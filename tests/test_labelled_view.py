"""Pictures drawn by SolidCraft with labels written over them. A label is
only worth something at the place where the camera shows what it names."""

import math
import shutil
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from matplotlib.image import imread, imsave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mechanical"))

from labelled_view import (  # noqa: E402
    Camera,
    Label,
    View,
    annotate,
    label_boxes,
    label_lines,
    made_from,
    photograph,
)
from solidcraft_cli import block, paint, solidcraft  # noqa: E402

needs_solidcraft = pytest.mark.skipif(
    shutil.which("solidcraft-cli") is None, reason="SolidCraft not installed"
)

SIZE = (320, 220)
PLAIN_GREY = 120
JPEG_TRACE = 4  # levels, in the squares that a line touches
FROM_ABOVE = Camera(target=(5.0, 10.0, 8.0), yaw=0.0, pitch=1.57, distance=2500.0, fov=0.06)
FROM_THE_SIDE = Camera(target=(5.0, 10.0, 8.0), yaw=0.35, pitch=0.8, distance=900.0, fov=0.2)


@pytest.fixture
def view():
    label = Label("Carton", ((5.0, 10.0, 8.0),), (60.0, -50.0), color="#ff0000")
    return View("plain", SIZE, FROM_THE_SIDE, (label,), {"commands": []})


@pytest.fixture
def photo(tmp_path):
    path = tmp_path / "photo.png"
    imsave(path, np.full((SIZE[1], SIZE[0], 3), PLAIN_GREY, dtype=np.uint8))
    return path


@pytest.fixture(scope="module")
def three_cubes(tmp_path_factory):
    """A red, a green and a blue cube, far apart and at three heights."""
    spots = ((0.0, 0.0, 0.0), (60.0, 20.0, 30.0), (-50.0, 35.0, 10.0))
    design = tmp_path_factory.mktemp("cubes") / "cubes.sc"
    steps = []
    for name, color, spot in zip("rgb", ("#ff0000", "#00c000", "#0000ff"), spots, strict=True):
        steps += [block(name, (4, 4, 4), [at - 2.0 for at in spot]), paint(color, name)]
    solidcraft("run", "-", "--save", str(design), script={"commands": steps})
    return design, spots


@needs_solidcraft
@pytest.mark.parametrize("camera", [FROM_ABOVE, FROM_THE_SIDE], ids=["above", "side"])
def test_a_spot_is_found_where_solidcraft_draws_it(three_cubes, camera, tmp_path):
    design, spots = three_cubes
    drawn = photograph(design, View("cubes", SIZE, camera, (), {}), tmp_path / "cubes.png")
    seen = imread(drawn)[..., :3]
    assert seen.shape == (SIZE[1], SIZE[0], 3)
    for channel, spot in enumerate(spots):
        others = np.delete(seen, channel, axis=2).max(axis=2)
        rows, columns = np.nonzero(seen[..., channel] > others + 0.25)
        middle = columns.mean() + 0.5, rows.mean() + 0.5
        assert math.dist(middle, camera.pixel(spot, SIZE)) < 1.0, spot


def test_a_label_is_written_at_its_distance_from_what_it_names(view, photo, tmp_path):
    (spot,), (right, down) = view.labels[0].spots, view.labels[0].offset
    x, y = view.camera.pixel(spot, SIZE)
    ((left, top, far, bottom),) = label_boxes(view)
    assert ((left + far) / 2.0, (top + bottom) / 2.0) == pytest.approx((x + right, y + down), abs=1)
    seen = imread(annotate(photo, view, tmp_path / "labelled.jpg")).astype(float)
    inside = seen[round(top) + 3 : round(bottom) - 3, round(left) + 3 : round(far) - 3]
    red = (inside[..., 0] > 200) & (inside[..., 1] < 60)
    assert 0.4 < red.mean() < 0.95, "a red box with its text in it"
    assert abs(seen[round(y), round(x)].mean() - PLAIN_GREY) > 40, "a dot on what it names"


