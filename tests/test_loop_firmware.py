"""Firmware of the loop rig: the generated header follows the yaml, and the
console, free of hardware access, passes its C tests on this machine."""

import copy
import importlib.util
import pathlib
import re
import shutil
import subprocess

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / "firmware" / "loops"
HEADER = FIRMWARE / "src" / "rig_config.h"
YAML = ROOT / "config" / "board.yaml"


def _generator():
    path = FIRMWARE / "scripts" / "gen_config.py"
    spec = importlib.util.spec_from_file_location("gen_loop_config", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _define(name: str) -> str:
    match = re.search(rf"^#define {name} (.+)$", HEADER.read_text(encoding="utf-8"), re.M)
    assert match, f"{name} missing from rig_config.h"
    return match[1]


def test_committed_header_matches_the_yaml(tmp_path):
    out = tmp_path / "rig_config.h"
    _generator().main(str(YAML), str(out))
    assert out.read_text(encoding="utf-8") == HEADER.read_text(encoding="utf-8"), (
        "run `make config` in firmware/loops and commit src/rig_config.h"
    )


def test_header_holds_register_values_worked_out_by_hand():
    # 100 us at 170 MHz / 4 / 19; synchronous /4 is code 3, 6.5 cycles code 1
    assert _define("LISTEN_SAMPLES") == "224u"
    assert (_define("ADC_CKMODE"), _define("ADC_SAMPLING")) == ("3u", "1u")
    text = HEADER.read_text(encoding="utf-8")
    assert '{"black_pawn", 785u}' in text and '{"white_king", 278u}' in text
    # row 1 on D7 = PA8 = TIM1 channel 1; column b on A3 = PB0 = ADC1 input 15,
    # and op-amp 2 through its input 2, heard on ADC2 input 16
    assert "{1u, GPIOA, 8u}" in text
    assert "{GPIOB, 0u, ADC1, 15u, OPAMP2, 2u, ADC2, 16u}" in text


@pytest.mark.parametrize(
    ("key", "pins", "message"),
    [
        ("row_pins", ["D7", "D8", "D3"], "PB3 is not an output of timer 1"),
        ("column_pins", ["A1", "A3", "A4"], "PC1 does not reach both a converter and an op-amp"),
    ],
)
def test_pins_without_the_right_peripheral_are_refused(tmp_path, key, pins, message):
    raw = copy.deepcopy(yaml.safe_load(YAML.read_text(encoding="utf-8")))
    raw["cross_loops"]["rig"][key] = pins
    changed = tmp_path / "board.yaml"
    changed.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        _generator().main(str(changed), str(tmp_path / "rig_config.h"))


@pytest.mark.skipif(shutil.which("make") is None, reason="no make")
@pytest.mark.parametrize("has_environment", [True, False])
def test_make_config_runs_in_the_environment_of_the_project(tmp_path, has_environment):
    # a board flashed for other values tells to run `make config`, nothing more
    firmware, python = tmp_path / "firmware" / "loops", tmp_path / ".venv" / "bin" / "python"
    for folder in (firmware, python.parent):
        folder.mkdir(parents=True)
    shutil.copy(FIRMWARE / "Makefile", firmware)
    if has_environment:
        python.touch()
    told = subprocess.run(
        ["make", "-n", "config"], cwd=firmware, check=True, capture_output=True, text=True
    )
    interpreter = "../../.venv/bin/python" if has_environment else "python3"
    assert f"PYTHONPATH=../.. {interpreter} scripts/gen_config.py" in told.stdout


@pytest.mark.skipif(shutil.which("cc") is None, reason="no C compiler")
def test_console_passes_its_host_tests(tmp_path):
    program = tmp_path / "test_console"
    sources = [str(FIRMWARE / "test" / "test_console.c"), str(FIRMWARE / "src" / "console.c")]
    flags = ["-std=c11", "-Wall", "-Wextra", "-Werror", f"-I{FIRMWARE / 'src'}"]
    subprocess.run(["cc", *flags, *sources, "-o", str(program)], check=True)
    done = subprocess.run([str(program)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
