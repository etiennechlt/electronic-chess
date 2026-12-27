"""The Nucleo of the loop test and its USB cable, in 3D.

Places are those of ST's manual UM2505 rev 7, figures 4 and 6: distance from
the left edge then from the lower edge, the USB socket on top. On the table
the board is turned so that this socket is on the right.
"""

from __future__ import annotations

from collections.abc import Sequence

from loop_rig_layout import (
    NUCLEO_AT,
    NUCLEO_LIFT_MM,
    NUCLEO_MM,
    SOCKET_MM,
    SOCKET_PITCH_MM,
    SOCKETS,
    Point,
)
from solidcraft_cli import Step, bent_wire, block, paint, printed, rod, step

FACE_MM = NUCLEO_LIFT_MM + NUCLEO_MM[2]
NAME = "NUCLEO-G431RB"

_WHITE, _BLACK, _SILVER, _BRASS = "#f4f4f1", "#232326", "#b9bdc1", "#c9a63c"
_BLUE, _PRINT = "#2d7fd3", "#1f3f8f"
_PIN_MM = 0.64
_HEADERS = (4.52, 65.48)  # two rows of pins on each long side
_HEADER_PINS = 19
_HEADER_MIDDLE = 27.9
_COLLAR_MM = 2.5
_PINS_ABOVE_MM = 6.0
_TAB_MM = (18.5, 2.0)  # what the lower corners lack
_CHIPS = {"microcontroller": (32.3, 24.1), "probe": (29.4, 68.4)}
_BUTTONS = {"blue button": ((26.5, 53.4), _BLUE), "black button": ((43.1, 53.4), _BLACK)}
_CONNECTORS = {"JP5": (57.6, 64.6, 5.1, 10.2), "CN4": (10.3, 66.0, 5.2, 12.8)}
_USB_MM = (8.0, 5.6, 2.7)
_USB_OUT_MM = 0.6
_PLUG_MM = (22.0, 10.6, 7.0)
_CABLE_MM = 3.8


def _part(
    name: str, place: Sequence[float], size: Sequence[float], floor: float = FACE_MM, **more: str
) -> Step:
    """A box centred on a place of the manual, turned with the board."""
    (across, up), (wide, high, tall) = place, size
    x, y = NUCLEO_AT[0] + up, NUCLEO_AT[1] + NUCLEO_MM[1] - across
    return block(name, (high, wide, tall), (x - high / 2.0, y - wide / 2.0, floor), **more)


def _pins() -> list[Step]:
    """The pins that cross the board: it stands on their lower ends."""
    body, side = "nucleo pins", (_PIN_MM, _PIN_MM)
    first = _HEADER_MIDDLE - (_HEADER_PINS - 1) / 2.0 * SOCKET_PITCH_MM
    steps = [_part(body, (4.5, 76.0), (*side, _PINS_ABOVE_MM))]  # ground pin of a corner
    for middle in _HEADERS:
        place = middle + SOCKET_PITCH_MM / 2.0, first
        for level, floor, tall in (
            ("below", 0.0, NUCLEO_LIFT_MM), ("above", FACE_MM + _COLLAR_MM, _PINS_ABOVE_MM),
        ):
            name = f"pins {level} at {middle:g}"
            steps += [
                _part(name, place, (*side, tall), floor, joins=body),
                step(
                    "solid.pattern.rectangular", name=f"all {name}", features=[name],
                    dir1=[1, 0, 0], count1=_HEADER_PINS, spacing1=SOCKET_PITCH_MM,
                    dir2=[0, 1, 0], count2=2, spacing2=SOCKET_PITCH_MM,
                ),
            ]
    return [*steps, paint(_BRASS, body)]


def _black_plastic() -> list[Step]:
    """Collars of the pins, sockets, chips and connectors."""
    long = _HEADER_PINS * SOCKET_PITCH_MM
    collar = (2.0 * SOCKET_PITCH_MM, long, _COLLAR_MM)
    body = "nucleo plastic"
    steps = [_part(body, (_HEADERS[0], _HEADER_MIDDLE), collar)]
    steps.append(_part("collar", (_HEADERS[1], _HEADER_MIDDLE), collar, joins=body))
    for name, (across, first, pins) in SOCKETS.items():
        middle = first + (len(pins) - 1) / 2.0 * SOCKET_PITCH_MM
        size = (SOCKET_PITCH_MM, len(pins) * SOCKET_PITCH_MM - 0.2, SOCKET_MM)
        steps.append(_part(name, (across, middle), size, joins=body))
    for name, place in _CHIPS.items():
        steps.append(_part(name, place, (10.0, 10.0, 1.4), joins=body))
    for name, (across, up, wide, high) in _CONNECTORS.items():
        steps.append(_part(name, (across, up), (wide, high, SOCKET_MM - 2.0), joins=body))
    return [*steps, paint(_BLACK, body)]


def _buttons() -> list[Step]:
    steps = []
    for name, ((across, up), color) in _BUTTONS.items():
        base, x, y = f"nucleo {name} base", NUCLEO_AT[0] + up, NUCLEO_AT[1] + NUCLEO_MM[1] - across
        cap = f"nucleo {name}"
        steps += [
            _part(base, (across, up), (6.0, 6.0, 2.0)),
            rod(cap, 3.6, 1.6, (x, y, FACE_MM + 2.0)),
            paint(_SILVER, base), paint(color, cap),
        ]
    return steps


def nucleo_steps() -> list[Step]:
    board, usb = "nucleo", "nucleo usb"
    cut, deep = _TAB_MM
    x, y = NUCLEO_AT
    size = (deep, cut, NUCLEO_MM[2])
    name = "nucleo name"
    return [
        block(board, NUCLEO_MM, (x, y, NUCLEO_LIFT_MM)),
        block("near corner", size, (x, y, NUCLEO_LIFT_MM), cuts=board),
        block("far corner", size, (x, y + NUCLEO_MM[1] - cut, NUCLEO_LIFT_MM), cuts=board),
        paint(_WHITE, board),
        *_pins(),
        *_black_plastic(),
        *_buttons(),
        _part(usb, (35.0, NUCLEO_MM[0] + _USB_OUT_MM - _USB_MM[1] / 2.0), _USB_MM),
        paint(_SILVER, usb),
        *printed(name, [(NAME, x + 5.0, y + 48.5)], 3.0, FACE_MM, 0.05),
        paint(_PRINT, name),
    ]


def usb_cable_steps(end: Point) -> list[Step]:
    """From the socket of the board to `end`, on the way to the computer."""
    plug, cable = "usb plug", "usb cable"
    x = NUCLEO_AT[0] + NUCLEO_MM[0] + _USB_OUT_MM + 0.8
    y, z = NUCLEO_AT[1] + NUCLEO_MM[1] - 35.0, FACE_MM + _USB_MM[2] / 2.0
    corner = (x, y - _PLUG_MM[1] / 2.0, z - _PLUG_MM[2] / 2.0)
    start = x + _PLUG_MM[0]
    lying = _CABLE_MM / 2.0 + 0.05
    corners = [
        (start, y, z), (start + 12.0, y, z), (start + 30.0, y - 6.0, lying),
        (end[0] - 20.0, end[1], lying), (end[0], end[1], lying),
    ]
    return [
        block(plug, _PLUG_MM, corner),
        *bent_wire(cable, corners, 12.0, _CABLE_MM),
        paint(_BLACK, plug, cable),
    ]
