"""The whole loop test on its table, assembled in SolidCraft.

Sizes come from config/board.yaml, places from loop_rig_layout, so the
drawing follows the values of the test. Each layer is a group of its own:
hide one in SolidCraft to look under it.
"""

from __future__ import annotations

import json
import zipfile
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from loop_breadboard import nucleo_wires, part_values
from loop_rig import part_parameters
from loop_rig_layout import (
    LEAD_BEND_MM,
    NUCLEO_AT,
    SOCKET_TOP_MM,
    discs_mm,
    jumpers_mm,
    levels_mm,
    loop_leads_mm,
    nucleo_pin_mm,
)
from loop_rig_nucleo import nucleo_steps, usb_cable_steps
from loop_rig_parts import (
    TOP_MM,
    breadboard_steps,
    bridge_steps,
    loop_pin_steps,
    on_board,
    part_steps,
    plug_steps,
)
from solidcraft_cli import (
    Step,
    bent_wire,
    block,
    group,
    paint,
    printed,
    rod,
    solidcraft,
    step,
)

from chessboard_calc.config import BoardConfig
from chessboard_calc.loopfield import rig_loops, wound_wire_mm

DESIGN = Path(__file__).resolve().parent / "loop-rig" / "loop-rig-assembled.sc"
CHECKS_AT_ONCE = 7
SLOW_BODIES = 4

TABLE_MM = (485.0, 660.0, 18.0)
TABLE_AT = (-35.0, -230.0)
PLYWOOD_MM = 200.0
JUMPER_D_MM = 1.3
_JUMPER_BEND_MM = 9.0
_CORNER_MM = 3.0  # a wire does not turn sharper around the end of a row
_PENCIL_MM = 0.1  # depth of the lines, flush with the surface
_LINE_MM, _AXIS_MM, _TICK_MM = 1.0, 0.5, 4.0
_NAME_MM, _MARGIN_MM = 8.0, 7.0  # files and ranks, beside the squares
_CAPACITOR_MM = (3.2, 1.6, 1.1)
_AIR_MM = 72.0  # between two layers pulled apart

_TABLE, _CARDBOARD, _PLYWOOD, _PENCIL = "#3f5661", "#cbc4b6", "#ead3a4", "#5f5040"
_COPPER, _FAINT = "#d9692a", "#a39c8f"
_BASE_OF = {"black": "#3b3b40", "white": "#efeae0"}
_CAPACITOR = "#a98f6b"
# in the order of loop_breadboard.nucleo_wires: columns, 3V3, rows, 5V, ground
_JUMPER_COLOURS = (
    "#8e44ad", "#2f7ed8", "#16a085", "#ef7d1a", "#f2c81e", "#35a853", "#8d5a3b", "#d32f2f",
    "#2a2a2c",
)


# ---- layers ------------------------------------------------------------------


def _loop(name: str, corner: Sequence[float], size: Sequence[float], band: float) -> list[Step]:
    """The turns of a loop side by side, as one flat band."""
    (x, y, z), (length, width, thickness) = corner, size

    def edges(inset: float) -> list[list[float]]:
        across, up = (x + inset, x + length - inset), (y + inset, y + width - inset)
        return [[a, b, z + thickness / 2.0] for a in across for b in up]

    inside = (length - 2.0 * band, width - 2.0 * band, thickness)
    return [
        block(name, size, corner),
        step("solid.fillet", name=f"{name} bends", edges=edges(0.0), radius=_CORNER_MM),
        block(f"{name} inside", inside, (x + band, y + band, z), cuts=name),
        step("solid.fillet", name=f"{name} inner bends", edges=edges(band),
             radius=_CORNER_MM - band),
        paint(_COPPER, name),
    ]


def loop_steps(cfg: BoardConfig, level: Mapping[str, float], rows: bool) -> list[Step]:
    """The three loops of the rows, or those of the columns."""
    loops, thickness = rig_loops(cfg), wound_wire_mm(cfg)
    ((start, end),) = loops.spans_mm
    width, band = max(loops.widths_mm) + thickness, len(loops.widths_mm) * thickness
    steps = []
    for i in range(loops.count):
        side = loops.center_mm(i) - width / 2.0
        if rows:
            name, corner = f"row loop {i + 1}", (start, side, level["row loops"])
            size = (end - start, width, thickness)
        else:
            name, corner = f"column loop {'abc'[i]}", (side, start, level["column loops"])
            size = (width, end - start, thickness)
        steps += _loop(name, corner, size, band)
    return steps


