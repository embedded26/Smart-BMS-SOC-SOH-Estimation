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
from pathlib import Path

import numpy as np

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

    def one(job: tuple[str, str, str, str]) -> str | None:
        cell, base, name, digest = job
        path = DATA / cell / name
        if not (path.exists() and _sha256(path) == digest):
            path.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(base + urllib.parse.quote(name)) as r:
                path.write_bytes(r.read())
            if _sha256(path) != digest:
                path.unlink()
                return name
        return None

    jobs = [
        (cell, entry["base_url"], name, digest)
        for cell, entry in manifest.items()
        for name, digest in entry["files"].items()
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
