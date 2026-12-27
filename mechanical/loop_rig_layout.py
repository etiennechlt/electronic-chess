"""Where everything of the loop test lies on the table, in mm.

x runs along the files and y along the ranks from the corner of a1, as on
the plywood; the table top is z = 0. The cardboard is behind, the breadboard
and the Nucleo in front of it, farther from the loops than the test plan
asks for metal. A wire is the list of points it goes through.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "measurements"))

from loop_breadboard import LOOP_ENDS, SIZE_MM, hole_mm, nucleo_wires
from loopsteps import check_steps, position_mm, rig_discs

from chessboard_calc.config import BoardConfig
from chessboard_calc.loopfield import rig_loops, wound_wire_mm

Point = tuple[float, float, float]

BREADBOARD_AT = (215.0, -114.6)  # front left corner
NUCLEO_AT = (262.0, -210.0)
NUCLEO_MM = (82.5, 70.0, 1.6)  # lying with its USB socket to the right
NUCLEO_LIFT_MM = 9.0  # it stands on the pins under it
SOCKET_MM = 8.5  # height of the black sockets
SOCKET_TOP_MM = NUCLEO_LIFT_MM + NUCLEO_MM[2] + SOCKET_MM
PLUG_MM = (2.5, 2.5, 14.0)  # black end of a jumper wire
PIN_TOP_MM = SIZE_MM[2] + 5.5  # tip of the pin soldered to the end of a loop

# UM2505 rev 7, figure 6, USB socket on top: distance of each socket from
# the left edge, of its lowest pin from the lower edge, then its pins upwards.
SOCKETS = {
    "CN8": (10.87, 5.04, ("A5", "A4", "A3", "A2", "A1", "A0")),
    "CN6": (10.87, 22.82, ("VIN", "GND", "GND", "5V", "3V3", "NRST", "IOREF", "NC")),
    "CN9": (59.13, 5.04, ("D0", "D1", "D2", "D3", "D4", "D5", "D6", "D7")),
    "CN5": (
        59.13, 26.88, ("D8", "D9", "D10", "D11", "D12", "D13", "GND", "AREF", "D14", "D15"),
    ),
}
SOCKET_PITCH_MM = 2.54

WAITING_AT = (30.0, -75.0)  # discs not on the board, in a row
WAITING_STEP_MM = 45.0

# Leads of a loop: laid flat along the cardboard, each at its own distance
# from it so that no two pairs cross, then up to the breadboard.
_LANE_MM = 8.0
_LANE_STEP_MM = 6.0
_LAID_MM = 0.45  # middle of a pair lying on the table
_FLAT_MM = 1.3  # side by side until they are out from under the cardboard
_TURN_MM = 40.0  # length of one turn of the pair
_APART_MM = 0.46  # between the middles of its two wires
_STEP_MM = 0.5
LEAD_BEND_MM = 8.0
_CLIMB_AT_Y = -46.0  # where a pair opens, behind the breadboard
_CLIMB_MM = 13.0
_OPEN_MM = 6.0  # still side by side after the last turn
_LEAD_ARCS_MM = {"1": 23.0, "2": 18.5}  # the first goes over the pin of the second

# Jumper wires: pitches aside, so as not to hide the parts in front of the
# hole, and height, so that two wires that cross do not touch. They run side
# by side in front of the breadboard before they part.
JUMPERS_PART_AT_Y = BREADBOARD_AT[1] - 14.0
_JUMPERS = {
    "b6": (1.5, 46.0), "b12": (1.5, 43.0), "b18": (1.5, 49.0), "b24": (0.0, 43.0),
    "c39": (-2.5, 46.0), "c41": (3.0, 52.0), "c51": (-1.5, 55.0),
    "B+58": (0.0, 58.0), "B-59": (0.0, 61.0),
}


def levels_mm(cfg: BoardConfig) -> dict[str, float]:
    """Underside of every layer, from the table up."""
    wire, disc = wound_wire_mm(cfg), cfg.cross_loops.disc
    rows = wire + cfg.cross_loops.rig.support_mm
    wood = rows + wire
    bases = wood + cfg.gap.surface_mm
    return {
        "column loops": 0.0,
        "cardboard": wire,
        "row loops": rows,
        "plywood": wood,
        "bases": bases,
        "discs": bases + cfg.gap.felt_mm + disc.base_floor_mm,
    }


def discs_mm(cfg: BoardConfig) -> dict[str, tuple[float, float]]:
    """Middle of every disc, as check B3 lays them; the others wait in front."""
    (step,) = check_steps(cfg, "B3", None)
    lean = cfg.cross_loops.acceptance.lean_mm
    placed = {item.disc: position_mm(cfg, item, lean) for item in step.placed}
    waiting = [name for name in rig_discs(cfg) if name not in placed]
    x, y = WAITING_AT
    return placed | {name: (x + i * WAITING_STEP_MM, y) for i, name in enumerate(waiting)}


def nucleo_pin_mm(pin: str) -> tuple[float, float]:
    """A pin of the sockets, from the front left corner of the board."""
    for across, first, pins in SOCKETS.values():
        if pin in pins:
            return first + pins.index(pin) * SOCKET_PITCH_MM, NUCLEO_MM[1] - across
    raise ValueError(f"no pin {pin!r} on the sockets of the Nucleo")


def length_mm(path: Sequence[Point]) -> float:
    return sum(math.dist(a, b) for a, b in zip(path, path[1:], strict=False))


def _toward(corner: np.ndarray, other: np.ndarray) -> np.ndarray:
    """Where the bend of a corner begins or ends, half way at most."""
    way = other - corner
    return corner + way * min(0.5, LEAD_BEND_MM / np.linalg.norm(way))


def _rounded(corners: Sequence[Point]) -> np.ndarray:
    """A line through `corners`, its bends rounded, as even steps."""
    spots = [np.array(corner, dtype=float) for corner in corners]
    line, share = [spots[0]], np.linspace(0.0, 1.0, 12)[:, None]
    for before, corner, after in zip(spots, spots[1:], spots[2:], strict=False):
        enter, leave = _toward(corner, before), _toward(corner, after)
        curve = (1 - share) ** 2 * enter + 2 * share * (1 - share) * corner + share**2 * leave
        line.extend(curve)
    dense = np.array([*line, spots[-1]])
    travelled = np.append(0.0, np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1)))
    even = np.linspace(0.0, travelled[-1], max(3, math.ceil(travelled[-1] / _STEP_MM) + 1))
    return np.column_stack([np.interp(even, travelled, dense[:, axis]) for axis in range(3)])


def _board_mm(hole: str) -> tuple[float, float]:
    x, y = hole_mm(hole)
    return BREADBOARD_AT[0] + x, BREADBOARD_AT[1] + y


def _laid_corners(cfg: BoardConfig, index: int, pin_x: float) -> list[Point]:
    """From the end of a loop to the place where its pair opens."""
    loops, level, wire = rig_loops(cfg), levels_mm(cfg), wound_wire_mm(cfg)
    ((start, end),) = loops.spans_mm
    lane, side = index % loops.count, cfg.plateau.grid * cfg.pitch.plateau_mm
    middle = loops.center_mm(lane)
    if index < loops.count:  # a row leaves on the right, over the edge of the cardboard
        away = _LANE_MM + lane * _LANE_STEP_MM
        height = level["row loops"] + wire / 2.0
        way = [
            (end, middle, height),
            (end + _FLAT_MM, middle, height + wire),
            (side + away, middle, _LAID_MM),
            (side + away, -away, _LAID_MM),
        ]
    else:  # a column leaves in front, from under the cardboard
        away = _LANE_MM + (loops.count - 1 - lane) * _LANE_STEP_MM
        way = [
            (middle, start, wire / 2.0),
            (middle, start - _FLAT_MM, wire / 2.0),
            (middle, start - _FLAT_MM - 2.0, _LAID_MM),
            (middle, -away, _LAID_MM),
        ]
    return [*way, (pin_x, -away, _LAID_MM), (pin_x, _CLIMB_AT_Y, _CLIMB_MM)]


def _twisted(line: np.ndarray, side: float) -> np.ndarray:
    """Corners of one of two wires twisted around `line`, four to a turn,
    the wires side by side at both ends."""
    travelled = np.append(0.0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1)))
    quarters = 4 * round((travelled[-1] - _FLAT_MM) / _TURN_MM)
    corners = np.append(0.0, np.linspace(_FLAT_MM, travelled[-1], quarters + 1))

    def at_corners(values: np.ndarray) -> np.ndarray:
        return np.column_stack([np.interp(corners, travelled, column) for column in values.T])

    ahead = at_corners(np.gradient(line, axis=0))
    ahead /= np.linalg.norm(ahead, axis=1)[:, None]
    flat = np.column_stack([ahead[:, 1], -ahead[:, 0], np.zeros(len(ahead))])
    flat /= np.linalg.norm(flat, axis=1)[:, None]
    angle = math.pi / 2.0 * np.append(0.0, np.arange(quarters + 1))
    around = np.cos(angle)[:, None] * flat + np.sin(angle)[:, None] * np.cross(ahead, flat)
    return at_corners(line) + side * _APART_MM / 2.0 * around


def loop_leads_mm(cfg: BoardConfig) -> dict[tuple[str, str], list[Point]]:
    """The corners of both wires of every loop, from the loop to its two pins."""
    leads, tip = {}, PIN_TOP_MM + wound_wire_mm(cfg)
    for index, (ref, ends) in enumerate(LOOP_ENDS.items()):
        pin_x, _ = _board_mm(ends["1"])
        laid = _rounded(_laid_corners(cfg, index, pin_x))
        onward = (laid[-1] - laid[-2]) * _OPEN_MM / math.dist(laid[-1], laid[-2])
        for end, side in (("1", 1.0), ("2", -1.0)):
            pair, (_, y) = _twisted(laid, side), _board_mm(ends[end])
            corners = [*pair, pair[-1] + onward, (pin_x, y, _LEAD_ARCS_MM[end]), (pin_x, y, tip)]
            leads[ref, end] = [tuple(float(value) for value in corner) for corner in corners]
    return leads


def jumpers_mm(cfg: BoardConfig) -> dict[str, list[Point]]:
    """The corners of the wire of every pin of the Nucleo, from the top of the
    plug on the breadboard to the top of the one on its socket."""
    paths = {}
    for pin, hole in nucleo_wires(cfg.cross_loops.rig).items():
        aside, top = _JUMPERS[hole]
        x, y = _board_mm(hole)
        across, up = nucleo_pin_mm(pin)
        end = NUCLEO_AT[0] + across, NUCLEO_AT[1] + up
        beside = x + aside * SOCKET_PITCH_MM
        paths[pin] = [
            (x, y, SIZE_MM[2] + PLUG_MM[2]),
            (x, y, top),
            *([(beside, y - 6.0, top)] if aside else []),
            (beside, JUMPERS_PART_AT_Y, top),
            (*end, top),
            (*end, SOCKET_TOP_MM + PLUG_MM[2]),
        ]
    return paths
