"""The whole loop test laid out on a table, in 3D. Its layers must lie where
the simulation puts them, its wires must reach where they go, the metal must
stay as far from the loops as the plan asks, and nothing may overlap."""

import math
import re
import shutil
import sys
from pathlib import Path

import pytest
from boardgen.bench import HEADERS, header_placements
from shapely.geometry import LineString, Point, box

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mechanical"))
sys.path.insert(0, str(ROOT / "measurements"))

import solidcraft_cli  # noqa: E402
from loop_breadboard import BRIDGES, LOOP_ENDS, PARTS, SIZE_MM, hole_mm, nucleo_wires  # noqa: E402
from loop_rig_layout import (  # noqa: E402
    BREADBOARD_AT,
    NUCLEO_AT,
    NUCLEO_MM,
    SOCKET_TOP_MM,
    discs_mm,
    jumpers_mm,
    length_mm,
    levels_mm,
    loop_leads_mm,
    nucleo_pin_mm,
)
from loop_rig_parts import BLUE, HOLE_DEPTH_MM, RED, colour_bands, on_board  # noqa: E402
from loop_rig_scene import (  # noqa: E402
    DESIGN,
    build,
    drawing_steps,
    lighten,
    measure,
    overlaps,
    scene_script,
)
from loopsteps import PAWNS, rig_discs  # noqa: E402

from chessboard_calc.loopfield import rig_heights_mm, rig_loops, wound_wire_mm  # noqa: E402

needs_solidcraft = pytest.mark.skipif(
    shutil.which("solidcraft-cli") is None, reason="SolidCraft not installed"
)
needs_footprints = pytest.mark.skipif(
    not Path("/usr/share/kicad/footprints/Module.pretty").exists(),
    reason="KiCad libraries not installed",
)
HEAVIEST_DESIGN_BYTES = 500_000
SPARE_MM = 50.0  # a loop begun at its far corner, a tinned tip, a less direct way


@pytest.fixture(scope="module")
def plan():
    return (ROOT / "measurements" / "essai-boucles.md").read_text(encoding="utf-8")


def _cm(plan: str, told: str) -> float:
    """A distance the plan gives in centimetres, in mm."""
    return 10.0 * float(re.search(told, plan)[1])


def _on_table(corner, spot) -> list[float]:
    return [a + b for a, b in zip(corner, spot, strict=True)]


# ---- where things lie --------------------------------------------------------


def test_layers_are_stacked_as_high_as_in_the_simulation(cfg):
    level, wire = levels_mm(cfg), wound_wire_mm(cfg)
    winding = level["discs"] + cfg.cross_loops.disc.height_mm / 2.0
    seen = [winding - (level[loops] + wire / 2.0) for loops in ("row loops", "column loops")]
    assert seen == pytest.approx(rig_heights_mm(cfg))


def test_the_layers_follow_the_yaml(cfg):
    rig = cfg.cross_loops.rig.model_copy(update={"support_mm": 5.0})
    loops = cfg.cross_loops.model_copy(update={"rig": rig})
    thicker = cfg.model_copy(update={"cross_loops": loops})
    extra = 5.0 - cfg.cross_loops.rig.support_mm
    assert levels_mm(thicker)["discs"] - levels_mm(cfg)["discs"] == pytest.approx(extra)
    assert levels_mm(thicker)["cardboard"] == levels_mm(cfg)["cardboard"]


def test_four_black_pawns_lean_toward_the_empty_square_as_check_b3_asks(cfg):
    pitch = cfg.pitch.plateau_mm
    centre, away = 1.5 * pitch, pitch - cfg.cross_loops.acceptance.lean_mm
    around = [(centre - away, centre), (centre, centre - away)]
    around += [(centre, centre + away), (centre + away, centre)]
    drawn = discs_mm(cfg)
    assert set(drawn) == set(rig_discs(cfg))
    seen = sorted(drawn[name] for name in PAWNS)
    assert [x for spot in seen for x in spot] == pytest.approx([x for s in around for x in s])


def test_metal_stays_as_far_from_the_loops_as_the_plan_asks(cfg, plan):
    clear = _cm(plan, r"à plus de\s+(\d+) cm de tout métal")
    loops = rig_loops(cfg)
    ((start, end),) = loops.spans_mm
    first, last = loops.center_mm(0), loops.center_mm(loops.count - 1)
    reach = max(loops.widths_mm) / 2.0
    copper = box(start, first - reach, end, last + reach).union(
        box(first - reach, start, last + reach, end)
    )
    for (x, y), size in ((BREADBOARD_AT, SIZE_MM), (NUCLEO_AT, NUCLEO_MM)):
        assert copper.distance(box(x, y, x + size[0], y + size[1])) > clear
    for name in set(discs_mm(cfg)) - set(PAWNS):
        waiting = Point(discs_mm(cfg)[name]).buffer(cfg.cross_loops.disc.outer_d_mm / 2.0)
        assert copper.distance(waiting) > clear, name


