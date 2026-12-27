"""Serial link of the loop rig, against the real console code of the
firmware compiled for this computer and reached through a pseudo-terminal."""

import os
import shutil
import subprocess
import sys
import tty
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "measurements"))

import looplink  # noqa: E402
from looplink import (  # noqa: E402
    SQUARES,
    Board,
    LinkError,
    format_scan,
    parse_reply,
    parse_scans,
)

FIRMWARE = ROOT / "firmware" / "loops"
WHITE_KING = 11


@pytest.fixture(scope="module")
def console_program(tmp_path_factory):
    if shutil.which("cc") is None:
        pytest.skip("no C compiler")
    program = tmp_path_factory.mktemp("console") / "host_console"
    sources = [str(FIRMWARE / "test" / "host_console.c"), str(FIRMWARE / "src" / "console.c")]
    flags = ["-std=c11", "-D_POSIX_C_SOURCE=200809L", "-Wall", "-Wextra", "-Werror"]
    subprocess.run(
        ["cc", *flags, f"-I{FIRMWARE / 'src'}", *sources, "-o", str(program)], check=True
    )
    return program


@pytest.fixture()
def port(console_program):
    """Path of a serial port with the firmware console at its other end."""
    master, slave = os.openpty()
    tty.setraw(slave)
    process = subprocess.Popen([str(console_program)], stdin=master, stdout=master)
    yield os.ttyname(slave)
    process.terminate()
    process.wait()
    os.close(master)
    os.close(slave)


@pytest.fixture()
def made_up_codes():
    ramp = np.arange(224) % 7
    return {
        square: 100 * (int(square[1]) - 1) + 10 * "abc".index(square[0]) + ramp
        for square in SQUARES
    }


def test_a_scan_crosses_the_link_unharmed(cfg, port, made_up_codes):
    with Board(cfg, port) as board:
        (scan,) = parse_scans(cfg, board.scan(klass=0, gain=2))
    assert (scan.klass, scan.gain, scan.crystal) == (0, 2, True)
    assert list(scan.codes) == list(SQUARES)
    for square, codes in made_up_codes.items():
        assert np.array_equal(scan.codes[square], codes)
    assert scan.grid()[2, 1, 0] == 210  # row 3, column b


def test_one_square_can_be_asked_for(cfg, port):
    with Board(cfg, port) as board:
        (scan,) = parse_scans(cfg, board.scan(klass=5, gain=1, square="b2"))
    assert (scan.klass, list(scan.codes)) == (5, ["b2"])


def test_python_writes_the_very_text_of_the_firmware(cfg, port, made_up_codes):
    # the simulated rig speaks through format_scan: it must not drift
    with Board(cfg, port) as board:
        for klass in (0, WHITE_KING):
            text = board.scan(klass, 1)
            assert format_scan(cfg, klass, 1, made_up_codes) == text


def test_an_error_of_the_board_reaches_the_user(cfg, port):
    with Board(cfg, port) as board:
        with pytest.raises(LinkError, match="converter timeout on a1"):
            board.scan(WHITE_KING, 8)
        assert parse_scans(cfg, board.scan(WHITE_KING, 1))


def test_a_silent_port_is_reported(cfg, monkeypatch):
    monkeypatch.setattr(looplink, "SILENCE_S", 0.1)
    master, slave = os.openpty()
    try:
        with pytest.raises(LinkError, match="does not answer"):
            Board(cfg, os.ttyname(slave))
    finally:
        os.close(master)
        os.close(slave)


@pytest.mark.parametrize("leftover", [b"s 0", b"s 0 1\ns 1 1\n"])
def test_replies_left_by_an_interrupted_run_are_skipped(cfg, port, leftover):
    # half a command typed, or scans nobody has read
    interrupted = os.open(port, os.O_RDWR | os.O_NOCTTY)
    os.write(interrupted, leftover)
    os.close(interrupted)
    with Board(cfg, port) as board:
        (scan,) = parse_scans(cfg, board.scan(klass=3, gain=1))
    assert scan.klass == 3


def test_a_missing_port_is_reported(cfg):
    with pytest.raises(LinkError, match="cannot open /dev/no-such-port"):
        Board(cfg, "/dev/no-such-port")


def test_a_file_given_as_a_port_is_reported_and_closed(cfg, tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("no port\n")
    os.close(next_free := os.dup(0))
    with pytest.raises(LinkError, match="notes.txt is not a serial port"):
        Board(cfg, str(path))
    os.close(still_free := os.dup(0))
    assert still_free == next_free


@pytest.mark.parametrize(
    ("before", "after", "message"),
    [
        ("samples=224", "samples=223", "samples"),
        ("blanking_ns=8000", "blanking_ns=6000", "blanking_ns"),
        ("burst_hz=216561", "burst_hz=200000", "burst_hz"),
        ("\r\nb2,", "\r\nb2,7,", "b2"),
        ("\r\nb2,110,111,", "\r\nb2,110,112,", "b2"),
        ("# end", "", "cut short"),
        ("\r\nb2,", "\r\nz9,", "z9"),
        ("class=0", "clas=0", "class"),
        ("class=0", "class=12", "class"),
        ("gain=1", "gain=", "gain"),
        ("clock=crystal", "clck=crystal", "clock"),
        ("# end", "# \ufffd\r\n# end", "damaged"),
    ],
)
def test_a_damaged_or_foreign_scan_is_refused(cfg, made_up_codes, before, after, message):
    text = format_scan(cfg, 0, 1, made_up_codes)
    assert before in text
    with pytest.raises(LinkError, match=message):
        parse_scans(cfg, text.replace(before, after))


def test_a_reply_to_the_question_asked_is_kept(cfg, made_up_codes):
    text = "".join(format_scan(cfg, klass, 4, made_up_codes) for klass in (6, 6, 7))
    assert [scan.klass for scan in parse_reply(cfg, text, (6, 6, 7), gain=4)] == [6, 6, 7]
    alone = format_scan(cfg, 0, 1, {"b2": made_up_codes["b2"]})
    assert len(parse_reply(cfg, alone, (0,), gain=1, square="b2")) == 1


@pytest.mark.parametrize(
    "asked",
    [
        {"classes": (6, 7), "gain": 4},  # one scan missing
        {"classes": (6,), "gain": 4},  # one too many
        {"classes": (7, 6), "gain": 4},  # those of another step
        {"classes": (6, 6), "gain": 1},
        {"classes": (6, 6), "gain": 4, "square": "b2"},
    ],
)
def test_a_reply_to_another_question_is_refused(cfg, made_up_codes, asked):
    # what an interrupted run left behind is sound, and still wrong
    text = "".join(format_scan(cfg, 6, 4, made_up_codes) for _ in range(2))
    with pytest.raises(LinkError, match="not what was asked"):
        parse_reply(cfg, text, **asked)


def test_a_reply_with_a_missing_square_is_refused(cfg, made_up_codes):
    codes = {square: made_up_codes[square] for square in SQUARES if square != "c3"}
    with pytest.raises(LinkError, match="not what was asked"):
        parse_reply(cfg, format_scan(cfg, 6, 1, codes), (6,), gain=1)


def test_several_scans_and_notes_share_a_file(cfg, made_up_codes):
    text = "# step B1-battery\r\n" + "".join(
        format_scan(cfg, klass, 4, {"b2": made_up_codes["b2"]}) for klass in (0, 6, 6)
    )
    assert [(scan.klass, scan.gain) for scan in parse_scans(cfg, text)] == [(0, 4), (6, 4), (6, 4)]
