"""Verdicts of the loop test, on sessions recorded from the simulated rig:
a sound rig passes every check, each fault of the design fails the check
meant to catch it, and a fault of the bench is named without any verdict.
"""

import re
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from loopfaults import shifted, with_cut_loop, with_disc, with_tone

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "measurements"))

from loopchecks import judge, pending  # noqa: E402
from looplink import parse_scans  # noqa: E402
from loopreferences import Bench, make_references, widest_pair  # noqa: E402
from loopsim import make_simulated_rig  # noqa: E402
from loopsteps import CHECKS, Placed, check_steps, reference_steps  # noqa: E402

from chessboard_calc.looprig import LOOP_NAMES  # noqa: E402

WHITE_KING = 11
FRENCH_LOOPS = ("rangée 1", "rangée 2", "rangée 3", "colonne a", "colonne b", "colonne c")


@pytest.fixture(scope="module")
def bench(cfg):
    return Bench.from_config(cfg)


@pytest.fixture(scope="module")
def rig(cfg):
    return make_simulated_rig(cfg, seed=1)


@pytest.fixture(scope="module")
def steady(rig):
    """The same rig, its discs always laid right on their marks."""
    return replace(rig, placing_mm=0.0)


@pytest.fixture(scope="module")
def spread(rig):
    """The rig with its four pawns tuned apart, all within the tolerance."""
    own_hz = {1: 217_000.0, 2: 215_100.0, 3: 216_800.0, 4: 218_200.0}
    tuned = {
        f"black_pawn_{i}": replace(rig.discs["black_pawn_1"], own_hz=own_hz[i]) for i in own_hz
    }
    return replace(rig, discs={**rig.discs, **tuned})


def _session(bench, record, checks, gain=1):
    """References and outcomes of the checks, as a guided session gets them."""

    def scans(step):
        return parse_scans(bench.cfg, record(step, gain))

    recordings = {step.name: scans(step) for step in reference_steps(bench.cfg, checks)}
    references = make_references(bench, recordings)
    outcomes = {}
    for check in checks:
        steps = check_steps(bench.cfg, check, widest_pair(references))
        recordings = {step.name: scans(step) for step in steps}
        outcomes[check] = judge(bench, check, recordings, references)
    return references, outcomes


def _outcome(bench, record, check):
    return _session(bench, record, (check,))[1][check]


def _altered(rig, names, change):
    """Records like the rig, except for the steps in `names`: those are
    recorded by `change(step)`, given as (rig, step)."""

    def record(step, gain):
        used, played = change(step) if step.name in names else (rig, step)
        return used.record(played, gain)

    return record


def _moved(step, **squares):
    """The same step with some discs laid on other squares."""
    placed = [replace(i, square=squares.get(i.disc, i.square), toward=None) for i in step.placed]
    return replace(step, placed=tuple(placed))


@pytest.fixture(scope="module")
def sound(bench, steady):
    return _session(bench, steady.record, CHECKS)


# ---- a sound rig -----------------------------------------------------------


def test_a_sound_rig_passes_every_check(sound):
    _, outcomes = sound
    assert {check: outcome.passed for check, outcome in outcomes.items()} == dict.fromkeys(
        CHECKS, True
    )


def test_references_give_the_own_frequency_of_each_disc(rig, sound):
    references, _ = sound
    for name, reference in references.items():
        disc = rig.discs[name]
        assert reference.ringdown.own_hz == pytest.approx(disc.own_hz, abs=300.0)
        assert reference.ringdown.quality == pytest.approx(disc.quality, rel=0.1)
        assert reference.calibration.reversed_loops == ()


