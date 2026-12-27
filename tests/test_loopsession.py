"""The folder of a session: never mixed, never half written, never lost."""

import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from loopfaults import aged, rewound

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "measurements"))

from loopsession import Session, SessionError, latest_folder  # noqa: E402
from loopsim import make_simulated_rig  # noqa: E402
from loopsteps import Placed, Step  # noqa: E402

BLACK_PAWN, WHITE_PAWN = 0, 6
STEP = Step("B2-toward-c2", (Placed("black_pawn_1", "b2", "c2"),), (BLACK_PAWN,), readings=2)
OTHER = Step("B3-surrounded", (Placed("black_pawn_1", "a2"),), (BLACK_PAWN,))


@pytest.fixture(scope="module")
def rig(cfg):
    return make_simulated_rig(cfg)


@pytest.fixture()
def folder(tmp_path):
    return tmp_path / "loops" / "2026-12-26"


@pytest.fixture()
def session(cfg, folder, rig):
    """A session on the board where one step is recorded."""
    session = Session.open(cfg, folder, source="board", gain=2)
    session.save(STEP, rig.record(STEP, 2))
    return session


def _files(folder):
    return sorted(str(path.relative_to(folder)) for path in folder.rglob("*") if path.is_file())


def test_a_step_is_read_back_as_it_was_recorded(session):
    assert session.has([STEP]) and not session.has([STEP, OTHER])
    scans = session.load([STEP])[STEP.name]
    assert [(scan.klass, scan.gain) for scan in scans] == [(BLACK_PAWN, 2)] * 2


def test_a_recording_says_where_it_comes_from_and_what_was_on_the_rig(session):
    note = session.path(STEP.name).read_text(encoding="ascii").splitlines()[0]
    assert note.startswith("# source=board gain=2 loops=4x34mm discs=58x0.2mm time=2")
    assert note.endswith("black_pawn_1 on b2, 10 mm toward c2")


def test_opening_a_session_writes_nothing(cfg, folder):
    assert Session.open(cfg, folder).gain == 1
    assert not folder.exists()


def test_a_session_is_opened_again_as_it_was_recorded(cfg, folder, session):
    found = Session.open(cfg, folder)
    assert (found.source, found.gain) == ("board", 2)


@pytest.mark.parametrize(
    ("asked", "message"),
    [({"source": "simulation"}, "from the board"), ({"gain": 4}, "gain of 2")],
)
def test_recordings_of_two_kinds_never_share_a_folder(cfg, folder, session, asked, message):
    with pytest.raises(SessionError, match=message):
        Session.open(cfg, folder, **asked)


@pytest.mark.parametrize(
    ("part", "change", "now"),
    [
        ("loop", {"mean_width_mm": 36.0}, "loops=4x36mm"),
        ("loop", {"turns": 5}, "loops=5x34mm"),
        ("disc", {"turns": 60}, "discs=60x0.2mm"),
        ("disc", {"wire_mm": 0.18}, "discs=58x0.18mm"),
    ],
)
def test_recordings_of_a_rig_wound_otherwise_are_refused(cfg, folder, session, part, change, now):
    # loops wound again the same day: the former recordings must not judge them
    with pytest.raises(SessionError, match=f"loops=4x34mm discs=58x0.2mm.*{now}.*--session"):
        Session.open(rewound(cfg, part, **change), folder)


def test_a_new_pass_mark_leaves_the_recordings_usable(cfg, folder, session):
    assert Session.open(rewound(cfg, "acceptance", snr_min_db=26.0), folder).gain == 2


def test_a_recording_made_before_what_it_is_measured_against_is_known(folder, session, rig):
    session.save(OTHER, rig.record(OTHER, 2))
    assert session.is_older(STEP.name, [OTHER.name])  # even within the same second
    aged(folder)
    session.save(OTHER, rig.record(OTHER, 2))
    assert session.is_older(STEP.name, [OTHER.name])
    assert not session.is_older(OTHER.name, [STEP.name])


def test_a_folder_already_mixed_is_refused(cfg, folder, session, rig):
    replace(session, source="simulation").save(OTHER, rig.record(OTHER, 2))
    with pytest.raises(SessionError, match="mixes"):
        Session.open(cfg, folder)


def test_a_file_that_is_no_recording_is_named(cfg, folder, session):
    (folder / "shopping.csv").write_text("wire,2\n", encoding="ascii")
    with pytest.raises(SessionError, match="shopping.csv"):
        Session.open(cfg, folder)


def test_a_file_given_as_the_folder_is_refused(cfg, tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("not a folder", encoding="ascii")
    with pytest.raises(SessionError, match="notes.txt"):
        Session.open(cfg, path)


def test_a_save_that_fails_leaves_the_former_recording(session, rig):
    before = session.path(STEP.name).read_bytes()
    for step in (STEP, OTHER):
        with pytest.raises(UnicodeEncodeError):
            session.save(step, rig.record(step, 2) + "\ufffd")
    assert session.path(STEP.name).read_bytes() == before
    assert not session.has([OTHER])


@pytest.mark.parametrize(
    ("before", "after"), [("\nb2,", "\nb2,7,"), ("# end", ""), ("# end", "# \ufffd")]
)
def test_a_damaged_recording_is_named_and_can_be_redone(session, before, after):
    path = session.path(STEP.name)
    path.write_text(path.read_text(encoding="ascii").replace(before, after), encoding="utf-8")
    with pytest.raises(SessionError, match="B2-toward-c2.csv.*[Dd]elete"):
        session.load([STEP])


def test_a_recording_of_another_question_is_refused(session):
    # its step changed in the code since: other class, or more readings
    for changed in (replace(STEP, classes=(WHITE_PAWN,)), replace(STEP, readings=3)):
        with pytest.raises(SessionError, match="not what was asked"):
            session.load([changed])


def test_replaced_recordings_are_moved_never_deleted(cfg, folder, session, rig):
    first = session.path(STEP.name).read_bytes()
    session.archive([STEP.name, OTHER.name])
    assert not session.has([STEP])
    session.save(STEP, rig.record(STEP, 2))
    session.archive([STEP.name])
    assert _files(folder) == [f"replaced-{n}/B2-toward-c2.csv" for n in (1, 2)]
    assert (folder / "replaced-1" / "B2-toward-c2.csv").read_bytes() == first
    assert Session.open(cfg, folder, "simulation", 8)  # nothing left to mix with


def test_archiving_nothing_leaves_no_empty_folder(folder, session):
    session.archive([OTHER.name])
    assert _files(folder) == ["B2-toward-c2.csv"]
    assert not list(folder.glob("replaced-*"))


def test_the_latest_session_is_the_one_recorded_last(cfg, tmp_path, session, rig):
    # by date of recording: a session may run past midnight or have its own name
    data = session.folder.parent
    named = Session.open(cfg, data / "essai-2", "board", 1)
    named.save(OTHER, rig.record(OTHER, 1))
    older = session.path(STEP.name)
    stamp = older.stat().st_mtime
    os.utime(named.path(OTHER.name), (stamp + 60, stamp + 60))
    assert latest_folder(data) == named.folder
    os.utime(older, (stamp + 120, stamp + 120))
    assert latest_folder(data) == session.folder


def test_no_session_yet_is_said_plainly(tmp_path):
    with pytest.raises(SessionError, match="nothing recorded"):
        latest_folder(tmp_path / "loops")
