"""Magnetics of the crossed loops (ADR 0011): every mutual inductance
between row loops, column loops and the wound discs of the pieces.

Conventions: dimensions in mm, inductance in uH, fields per ampere in
uH/mm2. Every loop is wound counterclockwise seen from above, so a disc
inside a loop couples positively and a disc in the next row negatively.
Loops are sets of straight filaments, discs are area quadratures weighted
by the number of turns enclosing each point.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
from numpy.typing import ArrayLike

from .config import BoardConfig
from .physics import MU0_H_PER_M

_MU0_4PI_UH_PER_MM = MU0_H_PER_M / (4.0 * math.pi) * 1e3
_ROUND_WIRE_GMR = math.exp(-0.25)  # geometric mean radius over the wire radius
_DISC_ANGLES = 16
_CORE_NODES, _WINDING_NODES = 4, 6
_RING_NODES, _RING_ANGLES = 6, 96
_COUPLING_SAMPLES = 80


@dataclass(frozen=True)
class LoopSet:
    """Parallel loops, one per row: nested rectangular turns along the row."""

    count: int
    pitch_mm: float
    widths_mm: tuple[float, ...]  # across the row, one per nested turn
    spans_mm: tuple[tuple[float, float], ...]  # along the row, one per tile

    def center_mm(self, index: int) -> float:
        return (index + 0.5) * self.pitch_mm


@dataclass(frozen=True)
class Disc:
    """Area quadrature of a wound disc: offsets from its centre and the
    enclosed turns times area carried by each point."""

    dx_mm: np.ndarray
    dy_mm: np.ndarray
    weight_mm2: np.ndarray


@dataclass(frozen=True)
class DiscCoupling:
    """Mutual inductance of two coplanar discs against their distance,
    stored times the cube of the distance, which varies slowly."""

    distance_mm: np.ndarray
    scaled: np.ndarray

    def mutual_uH(self, distance_mm: ArrayLike) -> np.ndarray:
        d = np.asarray(distance_mm, dtype=float)
        return np.interp(d, self.distance_mm, self.scaled) / d**3


def _nested_widths(mean_mm: float, turns: int, turn_pitch_mm: float) -> tuple[float, ...]:
    return tuple(mean_mm + (2 * k - (turns - 1)) * turn_pitch_mm for k in range(turns))


def board_loops(cfg: BoardConfig) -> LoopSet:
    """The eight loops of one direction, each split over the tiles it crosses."""
    loop, pitch = cfg.cross_loops.loop, cfg.pitch.plateau_mm
    tile_mm, edge = loop.tile_squares * pitch, loop.edge_clearance_mm
    tiles = cfg.plateau.grid // loop.tile_squares
    return LoopSet(
        count=cfg.plateau.grid,
        pitch_mm=pitch,
        widths_mm=_nested_widths(loop.mean_width_mm, loop.turns, loop.turn_pitch_mm),
        spans_mm=tuple((k * tile_mm + edge, (k + 1) * tile_mm - edge) for k in range(tiles)),
    )


def wound_wire_mm(cfg: BoardConfig) -> float:
    """Outer diameter of the enamelled wire of the discs and the rig loops."""
    return cfg.cross_loops.disc.wire_mm + cfg.resonator.coil.insulation_extra_mm


def rig_loops(cfg: BoardConfig) -> LoopSet:
    """The hand-wound loops of the test: full length, turns touching."""
    loop, pitch = cfg.cross_loops.loop, cfg.pitch.plateau_mm
    edge = loop.edge_clearance_mm
    return LoopSet(
        count=cfg.cross_loops.rig.squares,
        pitch_mm=pitch,
        widths_mm=_nested_widths(loop.mean_width_mm, loop.turns, wound_wire_mm(cfg)),
        spans_mm=((edge, cfg.plateau.grid * pitch - edge),),
    )


def _disc_to_surface_mm(cfg: BoardConfig) -> float:
    """Middle of the winding down to the underside of the wood."""
    disc = cfg.cross_loops.disc
    return cfg.gap.surface_mm + cfg.gap.felt_mm + disc.base_floor_mm + disc.height_mm / 2.0


def board_heights_mm(cfg: BoardConfig) -> tuple[float, float]:
    """Winding above the row loops and above the column loops, on the tiles."""
    rows = _disc_to_surface_mm(cfg)
    return rows, rows + cfg.gap.pcb_mm


def rig_heights_mm(cfg: BoardConfig) -> tuple[float, float]:
    """The same two heights on the hand-wound rig."""
    wire = wound_wire_mm(cfg)
    rows = _disc_to_surface_mm(cfg) + wire / 2.0
    return rows, rows + wire + cfg.cross_loops.rig.support_mm


def make_disc(turns: float, outer_d_mm: float, core_d_mm: float) -> Disc:
    """Quadrature of a flat winding whose turns spread evenly from core to rim."""
    core, rim = core_d_mm / 2.0, outer_d_mm / 2.0
    radii, weights = [], []
    for start, end, nodes in ((0.0, core, _CORE_NODES), (core, rim, _WINDING_NODES)):
        x, w = np.polynomial.legendre.leggauss(nodes)
        radii.append(start + (end - start) * (x + 1.0) / 2.0)
        weights.append(w * (end - start) / 2.0)
    r, w = np.concatenate(radii), np.concatenate(weights)
    enclosing = turns * np.minimum(1.0, (rim - r) / (rim - core))
    angle = 2.0 * math.pi * (np.arange(_DISC_ANGLES) + 0.5) / _DISC_ANGLES
    return Disc(
        dx_mm=np.outer(r, np.cos(angle)).ravel(),
        dy_mm=np.outer(r, np.sin(angle)).ravel(),
        weight_mm2=np.repeat(w * r * enclosing * 2.0 * math.pi / _DISC_ANGLES, _DISC_ANGLES),
    )


def piece_disc(cfg: BoardConfig) -> Disc:
    disc = cfg.cross_loops.disc
    return make_disc(disc.turns, disc.outer_d_mm, disc.core_d_mm)


def _segment_bz(
    x: np.ndarray,
    y: np.ndarray,
    z: ArrayLike,
    start: tuple[float, float],
    end: tuple[float, float],
) -> np.ndarray:
    """Vertical Biot-Savart field of a straight filament in the plane z = 0."""
    length = math.hypot(end[0] - start[0], end[1] - start[1])
    ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    rx, ry = x - start[0], y - start[1]
    along = rx * ux + ry * uy
    aside = ux * ry - uy * rx
    distance2 = aside * aside + np.square(z)
    ends = along / np.sqrt(along**2 + distance2)
    ends = ends + (length - along) / np.sqrt((length - along) ** 2 + distance2)
    return _MU0_4PI_UH_PER_MM * aside / distance2 * ends


def rectangle_bz(
    x: np.ndarray, y: np.ndarray, z: ArrayLike, x0: float, x1: float, y0: float, y1: float
) -> np.ndarray:
    """Vertical field of one counterclockwise rectangular turn."""
    corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    sides = zip(corners, corners[1:] + corners[:1], strict=True)
    return sum(_segment_bz(x, y, z, start, end) for start, end in sides)


def loop_disc_mutual_uH(
    loops: LoopSet, disc: Disc, along_mm: ArrayLike, across_mm: ArrayLike, height_mm: ArrayLike
) -> np.ndarray:
    """Mutual inductances [loop, disc]. `along` runs with the loops: x for
    row loops, y for column loops. One height for all discs, or one each."""
    x = np.asarray(along_mm, dtype=float)[:, None] + disc.dx_mm
    y = np.asarray(across_mm, dtype=float)[:, None] + disc.dy_mm
    z = np.broadcast_to(np.asarray(height_mm, dtype=float), (x.shape[0],))[:, None]

    def flux(index: int) -> np.ndarray:
        center = loops.center_mm(index)
        field = sum(
            rectangle_bz(x, y, z, start, end, center - width / 2.0, center + width / 2.0)
            for width in loops.widths_mm
            for start, end in loops.spans_mm
        )
        return field @ disc.weight_mm2

    return np.stack([flux(index) for index in range(loops.count)])


def disc_mutual_uH(
    turns: float, outer_d_mm: float, core_d_mm: float, distance_mm: np.ndarray
) -> np.ndarray:
    """Neumann integral between two identical coplanar discs, by distance."""
    core, rim = core_d_mm / 2.0, outer_d_mm / 2.0
    x, w = np.polynomial.legendre.leggauss(_RING_NODES)
    radii, ring_turns = core + (rim - core) * (x + 1.0) / 2.0, turns * w / 2.0
    angle = 2.0 * math.pi * np.arange(_RING_ANGLES) / _RING_ANGLES
    cos, sin = np.cos(angle), np.sin(angle)
    facing = np.cos(angle[:, None] - angle[None, :])
    step2 = (2.0 * math.pi / _RING_ANGLES) ** 2
    rings = [(p, q) for p in range(_RING_NODES) for q in range(_RING_NODES)]

    def at(distance: float) -> float:
        total = 0.0
        for p, q in rings:
            dx = distance + radii[q] * cos[None, :] - radii[p] * cos[:, None]
            dy = radii[q] * sin[None, :] - radii[p] * sin[:, None]
            share = ring_turns[p] * ring_turns[q] * radii[p] * radii[q]
            total += share * float((facing / np.hypot(dx, dy)).sum())
        return _MU0_4PI_UH_PER_MM * total * step2

    return np.array([at(float(d)) for d in distance_mm])


@functools.lru_cache(maxsize=8)
def _coupling_curve(turns: int, outer_d_mm: float, core_d_mm: float, far_mm: float) -> DiscCoupling:
    distance = np.geomspace(outer_d_mm * 1.05, far_mm, _COUPLING_SAMPLES)
    mutual = disc_mutual_uH(turns, outer_d_mm, core_d_mm, distance)
    return DiscCoupling(distance_mm=distance, scaled=mutual * distance**3)


def disc_coupling(cfg: BoardConfig) -> DiscCoupling:
    """Coupling between two pieces, from touching discs to opposite corners."""
    disc = cfg.cross_loops.disc
    diagonal_mm = math.sqrt(2.0) * cfg.plateau.grid * cfg.pitch.plateau_mm
    return _coupling_curve(disc.turns, disc.outer_d_mm, disc.core_d_mm, diagonal_mm)


class _Filament(NamedTuple):
    axis: int  # 0 runs along x, 1 along y
    start: float
    end: float
    offset: float  # on the other axis
    sign: float


def _filaments(loops: LoopSet, index: int, crossed: bool) -> list[_Filament]:
    """Sides of one loop; `crossed` lays the loop along y instead of x."""
    center, sides = loops.center_mm(index), []
    for width in loops.widths_mm:
        low, high = center - width / 2.0, center + width / 2.0
        for start, end in loops.spans_mm:
            sides += [
                _Filament(0, start, end, low, 1.0),
                _Filament(1, low, high, end, 1.0),
                _Filament(0, start, end, high, -1.0),
                _Filament(1, low, high, start, -1.0),
            ]
    if not crossed:
        return sides
    return [side._replace(axis=1 - side.axis, sign=-side.sign) for side in sides]


def _filament_mutual_uH(a: _Filament, b: _Filament, distance_mm: float) -> float:
    """Grover's parallel filaments, as a sum over the four pairs of ends."""

    def term(u: float) -> float:
        return u * math.asinh(u / distance_mm) - math.hypot(u, distance_mm)

    ends = term(b.end - a.start) - term(b.end - a.end)
    ends += term(b.start - a.end) - term(b.start - a.start)
    return _MU0_4PI_UH_PER_MM * ends


