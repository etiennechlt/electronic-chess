"""SolidCraft without its window: the steps of a script, and what runs it.

A drawing function returns steps, plain data, so that scripts are put
together and tested without the program. Lengths are in mm.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from collections.abc import Iterable, Sequence

import numpy as np

CLI = "solidcraft-cli"
TIMEOUT_S = 120
_SHORTEST_MM = 1e-6
_STRAIGHT_RAD = 1e-4

# Matte: bare metal looks black where there is nothing around to reflect.
_LOOK = {"metallic": 0.0, "roughness": 0.45, "dielectric_ior": 1.5}

Step = dict[str, object]
Spot = Sequence[float]


def step(command: str, **params: object) -> Step:
    """One command of a SolidCraft script."""
    return {"command": command, "params": params}


def _outcome(name: str, joins: str | None, cuts: str | None) -> dict[str, object]:
    """What a new shape becomes: a body of its own, or part of another."""
    if joins:
        return {"name": name, "operation": "join", "targets": [joins]}
    if cuts:
        return {"name": name, "operation": "cut", "targets": [cuts]}
    return {"name": name, "operation": "new", "body_name": name}


def block(
    name: str, size: Spot, corner: Spot, *, joins: str | None = None, cuts: str | None = None
) -> Step:
    """A box, from its lowest corner."""
    length, width, height = size
    return step(
        "solid.box", length=length, width=width, height=height, corner=list(corner),
        **_outcome(name, joins, cuts),
    )


def rod(
    name: str, diameter: float, height: float, base: Spot, axis: Spot = (0, 0, 1), *,
    joins: str | None = None, cuts: str | None = None,
) -> Step:
    """A cylinder, from the middle of one end."""
    return step(
        "solid.cylinder", diameter=diameter, height=height, base=list(base), axis=list(axis),
        **_outcome(name, joins, cuts),
    )


def bent_wire(
    name: str, corners: Sequence[Spot], bend: float, diameter: float, *, joins: str | None = None
) -> list[Step]:
    """A round wire in straight lines, its corners rounded to a radius of
    `bend` or to what the shortest line next to them allows. SolidCraft
    builds and compares these many times faster than smooth curves."""
    curves, start = [], list(corners[0])
    for before, corner, after in zip(corners, corners[1:], corners[2:], strict=False):
        arc = _arc(before, corner, after, bend)
        if arc is None:
            continue
        if math.dist(start, arc[0]) > _SHORTEST_MM:  # two bends may meet
            curves.append(step("sketch.line3d", points=[start, arc[0]]))
        curves.append(step("sketch.arc3d", start=arc[0], through=arc[1], end=arc[2]))
        start = arc[2]
    curves.append(step("sketch.line3d", points=[start, list(corners[-1])]))
    path = f"{name} path"
    return [
        step("sketch.create3d", name=path),
        *curves,
        step("sketch.finish"),
        # the curves of a new sketch are called w1, w2 and so on
        step(
            "solid.pipe", path_sketch=path, path=[f"w{i + 1}" for i in range(len(curves))],
            diameter=diameter, **_outcome(name, joins, None),
        ),
    ]


def _arc(before: Spot, corner: Spot, after: Spot, bend: float) -> list[list[float]] | None:
    """Start, middle and end of the round that replaces a corner, None on a
    straight line."""
    lengths = math.dist(before, corner), math.dist(corner, after)
    ways = [
        [(b - a) / length for a, b in zip(corner, other, strict=True)]
        for other, length in zip((before, after), lengths, strict=True)
    ]
    half_angle = math.acos(max(-1.0, min(1.0, float(np.dot(*ways))))) / 2.0
    if math.pi - 2.0 * half_angle < _STRAIGHT_RAD:
        return None
    away = min(bend / math.tan(half_angle), min(lengths) / 2.0)
    radius = away * math.tan(half_angle)
    inward = [(a + b) / (2.0 * math.cos(half_angle)) for a, b in zip(*ways, strict=True)]
    deep = radius / math.sin(half_angle) - radius
    return [
        [c + away * w for c, w in zip(corner, ways[0], strict=True)],
        [c + deep * w for c, w in zip(corner, inward, strict=True)],
        [c + away * w for c, w in zip(corner, ways[1], strict=True)],
    ]


def printed(
    name: str, texts: Sequence[tuple[str, float, float]], height: float, z: float, thickness: float
) -> list[Step]:
    """Letters lying flat at `z`, all in one body. SolidCraft makes one body
    of every stroke that stands alone, called `name`, `name (2)` and so on."""
    plane = {"origin": [0, 0, z], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]}
    strokes = sum(2 if letter in "ij" else 1 for text, *_ in texts for letter in text)
    others = [f"{name} ({i})" for i in range(2, strokes + 1)]
    return [
        step("sketch.create", name=f"{name} letters", plane=plane),
        *(step("sketch.text", text=text, at=[x, y], height=height) for text, x, y in texts),
        step("sketch.finish"),
        step("solid.extrude", distance=thickness, **_outcome(name, None, None)),
        step("solid.combine", name=f"{name} fused", target=name, tools=others, operation="join"),
    ]


def paint(color: str, *bodies: str) -> Step:
    return step("appearance.assign", bodies=list(bodies), color=color, opacity=1, pbr=_LOOK)


def group(name: str, steps: Iterable[Step]) -> list[Step]:
    """The bodies made by `steps`, under one name that hides or shows them all."""
    return [
        step("component.create", name=name), *steps, step("component.activate", component=0)
    ]


def solidcraft(*arguments: str, script: dict | None = None) -> str:
    """What SolidCraft answers; RuntimeError with its own words if it refuses."""
    if shutil.which(CLI) is None:
        raise RuntimeError(f"{CLI} not found: install SolidCraft to build the loop test in 3D")
    try:
        done = subprocess.run(
            [CLI, *arguments],
            input=None if script is None else json.dumps(script),
            capture_output=True, text=True, timeout=TIMEOUT_S, check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"no answer from SolidCraft in {TIMEOUT_S} s") from error
    if done.returncode != 0:
        raise RuntimeError(f"SolidCraft failed: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout
