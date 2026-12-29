"""The C audit against a plain double-precision version of the same steps."""

import numpy as np
import pytest
from sbms_bench.core import ESTIMATE, Audit, CellModel


@pytest.fixture
def model():
    flat = np.full((2, 2), 0.02)
    ocv = np.tile(np.linspace(3.0, 4.2, 13), (2, 1))
    return CellModel(
        3.0, np.array([0.0, 25.0]), ocv, flat, flat, flat, flat,
        np.array([10.0, 10.0]), np.array([200.0, 200.0]), np.array([5.0, 5.0]),
    )  # fmt: skip


def test_matches_reference_on_a_random_trip(model):
    rng = np.random.default_rng(5)
    n, capacity, offset = 7000, 2.8, -0.04
    dt = np.ones(n)
    current = rng.uniform(-2.4, 0.2, n)
    soc = 1 + np.cumsum(current) / 3600 / capacity
    out = np.zeros(n, dtype=ESTIMATE)
    out["soc"] = soc + 0.03 * np.sin(np.arange(n) / 900)
    out["soc_sigma"] = 0.01 + 0.01 * np.arange(n) / n
    rest_v = 3.0 + 1.2 * soc[-1]

    audit = Audit(2.0, 2.5)
    audit.trip(current + offset, dt, out)
    audit.rest(model, rest_v, 25.0)
    back = -current.sum() / 3600
    audit.count(back / 3 + offset, 3 * 3600)
    assert audit.full() == "inside"

    # 7000 s do not fit in 32 one-minute points: spacing doubles twice.
    points = np.arange(240, n + 1, 240) - 1
    want = np.max(np.abs(out["soc"] - soc)[points] / out["soc_sigma"][points])
    assert audit.state.current_offset_a == pytest.approx(offset, rel=1e-3)
    assert audit.state.capacity_ah == pytest.approx(capacity, rel=1e-3)
    assert audit.state.last_score == pytest.approx(want, rel=0.02)


def test_reaches_the_target_when_the_fleet_band_is_too_narrow(model):
    """Scores drawn 2.5 times larger than the fleet's; 300 trips, 20 products."""
    rng = np.random.default_rng(8)
    n = 1400  # to 22 %, low enough for the rest to count
    current, dt = np.full(n, -6.0), np.ones(n)
    soc = 1 + np.cumsum(current) / 3600 / 3.0
    late = []
    for _ in range(20):
        audit = Audit(2.0, 2.0)
        for k in range(300):
            score = 2.5 * 2.0 * abs(rng.normal()) / 1.645
            if k >= 100:
                late.append(score <= audit.band)
            out = np.zeros(n, dtype=ESTIMATE)
            out["soc_sigma"] = 0.01
            out["soc"] = soc + 0.01 * score
            audit.trip(current, dt, out)
            audit.rest(model, 3.0 + 1.2 * soc[-1], 25.0)
            audit.count(6.0, n)
            assert audit.full() in ("inside", "outside")
    assert np.mean(late) == pytest.approx(0.90, abs=0.02)
