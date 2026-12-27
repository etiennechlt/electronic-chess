"""Losses of a hand-wound disc at the frequency of each class.

A disc is a pile of circular turns in the slot of its winding jig. The
field of all the others crosses every turn, and the eddy currents it
drives there cost far more than the plain resistance of the copper.
Both parts are exact here: that field (elliptic integrals), and what a
round wire loses in it (Bessel functions). The flat multiplier of
inductance.coil_esr_ohm is two to nine times too low for such a disc.

Lengths are in metres past the constructors, fields per ampere.
"""

from __future__ import annotations

import functools
import itertools
import math
from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
from scipy.special import ellipe, ellipk, jv

from .config import BoardConfig
from .physics import MU0_H_PER_M, RHO_CU_OHM_M
from .resonance import frequency_plan

_NESTED_STEP = math.sqrt(3.0) / 2.0  # a layer resting in the grooves of the last one
_RADIAL_NODES = 40


@dataclass(frozen=True)
class Winding:
    """Circular turns of one round wire, from the core outwards."""

    radius_m: np.ndarray
    height_m: np.ndarray  # from the middle of the slot
    copper_m: float  # diameter without enamel

    @property
    def length_m(self) -> np.ndarray:
        return 2.0 * math.pi * self.radius_m


def wind(turns: int, core_d_mm: float, slot_mm: float, copper_mm: float, wire_mm: float) -> Winding:
    """Turns laid side by side across the slot, layer upon layer."""
    across = int(slot_mm / wire_mm + 1e-9)
    if across < 1:
        raise ValueError(f"a wire of {wire_mm} mm does not enter a slot of {slot_mm} mm")
    pitch_mm = slot_mm / across
    layer_mm = wire_mm * (_NESTED_STEP if across > 1 else 1.0)

    def places() -> Iterator[tuple[float, float]]:
        for layer in itertools.count():
            nested = int(across > 1 and layer % 2 == 1)
            radius_mm = (core_d_mm + wire_mm) / 2.0 + layer * layer_mm
            for place in range(across - nested):
                yield radius_mm, (place + (1 + nested) / 2.0) * pitch_mm - slot_mm / 2.0

    radius_mm, height_mm = np.array(list(itertools.islice(places(), turns))).T
    return Winding(radius_mm * 1e-3, height_mm * 1e-3, copper_mm * 1e-3)


def _turn_pairs(winding: Winding) -> tuple[np.ndarray, ...]:
    """Radius, height and own index of every turn, against each other turn."""
    own, other = np.nonzero(~np.eye(len(winding.radius_m), dtype=bool))
    rise = winding.height_m[own] - winding.height_m[other]
    return own, winding.radius_m[own], winding.radius_m[other], rise


def winding_inductance_uH(winding: Winding) -> float:
    """Maxwell's mutual inductance of every pair of turns, and of each alone."""
    _, a, b, rise = _turn_pairs(winding)
    m = 4.0 * a * b / ((a + b) ** 2 + rise**2)
    k = np.sqrt(m)
    pairs = np.sqrt(a * b) * ((2.0 / k - k) * ellipk(m) - 2.0 / k * ellipe(m))
    alone = winding.radius_m * (np.log(16.0 * winding.radius_m / winding.copper_m) - 1.75)
    return float(MU0_H_PER_M * (pairs.sum() + alone.sum()) * 1e6)


def _crossing_field2(winding: Winding) -> np.ndarray:
    """Squared field across each turn, in T^2 for one ampere in the wire."""
    own, r, source, rise = _turn_pairs(winding)
    far2, near2 = (source + r) ** 2 + rise**2, (source - r) ** 2 + rise**2
    m = 4.0 * source * r / far2
    first, second = ellipk(m), ellipe(m)
    scale = MU0_H_PER_M / (2.0 * math.pi * np.sqrt(far2))
    square = source**2 - r**2 - rise**2
    axial = scale * (first + square / near2 * second)
    radial = scale * rise / r * ((source**2 + r**2 + rise**2) / near2 * second - first)

    count, radius = len(winding.radius_m), winding.radius_m
    # a bent wire also crosses its own field: the mean that stretches a ring
    bend = MU0_H_PER_M / (4.0 * math.pi * radius)
    bend = bend * (np.log(16.0 * radius / winding.copper_m) - 0.75)
    along_axis = np.bincount(own, axial, count) + bend
    return along_axis**2 + np.bincount(own, radial, count) ** 2


def skin_factor(copper_m: float, freq_hz: float) -> float:
    """Resistance of a lone straight round wire over its steady value."""
    x = np.sqrt(-2j * math.pi * freq_hz * MU0_H_PER_M / RHO_CU_OHM_M) * copper_m / 2.0
    return float((x * jv(0, x) / (2.0 * jv(1, x))).real)


def transverse_loss_w_per_m(copper_m: float, freq_hz: float) -> float:
    """Heat in a round wire crossed by an alternating field of one tesla peak."""
    radius, angular = copper_m / 2.0, 2.0 * math.pi * freq_hz
    k = np.sqrt(-1j * angular * MU0_H_PER_M / RHO_CU_OHM_M)
    nodes, weights = np.polynomial.legendre.leggauss(_RADIAL_NODES)
    rho = radius * (nodes + 1.0) / 2.0
    eddies = np.sum(radius / 2.0 * weights * rho * np.abs(jv(1, k * rho)) ** 2)
    inside = 2.0 / (k * jv(0, k * radius))
    return float(math.pi * angular**2 / (2.0 * RHO_CU_OHM_M) * abs(inside) ** 2 * eddies)


def winding_resistance_ohm(winding: Winding, freq_hz: float) -> float:
    """Series resistance at that frequency: skin effect, then eddy currents."""
    section_m2 = math.pi * winding.copper_m**2 / 4.0
    steady = RHO_CU_OHM_M * winding.length_m.sum() / section_m2
    crossed = float(np.sum(winding.length_m * _crossing_field2(winding)))
    eddies = 2.0 * transverse_loss_w_per_m(winding.copper_m, freq_hz) * crossed
    return float(steady * skin_factor(winding.copper_m, freq_hz) + eddies)


@functools.lru_cache(maxsize=32)
def _disc_winding(
    turns: int, core_d_mm: float, slot_mm: float, copper_mm: float, wire_mm: float
) -> Winding:
    return wind(turns, core_d_mm, slot_mm, copper_mm, wire_mm)


def disc_winding(cfg: BoardConfig) -> Winding:
    disc = cfg.cross_loops.disc
    wire_mm = disc.wire_mm + cfg.resonator.coil.insulation_extra_mm
    return _disc_winding(disc.turns, disc.core_d_mm, disc.height_mm, disc.wire_mm, wire_mm)


def turn_worth(cfg: BoardConfig) -> float:
    """What the last turn takes from the own frequency of a disc, as a share."""
    full = disc_winding(cfg)
    fewer = Winding(full.radius_m[:-1], full.height_m[:-1], full.copper_m)
    return math.sqrt(winding_inductance_uH(full) / winding_inductance_uH(fewer)) - 1.0


def disc_quality(cfg: BoardConfig) -> np.ndarray:
    """Quality factor of the disc at the frequency of each class."""
    winding, inductance_h = disc_winding(cfg), cfg.resonator.L_target_uH * 1e-6
    return np.array(
        [
            2.0 * math.pi * line.f0_hz * inductance_h / winding_resistance_ohm(winding, line.f0_hz)
            for line in frequency_plan(cfg).lines
        ]
    )