def test_measured_values_agree_with_the_circuit_model(sound):
    # the same arrangements solved without noise, for discs at their nominal Q:
    # 0.94 to 1.10 for a leaning pawn, -0.37 and 0.90 around b2, 0.83 to 0.90
    # side by side, the more alike the two pawns the less
    _, outcomes = sound
    values = {check: outcome.values for check, outcome in outcomes.items()}
    assert 20.0 < values["B0"]["quality_min"] < values["B0"]["quality_max"] < 40.0
    assert 29.0 < values["B1"]["snr_db"] < 34.0
    assert values["B1"]["signal"] == pytest.approx(1.0, abs=0.02)
    assert values["B2"]["piece_min"] == pytest.approx(0.94, abs=0.04)
    assert values["B2"]["piece_max"] == pytest.approx(1.10, abs=0.04)
    assert values["B3"]["empty"] == pytest.approx(-0.37, abs=0.05)
    assert values["B3"]["piece_min"] == pytest.approx(0.90, abs=0.06)
    assert values["B4"]["piece_min"] == pytest.approx(0.87, abs=0.06)
    assert values["B5"]["errors"] == 0
    assert values["B6"]["shift_hz"] < 200.0


def test_loops_wound_backwards_are_named_and_change_nothing(bench, steady):
    backwards = replace(steady, gains=steady.gains * np.outer([-1, 1, 1], [1, 1, -1]))
    references, outcomes = _session(bench, backwards.record, ("B2", "B3"))
    assert references["black_pawn_1"].calibration.reversed_loops == ("row 1", "column c")
    for check, sound in _session(bench, steady.record, ("B2", "B3"))[1].items():
        assert outcomes[check].passed
        expected = sound.values["piece_min"]
        assert outcomes[check].values["piece_min"] == pytest.approx(expected, abs=0.03)


def test_the_internal_amplifier_gives_the_same_verdicts(bench, rig, sound):
    _, outcomes = _session(bench, rig.record, ("B1", "B3"), gain=8)
    assert outcomes["B1"].passed and outcomes["B3"].passed
    assert outcomes["B1"].values["snr_db"] > sound[1]["B1"].values["snr_db"] + 10.0


def test_a_check_not_recorded_yet_shows_its_criterion_only(cfg, sound):
    for check, outcome in sound[1].items():
        waiting = pending(cfg, check)
        assert waiting.criterion == outcome.criterion
        assert (waiting.result, waiting.passed) == ("", None)


# ---- B0 and B1 -------------------------------------------------------------


def test_a_single_disc_that_loses_too_much_fails_b0(bench, rig):
    poor = with_disc(rig, "white_knight", quality=15.0)
    outcome = _outcome(bench, poor.record, "B0")
    assert outcome.passed is False and "cavalier blanc" in outcome.result
    assert outcome.values["quality_min"] == pytest.approx(15.0, rel=0.1)


def test_interference_fails_b1_and_names_the_situation(bench, rig):
    noisy = replace(rig, noise_v=6e-3)
    outcome = _outcome(bench, _altered(rig, {"B1-charger"}, lambda s: (noisy, s)), "B1")
    assert not outcome.passed and "chargeur" in outcome.result
    assert outcome.values["snr_db"] < 20.0


def test_interference_in_one_band_only_fails_b1(bench, rig):
    # the pawn lying on b2 is quiet, the band of the white king is not
    def record(step, gain):
        text = rig.record(step, gain)
        if step.name != "B1-mains":
            return text
        noisy = replace(rig, noise_v=8e-3).record(step, gain)
        parts = [t.split("# scan ") for t in (text, noisy)]
        return "# scan ".join(
            loud if f"class={WHITE_KING} " in loud else quiet
            for quiet, loud in zip(*parts, strict=True)
        )

    outcome = _outcome(bench, record, "B1")
    assert not outcome.passed and "roi blanc, secteur" in outcome.result


@pytest.mark.parametrize(
    ("hz", "piece"),
    [(262e3, "fou noir"), (290e3, "tour noire"), (500e3, "tour blanche"), (540e3, "dame blanche")],
)
def test_interference_between_the_wound_classes_fails_b1(bench, rig, hz, piece):
    # a switching converter at 4 mV: a third of such a piece, and no wound disc hears it
    def record(step, gain):
        text = rig.record(step, gain)
        return with_tone(text, bench.cfg, hz, 4e-3) if step.name == "B1-charger" else text

    outcome = _outcome(bench, record, "B1")
    assert outcome.passed is False and f"{piece}, chargeur USB" in outcome.result
    assert outcome.values["snr_db"] < 15.0


