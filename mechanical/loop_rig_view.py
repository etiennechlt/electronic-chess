"""Pictures of the whole loop test for its guide, labelled in French.

Three views: the test on its table, its layers pulled apart, and the
breadboard from above, for whoever plugs the parts in. The design they are
taken from is saved next to the printed parts, to open in SolidCraft.

Usage, from the repository root with the project venv (two minutes):
    python mechanical/loop_rig_view.py
"""

from __future__ import annotations

import math
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common import load
from labelled_view import INK, Camera, Label, Pixels, Point, View, annotate, photograph
from loop_breadboard import COLUMNS, LOOP_ENDS, PARTS, SIZE_MM, part_values
from loop_rig_layout import (
    BREADBOARD_AT,
    JUMPERS_PART_AT_Y,
    NUCLEO_AT,
    NUCLEO_MM,
    discs_mm,
    jumpers_mm,
    levels_mm,
    loop_leads_mm,
)
from loop_rig_nucleo import FACE_MM, NAME
from loop_rig_parts import (
    CAN_MM,
    CHIP_MM,
    DISC_CAPACITOR_MM,
    RESISTOR_MM,
    SMALLEST_ELECTROLYTIC_F,
    TOP_MM,
    on_board,
)
from loop_rig_scene import (
    DESIGN,
    PLYWOOD_MM,
    build,
    jumper_colours,
    layers_mm,
    layers_script,
    lighten,
    scene_script,
)

from chessboard_calc.config import BoardConfig

ROOT = Path(__file__).resolve().parents[1]
IMAGES = ROOT / "docs" / "images"

_PREFIXES = {-12: "p", -9: "n", -6: "µ", -3: "m", 0: "", 3: "k"}

# ---- the breadboard, from above ----------------------------------------------

_BOARD_PX = (1600, 900)
_PX_PER_MM = 8.84
_BOARD_FOV = 0.02  # so narrow that tall parts hide nothing beside them
# Parts named together, then where their text goes: pixels from the middle
# of the first one, to the right and down.
_PART_LABELS: dict[tuple[str, ...], Pixels] = {
    ("R1",): (-28, 61), ("R2",): (24, 61), ("R3",): (65, 61),
    ("R4", "R5"): (60, 156), ("R6",): (38, 156),
    ("R7",): (68, 0), ("R8",): (12, -120),
    ("R9",): (68, 0), ("R10",): (68, 0), ("R11",): (68, 0),
    ("C1",): (82, 0), ("C2",): (82, 0), ("C3",): (14, -68),
    ("C4",): (-11, -120), ("C5",): (14, -120),
    ("C6",): (-54, 0), ("C7",): (-54, 0), ("C8",): (-54, 0),
    ("U1",): (-76, 24), ("U2",): (-76, 24),
}
_BESIDE_THEIR_NAME = ("C1", "C2")  # a line would hide where a lead goes
_LOOP_LABELS_AT_Y = -41.0
_BESIDE_A_PIN_PX = {"début": 40.0, "fin": 28.0}
_LEFT_OF_ITS_PIN = ("L1", "2")  # a short wire comes down on the right
_TAGS_BEFORE_THE_WIRES_PART_MM = 0.9
_TAG_SHIFTS_PX = {"5V": -14.0, "GND": 20.0}  # their wires are next to each other
_RULER_STEP = 5
_RULER_MM = 1.6  # from the edge of the board to its numbers
_RAILS = {"B+": "5 V", "B-": "masse", "T+": "repos", "T-": "masse"}


