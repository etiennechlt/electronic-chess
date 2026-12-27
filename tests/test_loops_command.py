"""The command of the loop test, from the prompts to the report."""

import os
import pty
import re
import sys
import threading
from dataclasses import replace
from pathlib import Path

import pytest
from loopfaults import aged, rewired, with_bad_joint, with_cut_loop, with_disc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "measurements"))

import loops  # noqa: E402
from loopsim import make_simulated_rig  # noqa: E402
from loopsteps import (  # noqa: E402
    CHECKS,
    Placed,
    check_steps,
    empty_step,
    reference_steps,
    wiring_step,
)

BLACK_PAWN, WHITE_PAWN = 0, 6
SETUP_B2 = ["wiring", "reference-black_pawn_1", "empty"]
LEANS = [f"B2-toward-{square}" for square in ("a2", "c2", "b1", "b3")]


@pytest.fixture()
def folder(tmp_path):
    return tmp_path / "session"


@pytest.fixture()
def simulate(folder):
    """Runs the command on the simulated rig, in the folder of the test."""
    return lambda *words: loops.main(["--simulate", "--session", str(folder), *words])


@pytest.fixture()
def recorded(monkeypatch):
    """Names of the steps recorded, in order; can be told to stop midway."""
    names, original = [], loops.make_simulated_rig

    class Watched:
        stop_after = None

        def __init__(self, cfg):
            self._rig = original(cfg)

        def record(self, step, gain):
            if len(names) == Watched.stop_after:
                raise KeyboardInterrupt
            names.append(step.name)
            return self._rig.record(step, gain)

    monkeypatch.setattr(loops, "make_simulated_rig", Watched)
    return names, Watched


def _names(folder):
    return {path.stem for path in folder.glob("*.csv")}


# ---- a rehearsal -----------------------------------------------------------


def test_a_whole_session_ends_with_seven_verdicts(cfg, simulate, folder, capsys):
    assert simulate("run") == 0
    printed, saved = capsys.readouterr().out, (folder / "rapport.md").read_text(encoding="utf-8")
    assert saved in printed and str(folder) in printed
    for check in CHECKS:
        assert f"| {check} |" in saved
    assert saved.count("| réussi |") == len(CHECKS) == 7 and "échoué" not in saved
    assert "simulée" in saved and "pion noir 1" in saved and "Montage vide" in saved
    planned = [*reference_steps(cfg, CHECKS), wiring_step(cfg, "black_pawn_1"), empty_step(cfg)]
    planned += [step for c in CHECKS for step in check_steps(cfg, c, ("black_pawn_1",) * 2)]
    assert _names(folder) == {step.name for step in planned}


def test_wires_and_references_come_before_anything_measured_against_them(simulate, recorded):
    names, _ = recorded
    simulate("run", "B2")
    assert names == SETUP_B2 + LEANS


def test_an_interrupted_session_resumes_where_it_stopped(simulate, recorded, capsys):
    names, rig = recorded
    rig.stop_after = 4
    assert simulate("run", "B2") == 130
    assert "recorded so far are kept" in capsys.readouterr().err
    rig.stop_after = None
    assert simulate("run", "B2") == 0
    assert names == SETUP_B2 + LEANS


def test_the_report_says_what_remains_to_be_done(simulate, capsys):
    simulate("run", "B6")
    capsys.readouterr()
    assert simulate("report") == 0
    report = capsys.readouterr().out
    assert "| B1 | au moins 20 dB | | à faire |" in report
    assert re.search(r"\| B6 \| moins de 1 kHz \| 0,[0-4] kHz \| réussi \|", report)


def test_a_report_without_any_recording_is_refused(simulate, capsys):
    assert simulate("report") == 1
    assert "no disc measured" in capsys.readouterr().err


def test_the_report_opens_the_latest_session(tmp_path, monkeypatch, capsys):
    # recorded yesterday evening, read after midnight
    monkeypatch.setattr(loops, "DATA", tmp_path)
    assert loops.main(["--simulate", "--session", str(tmp_path / "2026-12-25"), "run", "B2"]) == 0
    capsys.readouterr()
    assert loops.main(["report"]) == 0
    assert "# Séance simulée 2026-12-25" in capsys.readouterr().out


