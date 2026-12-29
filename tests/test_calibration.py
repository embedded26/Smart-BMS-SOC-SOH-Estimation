"""The calibration step must deliver the coverage it promises."""

import numpy as np
import pytest
from sbms_bench.evaluate import conformal_factor


def test_rank_uses_the_finite_sample_correction():
    scores = np.arange(1.0, 21.0)[:, None]
    # ceil(21 * 0.9) = 19, not 18
    assert conformal_factor(scores) == 19.0


def test_refuses_when_there_are_too_few_trips():
    with pytest.raises(ValueError, match="cannot support"):
        conformal_factor(np.ones((8, 5)), miss_rate=0.1)


def test_covers_new_trips_even_if_sigma_is_badly_scaled():
    rng = np.random.default_rng(3)
    hits = []
    for _ in range(2000):
        scores = 7.0 * rng.standard_t(3, size=(21, 1)) ** 2
        hits.append(scores[-1, 0] <= conformal_factor(scores[:-1]))
    # Exact expectation is 19/21 = 0.905.
    assert np.mean(hits) == pytest.approx(19 / 21, abs=0.02)