def _number(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def _value(ref: str, value: float) -> str:
    """10 kΩ or 100 nF, as on the bag the part comes in."""
    power = 3 * math.floor(math.log10(value) / 3.0 + 1e-9)
    unit = "Ω" if ref.startswith("R") else "F"
    return f"{_number(round(value / 10.0**power, 3))} {_PREFIXES[power]}{unit}"


def _shape(ref: str, values: dict[str, float]) -> tuple[float, float, float]:
    """Half length, half width and top of a part, as it lies on the board."""
    if ref.startswith("U"):  # shown by the middle of its end, away from the mark of pin 1
        length, width, top = CHIP_MM[0], 0.0, CHIP_MM[2]
    elif ref.startswith("R"):
        (width, length), top = RESISTOR_MM, RESISTOR_MM[0]
    elif values[ref] < SMALLEST_ELECTROLYTIC_F:
        length, width, top = DISC_CAPACITOR_MM
    else:
        length, width, top = CAN_MM[0], *CAN_MM
    return length / 2.0, width / 2.0, TOP_MM + top


def _side_facing(ref: str, values: dict[str, float], toward: Pixels) -> tuple[Point, Pixels]:
    """The point of a part nearest to its label, and the way from there on."""
    spots = [on_board(hole) for hole in PARTS[ref].values()]
    x, y = (sum(axis) / len(spots) for axis in zip(*spots, strict=True))
    (ax, ay), (bx, by) = spots[:2]
    apart = math.dist((ax, ay), (bx, by))
    way = (bx - ax) / apart, (by - ay) / apart
    long, wide, top = _shape(ref, values)
    right, up = toward[0] / _PX_PER_MM, -toward[1] / _PX_PER_MM
    along = max(-long, min(long, right * way[0] + up * way[1]))
    aside = max(-wide, min(wide, up * way[0] - right * way[1]))
    dx, dy = along * way[0] - aside * way[1], along * way[1] + aside * way[0]
    return (x + dx, y + dy, top), (toward[0] - dx * _PX_PER_MM, toward[1] + dy * _PX_PER_MM)


def _part_labels(cfg: BoardConfig) -> list[Label]:
    rig, labels = cfg.cross_loops.rig, []
    values = part_values(rig)
    for refs, offset in _PART_LABELS.items():
        text = " ".join(refs)
        if refs[0] in values:
            text += "\n" + _value(refs[0], values[refs[0]])
        if refs[0] in ("R1", "R2", "R3"):
            text += f" {_number(rig.wiring.series_w)} W"
        first, onward = _side_facing(refs[0], values, offset)
        others = []
        for ref in refs[1:]:
            shift = (on_board(PARTS[ref]["1"])[0] - on_board(PARTS[refs[0]]["1"])[0]) * _PX_PER_MM
            others.append(_side_facing(ref, values, (offset[0] - shift, offset[1]))[0])
        pointed = refs[0] not in _BESIDE_THEIR_NAME
        labels.append(Label(text, (first, *others), onward, pointed=pointed))
    return labels


def _loop_labels(cfg: BoardConfig) -> list[Label]:
    """Each loop by its row or column, then its start and its end."""
    rows, labels = cfg.cross_loops.rig.squares, []
    for i, (ref, ends) in enumerate(LOOP_ENDS.items()):
        place = f"rangée {i + 1}" if i < rows else f"colonne {'abc'[i - rows]}"
        x, _ = on_board(ends["1"])
        labels.append(Label(f"{ref}\n{place}", ((x, _LOOP_LABELS_AT_Y, TOP_MM),)))
        for end, text in (("1", "début"), ("2", "fin")):
            side = -1.0 if (ref, end) == _LEFT_OF_ITS_PIN else 1.0
            spot = (*on_board(ends[end]), TOP_MM)
            beside = side * _BESIDE_A_PIN_PX[text], 0.0
            labels.append(Label(text, (spot,), beside, INK, bare=True))
    return labels


def _wire_tags(cfg: BoardConfig) -> list[Label]:
    """The pin of the Nucleo each wire goes to, written on the wire."""
    colours, tags = jumper_colours(cfg), []
    for pin, path in jumpers_mm(cfg).items():
        x, _, height = path[-3]
        spot = (x, JUMPERS_PART_AT_Y + _TAGS_BEFORE_THE_WIRES_PART_MM, height)
        tags.append(Label(pin, (spot,), (_TAG_SHIFTS_PX.get(pin, 0.0), 0.0), colours[pin]))
    return tags


def _rulers() -> list[Label]:
    """Columns, rows and rails counted beside the board: nothing hides them."""
    (left, front), (length, depth, _) = BREADBOARD_AT, SIZE_MM
    marks = []
    for y in (front - _RULER_MM, front + depth + _RULER_MM):
        for column in range(_RULER_STEP, COLUMNS + 1, _RULER_STEP):
            marks.append((str(column), on_board(f"a{column}")[0], y))
    for x, rail_x in (
        (left - _RULER_MM, left - 2.5 * _RULER_MM),
        (left + length + _RULER_MM, left + length + 2.5 * _RULER_MM),
    ):
        marks += [(row, x, on_board(f"{row}1")[1]) for row in "abcdefghij"]
        marks += [(text, rail_x, on_board(f"{rail}3")[1]) for rail, text in _RAILS.items()]
    return [Label(text, ((x, y, TOP_MM),), bare=True) for text, x, y in marks]


def _breadboard_view(cfg: BoardConfig) -> View:
    height_mm = _BOARD_PX[1] / _PX_PER_MM
    middle = [at + size / 2.0 for at, size in zip(BREADBOARD_AT, SIZE_MM, strict=False)]
    distance = height_mm / 2.0 / math.tan(_BOARD_FOV / 2.0)
    camera = Camera((*middle, TOP_MM), 0.0, math.pi / 2.0, distance, _BOARD_FOV)
    labels = [*_rulers(), *_loop_labels(cfg), *_part_labels(cfg), *_wire_tags(cfg)]
    return View("loop-rig-breadboard", _BOARD_PX, camera, tuple(labels), scene_script(cfg))


# ---- the whole, and its layers -----------------------------------------------


def _sizes(cfg: BoardConfig) -> tuple[str, str, str]:
    """Side of the cardboard, its thickness, and that of the plywood."""
    side = cfg.plateau.grid * cfg.pitch.plateau_mm
    return tuple(map(_number, (side, cfg.cross_loops.rig.support_mm, cfg.gap.surface_mm)))


def _assembled_view(cfg: BoardConfig) -> View:
    level, (side, cardboard, plywood) = levels_mm(cfg), _sizes(cfg)
    placed, pitch = discs_mm(cfg), cfg.pitch.plateau_mm
    rim, on_wood = level["bases"] + 8.0, level["bases"]
    row_lead, column_lead = (loop_leads_mm(cfg)[ref, "1"] for ref in ("L3", "L4"))
    front = BREADBOARD_AT[1] + SIZE_MM[1] / 2.0
    labels = (
        Label("Quatre pions noirs : des disques\nbobinés, chacun dans son socle",
              ((*placed["black_pawn_4"], rim),), (70, -230)),
        Label(f"Contreplaqué de {plywood} mm,\ncases a1 à c3",
              ((0.15 * pitch, 3.0 * pitch, on_wood),), (-215, -40)),
        Label(f"Carton de {cardboard} mm,\n{side} x {side} mm",
              ((6.5 * pitch, 6.5 * pitch, level["row loops"]),), (0, -70)),
        Label("Boucles des rangées,\nsur le carton",
              ((6.0 * pitch, 2.5 * pitch + 17.0, level["plywood"]),), (40, -110)),
        Label("Boucles des colonnes,\nsous le carton", (column_lead[6],), (-255, 5)),
        Label("Deux bouts par boucle,\ntorsadés", (row_lead[8],), (90, -130)),
        Label("Platine d'essai", ((BREADBOARD_AT[0] + 4.0, front, TOP_MM),), (-130, 90)),
        Label(NAME.replace("NUCLEO", "Nucleo"),
              ((NUCLEO_AT[0] + 8.0, NUCLEO_AT[1] + NUCLEO_MM[1] / 2.0, FACE_MM),), (-200, 40)),
        Label("USB, vers l'ordinateur", ((420.0, -190.0, 3.0),), (190, -70)),
        Label("Pion, cavalier et roi blancs,\nloin des boucles",
              ((*placed["white_knight"], 8.0),), (-70, 130)),
    )
    camera = Camera((198.0, 38.0, 0.0), -0.22, 0.8, 1700.0, 0.3)
    return View("loop-rig-assembled", (1600, 1200), camera, labels, scene_script(cfg))


def _layers_view(cfg: BoardConfig) -> View:
    level, (side, cardboard, plywood) = layers_mm(cfg), _sizes(cfg)
    placed, pitch = discs_mm(cfg), cfg.pitch.plateau_mm
    far = cfg.plateau.grid * pitch
    labels = (
        Label("Disques dans leur socle", ((*placed["black_pawn_2"], level["bases"] + 8.0),),
              (250, -60)),
        Label(f"Contreplaqué de {plywood} mm", ((3.9 * pitch, 3.4 * pitch, level["plywood"]),),
              (290, -50)),
        Label("Boucles des rangées 1 à 3", ((far - 0.5, 2.5 * pitch, level["row loops"]),),
              (10, -120)),
        Label(f"Carton de {cardboard} mm, {side} x {side} mm",
              ((6.5 * pitch, 0.2 * pitch, level["cardboard"]),), (60, 90)),
        Label("Boucles des colonnes a à c", ((2.5 * pitch, 0.5, level["column loops"]),),
              (290, 0)),
    )
    corners = ((0.0, 0.0), (PLYWOOD_MM, 0.0), (0.0, PLYWOOD_MM))
    guides = tuple(((*at, level["plywood"]), (*at, level["column loops"])) for at in corners)
    camera = Camera((190.0, 52.0, 138.0), 0.28, 0.5, 1884.0, 0.21)
    return View("loop-rig-layers", (1600, 1150), camera, labels, layers_script(cfg), guides)


# ---- the program -------------------------------------------------------------


def views(cfg: BoardConfig) -> tuple[View, ...]:
    return _assembled_view(cfg), _layers_view(cfg), _breadboard_view(cfg)


def _designs(shown: Sequence[View], folder: Path) -> list[Path]:
    """The design each view is taken from. Two views of one scene share it."""
    designs = []
    for i, view in enumerate(shown):
        same = next((j for j in range(i) if shown[j].script == view.script), None)
        path = folder / f"{view.name}.sc"
        designs.append(build(view.script, path) if same is None else designs[same])
    return designs


def _draw(cfg: BoardConfig, folder: Path) -> dict[Path, Path]:
    """Every file, made in `folder`, with the place it goes to."""
    shown, made = views(cfg), {}
    designs = _designs(shown, folder)
    for view, design in zip(shown, designs, strict=True):
        photo = photograph(design, view, folder / f"{view.name}.png")
        made[annotate(photo, view, folder / f"{view.name}.jpg")] = IMAGES / f"{view.name}.jpg"
    made[lighten(designs[0], folder / f"light-{DESIGN.name}")] = DESIGN
    return made


def main() -> int:
    cfg, _ = load()
    with tempfile.TemporaryDirectory() as folder:
        try:
            made = _draw(cfg, Path(folder))
        except RuntimeError as error:
            print(error, file=sys.stderr)
            return 1
        for path, place in made.items():  # all of them or none
            shutil.copyfile(path, place)
            print(place.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