@pytest.mark.parametrize("left", [0.08, 0.6])
def test_a_signal_lost_in_one_situation_fails_b1(bench, rig, left):
    # a phone that smothers the rig: noise alone looks fine
    faint = replace(rig, gains=left * rig.gains)
    outcome = _outcome(bench, _altered(rig, {"B1-phone"}, lambda s: (faint, s)), "B1")
    assert outcome.passed is False and "téléphone" in outcome.result
    assert outcome.values["signal"] == pytest.approx(left, abs=0.02)


def test_a_dead_input_gives_no_verdict_on_b1(bench, rig):
    def record(step, gain):
        text = rig.record(step, gain)
        if step.name != "B1-battery":
            return text
        return "".join(_flat(line) for line in text.splitlines(keepends=True))

    outcome = _outcome(bench, record, "B1")
    assert (
        outcome.passed is None and "pion noir 1 non entendu sur b2 (B1-battery)" in outcome.result
    )


def _flat(line):
    if line.startswith("#"):
        return line
    square, *numbers = line.strip().split(",")
    return ",".join([square, *["372"] * (len(numbers) - 1), str(372 * (len(numbers) - 1))]) + "\r\n"


# ---- B2 to B4 --------------------------------------------------------------


@pytest.mark.parametrize("square", ["a2", "c2", "b1", "b3"])
def test_a_pawn_lost_in_one_direction_fails_b2(bench, rig, square):
    name = f"B2-toward-{square}"
    outcome = _outcome(bench, _altered(rig, {name}, lambda s: (_far(rig), s)), "B2")
    assert not outcome.passed and name in outcome.result


def _far(rig):
    return replace(rig, lean_mm=22.0)


def test_a_square_that_is_not_silent_fails_b3(bench, rig):
    intruder = replace(rig, discs={**rig.discs, "intruder": rig.discs["black_pawn_1"]})

    def crowd(step):
        return intruder, replace(step, placed=(*step.placed, Placed("intruder", "b2")))

    outcome = _outcome(bench, _altered(rig, {"B3-surrounded"}, crowd), "B3")
    assert not outcome.passed and outcome.values["empty"] > 0.10


def test_one_faint_pawn_fails_b3_though_b2_is_silent(bench, rig):
    faint = with_disc(rig, "black_pawn_3", quality=10.0)
    outcome = _outcome(bench, _altered(rig, {"B3-surrounded"}, lambda s: (faint, s)), "B3")
    assert outcome.passed is False and "pion noir 3" in outcome.result
    assert outcome.values["empty"] < 0.0


@pytest.mark.parametrize("name", ["B4-row", "B4-column"])
def test_two_pawns_that_silence_each_other_fail_b4(bench, rig, name):
    silenced = replace(
        rig, discs={disc: replace(made, quality=14.0) for disc, made in rig.discs.items()}
    )
    outcome = _outcome(bench, _altered(rig, {name}, lambda s: (silenced, s)), "B4")
    assert outcome.passed is False and name in outcome.result


def test_b4_would_have_caught_the_larger_disc(cfg):
    # 24 mm, the same wire and slot: the disc the decision document rejects
    crossed = cfg.cross_loops
    large = {"turns": 34, "outer_d_mm": 24.0, "core_d_mm": 19.4}
    crossed = crossed.model_copy(update={"disc": crossed.disc.model_copy(update=large)})
    larger = cfg.model_copy(update={"cross_loops": crossed})
    for seed in range(3):
        record = make_simulated_rig(larger, seed=seed).record
        assert _outcome(Bench.from_config(larger), record, "B4").passed is False