def test_a_picture_keeps_its_size_and_what_no_label_covers(view, photo, tmp_path):
    seen = imread(annotate(photo, view, tmp_path / "labelled.jpg"))
    assert seen.shape == (SIZE[1], SIZE[0], 3)
    x, y = view.camera.pixel(view.labels[0].spots[0], SIZE)
    assert np.abs(seen[round(y) + 20 :].astype(int) - PLAIN_GREY).max() <= JPEG_TRACE
    assert np.abs(seen[:, : round(x) - 20].astype(int) - PLAIN_GREY).max() <= JPEG_TRACE


def test_a_bare_label_is_letters_alone_in_the_colour_asked_for(view, photo, tmp_path):
    spot = view.labels[0].spots[0]
    yellow = Label("15", (spot,), (60.0, -50.0), color="#ffee00", bare=True)
    seen = imread(annotate(photo, replace(view, labels=(yellow,)), tmp_path / "bare.jpg"))
    x, y = view.camera.pixel(spot, SIZE)
    near = seen[round(y) - 65 : round(y) - 35, round(x) + 40 : round(x) + 80]
    letters = (near[..., 0] > 200) & (near[..., 1] > 180) & (near[..., 2] < 90)
    assert letters.sum() > 20
    assert np.abs(seen[round(y) - 5 : round(y) + 5].astype(int) - PLAIN_GREY).max() <= JPEG_TRACE


def test_the_line_and_the_dot_of_a_label_can_be_left_out(view, photo, tmp_path):
    beside = replace(view, labels=(replace(view.labels[0], pointed=False),))
    seen = imread(annotate(photo, beside, tmp_path / "beside.jpg"))
    x, y = view.camera.pixel(view.labels[0].spots[0], SIZE)
    around = seen[round(y) - 8 : round(y) + 8, round(x) - 8 : round(x) + 8].astype(int)
    assert np.abs(around - PLAIN_GREY).max() <= JPEG_TRACE
    assert label_boxes(beside) == label_boxes(view)


def test_the_lines_of_a_label_are_known(view):
    (spot,), (right, down) = view.labels[0].spots, view.labels[0].offset
    x, y = view.camera.pixel(spot, SIZE)
    line = pytest.approx((x + right, y + down)), pytest.approx((x, y))
    assert label_lines(view) == [[line]]
    for changes in ({"pointed": False}, {"bare": True}):
        assert label_lines(replace(view, labels=(replace(view.labels[0], **changes),))) == [[]]


def test_a_guide_is_a_dashed_line_from_one_spot_to_the_other(view, photo, tmp_path):
    ends = (5.0, 10.0, 8.0), (5.0, 10.0, 88.0)
    guided = replace(view, labels=(), guides=(ends,))
    seen = imread(annotate(photo, guided, tmp_path / "guided.jpg")).astype(int)
    (x, low), (_, high) = (view.camera.pixel(end, SIZE) for end in ends)
    column = seen[round(high) : round(low), round(x) - 1 : round(x) + 2]
    marked = np.abs(column - PLAIN_GREY).max(axis=(1, 2)) > 30
    assert 0.3 < marked.mean() < 0.9
    assert np.abs(seen[:, : round(x) - 6] - PLAIN_GREY).max() <= JPEG_TRACE


def test_a_picture_carries_the_mark_of_what_it_was_made_from(view, photo, tmp_path):
    picture = annotate(photo, view, tmp_path / "labelled.jpg")
    assert made_from(view).encode() in picture.read_bytes()


def test_the_mark_changes_with_anything_that_changes_the_picture(view):
    other_label = replace(view.labels[0], text="Bois")
    others = [
        replace(view, size=(321, 220)),
        replace(view, camera=FROM_ABOVE),
        replace(view, labels=(other_label,)),
        replace(view, guides=(((0.0, 0.0, 0.0), (0.0, 0.0, 9.0)),)),
        replace(view, script={"commands": [block("cube", (1, 1, 1), (0, 0, 0))]}),
    ]
    assert len({made_from(each) for each in (view, *others)}) == len(others) + 1


def test_the_mark_ignores_the_last_digits_of_a_length(view):
    # sines and square roots differ there from one processor to the next
    def at(x):
        return replace(view, script={"commands": [block("cube", (1, 1, 1), (x, 0.0, 0.0))]})

    assert made_from(at(0.1 + 0.2)) == made_from(at(0.3))
    assert made_from(at(-1e-17)) == made_from(at(0.0))
    assert made_from(at(0.31)) != made_from(at(0.3))
