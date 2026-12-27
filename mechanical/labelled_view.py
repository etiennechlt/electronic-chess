"""Pictures ray traced by SolidCraft, with labels written over them.

A label names spots of the scene, in mm. It is written at a distance from
the first one, at the pixel where the camera shows it, so it stays with its
part when the scene changes. Every picture carries a mark of what it was
made from: a test can tell an old one without drawing it again.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from matplotlib.colors import to_rgb
from matplotlib.figure import Figure
from matplotlib.image import imread
from matplotlib.patheffects import withStroke
from matplotlib.text import Text
from solidcraft_cli import Step, solidcraft, step

Point = tuple[float, float, float]
Pixels = tuple[float, float]
Box = tuple[float, float, float, float]  # left, top, right, bottom

PAPER, INK = "#ffffff", "#1d2329"
FONT_PX, BARE_FONT_PX = 23, 17
LEADER_PX, DOT_PX, DOT_EDGE_PX = 2.2, 9, 1.5
HALO_PX = 2.5  # white edge of what is drawn straight on the picture
_PADDING_PX, _GUIDE_PX = 7, 1.4
_DARK = 0.6  # a box darker than this has white letters
_DPI = 64  # a power of two: sizes in pixels stay whole
_JPEG = {"quality": 90, "subsampling": 0, "optimize": True, "progressive": True}
_MARK_DIGITS = 4  # tenths of a micron

_SETUP = "photo"
_SKY = {"id": "HDR-013", "intensity": 0.6}
_SUN = {
    "kind": "directional", "azimuth_deg": 140, "elevation_deg": 50, "softness": 0.25,
    "intensity_ev": 0.6,
}
_QUALITY = {"samples": 9, "max_depth": 4, "denoise": True, "tone_map": "aces_fitted"}


@dataclass(frozen=True)
class Camera:
    """SolidCraft's camera: it looks at `target`, angles in radians."""

    target: Point
    yaw: float
    pitch: float
    distance: float
    fov: float

    def pixel(self, spot: Point, size: tuple[int, int]) -> Pixels:
        """Where a picture of `size` shows a spot, from its upper left corner."""
        width, height = size
        turn, tilt = (math.cos(self.yaw), math.sin(self.yaw)), (
            math.cos(self.pitch), math.sin(self.pitch),
        )
        right = turn[0], -turn[1], 0.0
        back = -turn[1] * tilt[0], -turn[0] * tilt[0], tilt[1]
        up = turn[1] * tilt[1], turn[0] * tilt[1], tilt[0]
        away = [a - b for a, b in zip(spot, self.target, strict=True)]
        depth = self.distance - float(np.dot(away, back))
        scale = height / 2.0 / math.tan(self.fov / 2.0) / depth
        across, above = float(np.dot(away, right)), float(np.dot(away, up))
        return width / 2.0 + scale * across, height / 2.0 - scale * above


@dataclass(frozen=True)
class Label:
    """A text and what it names, a line and a dot on each spot unless it is
    not `pointed`. A bare one has neither box nor line, and `color` is that
    of its letters: a mark beside a thing."""

    text: str
    spots: tuple[Point, ...]
    offset: Pixels = (0.0, 0.0)  # from the first spot to the middle of the text
    color: str = PAPER
    bare: bool = False
    pointed: bool = True


@dataclass(frozen=True)
class View:
    name: str
    size: tuple[int, int]
    camera: Camera
    labels: tuple[Label, ...]
    script: dict  # draws the scene in SolidCraft
    guides: tuple[tuple[Point, Point], ...] = ()  # dashed, to show what goes under what


# ---- the picture -------------------------------------------------------------


def _photo_steps(view: View) -> list[Step]:
    width, height = view.size
    settings = {
        "mode": "final", "width": width, "height": height, "camera": asdict(view.camera),
        "job": {"method": "gpu_path", "options": _QUALITY},
    }
    return [
        step("render.library.environment.apply", name=_SETUP, set=settings, **_SKY),
        step("render.lights.add", name=_SETUP, set=_SUN),
    ]


def photograph(design: Path, view: View, photo: Path) -> Path:
    """The scene as the camera of `view` sees it, without its labels."""
    staged = photo.with_name(f"{photo.stem}-staged.sc")
    script = {"commands": _photo_steps(view)}
    solidcraft("run", "-", "--in", str(design), "--save", str(staged), "--quiet", script=script)
    solidcraft("render", str(staged), "--setup", _SETUP, "--out", str(photo), "--overwrite")
    return photo


