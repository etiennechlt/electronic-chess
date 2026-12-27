"""Printed parts of the loop test: a two-part winding jig and a pawn-sized
base that holds a disc at the height of a real piece. Expected volumes are
worked out here by hand, not read from the model."""

import math
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mechanical"))

import solidcraft_cli  # noqa: E402
from common import FIT_TIGHT, M3_CLEAR, M3_NUT_FLAT, M3_NUT_H, WALL_MIN  # noqa: E402
from loop_rig import (  # noqa: E402
    BODIES,
    FOLDER,
    PICTURE,
    build,
    design_script,
    draw,
    evaluate,
    main,
    part_parameters,
)

needs_solidcraft = pytest.mark.skipif(
    shutil.which("solidcraft-cli") is None, reason="SolidCraft not installed"
)


def _disc_area(diameter: float) -> float:
    return math.pi / 4.0 * diameter**2


def _expected_volumes(cfg) -> dict[str, float]:
    disc, coil_h = cfg.cross_loops.disc, cfg.cross_loops.disc.height_mm
    flange, seat, slot = disc.outer_d_mm + 14.0, 1.0, 2.4
    reach = disc.outer_d_mm / 2.0 + 1.5
    base = (
        _disc_area(flange) * 4.0
        + _disc_area(disc.core_d_mm) * (coil_h + seat)
        - _disc_area(M3_CLEAR) * (4.0 + coil_h + seat)
        - 3 * (reach - disc.core_d_mm / 2.0) * slot * 4.0
    )
    nut = M3_NUT_FLAT + 2.0 * FIT_TIGHT
    window = max(nut / math.sqrt(3.0), disc.core_d_mm / 2.0 + FIT_TIGHT) + WALL_MIN
    lid_t = seat + 1.4 + M3_NUT_H
    lid = (
        _disc_area(flange) * lid_t
        - _disc_area(disc.core_d_mm + 2.0 * FIT_TIGHT) * seat
        - _disc_area(M3_CLEAR) * 1.4
        - math.sqrt(3.0) / 2.0 * nut**2 * M3_NUT_H
        - 3 * (reach - window) * slot * lid_t
    )
    outer = cfg.cross_loops.base_d_mm["pawn"]
    floor = disc.base_floor_mm + cfg.gap.felt_mm
    across = np.linspace(-0.5, 0.5, 2001)
    groove = np.trapezoid(np.sqrt((outer / 2.0) ** 2 - across**2) - (outer / 2.0 - 1.0), across)
    test_base = (
        _disc_area(outer) * 8.0
        - _disc_area(disc.outer_d_mm + 1.0) * (8.0 - floor)
        - 4 * groove * 8.0
    )
    return {"jig-base": base, "jig-lid": lid, "test-base": float(test_base)}


def test_the_jig_leaves_exactly_the_height_of_the_winding(cfg):
    sizes = part_parameters(cfg)
    assert sizes["core_h"] - sizes["seat"] == pytest.approx(cfg.cross_loops.disc.height_mm)
    assert sizes["core_d"] == cfg.cross_loops.disc.core_d_mm


def test_the_test_base_holds_the_disc_as_high_as_a_real_piece_would(cfg):
    sizes = part_parameters(cfg)
    assert sizes["floor_t"] == pytest.approx(cfg.cross_loops.disc.base_floor_mm + cfg.gap.felt_mm)
    assert sizes["pocket_d"] > cfg.cross_loops.disc.outer_d_mm


def test_no_wall_is_too_thin_to_print(cfg):
    sizes = part_parameters(cfg)
    nut_corner = sizes["nut_af"] / math.sqrt(3.0)
    walls = {
        "core around the screw": (sizes["core_d"] - sizes["screw_d"]) / 2.0,
        "lid between core seat and nut": sizes["lid_t"] - sizes["seat"] - sizes["nut_h"],
        "lid between nut and window": sizes["lid_window_start"] - nut_corner,
        "lid between core seat and window": sizes["lid_window_start"] - sizes["seat_d"] / 2.0,
        "flange beyond the windows": sizes["flange_d"] / 2.0 - sizes["window_end"],
        "test base": (sizes["base_d"] - sizes["pocket_d"]) / 2.0 - sizes["groove"],
        "test base floor": sizes["floor_t"],
    }
    assert {name: wall for name, wall in walls.items() if wall < WALL_MIN - 1e-9} == {}


def test_every_dimension_of_the_design_is_a_named_parameter(cfg):
    script = design_script(cfg)
    added = [s["params"]["name"] for s in script["commands"] if s["command"] == "parameters.add"]
    assert added == list(part_parameters(cfg))
    features = [s["params"] for s in script["commands"] if s["command"].startswith("solid.")]
    sizes = [f[key] for f in features for key in ("diameter", "height", "length") if key in f]
    assert sizes and all(isinstance(size, str) and re.search("[a-z]", size) for size in sizes)


