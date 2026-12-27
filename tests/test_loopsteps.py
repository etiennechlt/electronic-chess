"""The steps of the loop test: which disc goes where, what is recorded."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "measurements"))

from loopsteps import (  # noqa: E402
    CHECKS,
    DISCS_OF,
    Placed,
    Step,
    check_steps,
    empty_step,
    instruction,
    reference_steps,
    rig_discs,
    wiring_step,
)

BLACK_PAWN, WHITE_PAWN, WHITE_KNIGHT, WHITE_KING = 0, 6, 7, 11


def test_discs_are_named_after_their_class(cfg):
    assert rig_discs(cfg) == {
        "black_pawn_1": BLACK_PAWN,
        "black_pawn_2": BLACK_PAWN,
        "black_pawn_3": BLACK_PAWN,
        "black_pawn_4": BLACK_PAWN,
        "white_pawn": WHITE_PAWN,
        "white_knight": WHITE_KNIGHT,
        "white_king": WHITE_KING,
    }


def test_every_disc_is_measured_alone_before_the_checks(cfg):
    steps = reference_steps(cfg, CHECKS)
    assert [step.placed[0].disc for step in steps] == list(rig_discs(cfg))
    assert {step.placed[0].square for step in steps} == {"b2"}
    assert set(DISCS_OF["B0"]) == set(rig_discs(cfg))


def test_only_the_discs_a_check_uses_are_asked_for(cfg):
    asked = [step.placed[0].disc for step in reference_steps(cfg, ("B6",))]
    assert asked == ["white_king"]


def test_swapped_wires_are_looked_for_on_a_corner(cfg):
    # b2 is the middle of the rig: nothing changes there when a and c are swapped
    step = wiring_step(cfg, "white_king")
    assert step.placed == (Placed("white_king", "a1"),)
    assert step.classes == (WHITE_KING,)


def test_the_empty_rig_is_heard_for_every_class_whatever_the_check(cfg):
    # other checks may join the session later, and share this recording
    assert empty_step(cfg).placed == ()
    assert set(empty_step(cfg).classes) == set(rig_discs(cfg).values())


def test_a_step_lists_the_scans_it_asks_for(cfg):
    step = Step("two-of-each", (), (WHITE_PAWN, WHITE_KNIGHT), readings=2)
    assert step.asked == (WHITE_PAWN, WHITE_PAWN, WHITE_KNIGHT, WHITE_KNIGHT)


def test_instructions_say_where_each_disc_goes(cfg):
    step = Step("B4-row", (Placed("black_pawn_2", "a2", "b2"), Placed("white_king", "c3")), (0,))
    text = instruction(cfg, step)
    assert "black_pawn_2 on a2, 10 mm toward b2" in text and "white_king centred on c3" in text
    assert "no disc" in instruction(cfg, Step("empty", (), (0,)))


def test_b0_only_needs_the_references(cfg):
    assert check_steps(cfg, "B0", None) == []


def test_b1_listens_to_every_class_even_those_not_wound(cfg):
    # an interference between two wound classes would only show once the board is built
    for step in check_steps(cfg, "B1", None):
        assert step.classes == tuple(range(12)) and step.square == "b2"
        assert [item.disc for item in step.placed] == ["black_pawn_1"]


def test_b5_plans_every_placement(cfg):
    steps = check_steps(cfg, "B5", None)
    assert len(steps) == len({step.name for step in steps}) == 20
    assert {step.classes for step in steps} == {(WHITE_PAWN, WHITE_KNIGHT)}