def test_b4_uses_the_two_pawns_furthest_apart_in_frequency(bench, spread):
    steps = reference_steps(bench.cfg, ("B4",))
    recordings = {step.name: parse_scans(bench.cfg, spread.record(step, 1)) for step in steps}
    pair = widest_pair(make_references(bench, recordings))
    assert pair == ("black_pawn_2", "black_pawn_4")
    assert {item.disc for item in check_steps(bench.cfg, "B4", pair)[0].placed} == set(pair)


# ---- faults of the bench: named, and no verdict ----------------------------


def _checked_on(rig, other, check):
    """References from one rig, the steps of a check from another one."""
    return lambda step, gain: (other if step.name.startswith(check) else rig).record(step, gain)


@pytest.mark.parametrize("check", ["B2", "B3", "B4", "B5"])
@pytest.mark.parametrize(("loop", "french"), list(zip(LOOP_NAMES, FRENCH_LOOPS, strict=True)))
def test_a_loop_that_comes_loose_is_named(bench, rig, check, loop, french):
    # it would fail B3 or B4, and send people winding wider loops
    record = _checked_on(rig, with_cut_loop(rig, loop), check)
    outcome = _outcome(bench, record, check)
    assert outcome.passed is None and outcome.result.startswith(f"{french} muette ({check}")


@pytest.mark.parametrize("noise_v", [1e-3, 2e-3])
def test_a_faint_loop_is_not_called_silent_under_noise(bench, rig, noise_v):
    # leaning away, the pawn leaks 5 % into row 3; the noise of ten scans is nearly as much
    faint = replace(rig, gains=rig.gains * np.array([[1.0], [1.0], [0.9]]), noise_v=noise_v)
    for _ in range(12):
        outcome = _outcome(bench, faint.record, "B2")
        assert outcome.passed is True, outcome.result


@pytest.mark.parametrize(
    ("check", "loop"), [("B2", "row 2"), ("B2", "column b"), ("B3", "row 3"), ("B4", "column a")]
)
def test_a_loop_cut_over_a_disc_is_no_failure_under_heavy_noise(bench, rig, check, loop):
    # 2 mV: the most that B1 accepts, 10 % of a pawn in a single scan
    noisy = replace(rig, noise_v=2e-3)
    cut = _checked_on(noisy, with_cut_loop(noisy, loop), check)
    for _ in range(6):
        outcome = _outcome(bench, cut, check)
        assert outcome.passed is None and "fil débranché" in outcome.result, outcome


@pytest.mark.parametrize("noise_v", [None, 2e-3])
def test_forgotten_discs_are_told_whatever_the_noise(bench, rig, noise_v):
    noisy = replace(rig, noise_v=noise_v)
    bare = _checked_on(noisy, replace(noisy, gains=0.0 * noisy.gains), "B3")
    for _ in range(6):
        assert _outcome(bench, bare, "B3").result.startswith("aucun disque entendu (B3-surrounded)")


@pytest.mark.parametrize("noise_v", [None, 1e-3])
@pytest.mark.parametrize(
    ("name", "gone"),
    [("B3-surrounded", 3), ("B4-row", 0), ("B4-column", 1), ("B5-knight-pawn-centred-2", 0)],
)
def test_one_disc_forgotten_among_others_is_no_failure(bench, rig, name, gone, noise_v):
    # its neighbours still leak into its loops, which are not silent
    noisy = replace(rig, noise_v=noise_v)

    def forget(step):
        return noisy, replace(step, placed=step.placed[:gone] + step.placed[gone + 1 :])

    outcome = _outcome(bench, _altered(noisy, {name}, forget), name[:2])
    assert outcome.passed is None and name in outcome.result, outcome
    assert re.search("non entendu sur|disque oublié", outcome.result)


def test_a_step_without_its_discs_says_so(bench, rig):
    bare = _altered(rig, {"B2-toward-c2"}, lambda s: (rig, replace(s, placed=())))
    outcome = _outcome(bench, bare, "B2")
    assert outcome.passed is None
    assert outcome.result.startswith("aucun disque entendu (B2-toward-c2)")


