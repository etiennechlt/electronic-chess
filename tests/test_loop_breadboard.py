"""The breadboard of the loop test, hole by hole. The plan draws it and
whoever wires the rig copies it: the metal under the holes must join the
parts exactly as the wiring diagram does."""

import math
import re
import sys
from collections import Counter
from itertools import chain
from pathlib import Path

import pytest
from analoggen.symlib import SYMBOL_DIR
from loopwiring import SUPPLIES, rig_circuit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mechanical"))

from loop_breadboard import (  # noqa: E402
    BRIDGES,
    BRIDGES_OF,
    LOOP_ENDS,
    PARTS,
    PITCH_MM,
    SIZE_MM,
    hole_mm,
    nucleo_wires,
    part_values,
    strip,
)

needs_symbols = pytest.mark.skipif(
    not SYMBOL_DIR.exists(), reason="KiCad libraries not installed"
)
LONGEST_1W_RESISTOR_MM = 12.0  # the one bought is half as long, others would do
BENT_LEADS_MM = 3.0  # both ends of a resistor, from its body down to the holes


def _span_mm(leads: dict[str, str]) -> float:
    return math.dist(*(hole_mm(hole) for hole in leads.values()))


def _used_holes(cfg) -> list[str]:
    leads = [part.values() for part in (*PARTS.values(), *LOOP_ENDS.values())]
    return [*chain(*leads), *chain(*BRIDGES), *nucleo_wires(cfg.cross_loops.rig).values()]


def _nets_on_the_board(cfg, rails_cut: bool) -> set[frozenset]:
    """Pins that the strips and the bridging wires join together."""
    plugs = {(ref, pin): hole for ref, part in PARTS.items() for pin, hole in part.items()}
    plugs |= {(ref, pin): hole for ref, ends in LOOP_ENDS.items() for pin, hole in ends.items()}
    plugs |= {("J1", pin): hole for pin, hole in nucleo_wires(cfg.cross_loops.rig).items()}
    under = {plug: strip(hole, rails_cut) for plug, hole in plugs.items()}
    joined = [{metal} for metal in under.values()]
    joined += [{strip(hole, rails_cut) for hole in bridge} for bridge in BRIDGES]
    pieces: list[set[str]] = []
    for metal in joined:
        touching = [piece for piece in pieces if piece & metal]
        pieces = [piece for piece in pieces if not piece & metal] + [metal.union(*touching)]
    return {frozenset(plug for plug, metal in under.items() if metal in piece) for piece in pieces}


def _nets_of_the_diagram(cfg) -> set[frozenset]:
    """The same, from the circuit; a pin left open stands alone."""
    circuit, rig = rig_circuit(cfg), cfg.cross_loops.rig
    board = next(part for part in circuit.components if part.ref == "J1")
    wired = {*SUPPLIES, *rig.row_pins, *rig.column_pins}
    names = {
        pin.number: SUPPLIES.get(name, name)  # KiCad says +5V, the board 5V
        for pin in board.sym.pins
        for name in pin.name.split("/")
        if name in wired
    }

    def label(ref, number):
        return (ref, names[number] if ref == "J1" else number)

    nets = {frozenset(label(*pin) for pin in pins) for pins in circuit.nets.values()}
    others = [part for part in circuit.components if part.ref != "J1"]
    return nets | {frozenset({(part.ref, number)}) for part in others for number in part.nc}


@needs_symbols
@pytest.mark.parametrize("rails_cut", [True, False])
def test_the_board_makes_the_circuit_of_the_wiring_diagram(cfg, rails_cut):
    # some boards cut their rails in the middle, others do not: both must work
    assert _nets_on_the_board(cfg, rails_cut) == _nets_of_the_diagram(cfg)


def test_a_hole_takes_one_lead(cfg):
    assert [hole for hole, leads in Counter(_used_holes(cfg)).items() if leads > 1] == []


def test_the_holes_are_where_the_board_has_them():
    length, width, _height = SIZE_MM
    assert PITCH_MM == 2.54
    assert math.dist(hole_mm("e1"), hole_mm("f1")) == pytest.approx(7.62)  # a DIP chip fits
    assert hole_mm("b5")[0] - hole_mm("a1")[0] == pytest.approx(4 * PITCH_MM)
    for corner, opposite in (("a1", "j63"), ("B+3", "T-61"), ("B-3", "T+61")):
        middle = [sum(pair) / 2.0 for pair in zip(hole_mm(corner), hole_mm(opposite), strict=True)]
        assert middle == pytest.approx([length / 2.0, width / 2.0])


