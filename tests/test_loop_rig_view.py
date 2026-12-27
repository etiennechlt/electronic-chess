"""The pictures of the loop test in its guide. Whoever wires the rig copies
them: every part must be named with its value, at its own place, and no
label may hide a hole that takes a lead."""

import math
import re
import shutil
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest
from analoggen.symlib import SYMBOL_DIR
from loopwiring import rig_circuit
from matplotlib.image import imread, imsave
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mechanical"))
sys.path.insert(0, str(ROOT / "measurements"))

import loop_rig_view  # noqa: E402
import solidcraft_cli  # noqa: E402
from labelled_view import (  # noqa: E402
    DOT_EDGE_PX,
    DOT_PX,
    HALO_PX,
    LEADER_PX,
    label_boxes,
    label_lines,
    made_from,
)
from loop_breadboard import (  # noqa: E402
    BRIDGES,
    BRIDGES_OF,
    COLUMNS,
    LOOP_ENDS,
    PARTS,
    SIZE_MM,
    nucleo_wires,
    part_values,
)
from loop_rig_layout import BREADBOARD_AT, jumpers_mm, levels_mm  # noqa: E402
from loop_rig_parts import (  # noqa: E402
    CAN_MM,
    SMALLEST_ELECTROLYTIC_F,
    TOP_MM,
    minus_stripe_mm,
    on_board,
)
from loop_rig_scene import DESIGN, jumper_colours, layers_mm  # noqa: E402

needs_symbols = pytest.mark.skipif(
    not SYMBOL_DIR.exists(), reason="KiCad libraries not installed"
)
ASSEMBLED, LAYERS, BREADBOARD = "loop-rig-assembled", "loop-rig-layers", "loop-rig-breadboard"
HEAVIEST_PICTURE_BYTES = 700_000
ON_A_PART_MM = 5.6  # half the diagonal of a chip
IN_VIEW_PX = 2.0  # from the middle of a hole of 10: two thirds of it show
NET_OF_A_RAIL = {"5 V": "5V", "masse": "GND", "repos": "REST"}
FRENCH_UNIT = {"R": " Ω", "k": " kΩ", "nF": " nF", "uF": " µF"}


@pytest.fixture(scope="module")
def views(cfg):
    return {view.name: view for view in loop_rig_view.views(cfg)}


@pytest.fixture(scope="module")
def plan():
    return (ROOT / "measurements" / "essai-boucles.md").read_text(encoding="utf-8")


def _boxes(view) -> list:
    return [box(*frame) for frame in label_boxes(view)]


def _hidden(view) -> list:
    """What each label hides of the picture: its box, its lines and their dots."""
    shapes = []
    for frame, lines in zip(_boxes(view), label_lines(view), strict=True):
        strokes = [LineString(line).buffer((LEADER_PX + HALO_PX) / 2.0) for line in lines]
        dots = [Point(end).buffer((DOT_PX + DOT_EDGE_PX) / 2.0) for _, end in lines]
        shapes.append(unary_union([frame, *strokes, *dots]))
    return shapes


def _of_part(view, ref: str) -> tuple[str, tuple]:
    """The label that names a part, and the spot it gives for it."""
    for label in view.labels:
        named = re.findall(r"\b[RCUL]\d+\b", label.text)
        if ref in named and not label.bare:
            return label.text, label.spots[named.index(ref)]
    raise AssertionError(f"{ref} is not named")


# ---- all three ---------------------------------------------------------------


def test_the_guide_has_one_picture_of_each_kind(views):
    assert set(views) == {ASSEMBLED, LAYERS, BREADBOARD}


@pytest.mark.parametrize("name", [ASSEMBLED, LAYERS, BREADBOARD])
def test_labels_stay_inside_the_picture_and_apart(views, name):
    view = views[name]
    named = list(zip((label.text for label in view.labels), _boxes(view), strict=True))
    assert [text for text, frame in named if not box(0, 0, *view.size).contains(frame)] == []
    assert [
        (one, other) for (one, first), (other, second) in combinations(named, 2)
        if first.distance(second) < 1.0
    ] == []


@pytest.mark.parametrize("name", [ASSEMBLED, LAYERS, BREADBOARD])
def test_no_label_covers_what_another_one_names(views, name):
    view = views[name]
    assert [
        (label.text, other.text)
        for label, frame in zip(view.labels, _boxes(view), strict=True)
        for other in view.labels
        for spot in other.spots
        if other is not label and frame.contains(Point(view.camera.pixel(spot, view.size)))
    ] == []


