"""Own frequency and quality factor of a resonator, from one ringdown.

A decaying sine on a steady voltage is fitted by least squares. Only the
frequency and the decay are searched; amplitude, phase and rest voltage
follow from them exactly, which keeps the search short and robust.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

_COARSE_SPAN, _COARSE_STEPS = 0.08, 81  # own frequencies tried around the guess
_FIRST_QUALITY = 50.0
_LEAST_EXPLAINED = 0.5  # share of the variance, below which nothing rings


@dataclass(frozen=True)
class Ringdown:
    own_hz: float
    quality: float
    amplitude: float  # at the start of the record, in the unit of the record


def fit_ringdown(record: np.ndarray, sample_rate_hz: float, guess_hz: float) -> Ringdown:
    """Fit one record. Raises ValueError when it holds no ringdown."""
    values = np.asarray(record, dtype=float)
    if np.ptp(values) == 0.0:
        raise ValueError("no ringdown: the record is flat")
    time = np.arange(len(values)) / sample_rate_hz

    def solve(freq: float, decay: float) -> tuple[np.ndarray, np.ndarray]:
        envelope, angle = np.exp(-decay * time), 2.0 * np.pi * freq * time
        basis = np.column_stack(
            [envelope * np.cos(angle), envelope * np.sin(angle), np.ones_like(time)]
        )
        weights = np.linalg.lstsq(basis, values, rcond=None)[0]
        return weights, basis @ weights - values

    first_decay = np.pi * guess_hz / _FIRST_QUALITY
    tried = guess_hz * (1.0 + np.linspace(-_COARSE_SPAN, _COARSE_SPAN, _COARSE_STEPS))
    start = min(tried, key=lambda freq: float(np.sum(solve(freq, first_decay)[1] ** 2)))

    def residual(scaled: np.ndarray) -> np.ndarray:
        return solve(start * scaled[0], first_decay * np.exp(scaled[1]))[1] / values.std()

    found = least_squares(residual, x0=[1.0, 0.0], x_scale=[1e-3, 0.1])
    freq, decay = start * found.x[0], first_decay * np.exp(found.x[1])
    weights, error = solve(freq, decay)
    if 1.0 - error.var() / values.var() < _LEAST_EXPLAINED:
        raise ValueError(f"no ringdown near {guess_hz / 1e3:.0f} kHz in this record")
    return Ringdown(
        own_hz=float(freq),
        quality=float(np.pi * freq / decay),
        amplitude=float(np.hypot(weights[0], weights[1])),
    )