# ---- the labels --------------------------------------------------------------


def _points(pixels: float) -> float:
    return pixels * 72.0 / _DPI


def _ink_on(color: str) -> str:
    red, green, blue = to_rgb(color)
    return INK if 0.299 * red + 0.587 * green + 0.114 * blue > _DARK else PAPER


def _middle(view: View, label: Label) -> Pixels:
    """Where the text is centred."""
    across, down = view.camera.pixel(label.spots[0], view.size)
    return across + label.offset[0], down + label.offset[1]


def _lines(view: View, label: Label) -> list[tuple[Pixels, Pixels]]:
    if label.bare or not label.pointed:
        return []
    start = _middle(view, label)
    return [(start, view.camera.pixel(spot, view.size)) for spot in label.spots]


def _write(axes, view: View, label: Label) -> Text:
    x, y = _middle(view, label)
    placed = {"ha": "center", "va": "center", "linespacing": 1.15}
    if label.bare:
        halo = [withStroke(linewidth=_points(HALO_PX), foreground=_ink_on(label.color))]
        return axes.text(x, y, label.text, color=label.color, fontsize=_points(BARE_FONT_PX),
                         path_effects=halo, zorder=2, **placed)
    halo = [withStroke(linewidth=_points(LEADER_PX + HALO_PX), foreground=PAPER)]
    for _, (across, down) in _lines(view, label):
        axes.plot([x, across], [y, down], color=INK, linewidth=_points(LEADER_PX),
                  path_effects=halo, zorder=1)
        axes.plot([across], [down], "o", color=INK, markersize=_points(DOT_PX),
                  markeredgecolor=PAPER, markeredgewidth=_points(DOT_EDGE_PX), zorder=2)
    font = _points(FONT_PX)
    box = {"boxstyle": f"round,pad={_PADDING_PX / FONT_PX},rounding_size=0.25",
           "facecolor": label.color, "edgecolor": INK, "linewidth": _points(1.2)}
    return axes.text(x, y, label.text, color=_ink_on(label.color), fontsize=font, bbox=box,
                     zorder=3, **placed)


def _overlay(view: View) -> tuple[Figure, list[Text]]:
    width, height = view.size
    figure = Figure(figsize=(width / _DPI, height / _DPI), dpi=_DPI)
    axes = figure.add_axes((0, 0, 1, 1), xlim=(0, width), ylim=(height, 0))
    axes.set_axis_off()
    for guide in view.guides:
        across, down = zip(*(view.camera.pixel(end, view.size) for end in guide), strict=True)
        axes.plot(across, down, color=INK, linewidth=_points(_GUIDE_PX), linestyle=(0, (5, 4)),
                  zorder=0)
    return figure, [_write(axes, view, label) for label in view.labels]


def label_boxes(view: View) -> list[Box]:
    """The part of the picture that each label covers."""
    figure, texts = _overlay(view)
    figure.draw_without_rendering()
    frames = [(text.get_bbox_patch() or text).get_window_extent() for text in texts]
    height = view.size[1]
    return [(frame.x0, height - frame.y1, frame.x1, height - frame.y0) for frame in frames]


def label_lines(view: View) -> list[list[tuple[Pixels, Pixels]]]:
    """The lines of each label, from the middle of its text to its dots."""
    return [_lines(view, label) for label in view.labels]


def annotate(photo: Path, view: View, picture: Path) -> Path:
    """`photo` with the labels of `view`, as a JPEG that carries its mark."""
    figure, _ = _overlay(view)
    figure.figimage(imread(photo)[..., :3], origin="upper", zorder=-1)
    figure.savefig(picture, format="jpg", pil_kwargs=_JPEG | {"comment": made_from(view)})
    return picture


# ---- the mark ----------------------------------------------------------------


def _rounded(value: object) -> object:
    """Without the last digits, which change from one processor to the next."""
    if isinstance(value, float):
        return round(value, _MARK_DIGITS) + 0.0  # no minus zero
    if isinstance(value, dict):
        return {key: _rounded(item) for key, item in value.items()}
    if isinstance(value, Iterable) and not isinstance(value, str):
        return [_rounded(item) for item in value]
    return value


def made_from(view: View) -> str:
    """Mark of all that a picture depends on: scene, camera, light and labels."""
    labels = [asdict(label) for label in view.labels]
    recipe = [view.script, _photo_steps(view), labels, view.guides]
    digest = hashlib.sha256(json.dumps(_rounded(recipe), sort_keys=True).encode())
    return f"made from {digest.hexdigest()[:16]}"