def _exchanged(rig, first, second):
    discs = {**rig.discs, first: rig.discs[second], second: rig.discs[first]}
    return replace(rig, discs=discs)


@pytest.mark.parametrize(
    ("check", "pair", "told"),
    [
        ("B2", ("black_pawn_1", "black_pawn_4"), "pion noir 1 sonne à 218,"),
        ("B3", ("black_pawn_2", "black_pawn_4"), "pion noir 2 et pion noir 4 échangés"),
        ("B3", ("black_pawn_1", "black_pawn_3"), None),
        ("B4", ("black_pawn_2", "black_pawn_4"), "pion noir 2 et pion noir 4 échangés"),
    ],
)
def test_pawns_exchanged_since_their_references_are_named(bench, spread, check, pair, told):
    # 0.1 % apart, 1 and 3 cannot be told from one another, and hardly matter
    outcome = _outcome(bench, _checked_on(spread, _exchanged(spread, *pair), check), check)
    if told is None:
        assert outcome.passed is True
    else:
        assert outcome.passed is None and told in outcome.result


def test_pawns_in_their_place_are_never_called_exchanged(bench, spread):
    outcomes = _session(bench, spread.record, ("B2", "B3", "B4"))[1]
    assert all(outcome.passed for outcome in outcomes.values())


@pytest.mark.parametrize("check", ["B1", "B2", "B3", "B4"])
def test_a_piece_louder_than_its_reference_asks_for_a_new_one(bench, rig, check):
    # reference taken through a bad joint, mended since: everything reads twice as loud
    poor = replace(rig, gains=0.5 * rig.gains)

    def record(step, gain):
        return (poor if step.name.startswith("reference") else rig).record(step, gain)

    outcome = _outcome(bench, record, check)
    assert outcome.passed is None and "référence à refaire" in outcome.result


# ---- B5 and B6 -------------------------------------------------------------


def test_b5_counts_a_piece_read_as_another_and_names_the_step(bench, rig):
    wrong = {"B5-pawn-knight-centred-1", "B5-knight-pawn-leaning-3"}
    alike = with_disc(rig, "white_pawn", own_hz=rig.discs["white_knight"].own_hz)
    outcome = _outcome(bench, _altered(rig, wrong, lambda s: (alike, s)), "B5")
    assert outcome.passed is False and outcome.values["errors"] == 2
    assert all(name in outcome.result for name in wrong)


def test_b5_tells_an_order_forgotten_from_an_error_of_the_board(bench, rig):
    # the two discs change places halfway: the hand may go on as before
    other = {"white_pawn": "white_knight", "white_knight": "white_pawn"}

    def as_before(step):
        placed = tuple(replace(item, disc=other[item.disc]) for item in step.placed)
        return rig, replace(step, placed=placed)

    name = "B5-knight-pawn-centred-1"
    outcome = _outcome(bench, _altered(rig, {name}, as_before), "B5")
    assert outcome.passed is None
    assert outcome.result == f"cavalier blanc et pion blanc échangés ({name})"


@pytest.mark.parametrize("shown", ["faint", "phantom"])
def test_b5_looks_at_every_square(bench, rig, shown):
    # b2 is read right in both cases
    def spoil(step):
        if shown == "faint":
            return replace(rig, gains=rig.gains * [1.0, 1.0, 0.2]), step
        extra = Placed("black_pawn_1", "a3")
        crowd = replace(rig, discs={**rig.discs, "black_pawn_1": rig.discs["white_knight"]})
        return crowd, replace(step, placed=(*step.placed, extra))

    outcome = _outcome(bench, _altered(rig, {"B5-pawn-knight-centred-2"}, spoil), "B5")
    assert outcome.passed is False and outcome.values["errors"] == 1


def test_b6_never_blames_the_cell_for_the_noise_of_the_converter(bench, cfg):
    # ten readings only gave the king within 160 Hz: two sound rigs in 240 failed
    limit_hz = cfg.cross_loops.acceptance.cell_shift_max_hz
    for seed in range(8):
        outcome = _outcome(bench, make_simulated_rig(cfg, seed).record, "B6")
        assert outcome.passed and outcome.values["shift_hz"] < 0.3 * limit_hz


