"""Wiring diagram of the loop test rig: the drawing, the circuit, the yaml
and the shopping list of the plan all say the same thing."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from analoggen.sexp import atom, find_all, find_one, parse
from analoggen.sheets import SchematicError
from analoggen.symlib import SYMBOL_DIR
from loopwiring import SCHEMATIC, crop, rig_circuit, rig_schematic

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not SYMBOL_DIR.exists(), reason="KiCad libraries not installed")
needs_kicad = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli missing")


@pytest.fixture(scope="module")
def circuit(cfg):
    return rig_circuit(cfg)


def _component(circuit, ref):
    return next(part for part in circuit.components if part.ref == ref)


def _nucleo_net(circuit, name):
    """Net on a pin of the Arduino headers, by the name printed next to it."""
    board = _component(circuit, "J1")
    number = next(pin.number for pin in board.sym.pins if name in pin.name.split("/"))
    return circuit.nets[board.pins[number]]


def test_each_row_pin_reaches_its_driver_input(cfg, circuit):
    inputs = [("U1", "2"), ("U1", "4"), ("U2", "2")]
    for pin, driver in zip(cfg.cross_loops.rig.row_pins, inputs, strict=True):
        assert driver in _nucleo_net(circuit, pin)


def test_each_row_runs_from_its_driver_through_a_resistor_and_a_loop_to_ground(circuit):
    for index, output in enumerate([("U1", "7"), ("U1", "5"), ("U2", "7")], start=1):
        resistor, loop = _component(circuit, f"R{index}"), _component(circuit, f"L{index}")
        assert output in circuit.nets[resistor.pins["1"]]
        assert resistor.pins["2"] == loop.pins["1"] and loop.pins["2"] == "GND"


def test_each_column_runs_from_the_rest_point_to_its_converter_pin(cfg, circuit):
    for index, pin in enumerate(cfg.cross_loops.rig.column_pins, start=1):
        loop, resistor = _component(circuit, f"L{3 + index}"), _component(circuit, f"R{8 + index}")
        assert loop.pins["1"] == resistor.pins["1"] and loop.pins["2"] == "REST"
        assert (f"R{8 + index}", "2") in _nucleo_net(circuit, pin)
        assert (f"C{5 + index}", "1") in _nucleo_net(circuit, pin)


def test_the_large_capacitors_show_which_way_round_they_go(circuit):
    for ref, live in (("C3", "5V"), ("C5", "REST")):
        capacitor = _component(circuit, ref)
        assert capacitor.part.symbol == "C_Polarized"  # its pin 1 carries the plus sign
        assert capacitor.pins == {"1": live, "2": "GND"}


def test_the_unused_driver_input_is_grounded(circuit):
    assert _component(circuit, "U2").pins["4"] == "GND"
    assert "5" in _component(circuit, "U2").nc


def test_values_come_from_the_yaml(cfg, circuit):
    changed = cfg.model_copy(deep=True)
    rig = changed.cross_loops.rig.model_copy(
        update={
            "driver": changed.cross_loops.rig.driver.model_copy(update={"r_series_ohm": 47.0}),
            "input": changed.cross_loops.rig.input.model_copy(update={"c_nF": 2.2}),
        }
    )
    crossed = changed.cross_loops.model_copy(update={"rig": rig})
    other = rig_circuit(changed.model_copy(update={"cross_loops": crossed}))
    assert _component(circuit, "R1").value == "22R 1W"
    assert _component(other, "R1").value == "47R 1W"
    assert (_component(circuit, "C6").value, _component(other, "C6").value) == ("1nF", "2.2nF")


def test_the_drawing_carries_the_circuit(cfg, circuit):
    rig_schematic(cfg, circuit).verify(circuit)


def test_a_wire_in_the_wrong_place_is_refused(cfg, circuit):
    schematic = rig_schematic(cfg, circuit)
    resistor = next(p for p in schematic.root.placed if p.comp.ref == "R1")
    schematic.root.wire(resistor.pin_pos("1"), resistor.pin_pos("2"))
    with pytest.raises(SchematicError, match="joined"):
        schematic.verify(circuit)


def test_no_label_points_down_over_the_part_it_names(cfg, circuit):
    # the engine draws the text of such a label outside its box
    assert {label.direction for label in rig_schematic(cfg, circuit).root.labels} <= set("rlu")


def test_the_drawing_stays_clear_of_the_title_block(cfg, circuit):
    left_mm, top_mm = 177.0, 166.0  # of the title block on an A4 sheet
    sheet = rig_schematic(cfg, circuit).root
    spots = [(part.extent()[2], part.extent()[3]) for part in sheet.placed]
    spots += [(label.x, label.y) for label in sheet.labels]
    assert not [spot for spot in spots if spot[0] > left_mm and spot[1] > top_mm]


def test_the_picture_is_cropped_to_the_drawing(cfg, circuit):
    page = '<svg width="297.0022mm" height="210.0072mm" viewBox="0.0000 0.0000 297.0022 210.0072">'
    frame = crop(page, rig_schematic(cfg, circuit).root)
    left, top, width, height = map(float, re.search(r'viewBox="([^"]+)"', frame)[1].split())
    assert 0.0 <= left and 0.0 <= top and left + width <= 297.0 and top + height <= 210.0
    assert f'width="{width}mm"' in frame and width < 240.0


def test_the_picture_carries_no_date(cfg, circuit):
    # drawing it again must not change the committed file
    page = "<title>SVG Image created as loop-rig.svg date 2026/12/26 16:22:45 </title>"
    assert crop(page, rig_schematic(cfg, circuit).root) == "<title>loop-rig</title>"


def _read_back(path: Path, folder: Path):
    """Nets and values of a schematic, as KiCad understands them."""
    out = folder / "read.net"
    command = ["kicad-cli", "sch", "export", "netlist", "--output", str(out), str(path)]
    subprocess.run(command, check=True, capture_output=True)
    tree = parse(out.read_text(encoding="utf-8"))
    nets = {}
    for net in find_all(find_one(tree, "nets"), "net"):
        name = atom(find_one(net, "name")[1])
        if not name.startswith("unconnected-"):
            nets[name.rsplit("/", 1)[-1]] = {
                (atom(find_one(node, "ref")[1]), atom(find_one(node, "pin")[1]))
                for node in find_all(net, "node")
            }
    values = {
        atom(find_one(part, "ref")[1]): atom(find_one(part, "value")[1])
        for part in find_all(find_one(tree, "components"), "comp")
    }
    return nets, values


@needs_kicad
def test_the_committed_drawing_is_the_circuit_of_the_yaml(circuit, tmp_path):
    nets, values = _read_back(SCHEMATIC, tmp_path)
    assert nets == {net: set(nodes) for net, nodes in circuit.nets.items()}, (
        "run tools/loopwiring.py and commit hardware/loop-rig"
    )
    assert values == {part.ref: part.value for part in circuit.components}


@needs_kicad
def test_kicad_finds_no_electrical_error(tmp_path):
    report = tmp_path / "erc.rpt"
    command = ["kicad-cli", "sch", "erc", "--severity-all", "--exit-code-violations"]
    done = subprocess.run([*command, "--output", str(report), str(SCHEMATIC)], capture_output=True)
    assert done.returncode == 0, report.read_text(encoding="utf-8")


def test_the_shopping_list_covers_the_circuit(circuit):
    plan = (ROOT / "measurements" / "essai-boucles.md").read_text(encoding="utf-8")
    rows = " ".join(
        re.search(rf"^\| {name} \|(.+?)\|", plan, re.M)[1]
        for name in ("Résistances", "Condensateurs du montage")
    )
    listed = {
        (value.replace(",", "."), unit): int(count)
        for value, unit, count in re.findall(r"([\d,]+) (ohms?|kohms?|nF|µF)[^,(]*\((\d+)\)", rows)
    }
    units = {"R": "ohms", "k": "kohms", "nF": "nF", "uF": "µF"}
    needed = {}
    for part in circuit.components:
        if part.ref[0] in "RC":
            value, unit = re.match(r"([\d.]+)(R|k|nF|uF)", part.value).groups()
            key = (value, units[unit])
            needed[key] = needed.get(key, 0) + 1
    singular = {(value, unit.rstrip("s")): count for (value, unit), count in listed.items()}
    assert singular == {(value, unit.rstrip("s")): count for (value, unit), count in needed.items()}
