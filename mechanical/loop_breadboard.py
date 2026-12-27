"""Where every part of the loop test plugs into an 830-point breadboard.

The test plan draws this board and whoever wires the rig copies it, so
tests/test_loop_breadboard.py follows the metal under the holes and checks
that it makes the circuit of tools/loopwiring.py. Holes are named as seen
from above, the cardboard on the far side: column 1 on the left, rows a to
e under the groove, f to j over it. A pair of rails runs along each long
side, B in front and T behind, + or - by the sign printed next to it.

The listening half is on the left, the sending half on the right. Loops
plug in behind, the wires of the Nucleo in front.
"""

from __future__ import annotations

import re
from itertools import chain

from chessboard_calc.config_loops import LoopRigCfg

# Usual 830-point board: BusBoard BB830, Conrad 1570453 within 0.2 mm.
SIZE_MM = (165.1, 54.6, 8.5)
PITCH_MM = 2.54
COLUMNS = 63
LAST_BEFORE_THE_CUT = 31  # many boards cut their rails in the middle
_LEFT_MM = (SIZE_MM[0] - (COLUMNS - 1) * PITCH_MM) / 2.0
# Rows and rails, in pitches from the middle of the groove.
_LEVELS = {
    **{row: -5.5 + step for step, row in enumerate("abcde")},
    **{row: 1.5 + step for step, row in enumerate("fghij")},
    **{"B+": -9.5, "B-": -8.5, "T+": 8.5, "T-": 9.5},
}

Leads = dict[str, str]  # pin of a part: hole it goes into


def _chip(first_column: int) -> Leads:
    """A DIP-8 across the groove, its mark on the left."""
    under = {str(1 + i): f"e{first_column + i}" for i in range(4)}
    return under | {str(8 - i): f"f{first_column + i}" for i in range(4)}


PARTS: dict[str, Leads] = {
    # sending: a driver, then a resistor for each of its loops
    "U1": _chip(38),
    "U2": _chip(50),
    "R1": {"1": "i39", "2": "i33"},
    "R2": {"1": "i41", "2": "i47"},
    "R3": {"1": "i51", "2": "i57"},
    "R4": {"1": "b39", "2": "B-39"},
    "R5": {"1": "b41", "2": "B-41"},
    "R6": {"1": "b51", "2": "B-51"},
    "C1": {"1": "d42", "2": "d40"},
    "C2": {"1": "d54", "2": "d52"},
    "C3": {"1": "B+46", "2": "B-46"},
    # rest voltage of the column loops, on the rail T+
    "R7": {"1": "d24", "2": "g24"},
    "R8": {"1": "T+25", "2": "T-29"},
    "C4": {"1": "T+9", "2": "T-9"},
    "C5": {"1": "T+22", "2": "T-22"},
    # listening: the same column of the board for each loop
    "R9": {"1": "g6", "2": "d6"},
    "R10": {"1": "g12", "2": "d12"},
    "R11": {"1": "g18", "2": "d18"},
    "C6": {"1": "a6", "2": "B-6"},
    "C7": {"1": "a12", "2": "B-12"},
    "C8": {"1": "a18", "2": "B-18"},
}
LOOP_ENDS: dict[str, Leads] = {  # start and end of each loop, on soldered pins
    "L1": {"1": "j33", "2": "T-33"},
    "L2": {"1": "j47", "2": "T-47"},
    "L3": {"1": "j57", "2": "T-57"},
    "L4": {"1": "j6", "2": "T+6"},
    "L5": {"1": "j12", "2": "T+12"},
    "L6": {"1": "j18", "2": "T+18"},
}
BRIDGES_OF: dict[str, tuple[tuple[str, str], ...]] = {  # short wires, by what they carry
    "GND": (
        ("a40", "B-40"),  # first driver
        ("a52", "B-52"),  # second driver, then its unused input
        ("a53", "B-53"),
        ("T-61", "B-61"),  # the two ground rails
        ("T-30", "T-34"),  # and, where a board cuts them, their two halves
        ("B-31", "B-33"),
    ),
    "5V": (
        ("a42", "B+42"),  # first driver, around its end
        ("e42", "f42"),
        ("g42", "g40"),
        ("a54", "B+54"),  # the same for the second
        ("e54", "f54"),
        ("g54", "g52"),
    ),
    "REST": (("j24", "T+24"),),
}
BRIDGES = tuple(chain(*BRIDGES_OF.values()))


def _parse(hole: str) -> tuple[str, int]:
    """Row or rail, and column; ValueError if the board has no such hole."""
    named = re.fullmatch(r"([a-j]|[BT][+-])(\d+)", hole)
    row, column = (named[1], int(named[2])) if named else ("", 0)
    if len(row) == 2:
        # ten groups of five holes, a gap after each
        exists = 3 <= column <= COLUMNS - 2 and (column - 2) % 6 != 0
    else:
        exists = 1 <= column <= COLUMNS
    if not named or not exists:
        raise ValueError(f"no hole {hole!r} on the breadboard")
    return row, column


def hole_mm(hole: str) -> tuple[float, float]:
    """Centre of a hole, from the front left corner of the board."""
    row, column = _parse(hole)
    return _LEFT_MM + (column - 1) * PITCH_MM, SIZE_MM[1] / 2.0 + _LEVELS[row] * PITCH_MM


def strip(hole: str, rails_cut: bool = True) -> str:
    """Name of the piece of metal under a hole."""
    row, column = _parse(hole)
    if len(row) == 1:
        return f"{column} {'front' if row in 'abcde' else 'back'}"
    if not rails_cut:
        return row
    return f"{row} {'left' if column <= LAST_BEFORE_THE_CUT else 'right'}"


def nucleo_wires(rig: LoopRigCfg) -> Leads:
    """Hole where the wire of each pin of the Nucleo ends."""
    rows = dict(zip(rig.row_pins, ("c39", "c41", "c51"), strict=True))
    columns = dict(zip(rig.column_pins, ("b6", "b12", "b18"), strict=True))
    return {**columns, "3V3": "b24", **rows, "5V": "B+58", "GND": "B-59"}


def part_values(rig: LoopRigCfg) -> dict[str, float]:
    """Ohms of every resistor, farads of every capacitor."""
    upper, lower = rig.wiring.rest_divider_ohm
    return {
        **dict.fromkeys(("R1", "R2", "R3"), rig.driver.r_series_ohm),
        **dict.fromkeys(("R4", "R5", "R6"), rig.wiring.pulldown_ohm),
        **{"R7": upper, "R8": lower},
        **dict.fromkeys(("R9", "R10", "R11"), rig.input.r_ohm),
        **dict.fromkeys(("C1", "C2", "C4"), rig.wiring.decoupling_nF * 1e-9),
        **dict.fromkeys(("C3", "C5"), rig.wiring.bulk_uF * 1e-6),
        **dict.fromkeys(("C6", "C7", "C8"), rig.input.c_nF * 1e-9),
    }
