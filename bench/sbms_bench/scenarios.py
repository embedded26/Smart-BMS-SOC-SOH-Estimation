"""What the estimator is told, and how wrong it is.

The recordings come from a laboratory tester. To see what a product would see,
the "field" scenario starts in the middle of a trip with a wrong SOC, a wrong
capacity and an imperfect sensor. All draws are seeded.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass

import numpy as np

from .core import CellModel, Config, Estimator, default_config
from .datasets import Trip


@dataclass(frozen=True)
class Scenario:
    name: str
    start_soc: tuple[float, float]  # the trip is entered at a random SOC here
    soc_error: float  # one standard deviation, as are all below
    capacity_error: float
    current_offset_a: float
    current_gain: float
    voltage_offset_v: float
    current_noise_a: float
    voltage_noise_v: float
    prior_current_a: float  # told to the filter: is the cell rested at start?


LAB = Scenario("lab", (1.0, 1.0), 0.01, 0.05, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
FIELD = Scenario(
    "field", (0.5, 0.95), 0.10, 0.05, 0.030, 0.005, 0.003, 0.020, 0.002, 3.0
)
SCENARIOS = {s.name: s for s in (LAB, FIELD)}


@dataclass
class Case:
    """One trip as the estimator sees it, with the truth kept alongside."""

    trip: Trip
    current: np.ndarray
    voltage: np.ndarray
    temp: np.ndarray
    dt: np.ndarray
    soc: np.ndarray
    soc0: float
    capacity0: float
    errors: np.ndarray  # SOC, capacity, gain, offset, voltage; in sigmas
    ah_before: float  # true charge moved between the full charge and the start
    hours_before: float


def draw(
    trip: Trip, scenario: Scenario, seed: int, device: np.ndarray | None = None
) -> Case:
    """`device` fixes the errors that stay with one product: all but the SOC."""
    key = zlib.crc32(f"{trip.cell}/{trip.label}/{scenario.name}".encode())
    rng = np.random.default_rng([key, seed])
    u, e = rng.uniform(), np.clip(rng.normal(size=5), -3, 3)
    if device is not None:
        e[1:] = device
    lo, hi = scenario.start_soc
    first = int(np.argmax(trip.soc <= lo + u * (hi - lo)))
    part = slice(first, None)
    n = len(trip.dt) - first
    truth = trip.soc[part]
    start = 1.0 if first == 0 else trip.soc[first - 1]
    return Case(
        trip,
        trip.current[part] * (1 + scenario.current_gain * e[2])
        + scenario.current_offset_a * e[3]
        + scenario.current_noise_a * rng.normal(size=n),
        trip.voltage[part]
        + scenario.voltage_offset_v * e[4]
        + scenario.voltage_noise_v * rng.normal(size=n),
        trip.temp[part],
        trip.dt[part],
        truth,
        float(np.clip(start + scenario.soc_error * e[0], 0, 1)),
        trip.q_ref_ah * (1 + scenario.capacity_error * e[1]),
        e,
        (start - 1.0) * trip.q_ref_ah,
        float(trip.dt[:first].sum()) / 3600,
    )


def tell(cfg: Config, scenario: Scenario) -> Config:
    """Give the filter the sensor's specification, not the actual errors."""
    return cfg.replace(
        sigma_capacity=scenario.capacity_error,
        sigma_current_offset=max(scenario.current_offset_a, 0.002),
        sigma_current_gain=max(scenario.current_gain, 0.001),
        sigma_voltage_offset=max(scenario.voltage_offset_v, 0.001),
        prior_current_a=scenario.prior_current_a,
    )


def run_filter(
    model: CellModel, cfg: Config, scenario: Scenario, case: Case
) -> np.ndarray:
    est = Estimator(model, tell(cfg, scenario))
    est.init(case.soc0, scenario.soc_error, case.capacity0)
    return est.run(case.current, case.voltage, case.temp, case.dt)


def run_coulomb(case: Case) -> np.ndarray:
    return case.soc0 + np.cumsum(case.current * case.dt) / 3600 / case.capacity0


TEXTBOOK_EKF = {"polarisation_error": 0.0, "load_error": 0.0}
TUNED_EKF = {
    "sigma_voltage_noise": 0.25,
    "polarisation_error": 0.018,
    "load_error": 0.0,
    "walk_rho": 0.14,
    "sigma_rho": 0.06,
}


def run_ekf(
    model: CellModel, scenario: Scenario, case: Case, tuned: bool
) -> np.ndarray:
    """The usual EKF: same cell model, every error treated as white noise.

    "textbook" sets the noise to the measured RMS voltage error. "tuned" sets
    it by search on the same trips and score as the main filter, which lands at
    0.25 V, more than ten times the real error.
    """
    settings = dict(TUNED_EKF if tuned else TEXTBOOK_EKF)
    if not tuned:
        rms = float(np.sqrt(np.mean(model.sigma_v**2)))
        settings["sigma_voltage_noise"] = float(np.hypot(rms, 0.002))
    arrays = {k: getattr(model, k) for k in CellModel.ARRAYS}
    arrays["sigma_v"] = np.full_like(model.sigma_v, 1e-6)
    cfg = default_config().replace(
        sigma_capacity=scenario.capacity_error,
        sigma_current_offset=0.0,
        sigma_current_gain=0.0,
        sigma_voltage_offset=0.0,
        prior_current_a=scenario.prior_current_a,
        outlier_sigma=0.0,
        **settings,
    )
    est = Estimator(CellModel(model.q_nominal_ah, **arrays), cfg)
    est.init(case.soc0, scenario.soc_error, case.capacity0)
    return est.run(case.current, case.voltage, case.temp, case.dt)