def loop_mutual_uH(
    loops_a: LoopSet,
    index_a: int,
    loops_b: LoopSet,
    index_b: int,
    separation_mm: float,
    gmr_mm: float,
    crossed: bool = False,
) -> float:
    """Mutual inductance of two loops, or self-inductance of one with itself.

    `gmr_mm` is the geometric mean radius of the conductor, which stands
    for the distance of a filament to itself. `crossed` turns the second
    loop by a right angle.
    """
    total = 0.0
    for a in _filaments(loops_a, index_a, crossed=False):
        for b in _filaments(loops_b, index_b, crossed=crossed):
            if a.axis == b.axis:
                distance = max(math.hypot(a.offset - b.offset, separation_mm), gmr_mm)
                total += a.sign * b.sign * _filament_mutual_uH(a, b, distance)
    return total


def round_wire_gmr_mm(wire_mm: float) -> float:
    return _ROUND_WIRE_GMR * wire_mm / 2.0


def row_leakage(
    loops: LoopSet, disc: Disc, height_mm: float, along_mm: Sequence[float]
) -> np.ndarray:
    """Average mutuals [loop, square] of centred discs: what each loop reads
    of a piece one, two or more squares away, over the places in `along`."""
    centers = np.array([loops.center_mm(i) for i in range(loops.count)])
    tables = [
        loop_disc_mutual_uH(loops, disc, np.full(loops.count, x), centers, height_mm)
        for x in along_mm
    ]
    return np.mean(tables, axis=0)