@pytest.mark.parametrize("name", [ASSEMBLED, LAYERS, BREADBOARD])
def test_the_line_of_a_label_crosses_no_other_line_and_no_text(views, name):
    view = views[name]
    frames = _boxes(view)
    lines = [
        (label.text, LineString(line))
        for label, drawn in zip(view.labels, label_lines(view), strict=True) for line in drawn
    ]
    assert [
        (text, other.text) for text, line in lines
        for other, frame in zip(view.labels, frames, strict=True)
        if other.text != text and line.distance(frame) < 3.0
    ] == []
    assert [
        (one, other) for (one, first), (other, second) in combinations(lines, 2)
        if one != other and first.intersects(second)
    ] == []


@pytest.mark.parametrize("name", [ASSEMBLED, LAYERS, BREADBOARD])
def test_labels_are_short_and_without_a_dash(views, name):
    for label in views[name].labels:
        assert not re.search("[\u2013\u2014]", label.text), label.text
        assert max(map(len, label.text.split("\n"))) <= 34, label.text


@pytest.mark.parametrize("name", [ASSEMBLED, LAYERS, BREADBOARD])
def test_the_committed_picture_is_the_one_the_yaml_gives(views, name):
    view, picture = views[name], loop_rig_view.IMAGES / f"{name}.jpg"
    content = picture.read_bytes()
    assert made_from(view).encode() in content, (
        "run mechanical/loop_rig_view.py and commit the result"
    )
    assert imread(picture).shape == (view.size[1], view.size[0], 3)
    assert len(content) < HEAVIEST_PICTURE_BYTES


@pytest.mark.parametrize("name", [ASSEMBLED, LAYERS, BREADBOARD])
def test_the_guide_shows_the_picture(plan, name):
    assert re.search(rf"!\[[^\]]{{20,}}\]\(\.\./docs/images/{name}\.jpg\)", plan)


# ---- the breadboard ----------------------------------------------------------


@needs_symbols
def test_every_part_is_named_with_the_value_of_the_wiring_diagram(cfg, views):
    values = {part.ref: part.value for part in rig_circuit(cfg).components}
    for ref in PARTS:
        text, _ = _of_part(views[BREADBOARD], ref)
        if ref.startswith("U"):
            continue  # its name is printed on it
        figure, unit, power = re.fullmatch(r"(\d+)(R|k|nF|uF)(?: (\d)W)?", values[ref]).groups()
        expected = figure + FRENCH_UNIT[unit] + (f" {power} W" if power else "")
        assert expected in text, ref


def _middle_of(ref: str) -> tuple[float, ...]:
    spots = [on_board(hole) for hole in PARTS[ref].values()]
    return tuple(sum(axis) / len(spots) for axis in zip(*spots, strict=True))


def test_every_part_is_named_at_its_own_place(views):
    for ref in PARTS:
        _, (x, y, _) = _of_part(views[BREADBOARD], ref)
        away = {other: math.dist((x, y), _middle_of(other)) for other in PARTS}
        assert min(away, key=away.get) == ref
        assert away[ref] < ON_A_PART_MM, ref


def test_the_mark_of_the_first_pin_of_a_chip_stays_clear(views):
    view = views[BREADBOARD]
    for ref in ("U1", "U2"):
        _, spot = _of_part(view, ref)
        x, y = on_board(PARTS[ref]["1"])
        mark = view.camera.pixel((x, y + 1.7, TOP_MM), view.size)  # inside the body
        assert math.dist(view.camera.pixel(spot, view.size), mark) > 15.0, ref


def test_every_wire_of_the_nucleo_is_named_after_its_pin(cfg, views):
    view, colours = views[BREADBOARD], jumper_colours(cfg)
    named = {label.text: (label, frame)
             for label, frame in zip(view.labels, _boxes(view), strict=True)}
    wires = {pin: LineString([view.camera.pixel(spot, view.size) for spot in path])
             for pin, path in jumpers_mm(cfg).items()}
    assert set(wires) == set(nucleo_wires(cfg.cross_loops.rig))
    for pin in wires:
        label, frame = named[pin]
        away = {other: wire.distance(frame.centroid) for other, wire in wires.items()}
        assert min(away, key=away.get) == pin
        assert label.color == colours[pin], pin


