"""The loop rig that exists only on paper is as uneven as one made by hand:
the values it gives are those to expect at the bench."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "measurements"))

from loopsim import make_simulated_rig  # noqa: E402
from loopsteps import CHECKS, check_steps, position_mm, reference_steps  # noqa: E402


def test_every_loop_answers_within_its_tolerance(cfg):
    spread = cfg.cross_loops.tolerances.gain_pct / 100.0
    gains = np.array([make_simulated_rig(cfg, seed).gains for seed in range(40)])
    assert np.all(np.linalg.matrix_rank(gains) == 1)  # one factor per row, one per column
    assert gains.min() >= (1.0 - spread) ** 2 and gains.max() <= (1.0 + spread) ** 2
    assert gains.max() - gains.min() > 2.0 * spread


def test_every_disc_is_laid_within_the_error_of_a_hand(cfg):
    rig, limit = make_simulated_rig(cfg), cfg.cross_loops.rig.placing_mm
    steps = [*reference_steps(cfg, CHECKS), *check_steps(cfg, "B5", None)]
    errors = []
    for step in steps:
        for item, disc in zip(step.placed, rig.laid(step), strict=True):
            mark = position_mm(cfg, item, rig.lean_mm)
            errors.append(np.hypot(disc.x_mm - mark[0], disc.y_mm - mark[1]))
    assert 0.8 * limit < max(errors) <= limit
    assert np.median(errors) == pytest.approx(limit / np.sqrt(2.0), rel=0.2)


def test_a_seed_always_gives_the_same_rig(cfg):
    (step,) = check_steps(cfg, "B3", None)
    first, again, other = (make_simulated_rig(cfg, seed).record(step, 1) for seed in (3, 3, 4))
    assert first == again != other