def _repeated(bodies: str, across: int, up: int, pitch: float) -> list[Step]:
    """Copies of a body from square to square, called after it: `name 2`..."""
    return [step(
        "solid.pattern.rectangular", name=f"{bodies} repeated", bodies=[bodies],
        dir1=[1, 0, 0], count1=across, spacing1=pitch, dir2=[0, 1, 0], count2=up, spacing2=pitch,
        body_name_start=2, body_name_template=f"{bodies} {{i}}",
    )]


def _copies(body: str, count: int) -> list[str]:
    return [body, *(f"{body} {i}" for i in range(2, count + 1))]


def _let_in(body: str, ink: str) -> Step:
    """Pencil flush with the surface, so that what lies on it lies flat."""
    return step("solid.combine", name=f"{ink} let in", target=body, tools=[ink],
                operation="cut", keep_tools=True)


def cardboard_steps(cfg: BoardConfig, level: Mapping[str, float]) -> list[Step]:
    grid, pitch = cfg.plateau.grid, cfg.pitch.plateau_mm
    side, thickness, ink = grid * pitch, cfg.cross_loops.rig.support_mm, "cardboard lines"
    floor, half = level["cardboard"] + thickness - _PENCIL_MM, _AXIS_MM / 2.0
    places = [i * pitch - half for i in range(1, grid)]
    lines = [((_AXIS_MM, side, _PENCIL_MM), (at, 0.0, floor)) for at in places]
    lines += [((side, _AXIS_MM, _PENCIL_MM), (0.0, at, floor)) for at in places]
    return [
        block("cardboard", (side, side, thickness), (0.0, 0.0, level["cardboard"])),
        block(ink, *lines[0]),
        *(block(f"{ink} {i}", *line, joins=ink) for i, line in enumerate(lines[1:], start=2)),
        _let_in("cardboard", ink),
        paint(_CARDBOARD, "cardboard"),
        paint(_FAINT, ink),
    ]


def _square_steps(cfg: BoardConfig, wood: str, ink: str, floor: float) -> list[Step]:
    """Square a1: its outline, its axes, and where the rim of a base goes."""
    pitch, thickness, edge = cfg.pitch.plateau_mm, cfg.gap.surface_mm, _LINE_MM / 2.0
    drawn = floor + thickness - _PENCIL_MM
    middle, half, inside = pitch / 2.0, _AXIS_MM / 2.0, pitch - 2.0 * edge
    rim = min(cfg.cross_loops.base_d_mm.values()) / 2.0
    lines = [((pitch, _AXIS_MM), (0.0, middle - half)), ((_AXIS_MM, pitch), (middle - half, 0.0))]
    for away in (rim, rim + cfg.cross_loops.acceptance.lean_mm):
        for at in (middle - away - half, middle + away - half):
            start = middle - _TICK_MM / 2.0
            lines += [((_AXIS_MM, _TICK_MM), (at, start)), ((_TICK_MM, _AXIS_MM), (start, at))]
    return [
        block(wood, (pitch, pitch, thickness), (0.0, 0.0, floor)),
        block(ink, (pitch, pitch, _PENCIL_MM), (0.0, 0.0, drawn)),
        block(f"{ink} inside", (inside, inside, _PENCIL_MM), (edge, edge, drawn), cuts=ink),
        *(
            block(f"{ink} mark {i}", (*size, _PENCIL_MM), (*corner, drawn), joins=ink)
            for i, (size, corner) in enumerate(lines)
        ),
        _let_in(wood, ink),
    ]


def plywood_steps(cfg: BoardConfig, level: Mapping[str, float]) -> list[Step]:
    """One square is drawn and copied, then the sheet is put together: far
    quicker than a hundred lines let into one large face."""
    squares, pitch = cfg.cross_loops.rig.squares, cfg.pitch.plateau_mm
    side, thickness, floor = squares * pitch, cfg.gap.surface_mm, level["plywood"]
    wood, ink, names = "square", "plywood lines", "plywood names"
    count, drawn, beside = squares**2, floor + thickness - _PENCIL_MM, side + _MARGIN_MM
    texts = [("abc"[i], (i + 0.5) * pitch - 2.4, beside) for i in range(squares)]
    texts += [(str(i + 1), beside, (i + 0.5) * pitch - _NAME_MM / 2.0) for i in range(squares)]
    return [
        *_square_steps(cfg, wood, ink, floor),
        *_repeated(wood, squares, squares, pitch),
        *_repeated(ink, squares, squares, pitch),
        block("plywood", (PLYWOOD_MM, PLYWOOD_MM, thickness), (0.0, 0.0, floor)),
        block("drawn squares", (side, side, thickness), (0.0, 0.0, floor), cuts="plywood"),
        *printed(names, texts, _NAME_MM, drawn, _PENCIL_MM),
        _let_in("plywood", names),
        step("solid.combine", name="one sheet", target="plywood", tools=_copies(wood, count),
             operation="join"),
        paint(_PLYWOOD, "plywood"),
        paint(_PENCIL, names, *_copies(ink, count)),
    ]


