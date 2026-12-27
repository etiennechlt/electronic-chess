"""Faults put into the simulated loop rig, for the tests of the loop test."""

import re
from dataclasses import replace

import numpy as np

from chessboard_calc.looprig import LOOP_NAMES

RAIL = 4095  # highest code of the converter


def with_disc(rig, name, **changes):
    """The rig with one of its discs made otherwise."""
    return replace(rig, discs={**rig.discs, name: replace(rig.discs[name], **changes)})


def with_cut_loop(rig, loop):
    """The rig once a wire of one of its loops has slipped out."""
    index, gains = LOOP_NAMES.index(loop), rig.gains.copy()
    if index < 3:
        gains[index] = 0.0
    else:
        gains[:, index - 3] = 0.0
    return replace(rig, gains=gains)


def with_bad_joint(rig, loop, ohm):
    """The rig with a resistance in series with one of its loops."""
    added = [ohm if name == loop else 0.0 for name in LOOP_NAMES]
    resistance = rig.model.loop_resistance_ohm + added
    return replace(rig, model=replace(rig.model, loop_resistance_ohm=resistance))


def rewound(cfg, part, **changes):
    """The configuration once the loops or the discs are wound otherwise."""
    crossed = cfg.cross_loops
    changed = getattr(crossed, part).model_copy(update=changes)
    return cfg.model_copy(update={"cross_loops": crossed.model_copy(update={part: changed})})


def aged(folder):
    """The same recordings, made years ago: a test runs within one second."""
    for path in folder.glob("*.csv"):
        text = path.read_text(encoding="ascii")
        path.write_text(re.sub(r" time=\d{4}", " time=2001", text, count=1), encoding="ascii")


def shifted(text, codes):
    """A recording with its rest point moved, held within the converter."""
    return "".join(_shift_line(line, codes) for line in text.splitlines(keepends=True))


def with_tone(text, cfg, hz, volts, seed=0):
    """A recording disturbed by a steady tone, out of step with every burst."""
    rng, crossed = np.random.default_rng(seed), cfg.cross_loops
    rate_hz = crossed.scan.sample_rate_hz(cfg.mcu.sysclk_mhz)
    codes_per_v = 2**crossed.rig.input.adc_bits / crossed.rig.input.adc_vref_v

    def disturb(line):
        if line.startswith("#"):
            return line
        square, *numbers = line.strip().split(",")
        time = np.arange(len(numbers) - 1) / rate_hz
        tone = np.cos(2.0 * np.pi * (hz * time + rng.random()))
        values = np.array(numbers[:-1], dtype=int) + np.rint(volts * codes_per_v * tone).astype(int)
        return ",".join([square, *map(str, values), str(values.sum())]) + "\r\n"

    return "".join(disturb(line) for line in text.splitlines(keepends=True))


def rewired(text, rows=(0, 1, 2), columns=(0, 1, 2)):
    """A recording of the nine squares through loops plugged in another order."""
    scans = text.split("# end\r\n")
    return "# end\r\n".join(_rewire_scan(scan, rows, columns) for scan in scans)


def _rewire_scan(scan, rows, columns):
    lines = scan.splitlines(keepends=True)
    heard = {line[:2]: line[2:] for line in lines if not line.startswith("#")}

    def source(square):
        return f"{'abc'[columns['abc'.index(square[0])]]}{rows[int(square[1]) - 1] + 1}"

    return "".join(
        line if line.startswith("#") else line[:2] + heard[source(line[:2])] for line in lines
    )


def _shift_line(line, codes):
    if line.startswith("#"):
        return line
    square, *numbers = line.strip().split(",")
    values = [min(max(int(n) + codes, 0), RAIL) for n in numbers[:-1]]
    return ",".join([square, *map(str, values), str(sum(values))]) + "\r\n"
