"""Public recordings: download, verify, and turn into 1 Hz trips.

The files are used under CC BY 4.0 and are not redistributed here. The GitHub
mirrors are pinned to a commit and every file is checked against a SHA-256.
"""

from __future__ import annotations

import csv
import hashlib
import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
from scipy.io import loadmat

from .core import ROOT

DATA = ROOT / "data"
MANIFEST = Path(__file__).with_name("manifest.json")
STEP_S = 1.0


@dataclass
class Trip:
    """One recording that starts from a full charge, averaged to 1 Hz."""

    cell: str
    name: str
    group: str  # temperature campaign
    kind: str  # hppc, c20, mixed, standard
    current: np.ndarray
    voltage: np.ndarray
    temp: np.ndarray
    dt: np.ndarray
    soc: np.ndarray  # reference, at the end of each step
    q_ref_ah: float
    rest_voltage: float  # just before the trip
    closing_charge_ah: float | None = None  # back to full, where recorded
    closing_hours: float | None = None  # from the end of the trip until then

    @property
    def label(self) -> str:
        return f"{self.group}/{self.name}"


# C/20 discharge capacity measured in the same campaign, in Ah. Computed from
# the C/20 files by `c20_capacity` and checked against it in the benchmark.
LG_GROUPS = {
    "25degC": 25,
    "40degC": 40,
    "10degC": 10,
    "0degC": 0,
    "n10degC": -10,
    "n20degC": -20,
}
STANDARD = ("UDDS", "HWFET", "LA92", "US06")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(verbose: bool = True) -> None:
    """Download whatever is missing and verify every file."""
    manifest = json.loads(MANIFEST.read_text())

    def one(job: tuple[Path, str, str]) -> str | None:
        path, url, digest = job
        if not (path.exists() and _sha256(path) == digest):
            path.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(url) as response:
                path.write_bytes(response.read())
            if _sha256(path) != digest:
                path.unlink()
                return path.name
        return None

    jobs = [
        (
            DATA / cell / name,
            entry["base_url"] + urllib.parse.quote(item["path"]),
            item["sha256"],
        )
        for cell, entry in manifest.items()
        for name, item in entry["files"].items()
    ]
    with ThreadPoolExecutor(6) as pool:
        bad = [name for name in pool.map(one, jobs) if name]
    if bad:
        raise RuntimeError(f"checksum mismatch: {bad}")
    if verbose:
        print(f"{len(jobs)} files present and verified in {DATA}")


def to_1hz(t, v, i_ah, temp):
    """Average to 1 s bins. Charge comes from the tester's own Ah counter."""
    keep = np.concatenate([[True], np.diff(t) > 1e-6])
    t, v, i_ah, temp = t[keep], v[keep], i_ah[keep], temp[keep]
    edges = np.arange(t[0], t[-1], STEP_S)
    charge = np.interp(edges, t, i_ah)
    current = np.diff(charge) * 3600.0 / STEP_S
    area = np.concatenate([[0], np.cumsum(np.diff(t) * (v[1:] + v[:-1]) / 2)])
    volts = np.diff(np.interp(edges, t, area)) / STEP_S
    mid = edges[1:] - STEP_S / 2
    return current, volts, np.interp(mid, t, temp), charge[1:] - charge[0]


def _read_lg(path: Path):
    with path.open() as f:
        rows = csv.reader(f)
        next(rows)
        # Time [s], Voltage, Current, Temperature, Capacity
        a = np.array([r[2:7] for r in rows], dtype=float)
    return a[:, 0], a[:, 1], a[:, 4], a[:, 3]


def c20_capacity(path: Path) -> float:
    """Charge from full to the 2.8 V cut-off at C/20."""
    _, _, ah, _ = _read_lg(path)
    return float(ah[: ah.argmin() + 1].max() - ah.min())


def lg_trips(root: Path | None = None) -> list[Trip]:
    root = root or DATA / "lg_hg2"
    trips = []
    for group in LG_GROUPS:
        files = sorted((root / group).glob("*_parsed.csv"))
        q = c20_capacity(next(p for p in files if "C20DisCh" in p.name))
        for path in files:
            name = path.name.split("_", 1)[1].removesuffix("_parsed.csv")
            kind = {"HPPC": "hppc", "C20DisCh": "c20"}.get(name)
            if kind is None:
                kind = "standard" if name in STANDARD else "mixed"
            t, v, ah, temp = _read_lg(path)
            if kind in ("hppc", "c20"):  # keep the discharge half only
                end = int(ah.argmin()) + 1
                t, v, ah, temp = t[:end], v[:end], ah[:end], temp[:end]
            current, volts, temp_1, used = to_1hz(t, v, ah, temp)
            trips.append(
                Trip(
                    "LG HG2",
                    name,
                    group,
                    kind,
                    current,
                    volts,
                    temp_1,
                    np.full(len(current), STEP_S),
                    1.0 + used / q,
                    q,
                    float(v[0]),
                )
            )
    return trips