def disc_steps(cfg: BoardConfig, name: str, spot: Sequence[float], base_z: float) -> list[Step]:
    """A printed base with its wound disc and the capacitor on top."""
    size, disc = part_parameters(cfg), cfg.cross_loops.disc
    piece = name.replace("_", " ")
    base, winding, capacitor = (f"{piece} {part}" for part in ("base", "winding", "capacitor"))
    x, y = spot
    floor, radius, groove = base_z + size["floor_t"], size["base_d"] / 2.0, size["groove"]
    top = floor + disc.height_mm
    steps = [
        rod(base, size["base_d"], size["base_h"], (x, y, base_z)),
        rod(f"{piece} pocket", size["pocket_d"], size["base_h"], (x, y, floor), cuts=base),
    ]
    for i, (across, up) in enumerate(((1, 0), (0, 1), (-1, 0), (0, -1))):
        middle = x + across * radius, y + up * radius
        cut = [2.0 * groove if way else groove for way in (across, up)]
        corner = middle[0] - cut[0] / 2.0, middle[1] - cut[1] / 2.0, base_z
        steps.append(block(f"{piece} mark {i + 1}", (*cut, size["base_h"]), corner, cuts=base))
    long, wide, _ = _CAPACITOR_MM
    ring = (disc.outer_d_mm + disc.core_d_mm) / 4.0
    return [
        *steps,
        rod(winding, disc.outer_d_mm, disc.height_mm, (x, y, floor)),
        rod(f"{piece} core", disc.core_d_mm, disc.height_mm, (x, y, floor), cuts=winding),
        block(capacitor, _CAPACITOR_MM, (x - long / 2.0, y + ring - wide / 2.0, top)),
        paint(_BASE_OF[name.split("_")[0]], base),
        paint(_COPPER, winding),
        paint(_CAPACITOR, capacitor),
    ]


# ---- wires -------------------------------------------------------------------


def _lead_steps(cfg: BoardConfig) -> list[Step]:
    steps = []
    for (ref, end), path in loop_leads_mm(cfg).items():
        name = f"{ref} lead {end}"
        steps += [*bent_wire(name, path, LEAD_BEND_MM, wound_wire_mm(cfg)), paint(_COPPER, name)]
    return steps


def jumper_colours(cfg: BoardConfig) -> dict[str, str]:
    """Colour of the wire of every pin of the Nucleo."""
    return dict(zip(nucleo_wires(cfg.cross_loops.rig), _JUMPER_COLOURS, strict=True))


def _jumper_steps(cfg: BoardConfig) -> list[Step]:
    steps, holes, colours = [], nucleo_wires(cfg.cross_loops.rig), jumper_colours(cfg)
    for pin, path in jumpers_mm(cfg).items():
        name, color = f"jumper {pin}", colours[pin]
        across, up = nucleo_pin_mm(pin)
        steps += [
            *bent_wire(name, path, _JUMPER_BEND_MM, JUMPER_D_MM), paint(color, name),
            *plug_steps(name, on_board(holes[pin]), TOP_MM, pin=True),
            *plug_steps(name, (NUCLEO_AT[0] + across, NUCLEO_AT[1] + up), SOCKET_TOP_MM, pin=False),
        ]
    return steps


# ---- the layers, pulled apart ------------------------------------------------


def layers_mm(cfg: BoardConfig) -> dict[str, float]:
    """The levels of the layers with air between them, to see each one."""
    real = levels_mm(cfg)
    order = ("column loops", "cardboard", "row loops", "plywood", "bases")
    return {name: real[name] + i * _AIR_MM for i, name in enumerate(order)}


def layers_script(cfg: BoardConfig) -> dict:
    """What lies under a piece, from the loops of the columns up."""
    level = layers_mm(cfg)
    placed = {name: spot for name, spot in discs_mm(cfg).items() if spot[1] > 0}
    return {"commands": [
        *loop_steps(cfg, level, rows=False),
        *cardboard_steps(cfg, level),
        *loop_steps(cfg, level, rows=True),
        *plywood_steps(cfg, level),
        *(s for name, spot in placed.items() for s in disc_steps(cfg, name, spot, level["bases"])),
    ]}


