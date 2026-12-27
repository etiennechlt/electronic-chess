#!/usr/bin/env python3
"""Generate src/rig_config.h from config/board.yaml for the loop rig.

Every number the firmware uses comes from cross_loops, bench and mcu in
the yaml; this script only turns them into register codes. Needs the
project's Python environment; the generated header is committed so plain
`make` works without it.
"""

import sys

from chessboard_calc.config import BoardConfig, load_config
from chessboard_calc.looprig import burst_ticks
from chessboard_calc.resonance import frequency_plan

TEMPLATE = """/* Generated from config/board.yaml by scripts/gen_config.py. Do not edit. */
#ifndef RIG_CONFIG_H
#define RIG_CONFIG_H

{defines}
#endif
"""

# What the pins of the STM32G431 and G474 reach (ST pin data and LL drivers).
TIMER1_CHANNEL = {"PA8": 1, "PA9": 2, "PA10": 3}
# converter, its input, op-amp, its input select, converter and input hearing the op-amp
COLUMN_INPUT = {
    "PA1": ("ADC1", 2, "OPAMP1", 0, "ADC1", 13),
    "PB0": ("ADC1", 15, "OPAMP2", 2, "ADC2", 16),
    "PA7": ("ADC2", 4, "OPAMP1", 2, "ADC1", 13),
}
CLOCK_MODE = {1: 1, 2: 2, 4: 3}  # synchronous converter clock, by divider
SAMPLING_CODE = {15: 0, 19: 1, 25: 2}  # by total cycles per 12-bit sample


def _port_and_pin(mcu_pin: str) -> str:
    return f"GPIO{mcu_pin[1]}, {int(mcu_pin[2:])}u"


def _row(mcu_pin: str) -> str:
    if mcu_pin not in TIMER1_CHANNEL:
        raise ValueError(f"{mcu_pin} is not an output of timer 1")
    return f"{{{TIMER1_CHANNEL[mcu_pin]}u, {_port_and_pin(mcu_pin)}}}"


def _column(mcu_pin: str) -> str:
    if mcu_pin not in COLUMN_INPUT:
        raise ValueError(f"{mcu_pin} does not reach both a converter and an op-amp")
    adc, channel, amp, select, amp_adc, amp_channel = COLUMN_INPUT[mcu_pin]
    return (
        f"{{{_port_and_pin(mcu_pin)}, {adc}, {channel}u, "
        f"{amp}, {select}u, {amp_adc}, {amp_channel}u}}"
    )


def _table(name: str, entries: list[str]) -> list[str]:
    return [f"#define {name} {{ \\", ", \\\n".join(f"    {entry}" for entry in entries) + " }"]


def header(cfg: BoardConfig) -> str:
    scan, rig, console = cfg.cross_loops.scan, cfg.cross_loops.rig, cfg.bench.console
    pins = cfg.bench.arduino_pins
    classes = zip(frequency_plan(cfg).lines, burst_ticks(cfg), strict=True)
    names = [f'{{"{line.color}_{line.piece}", {ticks}u}}' for line, ticks in classes]
    lines = [
        f"#define SYSCLK_HZ {cfg.mcu.sysclk_mhz * 1e6:.0f}u",
        f"#define CONSOLE_BAUD {rig.console_baud}u",
        f"#define CONSOLE_USART {console.usart}",
        f"#define CONSOLE_TX {_port_and_pin(console.tx)}",
        f"#define CONSOLE_RX {_port_and_pin(console.rx)}",
        "",
        "/* burst on a row loop, then silence, then one record on a column loop */",
        f"#define BURST_CYCLES {scan.burst_cycles}u",
        f"#define BLANKING_NS {scan.blanking_us * 1e3:.0f}u",
        f"#define SETTLE_US {scan.settle_us:.0f}u",
        f"#define LISTEN_SAMPLES {scan.samples(cfg.mcu.sysclk_mhz)}u",
        "",
        "/* converter clock and sampling time, as register codes */",
        f"#define ADC_CLOCK_DIV {scan.adc_clock_div}u",
        f"#define ADC_CKMODE {CLOCK_MODE[scan.adc_clock_div]}u",
        f"#define ADC_CYCLES_PER_SAMPLE {scan.adc_cycles_per_sample}u",
        f"#define ADC_SAMPLING {SAMPLING_CODE[scan.adc_cycles_per_sample]}u",
        "",
        "/* name, burst period in ticks of the core clock */",
        f"#define N_CLASSES {len(names)}u",
        *_table("CLASS_TABLE", names),
        "",
        "/* timer 1 channel, port, pin */",
        f"#define RIG_SQUARES {rig.squares}u",
        *_table("ROW_TABLE", [_row(pins[label]) for label in rig.row_pins]),
        "",
        "/* port, pin, converter, input, op-amp, its input, converter and input hearing it */",
        *_table("COLUMN_TABLE", [_column(pins[label]) for label in rig.column_pins]),
        "",
    ]
    return TEMPLATE.format(defines="\n".join(lines))


def main(cfg_path: str, out_path: str) -> None:
    text = header(load_config(cfg_path))
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