PANASONIC_GROUPS = ("25degC", "10degC", "0degC")
PANASONIC_KINDS = {
    "Cycle_1": "mixed",
    "Cycle_2": "mixed",
    "5pulse_HPPC": "hppc",
    "Test_C20": "c20",
}


def _read_mat(path: Path) -> list[np.ndarray]:
    mat = loadmat(path, simplify_cells=True)
    rec = next(v for k, v in mat.items() if not k.startswith("__"))
    cols = ("Time", "Voltage", "Ah", "Battery_Temp_degC")
    return [np.asarray(rec[c], dtype=float) for c in cols]


def panasonic_trips(root: Path | None = None) -> list[Trip]:
    """Recordings from before the cell aged noticeably (March to June 2017).

    Only one C/20 test exists, at 25 degC in May, so its capacity is used for
    all three temperatures. Later campaigns are left out: the cell lost about
    13 % of its 1C capacity by July and no reference exists in between.
    """
    root = root or DATA / "panasonic_18650pf"
    raw = {path: _read_mat(path) for path in sorted(root.glob("*/*.mat"))}
    c20_path = next(p for p in raw if "Test_C20" in p.name)
    c20_ah = raw[c20_path][2]
    q = float(c20_ah[: c20_ah.argmin() + 1].max() - c20_ah.min())
    trips = []
    for path, (t, v, ah, temp) in raw.items():
        kind = next(
            (k for s, k in PANASONIC_KINDS.items() if s.lower() in path.name.lower()),
            "standard",
        )
        if kind in ("hppc", "c20"):
            end = int(ah.argmin()) + 1
            t, v, ah, temp = t[:end], v[:end], ah[:end], temp[:end]
        current, volts, temp_1, used = to_1hz(t, v, ah, temp)
        name = path.stem.split("degC_", 1)[-1].removesuffix("_Pan18650PF")
        trips.append(
            Trip(
                "Panasonic 18650PF",
                "C20" if kind == "c20" else name,
                path.parent.name,
                kind,
                current,
                volts,
                temp_1,
                np.full(len(current), STEP_S),
                1.0 + used / q,
                q,
                float(v[0]),
            )
        )
    return trips


# In the order the laboratory ran them.
SAMSUNG_GROUPS = ("40degC", "25degC", "10degC", "0degC", "-10degC", "-20degC")


def intact(t: np.ndarray, ah: np.ndarray) -> bool:
    """False if rows run backwards in time or a stretch of driving is missing.

    Found after the first scoring, when two 40 degC trips showed impossible
    errors. It removes mixed cycles 3, 4 and 5 of that campaign.
    """
    dt = np.diff(t)
    return bool(np.all(dt > -1e-3) and np.all(np.abs(np.diff(ah))[dt > 5] < 0.03))


def samsung_trips(root: Path | None = None) -> list[Trip]:
    """All six campaigns in recorded order, each drive with the charge after it."""
    root = root or DATA / "samsung_30t"
    trips = []
    for group in SAMSUNG_GROUPS:
        paths = sorted((root / group).glob("*.mat"), key=_samsung_start)
        q = None
        for path, following in zip(paths, [*paths[1:], None], strict=True):
            name = path.stem.split("_")[2]
            if name.startswith("Charge"):
                continue
            t, v, ah, temp = _read_mat(path)
            kind = {"HPPC": "hppc", "C20DisCh": "c20"}.get(name)
            if kind == "c20":
                q = float(ah[: ah.argmin() + 1].max() - ah.min())
            if kind:
                end = int(ah.argmin()) + 1
                t, v, ah, temp = t[:end], v[:end], ah[:end], temp[:end]
            elif not intact(t, ah):
                continue
            else:
                kind = "standard" if name in STANDARD else "mixed"
            current, volts, temp_1, used = to_1hz(t, v, ah, temp)
            trip = Trip(
                "Samsung 30T",
                name,
                group,
                kind,
                current,
                volts,
                temp_1,
                np.full(len(current), STEP_S),
                used,  # turned into SOC below, once the capacity is known
                0.0,
                float(v[0]),
            )
            drive = kind in ("standard", "mixed")
            if drive and following is not None and "_Charge" in following.name:
                tc, _, charge, _ = _read_mat(following)
                trip.closing_charge_ah = float(charge[-1] - charge[0])
                gap = _samsung_start(following) - _samsung_start(path)
                trip.closing_hours = (
                    gap.total_seconds() - (t[-1] - t[0]) + tc[-1] - tc[0]
                ) / 3600
            trips.append(trip)
        for trip in trips:
            if trip.group == group:
                trip.q_ref_ah, trip.soc = q, 1.0 + trip.soc / q
    return trips


def _samsung_start(path: Path) -> datetime:
    return datetime.strptime(path.name[:14], "%m-%d-%y_%H.%M")