@needs_solidcraft
def test_volumes_and_sizes_are_those_worked_out_by_hand(cfg):
    measured = evaluate(cfg)
    assert set(measured) == set(BODIES)
    for name, volume in _expected_volumes(cfg).items():
        assert measured[name]["volume_mm3"] == pytest.approx(volume, rel=1e-3), name
        assert measured[name]["closed"], name
    heights = {n: b["bbox"]["max"][2] - b["bbox"]["min"][2] for n, b in measured.items()}
    assert heights == pytest.approx({"jig-base": 6.0, "jig-lid": 5.0, "test-base": 8.0})


def _stl_triangles(path: Path) -> np.ndarray:
    """Corners of a binary STL, one row of three points per triangle."""
    triangle = np.dtype([("normal", "<f4", 3), ("corners", "<f4", (3, 3)), ("extra", "<u2")])
    return np.fromfile(path, dtype=triangle, offset=84)["corners"].astype(float)


def _stl_volume(path: Path) -> float:
    """Volume enclosed by a binary STL, by the divergence theorem."""
    corners = _stl_triangles(path)
    crossed = np.cross(corners[:, 1], corners[:, 2])
    return float(np.einsum("ij,ij->i", corners[:, 0], crossed).sum() / 6.0)


@pytest.mark.parametrize("name", BODIES)
def test_the_committed_files_follow_the_yaml(cfg, name):
    expected = _expected_volumes(cfg)[name]
    assert _stl_volume(FOLDER / f"{name}.stl") == pytest.approx(expected, rel=5e-3), (
        "run mechanical/loop_rig.py and commit mechanical/loop-rig"
    )
    assert (FOLDER / f"{name}.step").exists()
    assert PICTURE.exists()


@pytest.mark.parametrize("name", BODIES)
def test_the_committed_meshes_stay_light(name):
    assert (FOLDER / f"{name}.stl").stat().st_size < 150_000


def _lid_points(cfg) -> np.ndarray:
    """Corners of the printed lid, measured from the foot of its axis."""
    points = _stl_triangles(FOLDER / "jig-lid.stl").reshape(-1, 3).round(3)
    return np.unique(points, axis=0) - [part_parameters(cfg)["spacing"], 0.0, 0.0]


def test_the_face_that_sets_the_winding_height_is_not_printed_over_a_void(cfg):
    sizes, points = part_parameters(cfg), _lid_points(cfg)
    seat_rim = np.isclose(np.hypot(points[:, 0], points[:, 1]), sizes["seat_d"] / 2.0, atol=0.01)
    span = points[seat_rim, 2].min(), points[seat_rim, 2].max()
    assert span == pytest.approx((sizes["lid_t"] - sizes["seat"], sizes["lid_t"]))


def test_the_nut_turns_its_flats_to_the_windows(cfg):
    sizes, points = part_parameters(cfg), _lid_points(cfg)
    foot = points[np.isclose(points[:, 2], 0.0), :2]
    corners = foot[np.isclose(np.hypot(*foot.T), sizes["nut_af"] / math.sqrt(3.0), atol=0.01)]
    angles = np.degrees(np.arctan2(corners[:, 1], corners[:, 0])) % 60.0
    assert len(corners) == 6
    assert angles == pytest.approx(30.0, abs=0.1)


@needs_solidcraft
def test_building_again_gives_the_committed_parts(cfg, tmp_path):
    files = build(cfg, tmp_path)
    assert all((FOLDER / path.name).exists() for path in files)
    assert {path.name for path in files} == {path.name for path in tmp_path.iterdir()}
    for path in tmp_path.glob("*.stl"):
        assert _stl_volume(path) == pytest.approx(_stl_volume(FOLDER / path.name), rel=1e-6)


@needs_solidcraft
def test_the_picture_is_drawn_from_the_design(cfg, tmp_path):
    picture = draw(cfg, FOLDER / "loop-rig.sc", tmp_path / "parts.png")
    assert picture.read_bytes().startswith(b"\x89PNG")


@needs_solidcraft
def test_a_refusal_by_solidcraft_is_reported_in_its_own_words(cfg, tmp_path):
    with pytest.raises(RuntimeError, match="missing.sc"):
        draw(cfg, tmp_path / "missing.sc", tmp_path / "parts.png")


@needs_solidcraft
def test_a_solidcraft_that_never_answers_is_reported(cfg, monkeypatch):
    monkeypatch.setattr(solidcraft_cli, "TIMEOUT_S", 0.001)
    with pytest.raises(RuntimeError, match="no answer from SolidCraft"):
        evaluate(cfg)


def test_a_missing_solidcraft_is_reported_and_nothing_is_written(monkeypatch, capsys):
    before = {path: path.stat().st_mtime_ns for path in FOLDER.iterdir()}
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert main() == 1
    assert "solidcraft-cli not found" in capsys.readouterr().err
    assert {path: path.stat().st_mtime_ns for path in FOLDER.iterdir()} == before