# ---- the whole ---------------------------------------------------------------


def scene_script(cfg: BoardConfig) -> dict:
    """The assembled test as a SolidCraft command script."""
    level = levels_mm(cfg)
    length, width, thickness = TABLE_MM
    x, y = TABLE_AT
    discs = [
        s for name, spot in discs_mm(cfg).items()
        for s in disc_steps(cfg, name, spot, level["bases"] if spot[1] > 0 else 0.0)
    ]
    return {"commands": [
        *group("Table", [block("table", TABLE_MM, (x, y, -thickness)), paint(_TABLE, "table")]),
        *group("Column loops", loop_steps(cfg, level, rows=False)),
        *group("Cardboard", cardboard_steps(cfg, level)),
        *group("Row loops", loop_steps(cfg, level, rows=True)),
        *group("Plywood", plywood_steps(cfg, level)),
        *group("Discs", discs),
        *group("Ends of the loops", [*_lead_steps(cfg), *loop_pin_steps()]),
        *group("Breadboard", breadboard_steps()),
        *group("Parts", part_steps(part_values(cfg.cross_loops.rig))),
        *group("Short wires", bridge_steps()),
        *group("Wires of the Nucleo", _jumper_steps(cfg)),
        *group("Nucleo", nucleo_steps()),
        *group("USB cable", usb_cable_steps((x + length, y + 40.0, 0.0))),
        # the paths of the wires, which would show through them
        step("browser.visibility", folder="sketches", visible=False),
    ]}


def build(script: dict, design: Path) -> Path:
    solidcraft("run", "-", "--save", str(design), "--quiet", script=script)
    return design


def lighten(design: Path, light: Path) -> Path:
    """The same design as its drawing steps alone, thirty times smaller.
    SolidCraft works the shapes out again when it opens it."""
    with zipfile.ZipFile(design) as full, zipfile.ZipFile(light, "w", zipfile.ZIP_DEFLATED) as kept:
        for entry in full.infolist():
            if not entry.filename.startswith("cache/"):
                kept.writestr(entry, full.read(entry), zipfile.ZIP_DEFLATED)
    return light


def drawing_steps(design: Path) -> dict:
    """What SolidCraft keeps of the script that drew a design."""
    with zipfile.ZipFile(design) as archive:
        return json.loads(archive.read("document.json"))


def measure(design: Path) -> dict[str, dict]:
    """Every body of a design by name: box, volume, centre of mass, closed or not."""
    report = json.loads(solidcraft("eval", str(design)))
    bodies = {body["name"]: body for body in report["bodies"]}
    if len(bodies) != report["body_count"]:
        raise RuntimeError(f"{design}: two bodies share a name")
    return bodies


def _shares(bodies: Mapping[str, dict]) -> list[tuple[list[str], list[str]]]:
    """What each check compares with what, so that every pair is seen once.
    The drilled blocks of the breadboard take the longest to compare: their
    pairs are spread over all the checks."""
    by_faces = sorted(bodies, key=lambda name: bodies[name]["faces"])
    light, slow = by_faces[:-SLOW_BODIES], by_faces[-SLOW_BODIES:]
    hands = [hand for i in range(CHECKS_AT_ONCE) if (hand := light[i::CHECKS_AT_ONCE])]
    shares = [(hand, [*_flat(hands[i:]), *slow]) for i, hand in enumerate(hands)]
    return [*shares, (slow, slow)]


def _flat(lists: Iterable[Iterable[str]]) -> list[str]:
    return [name for names in lists for name in names]


def overlaps(design: Path, bodies: Mapping[str, dict]) -> list[tuple[str, str, float]]:
    """Bodies that go through one another, with the volume they share in mm3."""

    def compare(share: tuple[list[str], list[str]]) -> list[tuple[str, str, float]]:
        script = {"commands": [step("inspect.interference", bodies=share[0], against=share[1])]}
        (found,) = json.loads(
            solidcraft("run", "-", "--in", str(design), "--results", script=script)
        )
        if found["unchecked"]:
            raise RuntimeError(f"{design}: overlaps not checked, {found['unchecked'][:3]}")
        return [(pair["a"], pair["b"], pair["volume_mm3"]) for pair in found["interferences"]]

    with ThreadPoolExecutor(CHECKS_AT_ONCE + 1) as pool:
        return [pair for found in pool.map(compare, _shares(bodies)) for pair in found]