def test_every_rail_is_named_after_what_it_carries(views):
    carried = {hole[:2]: net for net, wires in BRIDGES_OF.items()
               for wire in wires for hole in wire if hole[0] in "BT"}
    assert set(carried) == {"B+", "B-", "T+", "T-"}
    names = [label for label in views[BREADBOARD].labels if label.text in NET_OF_A_RAIL]
    for rail, net in carried.items():
        level = pytest.approx(on_board(f"{rail}3")[1])
        told = [NET_OF_A_RAIL[label.text] for label in names if label.spots[0][1] == level]
        assert told == [net, net], f"{rail}, at its two ends"


def test_every_loop_is_named_with_its_row_or_column(cfg, views):
    rows = cfg.cross_loops.rig.squares
    for i, (ref, ends) in enumerate(LOOP_ENDS.items()):
        text, spot = _of_part(views[BREADBOARD], ref)
        assert (f"rangée {i + 1}" if i < rows else f"colonne {'abc'[i - rows]}") in text
        assert abs(spot[0] - on_board(ends["1"])[0]) < 1.0, ref


def test_the_start_of_every_loop_is_told_from_its_end(views):
    view = views[BREADBOARD]
    told = [(label.text, label.spots[0][:2]) for label in view.labels if label.bare]
    for ends in LOOP_ENDS.values():
        for end, text in (("1", "début"), ("2", "fin")):
            assert (text, pytest.approx(on_board(ends[end]))) in told


def test_no_label_hides_a_hole_that_takes_a_lead(cfg, views):
    view, used = views[BREADBOARD], [hole for pair in BRIDGES for hole in pair]
    used += [hole for leads in (*PARTS.values(), *LOOP_ENDS.values()) for hole in leads.values()]
    used += nucleo_wires(cfg.cross_loops.rig).values()
    for label, hidden in zip(view.labels, _hidden(view), strict=True):
        for hole in used:
            x, y = view.camera.pixel((*on_board(hole), TOP_MM), view.size)
            assert hidden.distance(Point(x, y)) > IN_VIEW_PX, (label.text, hole)


def test_no_label_hides_the_minus_side_of_a_capacitor(cfg, views):
    view, values = views[BREADBOARD], part_values(cfg.cross_loops.rig)
    cans = [ref for ref, value in values.items()
            if ref[0] == "C" and value >= SMALLEST_ELECTROLYTIC_F]
    assert len(cans) == 2
    for ref in cans:
        (x, y), (wide, deep) = minus_stripe_mm(ref)
        corners = (x, y, TOP_MM + CAN_MM[1]), (x + wide, y + deep, TOP_MM + CAN_MM[1])
        (left, bottom), (right, top) = (view.camera.pixel(spot, view.size) for spot in corners)
        stripe = box(left, top, right, bottom)
        assert [label.text for label, hidden in zip(view.labels, _hidden(view), strict=True)
                if hidden.intersects(stripe)] == [], ref


def test_a_part_without_a_line_is_right_beside_its_name(views):
    view = views[BREADBOARD]
    for label, frame in zip(view.labels, _boxes(view), strict=True):
        if not label.pointed:
            spot = Point(view.camera.pixel(label.spots[0], view.size))
            assert frame.distance(spot) < 20.0, label.text


def test_a_ruler_counts_the_columns_and_the_rows_beside_the_board(views):
    view = views[BREADBOARD]
    marks = [(label, frame) for label, frame in zip(view.labels, _boxes(view), strict=True)
             if label.bare]
    (left, front), (length, depth, _) = BREADBOARD_AT, SIZE_MM
    corners = (left, front, TOP_MM), (left + length, front + depth, TOP_MM)
    board = box(*(at for corner in corners for at in view.camera.pixel(corner, view.size)))
    outside = [label for label, frame in marks if not board.intersects(frame)]
    for column in range(5, COLUMNS + 1, 5):
        spots = [label.spots[0][0] for label in outside if label.text == str(column)]
        assert spots == pytest.approx([on_board(f"a{column}")[0]] * 2), column
    for row in "abcdefghij":
        spots = [label.spots[0][1] for label in outside if label.text == row]
        assert spots == pytest.approx([on_board(f"{row}1")[1]] * 2), row


@pytest.mark.parametrize(
    ("value", "ref", "told"),
    [({"r_ohm": 220.0}, "R9", "220 Ω"), ({"c_nF": 0.47}, "C6", "470 pF")],
)
def test_labels_follow_the_values_of_the_yaml(cfg, value, ref, told):
    entry = cfg.cross_loops.rig.input.model_copy(update=value)
    rig = cfg.cross_loops.rig.model_copy(update={"input": entry})
    loops = cfg.cross_loops.model_copy(update={"rig": rig})
    changed = loop_rig_view.views(cfg.model_copy(update={"cross_loops": loops}))
    (view,) = (view for view in changed if view.name == BREADBOARD)
    assert told in _of_part(view, ref)[0]


