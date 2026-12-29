"""Calibrate on one set of trips, then score on another."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial

import numpy as np

from .core import CAUSES, CellModel, default_config
from .datasets import Trip
from .scenarios import SCENARIOS, Case, draw, run_coulomb, run_ekf, run_filter

DRAWS = 20
MISS_RATE = 0.10
METHODS = ("sbms", "ekf_tuned", "ekf_textbook", "coulomb")


@dataclass
class Result:
    """Everything kept from one run of one method on one case."""

    trip: str
    group: str
    mean_square: float
    worst: float
    score: float  # largest |error| / sigma in the trip
    sigma: float  # mean over the trip
    capacity_error: float  # relative, at the end
    capacity_prior_error: float
    capacity_score: float
    capacity_sigma: float
    share: np.ndarray
    reopened: int


def _run(method: str, model: CellModel, scenario, case: Case) -> np.ndarray | None:
    if method == "sbms":
        return run_filter(model, default_config(), scenario, case)
    if method.startswith("ekf"):
        return run_ekf(model, scenario, case, tuned=method == "ekf_tuned")
    return None


def _draws(model: CellModel, method: str, scenario: str, trip: Trip) -> list[Result]:
    return [_one(model, method, scenario, trip, seed) for seed in range(DRAWS)]


def _one(
    model: CellModel, method: str, scenario_name: str, trip: Trip, seed: int
) -> Result:
    scenario = SCENARIOS[scenario_name]
    case = draw(trip, scenario, seed)
    prior = case.capacity0 / trip.q_ref_ah - 1
    out = _run(method, model, scenario, case)
    nan = float("nan")
    if out is None:
        error = run_coulomb(case) - case.soc
        extra = (nan, nan, prior, prior, nan, nan, np.full(len(CAUSES), nan), 0)
        return Result(
            trip.label,
            trip.group,
            float(np.mean(error**2)),
            float(np.abs(error).max()),
            *extra,
        )
    error = out["soc"].astype(float) - case.soc
    kappa_error = trip.q_ref_ah / out["capacity_ah"][-1] - 1
    # capacity_sigma is relative to the estimate; the score compares kappas.
    kappa_sigma = out["capacity_sigma"][-1] * trip.q_ref_ah / out["capacity_ah"][-1]
    return Result(
        trip.label,
        trip.group,
        float(np.mean(error**2)),
        float(np.abs(error).max()),
        float(np.max(np.abs(error) / out["soc_sigma"])),
        float(out["soc_sigma"].mean()),
        float(out["capacity_ah"][-1] / trip.q_ref_ah - 1),
        prior,
        float(abs(kappa_error) / kappa_sigma),
        float(out["capacity_sigma"][-1]),
        out["share"].mean(0),
        int(out["reopened"][-1]),
    )


def run_all(
    model: CellModel, trips: list[Trip], method: str, scenario: str
) -> list[list[Result]]:
    """Results as [trip][draw]."""
    with ProcessPoolExecutor() as pool:
        return list(pool.map(partial(_draws, model, method, scenario), trips))


def grid(results: list[list[Result]], get: Callable[[Result], float]) -> np.ndarray:
    return np.array([[get(r) for r in row] for row in results])


def conformal_factor(scores: np.ndarray, miss_rate: float = MISS_RATE) -> float:
    """Split conformal quantile with the trip as the unit.

    `scores` is [trip, draw]. The finite-sample rank is taken over trips for
    each draw, because draws of one trip are not independent trips. The factor
    is the median over draws.
    """
    n = len(scores)
    rank = int(np.ceil((n + 1) * (1 - miss_rate)))
    if rank > n:
        raise ValueError(f"{n} trips cannot support a miss rate of {miss_rate}")
    return float(np.median(np.sort(scores, axis=0)[rank - 1]))


def leave_one_out_coverage(results: list[list[Result]]) -> dict:
    """Coverage and width if the band were calibrated on the cell's own trips."""
    score = grid(results, lambda r: r.score)
    sigma = grid(results, lambda r: r.sigma)
    keep = ~np.eye(len(score), dtype=bool)
    bands = np.array([conformal_factor(score[k]) for k in keep])
    covered = (score <= bands[:, None]).mean(1)
    return {
        "trip_coverage_pct": 100 * float(covered.mean()),
        "trip_coverage_95ci_pct": [100 * v for v in interval_of_mean(covered)],
        "half_width_pct": 100 * float((bands[:, None] * sigma).mean()),
    }


def interval_of_mean(per_trip: np.ndarray, seed: int = 0) -> tuple[float, float]:
    """95 % bootstrap interval, resampling trips."""
    rng = np.random.default_rng(seed)
    pick = rng.integers(len(per_trip), size=(4000, len(per_trip)))
    low, high = np.quantile(per_trip[pick].mean(1), [0.025, 0.975])
    return float(low), float(high)


def summarise(
    results: list[list[Result]],
    band: float | None = None,
    capacity_band: float | None = None,
) -> dict:
    rmse = np.sqrt(grid(results, lambda r: r.mean_square).mean(1))
    prior = grid(results, lambda r: r.capacity_prior_error)
    out = {
        "trips": len(results),
        "runs": len(results) * DRAWS,
        "soc_rmse_pct": 100 * float(np.sqrt(np.mean(rmse**2))),
        "worst_error_median_pct": 100
        * float(np.median(grid(results, lambda r: r.worst))),
        "capacity_prior_rms_pct": 100 * float(np.sqrt(np.mean(prior**2))),
    }
    if band is None or capacity_band is None:
        return out
    score = grid(results, lambda r: r.score)
    covered = (score <= band).mean(1)
    capacity_error = grid(results, lambda r: r.capacity_error)
    capacity_covered = (
        grid(results, lambda r: r.capacity_score) <= capacity_band
    ).mean(1)
    share = np.mean([[r.share for r in row] for row in results], axis=(0, 1))
    out |= {
        "band": band,
        "half_width_pct": 100 * band * float(grid(results, lambda r: r.sigma).mean()),
        "trip_coverage_pct": 100 * float(covered.mean()),
        "trip_coverage_95ci_pct": [100 * v for v in interval_of_mean(covered)],
        "two_sigma_trip_coverage_pct": 100 * float((score <= 2).mean()),
        "capacity_rms_pct": 100 * float(np.sqrt(np.mean(capacity_error**2))),
        "capacity_band": capacity_band,
        "capacity_half_width_pct": 100
        * capacity_band
        * float(grid(results, lambda r: r.capacity_sigma).mean()),
        "capacity_coverage_pct": 100 * float(capacity_covered.mean()),
        "share": dict(zip(CAUSES, share.round(4).tolist(), strict=True)),
        "reopened_pct": 100 * float((grid(results, lambda r: r.reopened) > 0).mean()),
    }
    return out