@pytest.mark.parametrize("hole", ["T+8", "B-2", "B-62", "a0", "a64", "k3", "T3", "", "a5 "])
def test_a_hole_the_board_does_not_have_is_refused(hole):
    with pytest.raises(ValueError, match=re.escape(repr(hole))):
        hole_mm(hole)


def test_a_strip_joins_five_holes_and_stops_at_the_groove():
    assert len({strip(f"{row}7") for row in "abcde"}) == 1
    assert len({strip("e7"), strip("f7"), strip("e8"), strip("B-7"), strip("B+7")}) == 5
    assert strip("T-3") == strip("T-31") != strip("T-33") == strip("T-61")
    assert strip("T-31", rails_cut=False) == strip("T-33", rails_cut=False)


def test_chips_lie_across_the_groove_with_their_mark_on_the_left():
    # seen from above, pins run left to right under the groove, then back over it
    for ref in ("U1", "U2"):
        left, bottom = hole_mm(PARTS[ref]["1"])
        for number, hole in PARTS[ref].items():
            step = int(number) - 1
            expected = (step, 0) if step < 4 else (7 - step, 3)
            across, up = hole_mm(hole)
            seen = (across - left) / PITCH_MM, (up - bottom) / PITCH_MM
            assert seen == pytest.approx(expected), (ref, number)


def test_leads_are_bent_no_closer_than_the_parts_allow():
    spans = {ref: _span_mm(part) for ref, part in PARTS.items() if ref[0] != "U"}
    too_short = {ref: span for ref, span in spans.items() if ref[0] == "R" and span < 10.0}
    assert too_short == {}  # body of 6.3 mm
    assert all(2.5 < spans[ref] < 7.7 for ref in spans if ref[0] == "C")
    for ref in ("R1", "R2", "R3"):
        assert spans[ref] >= LONGEST_1W_RESISTOR_MM + BENT_LEADS_MM


def test_every_loop_leaves_from_the_edge_next_to_the_cardboard():
    for ends in LOOP_ENDS.values():
        columns = {hole_mm(hole)[0] for hole in ends.values()}
        assert len(columns) == 1  # the two pins of a twisted pair side by side
        assert all(hole_mm(hole)[1] >= hole_mm("j1")[1] for hole in ends.values())


def test_row_and_column_loops_plug_in_an_order_that_never_crosses():
    # rows come from the right, the nearest one inside; columns from the left
    across = [hole_mm(ends["1"])[0] for ends in LOOP_ENDS.values()]
    rows, columns = across[:3], across[3:]
    assert rows == sorted(rows) and columns == sorted(columns)
    assert max(columns) < min(rows)


def test_the_wires_of_the_nucleo_follow_the_pins_of_the_yaml(cfg):
    rig = cfg.cross_loops.rig
    changed = rig.model_copy(update={"row_pins": ("D9", *rig.row_pins[1:])})
    before, after = nucleo_wires(rig), nucleo_wires(changed)
    assert after["D9"] == before[rig.row_pins[0]] and rig.row_pins[0] not in after
    assert set(before) == {*SUPPLIES.values(), *rig.row_pins, *rig.column_pins}


@needs_symbols
def test_values_are_those_of_the_wiring_diagram(cfg):
    unit = {"R": 1.0, "k": 1e3, "nF": 1e-9, "uF": 1e-6}
    told = {}
    for part in rig_circuit(cfg).components:
        if part.ref[0] in "RC":
            number, suffix = re.match(r"([\d.]+)(R|k|nF|uF)", part.value).groups()
            told[part.ref] = float(number) * unit[suffix]
    assert part_values(cfg.cross_loops.rig) == pytest.approx(told)


@needs_symbols
def test_short_wires_carry_what_their_colour_says(cfg):
    circuit = {part.ref: part.pins for part in rig_circuit(cfg).components}
    metal = {}
    for ref, leads in PARTS.items():
        for pin, hole in leads.items():
            if pin in circuit[ref]:
                metal[strip(hole)] = circuit[ref][pin]
    known = {net: [b for b in bridges if any(strip(h) in metal for h in b)]
             for net, bridges in BRIDGES_OF.items()}
    assert all(known.values())
    for net, bridges in known.items():
        for bridge in bridges:
            assert {metal[strip(h)] for h in bridge if strip(h) in metal} == {net}, bridge
