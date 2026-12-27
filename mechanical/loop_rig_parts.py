"""The breadboard of the loop test and the parts plugged into it, in 3D.

Shapes and sizes are those of the parts to buy: the footprints named in
tools/loopwiring.py, a BusBoard BB830 for the board. Every lead goes down
into its hole, so that a check for overlaps also tells a part whose leads
would miss theirs.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from loop_breadboard import BRIDGES_OF, COLUMNS, LOOP_ENDS, PARTS, PITCH_MM, SIZE_MM, hole_mm
from loop_rig_layout import BREADBOARD_AT, PIN_TOP_MM, PLUG_MM
from solidcraft_cli import Step, bent_wire, block, paint, printed, rod, step

TOP_MM = SIZE_MM[2]
HOLE_MM, HOLE_DEPTH_MM = 1.1, 3.0
LEAD_IN_MM = 2.0
LEAD_D_MM = 0.6
INK_MM = 0.05
SMALLEST_ELECTROLYTIC_F = 1e-6  # a disc of ceramic below, a can with a + side above

_BASE_MM = 1.5  # thickness of plastic under the holes
_GROOVE_MM = 3.0
_RAIL_MM = 8.88
_ROWS_FROM_MM = 8.98

RESISTOR_MM = (2.5, 6.3)  # diameter, length
DISC_CAPACITOR_MM = (4.0, 2.5, 4.0)
CAN_MM = (5.0, 11.0)
_STRIPE_MM = (1.5, 0.08)  # its width, and how far it stands out of the can
CHIP_MM = (9.3, 6.4, 3.3)
CHIP_FOOT_MM = 0.5  # under the body
CHIP_NAME = "TC4427"
_BRIDGE_D_MM = 1.3
_BRIDGE_TOP_MM = 2.0
_BOWS_MM = {("T-30", "T-34"): 2.6}  # around the pin between its two ends
_PIN_MM = 0.64

WHITE, BLACK, SILVER, BRASS = "#f1f0ea", "#1e1e20", "#c3c6c9", "#c9a63c"
RED, BLUE, INK = "#c62828", "#1f5fae", "#55585c"
_RESISTOR, _CERAMIC, _CAN = "#d8b98c", "#d99a2b", "#24344f"
_WIRE_OF_NET = {"GND": "#2a2a2c", "5V": "#d32f2f", "REST": "#e0b000"}
_DIGITS = (
    "black", "brown", "red", "orange", "yellow", "green", "blue", "violet", "grey", "white",
)
_BANDS = dict(enumerate(_DIGITS)) | {-1: "gold"}
BAND_COLOURS = {
    "black": "#161616", "brown": "#6d3f1f", "red": "#c62828", "orange": "#ef6c00",
    "yellow": "#fbc02d", "green": "#2e7d32", "blue": "#1565c0", "violet": "#6a1b9a",
    "grey": "#757575", "white": "#fafafa", "gold": "#b08d2e",
}


def on_board(hole: str) -> tuple[float, float]:
    """A hole of the breadboard, on the table."""
    x, y = hole_mm(hole)
    return BREADBOARD_AT[0] + x, BREADBOARD_AT[1] + y


# ---- the board ---------------------------------------------------------------


def _drilled(name: str, front: float, depth: float, rows: Sequence[float], rail: bool) -> list:
    """A block of the board with its field of holes, cut in one go."""
    x0, y0 = BREADBOARD_AT
    first_x, half = on_board("a1")[0], PITCH_MM / 2.0
    fields = [(0, COLUMNS - 1)]
    if rail:  # groups of five holes, a gap after each
        fields = [(start, start + 4) for start in range(2, COLUMNS - 1, 6)]
    plane = {"origin": [0, 0, TOP_MM], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]}
    low, high = min(rows) - half, max(rows) + half
    return [
        block(name, (SIZE_MM[0], depth, TOP_MM - _BASE_MM), (x0, y0 + front, _BASE_MM)),
        step("sketch.create", name=f"{name} field", plane=plane),
        *(
            step(
                "sketch.rectangle.two_point", p0=[first_x + left * PITCH_MM - half, low],
                p1=[first_x + right * PITCH_MM + half, high],
            )
            for left, right in fields
        ),
        step("sketch.finish"),
        step(
            "solid.cell_grid", name=f"{name} holes", sketch=f"{name} field", shape="square",
            size=HOLE_MM, web=PITCH_MM - HOLE_MM, depth=HOLE_DEPTH_MM, direction="negative",
            anchor=[first_x + fields[0][0] * PITCH_MM, min(rows), TOP_MM], clip="whole",
            targets=[name],
        ),
    ]


def _other_side(name: str, body: str) -> Step:
    """The back of the board is the mirror image of its front."""
    middle = BREADBOARD_AT[1] + SIZE_MM[1] / 2.0
    plane = {"origin": [0, middle, 0], "normal": [0, 1, 0]}
    return step("solid.mirror", name=name, bodies=[body], plane=plane, body_name=name)


def _rail_lines() -> list[Step]:
    """Red along the holes of +, blue along those of -, and the two signs."""
    first, last = on_board("a1")[0], on_board(f"a{COLUMNS}")[0]
    steps = []
    # each line runs beside its own holes, away from the other rail
    for name, sign, away, color in (("plus", "+", -1.9, RED), ("minus", "-", 1.6, BLUE)):
        body, size = f"{name} lines", (last - first, 0.5, INK_MM)
        front, behind = (on_board(f"{side}{sign}3")[1] for side in "BT")
        signs = [(sign, first - 0.6, y - 0.6) for y in (front, behind)]
        steps += [
            block(body, size, (first, front + away, TOP_MM)),
            block(f"{body} behind", size, (first, behind + away, TOP_MM), joins=body),
            *printed(f"{name} signs", signs, 1.6, TOP_MM, INK_MM),
            paint(color, body, f"{name} signs"),
        ]
    return steps


def _numbers_and_letters() -> list[Step]:
    """In small sets: fusing letters slows down in a crowd."""
    x0, y0 = BREADBOARD_AT
    columns = [1, *range(10, COLUMNS + 1, 10)]
    sets = {
        f"numbers {side}": [
            (str(n), on_board(f"a{n}")[0] - 0.55 * len(str(n)), y0 + y) for n in columns
        ]
        for side, y in (("in front", 9.9), ("behind", SIZE_MM[1] - 11.2))
    }
    sets["letters"] = [(row, x0 + 0.9, on_board(f"{row}1")[1] - 0.6) for row in "aefj"]
    prints = [s for name, texts in sets.items() for s in printed(name, texts, 1.25, TOP_MM, INK_MM)]
    return [*prints, paint(INK, *sets)]


def breadboard_steps() -> list[Step]:
    x0, y0 = BREADBOARD_AT
    base, front, front_rails = "breadboard base", "rows a to e", "front rails"
    back, back_rails = "rows f to j", "back rails"
    depth = (SIZE_MM[1] - _GROOVE_MM) / 2.0 - _ROWS_FROM_MM
    five = [on_board(f"{row}1")[1] for row in "abcde"]
    rails = [on_board(f"B{sign}3")[1] for sign in "+-"]
    return [
        block(base, (*SIZE_MM[:2], _BASE_MM), (x0, y0, 0.0)),
        *_drilled(front, _ROWS_FROM_MM, depth, five, rail=False),
        *_drilled(front_rails, 0.0, _RAIL_MM, rails, rail=True),
        _other_side(back, front),
        _other_side(back_rails, front_rails),
        paint(WHITE, base, front, front_rails, back, back_rails),
        *_rail_lines(),
        *_numbers_and_letters(),
    ]


# ---- parts -------------------------------------------------------------------


def colour_bands(ohm: float) -> tuple[str, str, str]:
    """The three rings that tell the value of a resistor."""
    power = math.floor(math.log10(ohm)) - 1
    tens, ones = divmod(round(ohm / 10.0**power), 10)
    return _BANDS[tens], _BANDS[ones], _BANDS[power]


def _lead(name: str, hole: str, *onward: Sequence[float]) -> list[Step]:
    """From the bottom of a hole up through the given points."""
    x, y = on_board(hole)
    return bent_wire(name, [(x, y, TOP_MM - LEAD_IN_MM), *onward], 0.9, LEAD_D_MM)


def _between(ref: str) -> tuple[tuple[float, float], tuple[float, float], float]:
    """For a part with two leads: its middle, the way from the first lead to
    the second, and half their distance."""
    (ax, ay), (bx, by) = (on_board(hole) for hole in PARTS[ref].values())
    apart = math.dist((ax, ay), (bx, by))
    way = (bx - ax) / apart, (by - ay) / apart
    return ((ax + bx) / 2.0, (ay + by) / 2.0), way, apart / 2.0


def resistor_steps(ref: str, ohm: float) -> list[Step]:
    """Lying on the board, its rings read from the first lead."""
    diameter, length = RESISTOR_MM
    (x, y), way, _ = _between(ref)
    height = TOP_MM + 0.2 + diameter / 2.0

    def along(distance: float) -> tuple[float, float, float]:
        return x + distance * way[0], y + distance * way[1], height

    rings = [-0.35, -0.18, -0.01, 0.33]  # middles, as shares of the length
    edges = [-0.5, *(share + side * 0.05 for share in rings for side in (-1, 1)), 0.5]
    steps = []
    for i in range(0, len(edges), 2):  # the body between the rings, in one piece
        start, end = edges[i] * length, edges[i + 1] * length
        steps.append(rod(ref if not i else f"{ref} part {i // 2}", diameter, end - start,
                         along(start), (*way, 0), joins=ref if i else None))
    for i, color in enumerate((*colour_bands(ohm), "gold")):
        ring = f"{ref} ring {i + 1}"
        steps.append(rod(ring, diameter + 0.1, 0.1 * length, along(edges[2 * i + 1] * length),
                         (*way, 0)))
        steps.append(paint(BAND_COLOURS[color], ring))
    for (pin, hole), end in zip(PARTS[ref].items(), (-0.5, 0.5), strict=True):
        steps += _lead(f"{ref} lead {pin}", hole, (*on_board(hole), height), along(end * length))
    return [*steps, paint(_RESISTOR, ref), paint(SILVER, *_lead_names(ref))]


def _lead_names(ref: str) -> list[str]:
    return [f"{ref} lead {pin}" for pin in PARTS[ref]]


def ceramic_steps(ref: str) -> list[Step]:
    """A small upright tile, its leads spread to reach the holes."""
    length, thickness, height = DISC_CAPACITOR_MM
    (x, y), way, half = _between(ref)
    bottom = TOP_MM + 2.8
    size = (length, thickness, height) if abs(way[0]) > 0.5 else (thickness, length, height)
    corner = x - size[0] / 2.0, y - size[1] / 2.0, bottom
    steps = [block(ref, size, corner)]
    inward = min(half, 0.35 * length)
    for (pin, hole), side in zip(PARTS[ref].items(), (-1, 1), strict=True):
        under = x + side * inward * way[0], y + side * inward * way[1]
        spread = [] if inward == half else [(*on_board(hole), TOP_MM + 0.7)]
        steps += _lead(f"{ref} lead {pin}", hole, *spread, (*under, bottom - 1.0), (*under, bottom))
    return [*steps, paint(_CERAMIC, ref), paint(SILVER, *_lead_names(ref))]


def minus_stripe_mm(ref: str) -> tuple[list[float], list[float]]:
    """Corner and size, from above, of the pale stripe of a can: it marks the
    side of the second lead, the -."""
    (x, y), way, _ = _between(ref)
    wide, proud = _STRIPE_MM
    out = 0.3 * CAN_MM[0], CAN_MM[0] / 2.0 + proud
    near = [(x + r * way[0], y + r * way[1]) for r in out]
    corner = [min(a, b) - wide / 2.0 * abs(w) for a, b, w in zip(*near, way[::-1], strict=True)]
    size = [abs(a - b) + wide * abs(w) for a, b, w in zip(*near, way[::-1], strict=True)]
    return corner, size


def electrolytic_steps(ref: str) -> list[Step]:
    """A can with its stripe on the side of the -."""
    diameter, height = CAN_MM
    (x, y), _, _ = _between(ref)
    bottom, stripe = TOP_MM + 0.4, f"{ref} minus"
    corner, size = minus_stripe_mm(ref)
    steps = [
        rod(ref, diameter, height, (x, y, bottom)),
        block(stripe, (*size, height + _STRIPE_MM[1]), (*corner, bottom)),
        step("solid.combine", name=f"{stripe} cut", target=stripe, tools=[ref],
             operation="cut", keep_tools=True),
    ]
    for pin, hole in PARTS[ref].items():
        spot = on_board(hole)
        steps += _lead(f"{ref} lead {pin}", hole, (*spot, bottom))
    return [*steps, paint(_CAN, ref), paint(WHITE, stripe), paint(SILVER, *_lead_names(ref))]


def chip_steps(ref: str) -> list[Step]:
    """A DIP-8 astride the groove, a white dot at its first pin."""
    spots = {pin: on_board(hole) for pin, hole in PARTS[ref].items()}
    x, y = (sum(axis) / len(spots) for axis in zip(*spots.values(), strict=True))
    length, width, height = CHIP_MM
    bottom = TOP_MM + CHIP_FOOT_MM
    steps = [block(ref, CHIP_MM, (x - length / 2.0, y - width / 2.0, bottom))]
    shoulder = bottom + 1.3
    for pin, (px, py) in spots.items():
        name, side = f"{ref} lead {pin}", math.copysign(1.0, py - y)
        body, outside = y + side * width / 2.0, py + side * 0.13
        low = min(body, outside)
        steps.append(block(name, (0.5, 0.26, shoulder - TOP_MM + LEAD_IN_MM),
                           (px - 0.25, py - 0.13, TOP_MM - LEAD_IN_MM)))
        steps.append(block(f"{name} shoulder", (1.3, abs(outside - body), 0.26),
                           (px - 0.65, low, shoulder), joins=name))
    mark, top = f"{ref} mark", bottom + height
    first = spots["1"]
    steps.append(rod(mark, 1.3, INK_MM, (first[0] + 0.1, y - width / 2.0 + 1.2, top)))
    label = f"{ref} name"
    steps += printed(label, [(CHIP_NAME, x - 3.5, y - 0.4)], 1.4, top, INK_MM)
    return [*steps, paint(BLACK, ref), paint(WHITE, mark, label), paint(SILVER, *_lead_names(ref))]


def part_steps(values: dict[str, float]) -> list[Step]:
    """Every part of the board, drawn after its kind."""
    steps = []
    for ref in PARTS:
        if ref.startswith("U"):
            steps += chip_steps(ref)
        elif ref.startswith("R"):
            steps += resistor_steps(ref, values[ref])
        elif values[ref] < SMALLEST_ELECTROLYTIC_F:
            steps += ceramic_steps(ref)
        else:
            steps += electrolytic_steps(ref)
    return steps


# ---- wires and pins ----------------------------------------------------------


def _bridge(bridge: tuple[str, str]) -> list[Step]:
    name, high = "bridge " + " ".join(bridge), TOP_MM + _BRIDGE_TOP_MM
    start, end = (on_board(hole) for hole in bridge)
    aside = _BOWS_MM.get(bridge, 0.0)
    across = [(x, y + aside, high) for x, y in (start, end)] if aside else []
    low = TOP_MM + 0.3
    corners = [(*start, low), (*start, high), *across, (*end, high), (*end, low)]
    steps = bent_wire(name, corners, 1.2, _BRIDGE_D_MM)
    for hole, spot in zip(bridge, (start, end), strict=True):
        bare = (*spot, TOP_MM - LEAD_IN_MM)
        steps.append(rod(f"{name} in {hole}", LEAD_D_MM, LEAD_IN_MM + 0.3, bare, joins=name))
    return steps


def bridge_steps() -> list[Step]:
    """Short insulated wires close to the board, coloured by what they carry."""
    steps = []
    for net, bridges in BRIDGES_OF.items():
        for bridge in bridges:
            steps += [*_bridge(bridge), paint(_WIRE_OF_NET[net], "bridge " + " ".join(bridge))]
    return steps


def loop_pin_steps() -> list[Step]:
    """The pins soldered to the ends of the loops, each in its black collar."""
    steps, collar = [], 2.5
    for ref, ends in LOOP_ENDS.items():
        for end, hole in ends.items():
            (x, y), pin, holder = on_board(hole), f"{ref} pin {end}", f"{ref} collar {end}"
            side = (_PIN_MM, _PIN_MM)
            corner = x - _PIN_MM / 2.0, y - _PIN_MM / 2.0
            above = TOP_MM + collar
            steps += [
                block(pin, (*side, LEAD_IN_MM), (*corner, TOP_MM - LEAD_IN_MM)),
                block(f"{pin} tip", (*side, PIN_TOP_MM - above), (*corner, above), joins=pin),
                block(holder, (collar, collar, collar), (x - collar / 2, y - collar / 2, TOP_MM)),
                paint(BRASS, pin), paint(BLACK, holder),
            ]
    return steps


def plug_steps(name: str, spot: Sequence[float], floor: float, pin: bool) -> list[Step]:
    """The black end of a jumper wire, with its pin when it shows."""
    x, y = spot
    plug = f"{name} plug" if pin else f"{name} far plug"
    steps = [block(plug, PLUG_MM, (x - PLUG_MM[0] / 2.0, y - PLUG_MM[1] / 2.0, floor)),
             paint(BLACK, plug)]
    if pin:
        steps += [
            block(f"{name} pin", (_PIN_MM, _PIN_MM, LEAD_IN_MM),
                  (x - _PIN_MM / 2.0, y - _PIN_MM / 2.0, floor - LEAD_IN_MM)),
            paint(BRASS, f"{name} pin"),
        ]
    return steps