def test_the_breadboard_fills_the_width_of_its_picture(views):
    view = views[BREADBOARD]
    left, front = BREADBOARD_AT
    (x0, _), (x1, _) = (
        view.camera.pixel((x, front, TOP_MM), view.size) for x in (left, left + SIZE_MM[0])
    )
    assert x1 - x0 > 0.88 * view.size[0]


# ---- the layers --------------------------------------------------------------


def test_layers_are_pulled_apart_in_their_real_order(cfg):
    real, drawn = levels_mm(cfg), layers_mm(cfg)
    order = sorted(drawn, key=drawn.get)
    assert order == sorted(drawn, key=real.get)
    assert all(drawn[above] - drawn[below] > 30.0
               for below, above in zip(order, order[1:], strict=False))


def test_layers_are_named_from_the_top_down(views):
    view = views[LAYERS]
    heights = [label.spots[0][2] for label in view.labels]
    assert len(heights) == 5 and heights == sorted(heights, reverse=True)
    written = [(frame[1] + frame[3]) / 2.0 for frame in label_boxes(view)]
    assert written == sorted(written), "read in the order of the layers"


def test_dashed_lines_drop_from_the_corners_of_the_plywood(cfg, views):
    drawn = layers_mm(cfg)
    for (x, y, high), (below_x, below_y, low) in views[LAYERS].guides:
        assert (x, y) == (below_x, below_y)
        assert {x, y} <= {0.0, 200.0}
        assert (high, low) == (drawn["plywood"], drawn["column loops"])
    assert len(views[LAYERS].guides) == 3, "the fourth corner is behind the sheets"


# ---- the program -------------------------------------------------------------


@pytest.fixture
def written(tmp_path, monkeypatch):
    """What main() replaces, in a folder of its own: a run that goes wrong
    here must not cost the project its pictures."""
    design = tmp_path / DESIGN.name
    pictures = [tmp_path / f"{name}.jpg" for name in (ASSEMBLED, LAYERS, BREADBOARD)]
    for path in (design, *pictures):
        path.write_bytes(b"from the last run")
    monkeypatch.setattr(loop_rig_view, "ROOT", tmp_path)
    monkeypatch.setattr(loop_rig_view, "IMAGES", tmp_path)
    monkeypatch.setattr(loop_rig_view, "DESIGN", design)
    return lambda: {path.name: path.read_bytes() for path in (design, *pictures)}


def _photograph_black(design, view, photo):
    imsave(photo, np.zeros((view.size[1], view.size[0], 3), dtype=np.uint8))
    return photo


def test_a_missing_solidcraft_is_reported_and_nothing_is_replaced(written, monkeypatch, capsys):
    before = written()
    monkeypatch.setattr(solidcraft_cli.shutil, "which", lambda name: None)
    assert loop_rig_view.main() == 1
    assert "solidcraft-cli not found" in capsys.readouterr().err
    assert written() == before


def test_a_failure_on_the_last_picture_replaces_none(cfg, written, monkeypatch, capsys):
    before, asked = written(), []

    def photograph(design, view, photo):
        asked.append(design.name)
        if len(asked) == len(loop_rig_view.views(cfg)):
            raise RuntimeError("the graphics driver gave up")
        return _photograph_black(design, view, photo)

    monkeypatch.setattr(loop_rig_view, "build", lambda script, design: design)
    monkeypatch.setattr(loop_rig_view, "photograph", photograph)
    assert loop_rig_view.main() == 1
    assert "gave up" in capsys.readouterr().err
    assert written() == before
    assert asked == [f"{ASSEMBLED}.sc", f"{LAYERS}.sc", f"{ASSEMBLED}.sc"], "one design, two views"


def test_a_good_run_replaces_the_design_and_every_picture(written, monkeypatch, capsys):
    before = written()
    monkeypatch.setattr(loop_rig_view, "build", lambda _, design: shutil.copyfile(DESIGN, design))
    monkeypatch.setattr(loop_rig_view, "photograph", _photograph_black)
    assert loop_rig_view.main() == 0
    after = written()
    assert [name for name in before if after[name] == before[name]] == []
    assert sorted(capsys.readouterr().out.split()) == sorted(before)
