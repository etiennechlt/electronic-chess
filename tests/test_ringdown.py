"""Own frequency and quality of a resonator from one recorded ringdown."""

import numpy as np
import pytest

from chessboard_calc.ringdown import fit_ringdown

FS_HZ, SAMPLES = 2_236_842.0, 224


def _record(own_hz, quality, amplitude, noise, seed, phase=0.7, rest=0.3):
    t = np.arange(SAMPLES) / FS_HZ
    decay = np.pi * own_hz / quality
    tone = amplitude * np.exp(-decay * t) * np.cos(2 * np.pi * own_hz * t + phase)
    return rest + tone + np.random.default_rng(seed).normal(0.0, noise, SAMPLES)


@pytest.mark.parametrize(
    ("own_hz", "quality", "amplitude"),
    [
        (216.6e3, 30.0, 7e-3),
        (223.1e3, 30.0, 7e-3),
        (379.9e3, 30.0, 11e-3),
        (612.6e3, 26.0, 13e-3),
    ],
)
def test_own_frequency_is_found_within_a_tenth_of_the_tuning_step(own_hz, quality, amplitude):
    # one turn moves a disc by 1.8 %; the tune command averages ten records
    records = [_record(own_hz, quality, amplitude, 0.5e-3 / 10**0.5, seed) for seed in range(8)]
    found = [fit_ringdown(record, FS_HZ, guess_hz=own_hz * 0.985).own_hz for record in records]
    assert np.abs(np.array(found) / own_hz - 1.0).max() < 0.0018


def test_clean_record_gives_back_every_parameter():
    fit = fit_ringdown(_record(216.6e3, 43.0, 9e-3, 0.0, 0), FS_HZ, guess_hz=212.0e3)
    assert fit.own_hz == pytest.approx(216.6e3, abs=1.0)
    assert fit.quality == pytest.approx(43.0, rel=1e-3)
    assert fit.amplitude == pytest.approx(9e-3, rel=1e-3)


def test_a_first_guess_five_percent_off_still_converges():
    # the first reading of a freshly wound disc, two turns too many or worse
    fit = fit_ringdown(_record(216.6e3, 43.0, 9e-3, 0.5e-3, 3), FS_HZ, guess_hz=205.8e3)
    assert fit.own_hz == pytest.approx(216.6e3, abs=200.0)


def test_a_flat_record_is_not_given_a_frequency():
    with pytest.raises(ValueError, match="flat"):
        fit_ringdown(np.full(SAMPLES, 0.3), FS_HZ, guess_hz=216.6e3)


def test_noise_without_a_resonator_is_not_given_a_frequency():
    silence = np.random.default_rng(4).normal(0.3, 0.5e-3, SAMPLES)
    with pytest.raises(ValueError, match="no ringdown"):
        fit_ringdown(silence, FS_HZ, guess_hz=216.6e3)