@pytest.mark.parametrize(("shift_hz", "passed"), [(400.0, True), (1600.0, False), (-1600.0, False)])
def test_b6_measures_what_the_cell_does(bench, rig, shift_hz, passed):
    moved = with_disc(rig, "white_king", own_hz=rig.discs["white_king"].own_hz + shift_hz)
    outcome = _outcome(bench, _altered(rig, {"B6-with-cell"}, lambda s: (moved, s)), "B6")
    assert outcome.passed is passed
    assert outcome.values["shift_hz"] == pytest.approx(abs(shift_hz), abs=250.0)


def test_b6_says_when_the_king_is_not_heard(bench, rig):
    bare = _altered(rig, {"B6-with-cell"}, lambda s: (rig, replace(s, placed=())))
    outcome = _outcome(bench, bare, "B6")
    assert outcome.passed is None
    assert outcome.result.startswith("roi blanc non entendu")


@pytest.mark.parametrize("wrong", [{"B6-with-cell"}, {"B6-without-cell", "B6-with-cell"}])
def test_b6_refuses_a_king_on_another_square(bench, rig, wrong):
    # left on b2 since its reference: its frequency never moves
    elsewhere = _altered(rig, wrong, lambda s: (rig, _moved(s, white_king="b2")))
    outcome = _outcome(bench, elsewhere, "B6")
    assert outcome.passed is None and "b2" in outcome.result


def test_b6_refuses_another_piece(bench, rig):
    other = replace(rig, discs={**rig.discs, "white_king": rig.discs["white_knight"]})
    both = {"B6-without-cell", "B6-with-cell"}
    outcome = _outcome(bench, _altered(rig, both, lambda s: (other, s)), "B6")
    assert outcome.passed is None and "référence" in outcome.result


# ---- every check -----------------------------------------------------------


@pytest.mark.parametrize("codes", [-372, 4000])
def test_a_check_recorded_at_the_limit_of_the_input_gives_no_verdict(bench, rig, codes):
    def record(step, gain):
        text = rig.record(step, gain)
        return shifted(text, codes) if step.name == "B3-surrounded" else text

    outcome = _outcome(bench, record, "B3")
    assert outcome.passed is None
    assert "écrêté" in outcome.result and "B3-surrounded" in outcome.result


def test_a_share_just_under_its_limit_never_shows_the_limit(bench, steady, cfg):
    # 69.7 % rounded to 70 would read "70 %, échoué"
    gain, limit = 4, cfg.cross_loops.acceptance.piece_min
    sound = _session(bench, steady.record, ("B2",), gain)[1]["B2"]
    weakest_step = sound.result.split()[-1]
    faint = replace(steady, gains=(limit - 0.005) / sound.values["piece_min"] * steady.gains)
    record = _altered(steady, {weakest_step}, lambda s: (faint, s))
    outcome = _session(bench, record, ("B2",), gain)[1]["B2"]
    assert limit - 0.01 < outcome.values["piece_min"] < limit
    assert outcome.passed is False and outcome.result.startswith(f"{100 * limit - 1:.0f} à")


@pytest.mark.parametrize(("quality", "shown", "passed"), [(18.9, "18", False), (19.1, "19", True)])
def test_a_value_just_under_its_limit_never_shows_the_limit(
    bench, rig, sound, quality, shown, passed
):
    # 18.9 rounded to 19 would read "19, échoué"
    names = [name for name in sound[0] if name != "white_king"]
    king = sound[0]["white_king"]
    king = replace(king, ringdown=replace(king.ringdown, quality=quality))
    outcome = judge(bench, "B0", {}, {**{name: sound[0][name] for name in names},
                                      "white_king": king})  # fmt: skip
    assert outcome.passed is passed and f"Q de {shown} à" in outcome.result
