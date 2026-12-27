"""Wiring diagram of the loop test rig, drawn for KiCad from the yaml.

    .venv/bin/python tools/loopwiring.py

Pins and values come from cross_loops.rig in config/board.yaml, for the
breadboard of measurements/essai-boucles.md: there is no board to make.
The drawing is checked against the circuit before anything is written.
Output: hardware/loop-rig/loop-rig.kicad_sch and, when kicad-cli is
installed, docs/images/loop-rig.svg.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from analoggen.circuit import GND, Circuit, Component, Part
from analoggen.sheets import GRID, Placed, Schematic, Sheet
from analoggen.symlib import load_symbol

from chessboard_calc.config import BoardConfig, load_config
from chessboard_calc.config_loops import LoopRigCfg

ROOT = Path(__file__).resolve().parents[1]
NAME = "loop-rig"
SCHEMATIC = ROOT / "hardware" / NAME / f"{NAME}.kicad_sch"
PICTURE = ROOT / "docs" / "images" / f"{NAME}.svg"

NUCLEO = Part("MCU_Module", "Arduino_UNO_R3", "Module:Arduino_UNO_R3")  # its Arduino headers
DRIVER = Part("Driver_FET", "TC4427xOA", "Package_DIP:DIP-8_W7.62mm")
R = Part("Device", "R", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal")
C = Part("Device", "C", "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm")
C_BULK = Part("Device", "C_Polarized", "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm")
LOOP = Part("Device", "L", "")  # wound by hand on the cardboard

SUPPLIES = {"+5V": "5V", "3V3": "3V3", "GND": GND}  # pin of the headers: net
ROWS = ("ROW1", "ROW2", "ROW3")
COLUMNS = ("COLUMN_A", "COLUMN_B", "COLUMN_C")
MARGIN_MM = 16.0  # around the drawing in the picture, room for the labels


# ---- circuit ---------------------------------------------------------------


def _ohms(value: float) -> str:
    return f"{value / 1e3:g}k" if value >= 1e3 else f"{value:g}R"


def _add_nucleo(circuit: Circuit, rig: LoopRigCfg) -> None:
    nets = {**SUPPLIES, **dict(zip(rig.row_pins, ROWS, strict=True))}
    nets.update(zip(rig.column_pins, COLUMNS, strict=True))
    pins = {}
    for pin in load_symbol(NUCLEO.lib, NUCLEO.symbol).pins:
        names = set(pin.name.split("/")) & set(nets)
        if names:
            pins[pin.number] = nets[names.pop()]
    symbol = load_symbol(NUCLEO.lib, NUCLEO.symbol)
    unused = tuple(pin.number for pin in symbol.pins if pin.number not in pins)
    circuit.add("J1", NUCLEO, "NUCLEO-G431RB", pins, nc=unused)


def _add_rows(circuit: Circuit, rig: LoopRigCfg, turns: int) -> None:
    supply, wiring = {"3": GND, "6": "5V"}, rig.wiring
    first = {**supply, "2": ROWS[0], "4": ROWS[1], "7": "DRIVE1", "5": "DRIVE2"}
    second = {**supply, "2": ROWS[2], "4": GND, "7": "DRIVE3"}
    circuit.add("U1", DRIVER, rig.driver.part, first, nc=("1", "8"))
    circuit.add("U2", DRIVER, rig.driver.part, second, nc=("1", "8", "5"))
    series = f"{_ohms(rig.driver.r_series_ohm)} {wiring.series_w:g}W"
    for i, row in enumerate(ROWS, start=1):
        circuit.add(f"R{i}", R, series, {"1": f"DRIVE{i}", "2": f"LOOP{i}"})
        circuit.add(f"L{i}", LOOP, f"row {i}, {turns} turns", {"1": f"LOOP{i}", "2": GND})
        circuit.add(f"R{i + 3}", R, _ohms(wiring.pulldown_ohm), {"1": row, "2": GND})
    for ref in ("C1", "C2"):
        circuit.add(ref, C, f"{wiring.decoupling_nF:g}nF", {"1": "5V", "2": GND})
    circuit.add("C3", C_BULK, f"{wiring.bulk_uF:g}uF", {"1": "5V", "2": GND})


def _add_columns(circuit: Circuit, rig: LoopRigCfg, turns: int) -> None:
    upper, lower = rig.wiring.rest_divider_ohm
    circuit.add("R7", R, _ohms(upper), {"1": "3V3", "2": "REST"})
    circuit.add("R8", R, _ohms(lower), {"1": "REST", "2": GND})
    circuit.add("C4", C, f"{rig.wiring.decoupling_nF:g}nF", {"1": "REST", "2": GND})
    circuit.add("C5", C_BULK, f"{rig.wiring.bulk_uF:g}uF", {"1": "REST", "2": GND})
    for i, column in enumerate(COLUMNS):
        name, heard = f"column {'abc'[i]}, {turns} turns", f"LOOP_{'ABC'[i]}"
        circuit.add(f"L{i + 4}", LOOP, name, {"1": heard, "2": "REST"})
        circuit.add(f"R{i + 9}", R, _ohms(rig.input.r_ohm), {"1": heard, "2": column})
        circuit.add(f"C{i + 6}", C, f"{rig.input.c_nF:g}nF", {"1": column, "2": GND})


def rig_circuit(cfg: BoardConfig) -> Circuit:
    circuit, rig, turns = Circuit(), cfg.cross_loops.rig, cfg.cross_loops.loop.turns
    _add_nucleo(circuit, rig)
    _add_rows(circuit, rig, turns)
    _add_columns(circuit, rig, turns)
    return circuit


# ---- drawing ---------------------------------------------------------------


class _Pen:
    """Places the parts of a circuit on a sheet, in steps of its grid."""

    def __init__(self, circuit: Circuit, sheet: Sheet) -> None:
        self._parts = {part.ref: part for part in circuit.components}
        self.sheet = sheet

    def put(self, ref: str, x: int, y: int, rot: int = 0) -> Placed:
        return self.sheet.place(self._parts[ref], x * GRID, y * GRID, rot)

    def ground(self, part: Placed, number: str) -> None:
        """Ground label beside the lower end of a part, never over it."""
        self.sheet.label(GND, *self.sheet.stub(part, number), "r")

    def upright(self, ref: str, x: int, y: int) -> None:
        """A part standing between the label of its net and ground."""
        part = self.put(ref, x, y)
        self.sheet.pin_label(part, "1")
        self.ground(part, "2")

    def sideways(self, part: Placed, numbers: Sequence[str]) -> None:
        """Ground label of a row of pins under a chip, clear of its name."""
        first, last = part.pin_pos(numbers[0]), part.pin_pos(numbers[-1])
        end = (round(last[0] + 4 * GRID, 4), last[1])
        self.sheet.wire(first, end)
        self.sheet.label(GND, *end, "r")

    def link(self, a: Placed, a_pin: str, b: Placed, b_pin: str) -> None:
        """Wire between two pins, with the name of its net."""
        start = a.pin_pos(a_pin)
        self.sheet.wire(start, b.pin_pos(b_pin))
        self.sheet.label(a.comp.pins[a_pin], *start, "r", kind="local")


def _declare_ground_supplied(sheet: Sheet, x: int, y: int) -> None:
    """Tells the electrical check of KiCad that ground comes from outside,
    here from the USB cable of the Nucleo. Not a part to buy."""
    flag = Part("power", "PWR_FLAG", "")
    symbol = load_symbol(flag.lib, flag.symbol)
    component = Component("#FLG1", flag, "PWR_FLAG", {"1": GND}, sym=symbol)
    mark = sheet.place(component, x * GRID, y * GRID)
    sheet.label(GND, *mark.pin_pos("1"), "l")


def _draw_nucleo(pen: _Pen) -> None:
    pen.sheet.text("Nucleo, Arduino headers", 14 * GRID, 12 * GRID)
    board = pen.put("J1", 34, 44)
    grounds = [number for number, net in board.comp.pins.items() if net == GND]
    for number in board.comp.pins:
        if number not in grounds:
            pen.sheet.pin_label(board, number)
    pen.sideways(board, sorted(grounds, key=board.pin_pos))
    for number in board.comp.nc:
        pen.sheet.pin_nc(board, number)
    _declare_ground_supplied(pen.sheet, 58, 72)


def _draw_driver(pen: _Pen, ref: str, y: int, channels: Mapping[str, tuple[int, int]]) -> None:
    """A driver and, for each of its outputs, a resistor then a row loop."""
    driver = pen.put(ref, 92, y)
    for number in ("2", "4", "6"):
        pen.sheet.pin_label(driver, number)
    pen.sideways(driver, ["3"])
    for number in driver.comp.nc:
        pen.sheet.pin_nc(driver, number)
    for output, (index, level) in channels.items():
        resistor = pen.put(f"R{index}", 120, level, rot=90)
        loop = pen.put(f"L{index}", 142, level, rot=90)
        start, turn = driver.pin_pos(output), 105 * GRID
        pen.sheet.wire(start, (turn, start[1]), (turn, level * GRID), resistor.pin_pos("1"))
        pen.sheet.label(f"DRIVE{index}", turn, level * GRID, "r", kind="local")
        pen.link(resistor, "2", loop, "1")
        pen.sheet.pin_label(loop, "2")


def _draw_rows(pen: _Pen) -> None:
    pen.sheet.text("Row loops send, one at a time", 78 * GRID, 12 * GRID)
    _draw_driver(pen, "U1", 28, {"7": (1, 26), "5": (2, 34)})
    _draw_driver(pen, "U2", 54, {"7": (3, 52)})
    pen.sheet.text("Keep the drivers off until the program runs", 14 * GRID, 80 * GRID, 1.6)
    pen.sheet.text("5 V supply, close to the drivers", 14 * GRID, 104 * GRID, 1.6)
    for i in range(3):
        pen.upright(f"R{i + 4}", 18 + 14 * i, 92)
        pen.upright(f"C{i + 1}", 18 + 14 * i, 116)


def _draw_rest(pen: _Pen, y: int, bus: int) -> None:
    """Divider and its capacitors; the rest voltage leaves on `bus`."""
    upper, lower = pen.put("R7", 68, y - 3), pen.put("R8", 68, y + 3)
    pen.sheet.pin_label(upper, "1")
    pen.ground(lower, "2")
    for ref, x in (("C4", 78), ("C5", 88)):
        pen.ground(pen.put(ref, x, y + 3), "2")
    pen.sheet.wire(upper.pin_pos("2"), (bus * GRID, y * GRID))
    pen.sheet.label("REST", (bus - 8) * GRID, y * GRID, "r", kind="local")


def _draw_columns(pen: _Pen) -> None:
    pen.sheet.text("Column loops listen, around the rest voltage", 66 * GRID, 76 * GRID)
    top, step, bus = 90, 14, 98
    _draw_rest(pen, top, bus)
    pen.sheet.wire((bus * GRID, top * GRID), (bus * GRID, (top + 2 * step) * GRID))
    for i in range(3):
        y = top + i * step
        loop = pen.put(f"L{i + 4}", 107, y, rot=270)
        resistor = pen.put(f"R{i + 9}", 124, y, rot=90)
        capacitor = pen.put(f"C{i + 6}", 132, y + 4)
        node = (132 * GRID, y * GRID)
        pen.sheet.wire((bus * GRID, y * GRID), loop.pin_pos("2"))
        pen.link(loop, "1", resistor, "1")
        pen.sheet.wire(resistor.pin_pos("2"), node, (142 * GRID, y * GRID))
        pen.sheet.wire(node, capacitor.pin_pos("1"))
        pen.sheet.label(COLUMNS[i], 142 * GRID, y * GRID, "r")
        pen.ground(capacitor, "2")


def rig_schematic(cfg: BoardConfig, circuit: Circuit) -> Schematic:
    baud = cfg.cross_loops.rig.console_baud
    sheet = Sheet(NAME, f"Loop test rig, breadboard wiring (console {baud} baud)", paper="A4")
    pen = _Pen(circuit, sheet)
    _draw_nucleo(pen)
    _draw_rows(pen)
    _draw_columns(pen)
    return Schematic(NAME, sheet)


# ---- files -----------------------------------------------------------------


def crop(svg: str, sheet: Sheet) -> str:
    """The picture without the blank paper around the drawing."""
    spots = [corner for part in sheet.placed for corner in _corners(part.extent())]
    spots += [(label.x, label.y) for label in sheet.labels] + [(t[1], t[2]) for t in sheet.texts]
    left, top = (max(0.0, min(spot[axis] for spot in spots) - MARGIN_MM) for axis in (0, 1))
    width, height = (
        max(spot[axis] for spot in spots) + MARGIN_MM - low for axis, low in ((0, left), (1, top))
    )
    frame = f'width="{width:.1f}mm" height="{height:.1f}mm" '
    frame += f'viewBox="{left:.1f} {top:.1f} {width:.1f} {height:.1f}"'
    svg = re.sub(r"<title>.*?</title>", f"<title>{NAME}</title>", svg, count=1)  # it holds a date
    return re.sub(r'width="[\d.]+mm" height="[\d.]+mm" viewBox="[^"]+"', frame, svg, count=1)


def _corners(extent: tuple[float, float, float, float]) -> list[tuple[float, float]]:
    return [extent[:2], extent[2:]]


def _export_picture(sheet: Sheet) -> None:
    with tempfile.TemporaryDirectory() as folder:
        options = ["--exclude-drawing-sheet", "--no-background-color", "--output", folder]
        command = ["kicad-cli", "sch", "export", "svg", *options, str(SCHEMATIC)]
        subprocess.run(command, check=True, capture_output=True)
        svg = (Path(folder) / f"{NAME}.svg").read_text(encoding="utf-8")
    PICTURE.write_text(crop(svg, sheet), encoding="utf-8")


def main() -> int:
    cfg = load_config()
    circuit = rig_circuit(cfg)
    schematic = rig_schematic(cfg, circuit)
    schematic.verify(circuit)
    SCHEMATIC.parent.mkdir(parents=True, exist_ok=True)
    for name, text in schematic.emit().items():
        (SCHEMATIC.parent / name).write_text(text, encoding="utf-8")
    print(f"wrote {SCHEMATIC.relative_to(ROOT)}: {len(circuit.components)} parts")
    if shutil.which("kicad-cli") is None:
        print("kicad-cli not installed: picture not updated", file=sys.stderr)
        return 0
    _export_picture(schematic.root)
    print(f"wrote {PICTURE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
