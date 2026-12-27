"""Link with the program of the loop rig (firmware/loops): commands out,
raw records in, over the serial port of the ST-Link.

Replies are text, kept as received and checked when they are read: length
and sum of every record, and timing against config/board.yaml, since a
board flashed for other values would give plausible but wrong results.
The port goes through the standard termios module: nothing to install.
"""

from __future__ import annotations

import glob
import os
import re
import termios
import tty
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Self

import numpy as np

from chessboard_calc.config import BoardConfig
from chessboard_calc.looprig import COLUMN_NAMES, ROW_NAMES, burst_ticks
from chessboard_calc.resonance import frequency_plan

SQUARES = tuple(f"{column}{row}" for row in ROW_NAMES for column in COLUMN_NAMES)
PORT_PATTERNS = ("/dev/serial/by-id/*ST*", "/dev/ttyACM*")
SILENCE_S = 1.0  # a reply never pauses that long
_END, _ERROR = "# end", "# error "
_CLOCKS = {True: "crystal", False: "internal"}


class LinkError(Exception):
    """The board does not answer, or answers something that cannot be used."""


@dataclass(frozen=True)
class Scan:
    klass: int
    gain: int
    crystal: bool  # clocked by the crystal of the board
    codes: Mapping[str, np.ndarray]  # converter codes, by square

    def grid(self) -> np.ndarray:
        """Codes [row, column, sample] of a scan of the nine squares."""
        records = np.array([self.codes[square] for square in SQUARES])
        return records.reshape(len(ROW_NAMES), len(COLUMN_NAMES), -1)


# ---- text ------------------------------------------------------------------


def _timing(cfg: BoardConfig) -> dict[str, str]:
    """What the firmware announces when it was built from this yaml."""
    scan = cfg.cross_loops.scan
    return {
        "fs_hz": str(int(scan.sample_rate_hz(cfg.mcu.sysclk_mhz))),
        "samples": str(scan.samples(cfg.mcu.sysclk_mhz)),
        "cycles": str(scan.burst_cycles),
        "blanking_ns": f"{scan.blanking_us * 1e3:.0f}",
    }