# ---- wires -------------------------------------------------------------------


def test_every_loop_end_reaches_its_own_pin_with_the_wire_left_for_it(cfg, plan):
    left = _cm(plan, r"Laisser (\d+) cm\s+à chaque bout")
    leads = loop_leads_mm(cfg)
    assert set(leads) == {(ref, end) for ref in LOOP_ENDS for end in ("1", "2")}
    for (ref, end), path in leads.items():
        pin = _on_table(BREADBOARD_AT, hole_mm(LOOP_ENDS[ref][end]))
        assert path[-1][:2] == pytest.approx(pin), (ref, end)
        assert path[-1][2] > SIZE_MM[2]
        assert length_mm(path) + SPARE_MM < left, (ref, end)


def test_leads_start_on_their_loop(cfg):
    loops, level, wire = rig_loops(cfg), levels_mm(cfg), wound_wire_mm(cfg)
    ((start, end),) = loops.spans_mm
    for (ref, _), path in loop_leads_mm(cfg).items():
        index = int(ref[1]) - 1
        row = index < loops.count
        across, up, height = path[0]
        along, aside = (across, up) if row else (up, across)
        assert along == pytest.approx(end if row else start), ref
        assert aside == pytest.approx(loops.center_mm(index % loops.count), abs=wire), ref
        layer = level["row loops" if row else "column loops"]
        assert height == pytest.approx(layer + wire / 2.0), ref


def test_leads_of_two_loops_never_cross_nor_come_close(cfg):
    from_above = {
        end: LineString([spot[:2] for spot in path]) for end, path in loop_leads_mm(cfg).items()
    }
    for (ref, _), lead in from_above.items():
        for (other, _), another in from_above.items():
            if ref < other:
                assert lead.distance(another) > 2.0, (ref, other)


def test_the_two_leads_of_a_loop_are_twisted_together(cfg):
    leads = loop_leads_mm(cfg)
    for ref in LOOP_ENDS:
        first, second = (LineString([p[:2] for p in leads[ref, end]]) for end in ("1", "2"))
        crossings = first.intersection(second)
        assert len(getattr(crossings, "geoms", [crossings])) > 5, ref


def test_the_wires_of_the_nucleo_join_the_right_pin_and_hole(cfg, plan):
    bought = _cm(plan, r"mâle-mâle de (\d+) cm")
    holes = nucleo_wires(cfg.cross_loops.rig)
    wires = jumpers_mm(cfg)
    assert set(wires) == set(holes)
    for pin, path in wires.items():
        hole = _on_table(BREADBOARD_AT, hole_mm(holes[pin]))
        socket = _on_table(NUCLEO_AT, nucleo_pin_mm(pin))
        assert [*path[0][:2], *path[-1][:2]] == pytest.approx([*hole, *socket]), pin
        assert length_mm(path) < bought, pin
        assert path[0][2] > SIZE_MM[2] and path[-1][2] > SOCKET_TOP_MM, pin


# ---- bought parts ------------------------------------------------------------


@needs_footprints
def test_the_nucleo_has_the_sockets_of_an_arduino_board(cfg):
    # KiCad draws that board mirrored: its y axis points down, and only
    # reading it upwards gives the view from above of ST's manual
    known = {}
    for ref, (x, y, turned) in header_placements().items():
        way = 1.0 if turned == 90.0 else -1.0
        known |= {pin: (x + way * 2.54 * i, y) for i, pin in enumerate(HEADERS[ref][2])}
    pins = [pin for pin in nucleo_wires(cfg.cross_loops.rig) if pin != "GND"]  # there are three
    (x, y), (known_x, known_y) = nucleo_pin_mm(pins[0]), known[pins[0]]
    for pin in pins:
        across, up = nucleo_pin_mm(pin)
        expected = known_x - known[pin][0], known_y - known[pin][1]
        assert (across - x, up - y) == pytest.approx(expected, abs=0.02), pin


def test_the_nucleo_is_drawn_from_above_like_the_photo_of_its_manual():
    # UM2505 rev 7, figure 4: the USB socket on top, D0 at the lower right
    # and A5 at the lower left. A mirrored board would swap the two rows.
    a5, d0, d7 = (nucleo_pin_mm(pin) for pin in ("A5", "D0", "D7"))
    to_usb = d7[0] - d0[0], d7[1] - d0[1]
    to_digital = d0[0] - a5[0], d0[1] - a5[1]
    assert to_usb[0] > 0, "the USB socket is on the right of the table"
    assert to_usb[0] * to_digital[1] - to_usb[1] * to_digital[0] < 0