def test_a_rehearsal_without_a_folder_leaves_nothing_behind(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(loops, "DATA", tmp_path / "data")
    assert loops.main(["--simulate", "run", "B2"]) == 0
    assert "| B2 |" in capsys.readouterr().out
    assert not (tmp_path / "data").exists()


# ---- recording anew --------------------------------------------------------


def test_a_check_is_recorded_anew_only_when_asked(simulate, recorded, folder):
    names, _ = recorded
    simulate("run", "B3")
    first = len(names)
    simulate("run", "B3")
    assert len(names) == first
    simulate("run", "B3", "--again")
    assert names[first:] == ["B3-surrounded"]
    assert [path.name for path in folder.glob("replaced-1/*")] == ["B3-surrounded.csv"]


def test_a_disc_wound_anew_is_measured_again_with_the_checks_it_serves(simulate, recorded):
    names, _ = recorded
    simulate("run")
    first = len(names)
    assert simulate("run", "black_pawn_2", "--again") == 0
    assert names[first:] == ["reference-black_pawn_2", "B3-surrounded", "B4-row", "B4-column"]


def test_b0_is_measured_anew_through_the_disc_that_was_mended(simulate, capsys):
    # it has no step of its own: --again would change nothing, and say "failed" again
    with pytest.raises(SystemExit):
        simulate("run", "B0", "--again")
    assert "run white_king --again" in capsys.readouterr().err


def test_a_check_older_than_a_reference_made_anew_is_recorded_again(simulate, recorded, folder):
    # B4 lays the two pawns furthest apart: another reference may name another pair
    names, _ = recorded
    simulate("run", "B4")
    first = len(names)
    aged(folder)
    (folder / "reference-black_pawn_2.csv").unlink()
    assert simulate("run", "B4") == 0
    assert names[first:] == ["reference-black_pawn_2", "B4-row", "B4-column"]
    assert {path.name for path in folder.glob("replaced-*/*")} == {"B4-row.csv", "B4-column.csv"}
    simulate("run", "B4")
    assert len(names) == first + 3


def test_the_report_never_judges_a_check_older_than_its_references(simulate, folder, capsys):
    simulate("run", "B3", "B6")
    aged(folder)
    (folder / "reference-black_pawn_2.csv").unlink()
    simulate("run", "B4")
    capsys.readouterr()
    simulate("report")
    report = capsys.readouterr().out
    assert re.search(r"\| B3 \| [^|]+\| \| à faire \|", report)
    assert "réussi" in report.split("| B6 |")[1].splitlines()[0]


def test_the_whole_session_is_recorded_anew_when_nothing_is_named(simulate, recorded, folder):
    names, rig = recorded
    simulate("run", "B2")
    before, rig.stop_after = len(names), len(names) + 2
    assert simulate("run", "--again") == 130
    assert names[before:] == SETUP_B2[:2]
    # stopped midway: only what is new counts, the former session is set aside
    assert _names(folder) == set(SETUP_B2[:2])
    assert {path.stem for path in folder.glob("replaced-1/*")} == {*SETUP_B2, *LEANS}


def test_nothing_is_set_aside_when_the_board_does_not_answer(simulate, folder, capsys):
    simulate("run", "B2")
    before = _names(folder)
    for path in folder.glob("*.csv"):  # as if they came from the board
        text = path.read_text(encoding="ascii").replace("source=simulation", "source=board", 1)
        path.write_text(text, encoding="ascii")
    words = ["--port", "/dev/no-such-port", "--session", str(folder), "run", "--again"]
    assert loops.main(words) == 1
    assert _names(folder) == before and not list(folder.glob("replaced-*"))


# ---- what is refused -------------------------------------------------------


def test_the_gain_of_a_session_is_kept_and_never_mixed(simulate, recorded, capsys):
    names, _ = recorded
    assert simulate("--gain", "4", "run", "B2") == 0
    count = len(names)
    assert simulate("--gain", "1", "run", "B6") == 1
    assert "gain of 4" in capsys.readouterr().err and len(names) == count
    assert simulate("run", "B2") == 0


def test_a_rehearsal_never_mixes_with_real_recordings(cfg, simulate, folder, monkeypatch, capsys):
    simulate("run", "B2")
    monkeypatch.setattr(loops, "Board", lambda cfg, port: _HandMovedRig(cfg))
    assert loops.main(["--session", str(folder), "run", "B2"]) == 1
    assert "simulation" in capsys.readouterr().err


@pytest.mark.parametrize(
    "words",
    [("run", "B7"), ("run", "black_pawn_2"), ("tune", "green_pawn"), ("--gain", "3", "run")],
)
def test_an_unknown_check_piece_or_gain_is_refused(simulate, words):
    with pytest.raises(SystemExit):
        simulate(*words)


def test_options_are_understood_after_the_command_too(folder, capsys):
    after = ["--simulate", "--gain", "4", "--session", str(folder)]
    assert loops.main(["run", "B2", *after]) == 0
    assert loops.main(["--session", str(folder), "report"]) == 0
    assert loops.main(["report", "--session", str(folder)]) == 0
    assert capsys.readouterr().out.count("| B2 |") == 3
    note = next(folder.glob("*.csv")).read_text(encoding="ascii").splitlines()[0]
    assert "source=simulation gain=4" in note


def test_a_simulated_disc_cannot_be_tuned(simulate, capsys):
    with pytest.raises(SystemExit):
        simulate("tune", "black_pawn")
    assert "needs the board" in capsys.readouterr().err


def test_a_missing_board_ends_with_a_message(folder, capsys):
    assert loops.main(["--port", "/dev/no-such-port", "--session", str(folder), "run"]) == 1
    assert "cannot open /dev/no-such-port" in capsys.readouterr().err
    assert not folder.exists()


def test_a_folder_that_cannot_be_written_ends_with_a_message(tmp_path, capsys):
    (tmp_path / "file").write_text("in the way", encoding="ascii")
    words = ["--simulate", "--session", str(tmp_path / "file" / "session"), "run", "B2"]
    assert loops.main(words) == 1
    assert str(tmp_path / "file") in capsys.readouterr().err


# ---- at the bench ----------------------------------------------------------


class _HandMovedRig:
    """Stands for the board and the person: discs follow the instructions.
    Each prompt uses up one of `faults`, played in place of the sound rig."""

    def __init__(self, cfg, faults=(), first_disc="black_pawn_1"):
        self._rig, self._faults = make_simulated_rig(cfg), list(faults)
        self.asked, self._step, self._play = [], None, None
        steps = [wiring_step(cfg, first_disc), empty_step(cfg), *reference_steps(cfg, CHECKS)]
        steps += [s for c in CHECKS for s in check_steps(cfg, c, ("black_pawn_1", "black_pawn_2"))]
        self._steps = {step.name: step for step in steps}

    def ask(self, prompt):
        self.asked.append(prompt)
        self._step = self._steps[prompt.split(":")[0].strip()]
        self._play = (self._faults.pop(0) if self._faults else None) or _sound
        return ""

    def scan(self, klass, gain, square=None):
        return self._play(
            self._rig, replace(self._step, classes=(klass,), readings=1, square=square), gain
        )

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    @property
    def names(self):
        return [prompt.split(":")[0].strip() for prompt in self.asked]


def _sound(rig, step, gain):
    return rig.record(step, gain)


def _row_3_dead(rig, step, gain):
    return with_cut_loop(rig, "row 3").record(step, gain)


def _outer_columns_swapped(rig, step, gain):
    return rewired(rig.record(step, gain), columns=(2, 1, 0))


def _damaged(rig, step, gain):
    return rig.record(step, gain).replace("\r\nb2,", "\r\nb2,7,")


def _left_by_an_interrupted_run(rig, step, gain):
    return rig.record(replace(step, classes=(WHITE_PAWN,)), gain)


def _disc_forgotten(rig, step, gain):
    return rig.record(replace(step, placed=(Placed("black_pawn_1", "b2"),)), gain)


def _no_disc(rig, step, gain):
    return rig.record(replace(step, placed=()), gain)


def _discs_exchanged(rig, step, gain):
    first, second = step.placed
    placed = (replace(first, disc=second.disc), replace(second, disc=first.disc))
    return rig.record(replace(step, placed=placed), gain)


def _twice_as_loud(rig, step, gain):
    return replace(rig, gains=2.0 * rig.gains).record(step, gain)


def _unplugged(rig, step, gain):
    raise OSError(5, "Input/output error")


@pytest.fixture()
def bench_run(cfg, folder, monkeypatch):
    """Runs the command with a person at the bench, through the given faults."""

    def run(*words, faults=(), **options):
        rig = _HandMovedRig(cfg, faults, **options)
        monkeypatch.setattr(loops, "Board", lambda cfg, port: rig)
        monkeypatch.setattr("builtins.input", rig.ask)
        return loops.main(["--session", str(folder), "run", *words]), rig

    return run


def test_the_person_is_told_what_to_do_before_each_step(bench_run, capsys):
    status, rig = bench_run("B2")
    assert status == 0 and rig.names == SETUP_B2 + LEANS
    assert "black_pawn_1 centred on a1" in rig.asked[0] and "no disc" in rig.asked[2]
    assert "black_pawn_1 on b2, 10 mm toward c2" in rig.asked[4]
    assert "simulée" not in capsys.readouterr().out


def test_the_screen_shows_that_a_step_is_being_recorded(bench_run, capsys):
    # nothing on the screen for ten seconds invites a second Enter, or a hand on the rig
    bench_run("B2")
    lines = [line for line in capsys.readouterr().out.splitlines() if "recording" in line]
    assert len(lines) == len(SETUP_B2 + LEANS)
    assert all(re.fullmatch(r"  recording, touch nothing \.{10} done", line) for line in lines)


@pytest.mark.parametrize(
    ("position", "fault", "told"),
    [
        (0, _outer_columns_swapped, "columns a and c"),
        (1, _row_3_dead, "row 3"),
        (1, _damaged, "damaged record on b2"),
        (1, _left_by_an_interrupted_run, "not what was asked"),
        (2, _disc_forgotten, "still heard on b2"),
        (3, _damaged, "damaged record on b2"),
        (3, _left_by_an_interrupted_run, "not what was asked"),
        (3, _row_3_dead, "row 3 is silent"),
        (4, _no_disc, "no disc is heard"),
        (5, _twice_as_loud, "run black_pawn_1 --again"),
    ],
)
def test_a_step_that_went_wrong_is_explained_and_asked_again(
    bench_run, capsys, position, fault, told
):
    status, rig = bench_run("B2", faults=[None] * position + [fault])
    printed = capsys.readouterr().out
    assert status == 0 and told in printed and "| B2 | au moins 70 % |" in printed
    planned = SETUP_B2 + LEANS
    assert rig.names == planned[: position + 1] + planned[position:]


def test_two_discs_exchanged_during_a_check_are_noticed_at_once(bench_run, capsys):
    # found at the end only, twenty placements would be done again
    faults = [None] * 4 + [_discs_exchanged]
    status, rig = bench_run("B5", faults=faults, first_disc="white_pawn")
    printed = capsys.readouterr().out
    assert status == 0 and "white_pawn and white_knight are exchanged" in printed
    assert rig.names[4:6] == ["B5-pawn-knight-centred-1"] * 2 and len(rig.names) == 4 + 21
    assert "| B5 | aucune erreur sur 20 poses | aucune erreur | réussi |" in printed


def test_a_loop_that_stays_silent_ends_with_its_name(bench_run, folder, capsys):
    status, _ = bench_run("B2", faults=[None, *[_row_3_dead] * 3])
    assert status == 1 and "row 3" in capsys.readouterr().err
    assert _names(folder) == {"wiring"}


def test_a_check_step_that_stays_wrong_is_kept_and_gets_no_verdict(bench_run, folder, capsys):
    # the rig may do what nobody foresaw: nothing must block the rest of the session
    status, rig = bench_run("B2", faults=[None] * 3 + [_no_disc] * 3)
    printed = capsys.readouterr().out
    assert status == 0 and rig.names == SETUP_B2 + LEANS[:1] * 3 + LEANS[1:]
    assert LEANS[0] in _names(folder)
    assert "kept as it is" in printed and "B2: no verdict, the report says why" in printed
    assert re.search(r"\| B2 \| au moins 70 % \| aucun disque entendu .*\| à refaire \|", printed)


def test_a_damaged_reply_is_never_kept(bench_run, folder, capsys):
    status, _ = bench_run("B2", faults=[None] * 3 + [_damaged] * 3)
    assert status == 1 and "damaged record on b2" in capsys.readouterr().err
    assert _names(folder) == set(SETUP_B2)


def test_a_weak_loop_stops_the_session_before_the_checks(bench_run, folder, capsys):
    def weak(rig, step, gain):
        return with_bad_joint(rig, "row 2", 25.0).record(step, gain)

    status, rig = bench_run("B3", faults=[weak] * 20)
    message = capsys.readouterr().err
    assert status == 1 and "row 2 answers" in message and "run --again" in message
    assert rig.names == ["wiring", *(f"reference-black_pawn_{n}" for n in (1, 2, 3, 4))]


def test_a_disc_left_beside_a_reference_stops_the_session(bench_run, folder, capsys):
    def beside(rig, step, gain):
        both = (*step.placed, Placed("black_pawn_1", "c2"))
        return rig.record(replace(step, placed=both), gain)

    status, _ = bench_run("B3", faults=[_sound, _sound, _sound, beside])
    message = capsys.readouterr().err
    assert status == 1 and "run black_pawn_3 --again" in message


def test_an_unplugged_board_ends_with_a_message(bench_run, folder, capsys):
    status, _ = bench_run("B2", faults=[None, None, None, None, _unplugged])
    message = capsys.readouterr().err
    assert status == 1 and "Input/output error" in message and "cable" in message
    assert _names(folder) == {*SETUP_B2, LEANS[0]}


def test_closing_the_input_stops_like_an_interruption(cfg, folder, monkeypatch, capsys):
    def closed(_):
        raise EOFError

    monkeypatch.setattr(loops, "Board", lambda cfg, port: _HandMovedRig(cfg))
    monkeypatch.setattr("builtins.input", closed)
    assert loops.main(["--session", str(folder), "run"]) == 130
    assert "recorded so far are kept" in capsys.readouterr().err


# ---- tuning ----------------------------------------------------------------


@pytest.fixture()
def tune(cfg, monkeypatch, capsys):
    """Runs the tune command on discs laid one after the other."""

    def run(piece, plays):
        rig, asked = make_simulated_rig(cfg), []
        left = list(plays)

        class Bench(_HandMovedRig):
            def scan(self, klass, gain, square=None):
                asked.append((klass, gain, square))
                step = replace(
                    reference_steps(cfg, CHECKS)[0], classes=(klass,), readings=1, square=square
                )
                return left[0](rig, step, gain)

        def answer(_):
            if asked:
                left.pop(0)
            return "" if left else "q"

        monkeypatch.setattr(loops, "Board", lambda cfg, port: Bench(cfg))
        monkeypatch.setattr("builtins.input", answer)
        return loops.main(["tune", piece]), capsys.readouterr().out, asked

    return run


def test_tune_reads_the_disc_on_b2_until_it_is_told_to_stop(cfg, tune):
    def low(rig, step, gain):
        return with_disc(rig, "black_pawn_1", own_hz=212.0e3).record(step, gain)

    status, printed, asked = tune("black_pawn", [low, low])
    assert status == 0 and printed.count("2.1 % low, remove 1 turn") == 2
    assert asked == [(BLACK_PAWN, 1, "b2")] * 2 * cfg.cross_loops.acceptance.reference_readings


def test_an_enter_pressed_too_early_does_not_answer_the_next_prompt(cfg, monkeypatch):
    # pressed twice, or while the last step was recorded: the terminal keeps it
    asked, (master, slave) = [], pty.openpty()

    class Bench(_HandMovedRig):
        def scan(self, klass, gain, square=None):
            asked.append(klass)
            return ""

    os.write(master, b"\n")
    over = threading.Event()

    def person():  # answers "q" to the prompt, whenever it comes
        while not over.wait(0.1):
            os.write(master, b"q\n")

    monkeypatch.setattr(loops, "Board", lambda cfg, port: Bench(cfg))
    with os.fdopen(slave) as terminal:
        monkeypatch.setattr(sys, "stdin", terminal)
        typing = threading.Thread(target=person)
        typing.start()
        try:
            assert loops.main(["tune", "black_pawn"]) == 0
        finally:
            over.set()
            typing.join()
    os.close(master)
    assert asked == []


def test_tune_goes_on_after_a_disc_that_does_not_ring_or_a_damaged_reply(tune):
    def absent(rig, step, gain):
        return rig.record(replace(step, placed=()), gain)

    status, printed, _ = tune("black_pawn", [absent, _damaged, _sound])
    assert status == 0
    assert "no ringdown near 217 kHz" in printed and "damaged record on b2" in printed
    assert re.search(r"in tune \(Q \d\d, \d+\.\d mV\)", printed)