def _burst(cfg: BoardConfig, klass: int) -> dict[str, str]:
    line, ticks = frequency_plan(cfg).lines[klass], burst_ticks(cfg)[klass]
    clock_hz = round(cfg.mcu.sysclk_mhz * 1e6)
    return {
        "class": str(klass),
        "name": f"{line.color}_{line.piece}",
        "burst_hz": str((clock_hz + ticks // 2) // ticks),
    }


def format_scan(
    cfg: BoardConfig, klass: int, gain: int, codes: Mapping[str, np.ndarray], crystal: bool = True
) -> str:
    """A scan as the firmware writes it, for the simulated rig."""
    fields = {**_burst(cfg, klass), **_timing(cfg), "gain": gain}
    fields["clock"] = _CLOCKS[crystal]
    lines = ["# scan " + " ".join(f"{key}={value}" for key, value in fields.items())]
    for square, samples in codes.items():
        values = [int(sample) for sample in samples]
        lines.append(",".join([square, *map(str, values), str(sum(values))]))
    return "".join(f"{line}\r\n" for line in [*lines, _END])


def _check_fields(got: Mapping[str, str], expected: Mapping[str, str]) -> None:
    for key, value in expected.items():
        if got.get(key) != value:
            raise LinkError(
                f"the board announces {key}={got.get(key)}, config/board.yaml gives {value}: "
                "run `make config && make` in firmware/loops and flash it again"
            )


def _parse_record(line: str, samples: int) -> tuple[str, np.ndarray]:
    square, *numbers = line.split(",")
    if square not in SQUARES:
        raise LinkError(f"record of an unknown square: {square[:20]!r}")
    if len(numbers) != samples + 1 or not all(number.isdecimal() for number in numbers):
        raise LinkError(f"damaged record on {square}: {len(numbers)} numbers")
    codes = np.array(numbers[:-1], dtype=int)
    if codes.sum() != int(numbers[-1]):
        raise LinkError(f"damaged record on {square}: wrong sum")
    return square, codes


def _read_header(line: str, expected: Sequence[Mapping[str, str]]) -> tuple[int, int, bool]:
    """Class, gain and clock of a scan, whose other fields must be those
    `expected` of its class."""
    fields = dict(re.findall(r"(\w+)=(\S+)", line))
    klass, gain, clock = (fields.get(key, "") for key in ("class", "gain", "clock"))
    is_known = klass.isdecimal() and int(klass) < len(expected)
    if not (is_known and gain.isdecimal() and clock in _CLOCKS.values()):
        raise LinkError(f"damaged scan: class={klass} gain={gain} clock={clock}")
    _check_fields(fields, expected[int(klass)])
    return int(klass), int(gain), clock == _CLOCKS[True]


def parse_scans(cfg: BoardConfig, text: str) -> list[Scan]:
    """Every scan of a reply, or of a file of replies. Other notes are skipped."""
    if not text.isascii():
        raise LinkError("damaged reply: it holds characters the board never sends")
    scans, samples = [], cfg.cross_loops.scan.samples(cfg.mcu.sysclk_mhz)
    classes = range(len(frequency_plan(cfg).lines))
    expected = [{**_timing(cfg), **_burst(cfg, klass)} for klass in classes]
    header: tuple[int, int, bool] | None = None
    records: dict[str, np.ndarray] = {}
    for line in filter(None, text.splitlines()):
        if line.startswith(_ERROR):
            raise LinkError(f"the board reports: {line.removeprefix(_ERROR)}")
        if line.startswith("# scan "):
            header, records = _read_header(line, expected), {}
        elif line == _END and header:
            scans.append(Scan(*header, records))
            header = None
        elif header and not line.startswith("#"):
            square, codes = _parse_record(line, samples)
            records[square] = codes
    if header:
        raise LinkError("scan cut short: its last line is missing")
    return scans


def parse_reply(
    cfg: BoardConfig, text: str, classes: Sequence[int], gain: int, square: str | None = None
) -> list[Scan]:
    """The scans of a reply, one per class asked for, in that order. Sound
    scans of another question are refused too: an interrupted run leaves some."""
    scans, squares = parse_scans(cfg, text), (square,) if square else SQUARES
    received = [(scan.klass, scan.gain, tuple(scan.codes)) for scan in scans]
    if received != [(klass, gain, squares) for klass in classes]:
        raise LinkError("the scans received are not what was asked")
    return scans


# ---- serial port -----------------------------------------------------------


def find_port() -> str:
    for pattern in PORT_PATTERNS:
        ports = sorted(glob.glob(pattern))
        if len(ports) == 1:
            return ports[0]
        if ports:
            raise LinkError(f"several serial ports, choose one with --port: {', '.join(ports)}")
    raise LinkError("no Nucleo found: plug its USB cable in, or give its port with --port")


def _open_port(path: str, baud: int) -> int:
    try:
        port = os.open(path, os.O_RDWR | os.O_NOCTTY)
    except PermissionError as error:
        raise LinkError(
            f"no right to open {path}: run `sudo usermod -aG dialout $USER`, then log in again"
        ) from error
    except OSError as error:
        raise LinkError(f"cannot open {path}: {error.strerror}") from error
    speed = getattr(termios, f"B{baud}")
    try:
        tty.setraw(port)
        settings = termios.tcgetattr(port)
        settings[4:6] = [speed, speed]
        settings[6][termios.VMIN] = 0
        settings[6][termios.VTIME] = max(1, round(SILENCE_S * 10))  # tenths of a second
        termios.tcsetattr(port, termios.TCSAFLUSH, settings)
    except termios.error as error:
        os.close(port)
        raise LinkError(f"{path} is not a serial port") from error
    return port


class Board:
    """The Nucleo at the other end of a serial port."""

    def __init__(self, cfg: BoardConfig, path: str | None = None) -> None:
        self._path = path or find_port()
        self._port = _open_port(self._path, cfg.cross_loops.rig.console_baud)
        try:
            os.write(self._port, b"\n")  # ends a command left half typed
            identity = self._ask("i", first="# loops ")
            _check_fields(dict(re.findall(r"(\w+)=(\S+)", identity)), _timing(cfg))
        except LinkError:
            self.close()
            raise

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        os.close(self._port)

    def scan(self, klass: int, gain: int, square: str | None = None) -> str:
        """One burst per square, as text: the nine squares unless one is named."""
        command = " ".join(filter(None, ["s", str(klass), str(gain), square]))
        return self._ask(command, first="# ")

    def _ask(self, command: str, first: str) -> str:
        """The reply to a command, from its first line on: what an interrupted
        run left unread comes before it."""
        os.write(self._port, f"{command}\n".encode())
        reply = ""
        while True:
            received = os.read(self._port, 65536)
            if not received:
                raise LinkError(
                    f"{self._path} does not answer {command!r}: is firmware/loops flashed?"
                )
            reply += received.decode("ascii", "replace")
            if first not in reply or not reply.endswith("\n"):
                continue
            answer = reply[reply.index(first) :]
            last = answer.rstrip().rsplit("\n", 1)[-1].strip()
            if last.startswith(_ERROR):
                raise LinkError(f"the board reports: {last.removeprefix(_ERROR)}")
            if last == _END:
                return answer