def test_a_pin_the_nucleo_does_not_have_is_refused():
    with pytest.raises(ValueError, match="D99"):
        nucleo_pin_mm("D99")


@pytest.mark.parametrize(
    ("ohm", "bands"),
    [
        (22.0, ("red", "red", "black")),
        (100.0, ("brown", "black", "brown")),
        (1e3, ("brown", "black", "red")),
        (1e4, ("brown", "black", "orange")),
        (4.7, ("yellow", "violet", "gold")),
    ],
)
def test_resistors_wear_the_bands_of_their_value(ohm, bands):
    assert colour_bands(ohm) == bands


def test_the_signs_and_the_lines_of_the_rails_are_beside_their_own_holes(cfg):
    rails = {rail: on_board(f"{rail}3")[1] for rail in ("B+", "B-", "T+", "T-")}
    signs, levels, colour, sketch = [], [], {}, ""
    for command, params in (each.values() for each in scene_script(cfg)["commands"]):
        name = params.get("name", "")
        if command == "sketch.create":
            sketch = name
        elif command == "sketch.text" and sketch in ("plus signs letters", "minus signs letters"):
            signs.append(params["text"])
            levels.append((params["text"], params["at"][1] + params["height"] / 2.0))
        elif command == "solid.box" and re.match(r"(plus|minus) lines", name):
            sign = "+" if name.startswith("plus") else "-"
            levels.append((sign, params["corner"][1]))
        elif command == "appearance.assign":
            colour |= dict.fromkeys(params["bodies"], params["color"])
    assert sorted(signs) == ["+", "+", "-", "-"] and len(levels) == 8
    for sign, level in levels:
        assert min(rails, key=lambda rail: abs(rails[rail] - level))[1] == sign
    assert {colour["plus signs"], colour["plus lines"]} == {RED}
    assert {colour["minus signs"], colour["minus lines"]} == {BLUE}


# ---- the design, built by SolidCraft -----------------------------------------


@pytest.fixture(scope="module")
def built(cfg, tmp_path_factory):
    return build(scene_script(cfg), tmp_path_factory.mktemp("scene") / DESIGN.name)


@pytest.fixture(scope="module")
def bodies(built):
    return measure(built)


def _box(body: dict) -> tuple[list[float], list[float]]:
    return body["bbox"]["min"], body["bbox"]["max"]


def _middle(body: dict) -> list[float]:
    return [(low + high) / 2.0 for low, high in zip(*_box(body), strict=True)]


@needs_solidcraft
def test_loops_lie_where_the_simulation_puts_them(cfg, bodies):
    loops, wire, level = rig_loops(cfg), wound_wire_mm(cfg), levels_mm(cfg)
    ((start, end),) = loops.spans_mm
    reach = (max(loops.widths_mm) + wire) / 2.0
    for index in range(loops.count):
        low, high = loops.center_mm(index) - reach, loops.center_mm(index) + reach
        for name, floor, turned in (
            (f"row loop {index + 1}", level["row loops"], False),
            (f"column loop {'abc'[index]}", level["column loops"], True),
        ):
            near, far = ((low, start), (high, end)) if turned else ((start, low), (end, high))
            seen = _box(bodies[name])
            assert seen[0] == pytest.approx([*near, floor], abs=1e-3), name
            assert seen[1] == pytest.approx([*far, floor + wire], abs=1e-3), name


@needs_solidcraft
def test_a_loop_is_as_wide_as_its_turns_side_by_side(cfg, bodies):
    loops, wire = rig_loops(cfg), wound_wire_mm(cfg)
    ((start, end),) = loops.spans_mm
    band = len(loops.widths_mm) * wire
    around = 2.0 * (end - start + max(loops.widths_mm) + wire - 2.0 * band)
    assert bodies["row loop 1"]["volume_mm3"] == pytest.approx(around * band * wire, rel=0.01)


@needs_solidcraft
def test_every_part_stands_between_its_holes(bodies):
    for ref, leads in PARTS.items():
        spots = [_on_table(BREADBOARD_AT, hole_mm(hole)) for hole in leads.values()]
        between = [sum(axis) / len(spots) for axis in zip(*spots, strict=True)]
        assert _middle(bodies[ref])[:2] == pytest.approx(between, abs=0.05), ref
        assert _box(bodies[ref])[0][2] >= SIZE_MM[2], ref


