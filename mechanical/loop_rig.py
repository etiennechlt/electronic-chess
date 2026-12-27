"""Printed parts of the loop test, built by SolidCraft from config/board.yaml.

A winding jig in two halves (`jig-base`, `jig-lid`) and a pawn-sized base
(`test-base`) that carries a wound disc as high as a real piece will. All
three print flat as they are drawn, without support.

Usage, from the repository root with the project venv:
    python mechanical/loop_rig.py
"""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common import FIT_TIGHT, M3_CLEAR, M3_NUT_FLAT, M3_NUT_H, WALL_MIN, load
from solidcraft_cli import solidcraft, step

from chessboard_calc.config import BoardConfig, PieceType

ROOT = Path(__file__).resolve().parents[1]
FOLDER = Path(__file__).resolve().parent / "loop-rig"
PICTURE = ROOT / "docs" / "images" / "loop-rig-parts.png"

JIG_BASE, JIG_LID, TEST_BASE = BODIES = ("jig-base", "jig-lid", "test-base")

# Winding jig, mm.
SEAT = 1.0            # the core enters the lid by this much and centres it
FLANGE_MARGIN = 7.0   # flange beyond the winding, all around
FLANGE_T = 4.0
LID_WEB = 1.4         # plastic the nut pulls on
WINDOW_W = 2.4        # a glue nozzle fits, and a rod to push the coil out
WINDOW_MARGIN = 1.5   # window beyond the winding
WINDOWS = 3
# Test base, mm.
BASE_H = 8.0
POCKET_FIT = 1.0      # hand-wound discs are not all the same size
GROOVE = 1.0          # width and depth of the four marks on the rim
MARKS = 4
SPACING_FIT = 6.0     # between two parts on the printer

# A tenth of a printed layer is close enough, and keeps the files in git small.
STL_OPTIONS = {"chord": 0.02, "flat_faces": "compact", "curved_faces": "chord"}
PICTURE_PX = (1200, 480)
FRAMED_SPACINGS = 3.1  # the row of three parts and a margin
CAMERA_PITCH_RAD = 0.75
CAMERA_FOV_RAD = 0.08  # narrow: the three parts are seen from the same side


def part_parameters(cfg: BoardConfig) -> dict[str, float]:
    """Every dimension of the design, in mm, under the name it has there."""
    disc = cfg.cross_loops.disc
    nut_af = M3_NUT_FLAT + 2.0 * FIT_TIGHT
    seat_d = disc.core_d_mm + 2.0 * FIT_TIGHT
    flange_d = disc.outer_d_mm + 2.0 * FLANGE_MARGIN
    return {
        "core_d": disc.core_d_mm,
        "core_h": disc.height_mm + SEAT,
        "seat": SEAT,
        "seat_d": seat_d,
        "screw_d": M3_CLEAR,
        "nut_af": nut_af,
        "nut_h": M3_NUT_H,
        "flange_d": flange_d,
        "flange_t": FLANGE_T,
        "lid_t": SEAT + LID_WEB + M3_NUT_H,
        "window_w": WINDOW_W,
        "window_end": disc.outer_d_mm / 2.0 + WINDOW_MARGIN,
        "lid_window_start": max(nut_af / math.sqrt(3.0), seat_d / 2.0) + WALL_MIN,
        "base_d": cfg.cross_loops.base_d_mm[PieceType.PAWN],
        "base_h": BASE_H,
        "floor_t": disc.base_floor_mm + cfg.gap.felt_mm,
        "pocket_d": disc.outer_d_mm + POCKET_FIT,
        "groove": GROOVE,
        "spacing": flange_d + SPACING_FIT,
    }


def _cylinder(
    name: str, diameter: str, height: str, base: Sequence, body: str, operation: str = "cut"
) -> dict:
    owner = {"body_name": body} if operation == "new" else {"targets": [body]}
    return step(
        "solid.cylinder", name=name, diameter=diameter, height=height,
        base=list(base), operation=operation, **owner,
    )


def _slots(
    name: str, size: tuple[str, str, str], corner: Sequence, axis_x: str, body: str, count: int
) -> list[dict]:
    """One box cut out of `body`, repeated around the vertical at `axis_x`."""
    length, width, height = size
    return [
        step(
            "solid.box", name=name, length=length, width=width, height=height,
            corner=list(corner), operation="cut", targets=[body],
        ),
        step(
            "solid.pattern.circular", name=f"{name}s", features=[name], count=count,
            axis={"origin": [axis_x, 0, 0], "dir": [0, 0, 1]},
        ),
    ]


