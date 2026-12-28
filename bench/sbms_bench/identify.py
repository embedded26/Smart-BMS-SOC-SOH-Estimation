"""Fit the cell model from recordings with known reference SOC.

With the time constants, the current knee and the activation temperature fixed,
terminal voltage is linear in every remaining parameter. The fit is therefore
one bounded least-squares problem per temperature, repeated over a small grid.
The grid values are chosen by predicting one fitting trip from the other.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np
from scipy.optimize import lsq_linear
from scipy.signal import lfilter

from .core import CellModel
from .datasets import Trip

N_OCV = 41
N_PAR = 11
TAU = ((10.0, 160.0), (20.0, 640.0), (20.0, 1280.0), (40.0, 640.0), (40.0, 1280.0))
ACTIVATION_K = (2500.0, 3500.0, 4500.0)
KNEE = (0.75, 1.5, 3.0, 6.0, 12.0)
SMOOTH_R = 0.3
SMOOTH_OCV = 0.05
PULL_OCV = 0.02
OCV_MIN_SLOPE = 0.05  # V per unit SOC
GRID_STEP_C = 5.0


@dataclass(frozen=True)
class Shape:
    """Parameters shared by all temperatures."""

    tau1: float
    tau2: float
    activation_k: float


def hat(soc: np.ndarray, n: int) -> np.ndarray:
    """Linear interpolation weights on a uniform grid over 0..1."""
    pos = np.clip(soc, 0, 1) * (n - 1)
    k = np.minimum(pos.astype(int), n - 2)
    w = pos - k
    out = np.zeros((len(soc), n))
    rows = np.arange(len(soc))
    out[rows, k] = 1 - w
    out[rows, k + 1] = w
    return out


def branch(drive: np.ndarray, tau: float, dt: float = 1.0) -> np.ndarray:
    a = np.exp(-dt / tau)
    return lfilter([1 - a], [1, -a], drive, axis=0)


def arrhenius(temp_c: np.ndarray, ref_c: float, activation_k: float) -> np.ndarray:
    return np.exp(activation_k * (1 / (temp_c + 273.15) - 1 / (ref_c + 273.15)))


@dataclass
class TemperatureFit:
    temp_c: float
    shape: Shape
    knee: float
    ocv_v: np.ndarray
    r: np.ndarray  # [3, N_PAR]: r0, r1, r2 at temp_c

    def voltage(self, trip: Trip) -> np.ndarray:
        """Open-loop simulation with the reference SOC."""
        x = np.r_[np.zeros(N_PAR), self.r.ravel()]
        return hat(trip.soc, N_OCV) @ self.ocv_v + (
            _features(trip, self.shape, self.knee, self.temp_c) @ x
        )


def _features(trip: Trip, shape: Shape, knee: float, ref_c: float) -> np.ndarray:
    b = hat(trip.soc, N_PAR)
    scaled = b * arrhenius(trip.temp, ref_c, shape.activation_k)[:, None]
    i = trip.current[:, None]
    return np.hstack(
        [
            b,
            scaled * i,
            branch(scaled * (knee * np.arcsinh(i / knee)), shape.tau1),
            branch(scaled * i, shape.tau2),
        ]
    )


def base_ocv(c20: Trip) -> np.ndarray:
    order = np.argsort(c20.soc)
    return np.interp(np.linspace(0, 1, N_OCV), c20.soc[order], c20.voltage[order])


def _prior_gram() -> np.ndarray:
    d2 = np.diff(np.eye(N_PAR), 2, axis=0)
    rows = [
        np.kron(np.eye(4)[k], (SMOOTH_R if k else SMOOTH_OCV) * d2) for k in range(4)
    ]
    rows.append(np.kron(np.eye(4)[0], PULL_OCV * np.eye(N_PAR)))
    a = np.vstack(rows)
    return a.T @ a


def fit_temperature(
    trips: Iterable[Trip], c20: Trip, shape: Shape, ref_c: float
) -> TemperatureFit:
    trips = list(trips)
    base = base_ocv(c20)
    n = N_PAR
    low = np.r_[np.full(n, -0.2), np.full(3 * n, 1e-4)]
    best = None
    for knee in KNEE:
        gram = _prior_gram()
        rhs = np.zeros(4 * n)
        power = 0.0
        for trip in trips:  # equal weight, however long the recording is
            a = _features(trip, shape, knee, ref_c)
            y = trip.voltage - hat(trip.soc, N_OCV) @ base
            gram += a.T @ a / len(y)
            rhs += a.T @ y / len(y)
            power += y @ y / len(y)
        # Bounded least squares through the Cholesky factor.
        chol = np.linalg.cholesky(gram + 1e-10 * np.eye(4 * n)).T
        target = np.linalg.solve(chol.T, rhs)
        x = lsq_linear(chol, target, (low, np.inf), tol=1e-8).x
        cost = power - 2 * rhs @ x + x @ gram @ x
        if best is None or cost < best[0]:
            best = (cost, knee, x)
    _, knee, x = best
    grid = np.linspace(0, 1, N_OCV)
    ocv = base + hat(grid, n) @ x[:n]
    ramp = OCV_MIN_SLOPE * grid
    ocv = np.maximum.accumulate(ocv - ramp) + ramp
    return TemperatureFit(ref_c, shape, knee, ocv, x[n:].reshape(3, n))


def error_table(residuals: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """RMS of the slow part of held-out voltage error, by SOC."""
    num = np.zeros(N_PAR)
    den = np.zeros(N_PAR)
    for soc, slow in residuals:
        b = hat(soc, N_PAR)
        num += b.T @ slow**2 / len(soc)
        den += b.sum(0) / len(soc)
    seen = den > 0.02
    grid = np.arange(N_PAR)
    var = np.interp(grid, grid[seen], num[seen] / den[seen])
    # A few trips give a noisy RMS, so share it between neighbours.
    padded = np.pad(var, 1, mode="edge")
    return np.sqrt(0.25 * padded[:-2] + 0.5 * var + 0.25 * padded[2:])


def slow_part(error: np.ndarray, seconds: int = 60) -> np.ndarray:
    kernel = np.ones(seconds) / seconds
    padded = np.pad(error, (seconds // 2, seconds - 1 - seconds // 2), mode="edge")
    return np.convolve(padded, kernel, mode="valid")


@dataclass
class GroupFit:
    fit: TemperatureFit
    sigma_v: np.ndarray
    held_out_rmse_v: float
    fast_rmse_v: float


def _fit_group(job: tuple[list[Trip], list[Trip], Trip, Shape, bool]) -> GroupFit:
    drives, extra, c20, shape, final = job
    ref_c = float(np.median(np.concatenate([t.temp for t in drives])))
    held_out, slow, fast = [], [], []
    for k, trip in enumerate(drives):
        others = [t for j, t in enumerate(drives) if j != k]
        error = trip.voltage - fit_temperature(
            others + extra, c20, shape, ref_c
        ).voltage(trip)
        drift = slow_part(error)
        held_out.append(np.mean(error**2))
        fast.append(np.mean((error - drift) ** 2))
        slow.append((trip.soc, drift))
    fit = fit_temperature(drives + extra, c20, shape, ref_c) if final else None
    return GroupFit(
        fit,
        error_table(slow),
        float(np.sqrt(np.mean(held_out))),
        float(np.sqrt(np.mean(fast))),
    )


def fit_cell(
    groups: list[tuple[list[Trip], list[Trip], Trip]], q_nominal_ah: float
) -> tuple[CellModel, list[GroupFit]]:
    """groups holds (drive trips, other recordings, C/20 discharge)."""
    shapes = [Shape(*tau, k) for tau, k in itertools.product(TAU, ACTIVATION_K)]
    with ProcessPoolExecutor() as pool:
        jobs = [(*g, s, False) for s in shapes for g in groups]
        scores = [r.held_out_rmse_v for r in pool.map(_fit_group, jobs)]
        mean = np.log(np.reshape(scores, (len(shapes), len(groups)))).mean(1)
        shape = shapes[int(np.argmin(mean))]
        fits = list(pool.map(_fit_group, [(*g, shape, True) for g in groups]))
    return assemble(fits, q_nominal_ah), fits


def assemble(groups: list[GroupFit], q_nominal_ah: float) -> CellModel:
    """Resample on an even temperature grid.

    Resistance is close to exponential in 1/T. Interpolating its logarithm here
    lets the firmware use plain linear interpolation on a finer grid.
    """
    groups = sorted(groups, key=lambda g: g.fit.temp_c)
    at = np.array([g.fit.temp_c for g in groups])
    shape = groups[0].fit.shape
    temps = np.unique(
        np.r_[
            at.min(),
            np.arange(np.ceil(at.min() / GRID_STEP_C), at.max() / GRID_STEP_C)
            * GRID_STEP_C,
            at.max(),
        ]
    )

    def resample(rows: list[np.ndarray], inverse: bool) -> np.ndarray:
        x, xq = (-1 / (at + 273.15), -1 / (temps + 273.15)) if inverse else (at, temps)
        y = np.log(np.stack(rows)) if inverse else np.stack(rows)
        out = np.stack([np.interp(xq, x, col) for col in y.T], axis=1)
        return np.exp(out) if inverse else out

    r = [resample([g.fit.r[k] for g in groups], True) for k in range(3)]
    return CellModel(
        q_nominal_ah=q_nominal_ah,
        temp_c=temps,
        ocv_v=resample([g.fit.ocv_v for g in groups], False),
        r0_ohm=r[0],
        r1_ohm=r[1],
        r2_ohm=r[2],
        sigma_v=resample([g.sigma_v for g in groups], False),
        tau1_s=np.full(len(temps), shape.tau1),
        tau2_s=np.full(len(temps), shape.tau2),
        i0_a=resample([np.array([g.fit.knee]) for g in groups], True)[:, 0],
    )