@needs_solidcraft
def test_every_lead_goes_down_into_its_own_hole(cfg, bodies):
    # the interference check then proves that it met a hole, not plastic
    plugs = [(f"{r} lead {pin}", hole) for r, ends in PARTS.items() for pin, hole in ends.items()]
    plugs += [(f"{r} pin {end}", hole) for r, two in LOOP_ENDS.items() for end, hole in two.items()]
    wires = nucleo_wires(cfg.cross_loops.rig)
    plugs += [(f"jumper {pin} pin", hole) for pin, hole in wires.items()]
    plugs += [(f"bridge {a} {b}", hole) for a, b in BRIDGES for hole in (a, b)]
    for name, hole in plugs:
        low, high = _box(bodies[name])
        x, y = _on_table(BREADBOARD_AT, hole_mm(hole))
        assert low[0] < x < high[0] and low[1] < y < high[1], (name, hole)
        assert SIZE_MM[2] - HOLE_DEPTH_MM < low[2] < SIZE_MM[2], name


@needs_solidcraft
def test_parts_that_have_a_way_round_show_it(bodies):
    for name, pin, other in (
        ("C3 minus", ("C3", "2"), ("C3", "1")),
        ("C5 minus", ("C5", "2"), ("C5", "1")),
    ):
        near, far = (_on_table(BREADBOARD_AT, hole_mm(PARTS[ref][p])) for ref, p in (pin, other))
        middle = _middle(bodies[name])[:2]
        assert math.dist(middle, near) < math.dist(middle, far), name


@needs_solidcraft
def test_the_mark_of_a_chip_is_at_its_first_pin(bodies):
    for ref in ("U1", "U2"):
        mark = _middle(bodies[f"{ref} mark"])[:2]
        away = {pin: math.dist(mark, _on_table(BREADBOARD_AT, hole_mm(hole)))
                for pin, hole in PARTS[ref].items()}
        assert min(away, key=away.get) == "1", ref


@needs_solidcraft
def test_every_body_is_a_closed_solid_on_or_above_the_table(bodies):
    assert [name for name, body in bodies.items() if not body["closed"]] == []
    below = {name for name, body in bodies.items() if _box(body)[0][2] < -1e-6}
    assert below == {"table"}


@needs_solidcraft
def test_nothing_goes_through_anything_else(built, bodies):
    assert overlaps(built, bodies) == []


@needs_solidcraft
def test_an_overlap_is_seen_whichever_bodies_are_compared_together(tmp_path):
    # more boxes than there are checks at once, each biting into the next
    boxes = [solidcraft_cli.block(f"box {i}", (10, 10, 10), (9 * i, 0, 0)) for i in range(12)]
    design = tmp_path / "row.sc"
    solidcraft_cli.solidcraft("run", "-", "--save", str(design), script={"commands": boxes})
    found = overlaps(design, measure(design))
    assert {frozenset(pair[:2]) for pair in found} == {
        frozenset((f"box {i}", f"box {i + 1}")) for i in range(11)
    }
    assert [volume for *_, volume in found] == pytest.approx([100.0] * 11)


@needs_solidcraft
def test_every_body_has_a_colour(cfg, bodies):
    painted = {
        name
        for step in scene_script(cfg)["commands"]
        if step["command"] == "appearance.assign"
        for name in step["params"]["bodies"]
    }
    assert set(bodies) - painted == set()


@needs_solidcraft
def test_the_committed_design_is_the_one_the_yaml_gives(built):
    assert drawing_steps(DESIGN) == drawing_steps(built), (
        "run mechanical/loop_rig_view.py and commit the result"
    )


@needs_solidcraft
def test_a_lightened_design_still_opens_whole(tmp_path):
    design = tmp_path / "box.sc"
    script = {"commands": [solidcraft_cli.block("box", (10, 20, 30), (0, 0, 0))]}
    solidcraft_cli.solidcraft("run", "-", "--save", str(design), script=script)
    light = lighten(design, tmp_path / "light.sc")
    assert light.stat().st_size < design.stat().st_size / 2
    assert drawing_steps(light) == drawing_steps(design)
    assert measure(light)["box"]["volume_mm3"] == pytest.approx(6000.0)


def test_nothing_but_the_parts_shows_when_the_design_is_opened():
    design = drawing_steps(DESIGN)
    sketches = {step["id"] for step in design["features"] if step["type"] == "sketch"}
    assert sketches
    assert sketches == set(design.get("visibility", {}).get("hidden_sketches", []))


def test_the_committed_design_stays_light():
    assert DESIGN.stat().st_size < HEAVIEST_DESIGN_BYTES


@needs_solidcraft
def test_a_missing_design_is_reported_in_the_words_of_solidcraft(tmp_path):
    with pytest.raises(RuntimeError, match="missing.sc"):
        measure(tmp_path / "missing.sc")


def test_a_missing_solidcraft_is_reported(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(solidcraft_cli.shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError, match="solidcraft-cli not found"):
        build(scene_script(cfg), tmp_path / "scene.sc")
    assert list(tmp_path.iterdir()) == []
