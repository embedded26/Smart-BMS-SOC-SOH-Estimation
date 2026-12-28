"""A product's life: trips in recorded order, with a full charge after each.

The estimator starts in the middle of every trip as in the "field" scenario, but
the sensor errors now belong to the product and stay the same. After each trip
the product rests, is charged, and checks its own band.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial

import numpy as np

from .core import Audit, CellModel, default_config
from .datasets import Trip
from .evaluate import conformal_factor, interval_of_mean
from .scenarios import FIELD, draw, run_ekf, run_filter

DEVICES = 20
REST_S = 60  # the rest voltage is the mean over the last minute of the trip
# Used where the charge after the trip is not recorded or not complete. Taken
# from the recorded charges after the LG tuning and calibration trips.
CLOSING_EXCESS = 1.01
CLOSING_HOURS = 3.4


@dataclass
class Life:
    """One array entry per trip, in order."""

    score: np.ndarray  # largest true |error| / sigma
    sigma: np.ndarray  # mean over the trip
    band: np.ndarray  # in force during the trip
    audited: np.ndarray  # the score the product found for itself, or nan


def _closing_charge(trip: Trip) -> tuple[float, float]:
    used = trip.q_ref_ah * (1 - trip.soc[-1])
    if trip.closing_charge_ah is None or trip.closing_charge_ah < used:
        return CLOSING_EXCESS * used, CLOSING_HOURS
    return trip.closing_charge_ah, trip.closing_hours


def live(
    model: CellModel,
    trips: list[Trip],
    method: str,
    band: float,
    audit_score: float,
    device: int,
) -> Life:
    rng = np.random.default_rng([99, device])
    fixed = np.clip(rng.normal(size=4), -3, 3)
    gain = 1 + FIELD.current_gain * fixed[1]
    offset = FIELD.current_offset_a * fixed[2]
    audit = Audit(band, audit_score)
    rows = []
    for trip in trips:
        case = draw(trip, FIELD, device, fixed)
        if method == "sbms":
            out = run_filter(model, default_config(), FIELD, case)
        else:
            out = run_ekf(model, FIELD, case, tuned=True)
        error = np.abs(out["soc"].astype(float) - case.soc)
        in_force = audit.band
        if case.hours_before > 0:
            mean = case.ah_before / case.hours_before * gain + offset
            audit.count(mean, case.hours_before * 3600)
        audit.trip(case.current, case.dt, out)
        audit.rest(
            model,
            float(case.voltage[-REST_S:].mean()),
            float(case.temp[-REST_S:].mean()),
        )
        ah, hours = _closing_charge(trip)
        audit.count(ah / hours * gain + offset, hours * 3600)
        judged = audit.full() in ("inside", "outside")
        rows.append(
            (
                float(np.max(error / out["soc_sigma"])),
                float(out["soc_sigma"].mean()),
                in_force,
                audit.state.last_score if judged else np.nan,
            )
        )
    return Life(*np.array(rows).T)


def run_lives(
    model: CellModel, trips: list[Trip], method: str, band: float, audit_score: float
) -> list[Life]:
    job = partial(live, model, trips, method, band, audit_score)
    with ProcessPoolExecutor() as pool:
        return list(pool.map(job, range(DEVICES)))


def audit_quantile(model: CellModel, trips: list[Trip], method: str) -> float:
    """What the audit reports on the calibration trips, at the band's quantile."""
    lives = run_lives(model, trips, method, 1.0, 1.0)
    scores = np.array([x.audited for x in lives]).T
    if np.isnan(scores).any():
        raise RuntimeError("a calibration trip could not be audited")
    return conformal_factor(scores)


def summarise_lives(lives: list[Life], trips: list[Trip], fixed_band: float) -> dict:
    score = np.array([x.score for x in lives]).T  # [trip, device]
    sigma = np.array([x.sigma for x in lives]).T
    band = np.array([x.band for x in lives]).T
    audited = np.array([x.audited for x in lives]).T

    def block(limit: np.ndarray, rows: np.ndarray) -> dict:
        inside = (score <= limit)[rows].mean(1)
        return {
            "trip_coverage_pct": 100 * float(inside.mean()),
            "trip_coverage_95ci_pct": [100 * v for v in interval_of_mean(inside)],
            "half_width_pct": 100 * float((limit * sigma)[rows].mean()),
        }

    everything = np.arange(len(trips))
    fixed = np.full_like(band, fixed_band)
    # The honest rival: a band that is simply wider by the same amount.
    equal = fixed * (band * sigma).mean() / (fixed * sigma).mean()
    split = len(trips) // 2
    groups = list(dict.fromkeys(t.group for t in trips))
    out = {
        "trips": len(trips),
        "devices": len(lives),
        "audited_pct": 100 * float(np.isfinite(audited).mean()),
        "fixed": block(fixed, everything),
        "self_correcting": block(band, everything),
        "fixed_at_equal_width": block(equal, everything),
        "first_half": {
            "fixed": block(fixed, everything[:split]),
            "self_correcting": block(band, everything[:split]),
        },
        "second_half": {
            "fixed": block(fixed, everything[split:]),
            "self_correcting": block(band, everything[split:]),
        },
        "final_band_median": float(np.median(band[-1])),
        "by_group": {},
    }
    for g in groups:
        rows = np.array([i for i, t in enumerate(trips) if t.group == g])
        out["by_group"][g] = {
            "trips": len(rows),
            "fixed": block(fixed, rows),
            "self_correcting": block(band, rows),
        }
    return out
