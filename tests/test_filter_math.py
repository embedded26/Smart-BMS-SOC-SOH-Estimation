"""Check the C filter against an independent double-precision implementation.

The C code stores the covariance in pieces. The reference below knows nothing
about that: it runs one textbook Schmidt-Kalman filter on the augmented state
[z, v1, v2, rho, kappa, initial-SOC, capacity, offset, gain, beta].
"""

import numpy as np
import pytest
from sbms_bench.core import NX, CellModel, Estimator, default_config


def small_noise_config():
    # A small per-sample noise is the harder case for single precision.
    return default_config().replace(sigma_voltage_noise=0.005, load_error=0.2)


def make_model() -> CellModel:
    grid = np.linspace(0, 1, 21)
    ocv = 3.0 + 0.9 * grid + 0.25 * grid**3 + 0.05 * np.sin(6 * grid)
    par = np.linspace(1.4, 1.0, 11)
    return CellModel(
        q_nominal_ah=3.0,
        temp_c=np.array([0.0, 25.0]),
        ocv_v=np.stack([ocv - 0.01, ocv]),
        r0_ohm=np.stack([0.05 * par, 0.02 * par]),
        r1_ohm=np.stack([0.06 * par, 0.015 * par]),
        r2_ohm=np.stack([0.03 * par, 0.01 * par]),
        sigma_v=np.stack([0.02 * par, 0.008 * par]),
        tau1_s=np.array([12.0, 8.0]),
        tau2_s=np.array([300.0, 200.0]),
        i0_a=np.array([3.0, 20.0]),
    )


