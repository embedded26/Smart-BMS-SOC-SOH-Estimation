"""The search behind the filter settings, for this filter and for the EKF.

Both are scored on the LG tuning trips (mixed cycles 3 and 4) with the same
objective. The search draws settings at random. The committed values are not
its winner digit for digit: this filter's were then simplified by hand to round
numbers with the measured voltage-error table, the EKF's were rounded. `make tune`
therefore also scores the committed values, so the difference is visible.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from functools import partial

import numpy as np

from .core import CellModel, Estimator, default_config
from .datasets import Trip
from .scenarios import FIELD, LAB, TUNED_EKF, draw, tell

DRAWS = 4
SEARCHES = {"sbms": 500, "ekf_tuned": 200}
KEYS = (
    "sigma_voltage_noise",
    "load_error",
    "model_error_length",
    "polarisation_error",
    "walk_rho",
    "sigma_rho",
)
TABLE = "voltage_error_table"  # multiplier; 0 leaves white noise only


def candidates(method: str) -> list[dict]:
    rng = np.random.default_rng([0, method == "sbms"])

    def between(low: float, high: float) -> float:
        return float(np.exp(rng.uniform(np.log(low), np.log(high))))

    out = []
    for _ in range(SEARCHES[method]):
        ekf = method == "ekf_tuned"
        out.append(
            {
                TABLE: 0.0 if ekf else between(0.1, 2),
                "sigma_voltage_noise": between(0.02, 0.5)
                if ekf
                else between(0.003, 0.3),
                "load_error": 0.0 if ekf else between(0.1, 4),
                "model_error_length": between(0.03, 1),
                "polarisation_error": between(0.005, 0.2),
                "walk_rho": between(0.01, 0.3),
                "sigma_rho": between(0.05, 0.4),
            }
        )
    return out


def committed(method: str) -> dict:
    cfg = default_config()
    out = {TABLE: 1.0} | {k: float(getattr(cfg, k)) for k in KEYS}
    return out if method == "sbms" else out | {TABLE: 0.0} | TUNED_EKF


def objective(
    model: CellModel, trips: list[Trip], method: str, settings: dict
) -> float:
    """Sum of logs: SOC error and calibrated band width, in lab and in field."""
    arrays = {k: getattr(model, k) for k in CellModel.ARRAYS}
    arrays["sigma_v"] = arrays["sigma_v"] * settings[TABLE] + 1e-6
    scaled = CellModel(model.q_nominal_ah, **arrays)
    base = default_config().replace(**{k: settings[k] for k in KEYS})
    total = 0.0
    for scenario in (LAB, FIELD):
        cfg = tell(base, scenario)
        if method == "ekf_tuned":
            cfg = cfg.replace(
                sigma_current_offset=0.0,
                sigma_current_gain=0.0,
                sigma_voltage_offset=0.0,
                outlier_sigma=0.0,
            )
        square, sigma, score = [], [], []
        for trip in trips:
            for seed in range(DRAWS):
                case = draw(trip, scenario, seed)
                est = Estimator(scaled, cfg)
                est.init(case.soc0, scenario.soc_error, case.capacity0)
                out = est.run(case.current, case.voltage, case.temp, case.dt)
                error = np.abs(out["soc"].astype(float) - case.soc)
                square.append(np.mean(error**2))
                sigma.append(out["soc_sigma"].mean())
                score.append(np.max(error / out["soc_sigma"]))
        rmse = 100 * np.sqrt(np.mean(square))
        width = 100 * np.quantile(score, 0.9) * np.mean(sigma)
        total += float(np.log(rmse) + np.log(width))
    return total


def search(model: CellModel, trips: list[Trip]) -> dict:
    report = {}
    with ProcessPoolExecutor() as pool:
        for method in SEARCHES:
            job = partial(objective, model, trips, method)
            tried = candidates(method)
            values = list(pool.map(job, tried, chunksize=5))
            best = int(np.argmin(values))
            used = job(committed(method))
            report[method] = {
                "tried": len(tried),
                "best_objective": values[best],
                "best": tried[best],
                "committed_objective": used,
                "committed": committed(method),
                "better_than_committed": int(np.sum(np.array(values) < used)),
            }
    return report