def _jig_base_steps() -> list[dict]:
    return [
        _cylinder("BaseFlange", "flange_d", "flange_t", (0, 0, 0), JIG_BASE, "new"),
        *_slots(
            "BaseWindow", ("window_end - core_d/2", "window_w", "flange_t"),
            ("core_d/2", "-window_w/2", 0), "0 mm", JIG_BASE, WINDOWS,
        ),
        _cylinder("Core", "core_d", "core_h", (0, 0, "flange_t"), JIG_BASE, "join"),
        _cylinder("BaseScrew", "screw_d", "flange_t + core_h", (0, 0, 0), JIG_BASE),
    ]


def _jig_lid_steps() -> list[dict]:
    """Printed nut side down: the seat sets the height of the winding, so
    it must not be the ceiling of a void."""
    here = "spacing"
    return [
        _cylinder("LidFlange", "flange_d", "lid_t", (here, 0, 0), JIG_LID, "new"),
        _cylinder("LidSeat", "seat_d", "seat", (here, 0, "lid_t - seat"), JIG_LID),
        _cylinder("LidScrew", "screw_d", "lid_t", (here, 0, 0), JIG_LID),
        step("sketch.create", name="NutOutline", plane="XY"),
        # Turned so that flats face the windows: more plastic between them.
        step(
            "sketch.polygon.circumscribed", center=[here, "0 mm"], diameter="nut_af", sides=6,
            angle=0,
        ),
        step("sketch.finish"),
        step(
            "solid.extrude", name="Nut", distance="nut_h", operation="cut", targets=[JIG_LID]
        ),
        *_slots(
            "LidWindow", ("window_end - lid_window_start", "window_w", "lid_t"),
            (f"{here} + lid_window_start", "-window_w/2", 0), here, JIG_LID, WINDOWS,
        ),
    ]


def _test_base_steps() -> list[dict]:
    here = "2*spacing"
    return [
        _cylinder("Rim", "base_d", "base_h", (here, 0, 0), TEST_BASE, "new"),
        _cylinder("Pocket", "pocket_d", "base_h - floor_t", (here, 0, "floor_t"), TEST_BASE),
        *_slots(
            "Mark", ("2*groove", "groove", "base_h"),
            (f"{here} + base_d/2 - groove", "-groove/2", 0), here, TEST_BASE, MARKS,
        ),
    ]


def design_script(cfg: BoardConfig) -> dict:
    """The three parts as a SolidCraft command script."""
    parameters = [
        step("parameters.add", name=name, expression=f"{value:.6g} mm")
        for name, value in part_parameters(cfg).items()
    ]
    steps = [*parameters, *_jig_base_steps(), *_jig_lid_steps(), *_test_base_steps()]
    return {"commands": steps}


def evaluate(cfg: BoardConfig) -> dict[str, dict]:
    """Build the parts in memory and measure them, by name."""
    report = json.loads(solidcraft("run", "-", script=design_script(cfg)))
    return {body["name"]: body for body in report["bodies"]}


def build(cfg: BoardConfig, folder: Path = FOLDER) -> list[Path]:
    """Write the design, and each part as STL (to print) and STEP."""
    folder.mkdir(parents=True, exist_ok=True)
    options = {"stl": STL_OPTIONS, "step": {}}
    files = {folder / f"{name}.{kind}": name for name in BODIES for kind in options}
    exports = [
        step("file.export", path=str(path), bodies=[name], **options[path.suffix[1:]])
        for path, name in files.items()
    ]
    design = folder / "loop-rig.sc"
    script = {"commands": [*design_script(cfg)["commands"], *exports]}
    solidcraft("run", "-", "--save", str(design), "--quiet", script=script)
    return [*files, design]


def _camera(cfg: BoardConfig) -> dict:
    """In front of the row of parts, far enough to frame it."""
    sizes = part_parameters(cfg)
    width_px, height_px = PICTURE_PX
    framed_mm = FRAMED_SPACINGS * sizes["spacing"] * height_px / width_px
    return {
        "target": [sizes["spacing"], 0.0, sizes["base_h"] / 2.0],
        "yaw": 0.0,
        "pitch": CAMERA_PITCH_RAD,
        "distance": framed_mm / (2.0 * math.tan(CAMERA_FOV_RAD / 2.0)),
        "fov": CAMERA_FOV_RAD,
    }


def draw(cfg: BoardConfig, design: Path, picture: Path = PICTURE) -> Path:
    """Picture of the three parts for the test plan."""
    width_px, height_px = PICTURE_PX
    solidcraft(
        "snapshot", "--in", str(design), "--out", str(picture),
        "--width", str(width_px), "--height", str(height_px),
        "--camera", json.dumps(_camera(cfg)), "--no-grid", "--no-axes",
    )
    return picture


def main() -> int:
    cfg, _ = load()
    try:
        files = build(cfg)
        files.append(draw(cfg, files[-1]))
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 1
    for path in files:
        print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