def drive(n: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    level = np.repeat(rng.normal(-1.5, 3.0, n // 15 + 1), 15)[:n]
    return np.clip(level, -12, 5)


class Reference:
    """Double-precision augmented filter with gain rows of nuisances zeroed."""

    def __init__(self, model, cfg, soc, soc_sigma):
        self.m, self.c = model, cfg
        self.x = np.array([soc, 0, 0, 0, 1.0])
        scale = np.zeros((NX, 5))
        scale[0, 0] = soc_sigma
        scale[4, 1] = cfg.sigma_capacity
        p = np.zeros((10, 10))
        p[5:, 5:] = np.eye(5)
        p[:NX, 5:] = scale
        p[:NX, :NX] = scale @ scale.T
        p[3, 3] += cfg.sigma_rho**2
        self.p = p

    def look(self, table, z, t):
        n = table.shape[1]
        w = np.clip((t - 0.0) / 25.0, 0, 1)
        row = (1 - w) * table[0].astype(float) + w * table[1].astype(float)
        k = min(int(z * (n - 1)), n - 2)
        slope = (row[k + 1] - row[k]) * (n - 1)
        return row[k] + slope * (z - k / (n - 1)), slope

    def step(self, i, v, t, dt):
        m, c, x = self.m, self.c, self.x
        z = x[0]
        w = np.clip(t / 25.0, 0, 1)
        lin = lambda a: (1 - w) * float(a[0]) + w * float(a[1])  # noqa: E731
        a1, a2 = np.exp(-dt / lin(m.tau1_s)), np.exp(-dt / lin(m.tau2_s))
        i0 = lin(m.i0_a)
        sc = np.exp(x[3])
        d1 = (1 - a1) * sc * self.look(m.r1_ohm, z, t)[0] * i0 * np.arcsinh(i / i0)
        d2 = (1 - a2) * sc * self.look(m.r2_ohm, z, t)[0] * i
        full = dt / 3600 / m.q_nominal_ah
        f = np.eye(10)
        f[0, 4] = i * full
        f[1, 1], f[1, 3] = a1, d1
        f[2, 2], f[2, 3] = a2, d2
        f[0, 7] = x[4] * full * c.sigma_current_offset
        f[0, 8] = x[4] * full * i * c.sigma_current_gain
        phi = np.exp(-abs(x[4] * i * full) / c.model_error_length)
        f[9, 9] = phi
        q = np.zeros(10)
        q[1] = (1 - a1**2) * (c.polarisation_error * d1 / (1 - a1)) ** 2
        q[2] = (1 - a2**2) * (c.polarisation_error * d2 / (1 - a2)) ** 2
        q[3] = c.walk_rho**2 * dt / 3600
        q[4] = c.walk_kappa**2 * dt / 3600
        q[9] = 1 - phi**2
        self.x = np.array(
            [z + x[4] * i * full, a1 * x[1] + d1, a2 * x[2] + d2, x[3], x[4]]
        )
        p = f @ self.p @ f.T + np.diag(q)

        x = self.x
        ocv, slope = self.look(m.ocv_v, x[0], t)
        drop = np.exp(x[3]) * i * self.look(m.r0_ohm, x[0], t)[0]
        sb = np.hypot(self.look(m.sigma_v, x[0], t)[0], c.sigma_voltage_offset)
        # e = estimate - truth, so beta enters the innovation with minus sign.
        h = np.array([slope, 1, 1, drop, 0, 0, 0, 0, 0, -sb])
        r = c.sigma_voltage_noise**2 + (c.load_error * (drop + x[1] + x[2])) ** 2
        s = h @ p @ h + r
        k = p @ h / s
        k[NX:] = 0
        self.x = x + k[:NX] * (v - ocv - drop - x[1] - x[2])
        ikh = np.eye(10) - np.outer(k, h)
        self.p = ikh @ p @ ikh.T + np.outer(k, k) * r


def simulate(model, cfg, rng, n, temp=25.0):
    """A cell whose errors are drawn exactly as the filter assumes."""
    ref = Reference(model, cfg, 0.9, 0.0)
    kappa = 1 + rng.normal(0, cfg.sigma_capacity)
    offset = rng.normal(0, cfg.sigma_current_offset)
    gain = rng.normal(0, cfg.sigma_current_gain)
    rho = rng.normal(0, cfg.sigma_rho)
    z, v1, v2, beta = 0.9, 0.0, 0.0, rng.normal()
    meas = drive(n, int(rng.integers(1 << 30)))
    truth, volts = np.empty(n), np.empty(n)
    lin = lambda a: float(np.interp(temp, model.temp_c, a))  # noqa: E731
    a1, a2 = np.exp(-1 / lin(model.tau1_s)), np.exp(-1 / lin(model.tau2_s))
    i0 = lin(model.i0_a)
    for k, im in enumerate(meas):
        i = im * (1 + gain) + offset
        dz = kappa * i / 3600 / 3.0
        r1, r2 = ref.look(model.r1_ohm, z, temp)[0], ref.look(model.r2_ohm, z, temp)[0]
        v1 = a1 * v1 + (1 - a1) * np.exp(rho) * r1 * i0 * np.arcsinh(i / i0)
        v2 = a2 * v2 + (1 - a2) * np.exp(rho) * r2 * i
        z += dz
        phi = np.exp(-abs(dz) / cfg.model_error_length)
        beta = phi * beta + np.sqrt(1 - phi**2) * rng.normal()
        sb = np.hypot(ref.look(model.sigma_v, z, temp)[0], cfg.sigma_voltage_offset)
        volts[k] = (
            ref.look(model.ocv_v, z, temp)[0]
            + np.exp(rho) * ref.look(model.r0_ohm, z, temp)[0] * i
            + v1
            + v2
            + sb * beta
            + rng.normal(0, cfg.sigma_voltage_noise)
        )
        truth[k] = z
    return meas, volts, truth


@pytest.mark.parametrize("temp", [0.0, 10.0, 25.0])
def test_matches_independent_reference(temp):
    model = make_model()
    cfg = small_noise_config().replace(walk_kappa=0.01, sigma_current_offset=0.05)
    est = Estimator(model, cfg)
    est.init(0.85, 0.08)
    ref = Reference(model, cfg, 0.85, 0.08)
    current, volts, _ = simulate(model, cfg, np.random.default_rng(1), 3000, temp)
    for i, v in zip(current, volts, strict=True):
        assert est.step(i, v, temp, 1.0) == 0
        ref.step(float(np.float32(i)), float(np.float32(v)), temp, 1.0)
    st = est.state
    s = np.array(st.s)
    total = s.T @ s + np.array(st.b_cov) + np.array(st.n_cov)
    want = np.diag(ref.p)[:NX]
    np.testing.assert_allclose(np.array(st.x), ref.x, atol=2e-4)
    np.testing.assert_allclose(np.diag(total), want, rtol=0.01)


def test_sigma_is_honest_when_assumptions_hold():
    """Normalised errors over many simulated cells must have variance near 1."""
    model = make_model()
    cfg = small_noise_config().replace(
        walk_rho=0.0, polarisation_error=0.0, load_error=0.0
    )
    rng = np.random.default_rng(7)
    scores = []
    for _ in range(60):
        meas, volts, truth = simulate(model, cfg, rng, 2700)
        est = Estimator(model, cfg)
        est.init(0.9 + rng.normal(0, 0.03), 0.03)
        n = len(meas)
        out = est.run(meas, volts, np.full(n, 25.0), np.ones(n))
        pick = [600, 1500, 2699]
        scores.append((out["soc"][pick] - truth[pick]) / out["soc_sigma"][pick])
    mean_square = np.mean(np.square(scores))
    assert 0.65 < mean_square < 1.45
