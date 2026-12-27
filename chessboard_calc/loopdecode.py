"""Decoder of the crossed loops: from the sampled ringdown of a column
loop to the class of the piece standing on each square.

A piece is searched at a few frequencies around its class, because its
own frequency is only tuned to about one percent. The leakage a piece
leaves on neighbouring squares is undone with the nominal couplings, and
what remains is divided by the response of a reference piece. The real
part of that ratio is the share: one for a piece centred on its square,
negative for leakage, which therefore never passes for a piece.

The simulation and the loop test both decode with this module.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from .config import BoardConfig
from .resonance import frequency_plan, ringdown_tau_us
from .winding import disc_quality

EMPTY = -1


@dataclass(frozen=True)
class Listener:
    """Demodulation of the listening window, per class and offset."""

    freqs_hz: np.ndarray  # [class], ascending: black pawn to white king
    quality: np.ndarray  # [class], of a reference disc
    offsets: np.ndarray  # [offset], relative to the class frequency
    time_s: np.ndarray  # [sample], from the start of the window
    kernels: np.ndarray  # [class, offset, sample], complex
    burst_s: np.ndarray  # [class], length of the burst
    blanking_s: float


def make_listener(cfg: BoardConfig) -> Listener:
    scan = cfg.cross_loops.scan
    samples = scan.samples(cfg.mcu.sysclk_mhz)
    time = np.arange(samples) / scan.sample_rate_hz(cfg.mcu.sysclk_mhz)
    freqs = np.array([line.f0_hz for line in frequency_plan(cfg).lines])
    qualities = disc_quality(cfg)
    span = scan.offset_span_pct / 100.0
    offsets = np.linspace(-span, span, scan.offset_steps)
    fade_out = np.hanning(2 * samples)[samples:]

    def kernel(freq: float, quality: float) -> np.ndarray:
        tau = ringdown_tau_us(freq, quality) * 1e-6
        window = np.exp(-time / (scan.window_decay_ratio * tau)) * fade_out
        tones = np.exp(-2j * np.pi * freq * np.outer(1.0 + offsets, time))
        weighted = 2.0 / window.sum() * window * tones
        # subtracting the window-weighted mean makes a steady voltage read zero
        return weighted - np.outer(weighted.sum(axis=1), window) / window.sum()

    return Listener(
        freqs_hz=freqs,
        quality=qualities,
        offsets=offsets,
        time_s=time,
        kernels=np.stack([kernel(f, q) for f, q in zip(freqs, qualities, strict=True)]),
        burst_s=scan.burst_cycles / freqs,
        blanking_s=scan.blanking_us * 1e-6,
    )


def demodulate(listener: Listener, klass: int, records: ArrayLike) -> np.ndarray:
    """Phasors [offset, ...] of records [..., sample] taken after a burst of `klass`."""
    return np.moveaxis(np.asarray(records) @ listener.kernels[klass].T, -1, 0)


def mode_phasors(listener: Listener, poles: np.ndarray) -> np.ndarray:
    """Phasors [class, offset, mode] of free oscillations exp(pole t).

    Each mode is driven by cos(w t) through a burst of every class, then
    rings alone; the loops hear its time derivative.
    """
    drive = 2j * np.pi * listener.freqs_hz[:, None]
    burst = listener.burst_s[:, None]
    decayed = np.exp(poles * burst)
    charged = sum(
        (np.exp(tone * burst) - decayed) / (tone - poles) / 2.0 for tone in (drive, -drive)
    )
    at_start = poles * charged * np.exp(poles * listener.blanking_s)
    ringing = np.exp(np.outer(poles, listener.time_s))
    heard = np.einsum("kdt,mt->kdm", listener.kernels, ringing, optimize=True)
    return heard * at_start[:, None, :]


def resonator_poles(freq_hz: ArrayLike, quality: ArrayLike) -> tuple[np.ndarray, np.ndarray]:
    """Poles and residues [2, ...] of the current in a lone resonator of
    unit inductance under a unit drive."""
    w0 = 2.0 * np.pi * np.asarray(freq_hz, dtype=float)
    damping = -w0 / (2.0 * np.asarray(quality))
    ringing = np.sqrt(w0**2 - damping**2)
    poles = np.stack([damping + 1j * ringing, damping - 1j * ringing])
    return poles, poles / np.stack([2j * ringing, -2j * ringing])


def reference_phasors(listener: Listener) -> np.ndarray:
    """Phasors [class, offset] of a reference piece tuned to each offset."""
    classes, steps = len(listener.freqs_hz), len(listener.offsets)
    own = np.outer(listener.freqs_hz, 1.0 + listener.offsets)
    reference = np.empty((classes, steps), dtype=complex)
    for step in range(steps):
        poles, residues = resonator_poles(own[:, step], listener.quality)
        phasors = mode_phasors(listener, poles.ravel())[:, step].reshape(classes, 2, classes)
        reference[:, step] = np.einsum("kpk,pk->k", phasors, residues)
    return reference


def signal_share(
    phasors: np.ndarray,
    reference: np.ndarray,
    rows_inverse: np.ndarray,
    columns_inverse: np.ndarray,
) -> np.ndarray:
    """Share [row, column] of a centred reference piece, for one class.

    `phasors` is [offset, row, column] and `reference` [offset]. The own
    frequency is the offset where the square speaks loudest.
    """
    clean = np.einsum("ai,dij,bj->dab", rows_inverse, phasors, columns_inverse, optimize=True)
    loudest = np.abs(clean).argmax(axis=0)
    ratio = clean / reference[:, None, None]
    return np.take_along_axis(ratio, loudest[None], axis=0)[0].real


def identify(shares: np.ndarray, threshold: float) -> np.ndarray:
    """Class of each square from shares [class, row, column], or EMPTY."""
    return np.where(shares.max(axis=0) > threshold, shares.argmax(axis=0), EMPTY)
