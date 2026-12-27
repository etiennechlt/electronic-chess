"""What the checks are measured against: the wires in their right place, each
disc alone on b2, the rig left empty. Whatever could not serve is refused
at the bench, by name, on recordings of the simulated rig.
"""

import re
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from loopfaults import rewired, shifted, with_bad_joint, with_disc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "measurements"))

from looplink import parse_scans  # noqa: E402
from loopreferences import (  # noqa: E402
    Bench,
    check_empty,
    check_wiring,
    expected_on_b2,
    make_reference,
    make_references,
    refuse_a_disc_left_beside,
    refuse_a_weak_loop,
    tuning_advice,
    tuning_report,
)
from loopsim import make_simulated_rig  # noqa: E402
from loopsteps import (  # noqa: E402
    CENTRE,
    CHECKS,
    Placed,
    Step,
    empty_step,
    reference_steps,
    wiring_step,
)

from chessboard_calc.loopdecode import demodulate  # noqa: E402
from chessboard_calc.looprig import RigDisc, RigFault, simulate_scan  # noqa: E402

BLACK_PAWN, WHITE_KING = 0, 11


@pytest.fixture(scope="module")
def bench(cfg):
    return Bench.from_config(cfg)


@pytest.fixture(scope="module")
def rig(cfg):
    return make_simulated_rig(cfg, seed=1)


# ---- what cannot serve as a reference --------------------------------------


def _reference(bench, rig, name, record=None, gain=1):
    (step,) = [s for s in reference_steps(bench.cfg, CHECKS) if s.placed[0].disc == name]
    text = (record or rig.record)(step, gain)
    return make_reference(bench, name, parse_scans(bench.cfg, text))


@pytest.mark.parametrize(
    ("asked", "laid", "seen"),
    [
        ("white_pawn", "white_knight", "white_knight"),
        ("white_knight", "white_pawn", "white_pawn"),
        ("white_king", "white_pawn", "white_pawn"),
    ],
)
def test_another_disc_is_refused_by_the_name_of_its_class(bench, rig, asked, laid, seen):
    swapped = replace(rig, discs={**rig.discs, asked: rig.discs[laid]})
    with pytest.raises(RigFault, match=f"{asked} rings .* like a {seen}"):
        _reference(bench, swapped, asked)


def test_a_disc_too_far_from_the_burst_to_answer_asks_for_its_class(bench, rig):
    # a quiet room lets its faint ringing through, and it is then named
    swapped = replace(rig, discs={**rig.discs, "black_pawn_1": rig.discs["white_pawn"]})
    with pytest.raises(RigFault, match="no disc heard.*check its class"):
        _reference(bench, replace(swapped, noise_v=1e-3), "black_pawn_1")


def test_a_disc_between_two_classes_is_not_called_another_piece(bench, rig):
    # turns to spare and a large capacitor: nearer the queen, of which this rig has none
    target_hz = bench.model.listener.freqs_hz[WHITE_KING]
    untuned = with_disc(rig, "white_king", own_hz=0.945 * target_hz)
    with pytest.raises(
        RigFault, match="white_king is out of tune .*remove 3 turns.*right disc, tune"
    ):
        _reference(bench, untuned, "white_king")


@pytest.mark.parametrize(("off", "advice"), [(-0.024, "remove 1 turn"), (0.030, "wind 2 turns")])
def test_a_disc_out_of_tune_is_refused_with_what_to_do(bench, rig, off, advice):
    target_hz = bench.model.listener.freqs_hz[BLACK_PAWN]
    detuned = with_disc(rig, "black_pawn_2", own_hz=target_hz * (1.0 + off))
    with pytest.raises(RigFault, match=f"black_pawn_2.*{advice}"):
        _reference(bench, detuned, "black_pawn_2")


def test_a_disc_tuned_to_the_limit_is_accepted(bench, rig, cfg):
    limit = 1.0 + cfg.cross_loops.scan.tuning_tol_pct / 100.0
    own_hz = bench.model.listener.freqs_hz[BLACK_PAWN] * limit
    tuned = with_disc(rig, "black_pawn_2", own_hz=own_hz)
    assert _reference(bench, tuned, "black_pawn_2").ringdown.own_hz == pytest.approx(
        own_hz, abs=300.0
    )


@pytest.mark.parametrize("codes", [-372, 4000])
def test_an_input_at_its_limit_is_refused(bench, rig, codes):
    # rest point lost, at 0 V or at the supply: half of every wave is cut
    def record(step, gain):
        return shifted(rig.record(step, gain), codes)

    with pytest.raises(RigFault, match="limit"):
        _reference(bench, rig, "black_pawn_1", record)


# ---- wiring and empty rig --------------------------------------------------


def _wired(rig, **order):
    return lambda step, gain: rewired(rig.record(step, gain), **order)


@pytest.mark.parametrize(
    ("order", "named"),
    [
        ({"columns": (2, 1, 0)}, "columns a and c"),
        ({"rows": (2, 1, 0)}, "rows 1 and 3"),
    ],
)
def test_swapped_outer_wires_are_named(bench, rig, order, named):
    step, record = wiring_step(bench.cfg, "black_pawn_1"), _wired(rig, **order)
    assert _reference(bench, rig, "black_pawn_1", record)  # unseen from b2
    check_wiring(bench, step, parse_scans(bench.cfg, rig.record(step, 1)))
    with pytest.raises(RigFault, match=named):
        check_wiring(bench, step, parse_scans(bench.cfg, record(step, 1)))


def test_a_middle_wire_swapped_shows_on_b2(bench, rig):
    with pytest.raises(RigFault, match="heard on a2.*columns a and b"):
        _reference(bench, rig, "black_pawn_1", _wired(rig, columns=(1, 0, 2)))


def test_a_disc_forgotten_on_the_empty_rig_is_noticed(bench, rig):
    step = empty_step(bench.cfg)
    references = {name: _reference(bench, rig, name) for name in ("black_pawn_1", "white_king")}
    check_empty(bench, parse_scans(bench.cfg, rig.record(step, 1)), references)
    left = replace(step, placed=(Placed("white_king", "c1"),))
    with pytest.raises(RigFault, match="still heard on c1"):
        check_empty(bench, parse_scans(bench.cfg, rig.record(left, 1)), references)


def test_a_wiring_step_without_its_disc_is_noticed(bench, rig):
    step = wiring_step(bench.cfg, "black_pawn_1")
    scans = parse_scans(bench.cfg, rig.record(replace(step, placed=()), 1))
    with pytest.raises(RigFault, match="no disc heard"):
        check_wiring(bench, step, scans)


# ---- all the references together -------------------------------------------


def _references(bench, rig, checks=CHECKS):
    texts = {step.name: rig.record(step, 1) for step in reference_steps(bench.cfg, checks)}
    return make_references(
        bench, {name: parse_scans(bench.cfg, text) for name, text in texts.items()}
    )


def test_a_disc_left_beside_another_during_its_reference_is_noticed(bench, rig):
    # of the same class, it makes one loop look wound backwards, for that reference only
    references = _references(bench, rig)
    refuse_a_disc_left_beside(references)
    steps = reference_steps(bench.cfg, CHECKS)
    (step,) = [step for step in steps if step.placed[0].disc == "black_pawn_2"]
    both = replace(step, placed=(*step.placed, Placed("black_pawn_1", "c2")))
    text = with_disc(rig, "black_pawn_1", quality=20.0).record(both, 1)  # louder, it is refused
    odd = make_reference(bench, "black_pawn_2", parse_scans(bench.cfg, text))
    with pytest.raises(RigFault, match="black_pawn_2 hears column c .*run black_pawn_2 --again"):
        refuse_a_disc_left_beside({**references, "black_pawn_2": odd})


def test_loops_wound_backwards_are_so_for_every_disc(bench, rig):
    backwards = replace(rig, gains=rig.gains * np.outer([1, -1, 1], [-1, 1, 1]))
    refuse_a_disc_left_beside(_references(bench, backwards))


@pytest.mark.parametrize(
    ("loop", "ohm"),
    [
        ("row 1", 30.0),
        ("row 2", 20.0),
        ("row 3", 30.0),
        ("column a", 350.0),
        ("column b", 700.0),
        ("column c", 350.0),
    ],
)
def test_a_weak_loop_is_named_from_the_references(bench, rig, loop, ohm):
    # every reference goes through row 2 and column b: weak, they make all the rest look loud
    refuse_a_weak_loop(bench, _references(bench, rig))
    with pytest.raises(RigFault, match=rf"^{loop} answers [3-7]\d% .*run --again"):
        refuse_a_weak_loop(bench, _references(bench, with_bad_joint(rig, loop, ohm)))


def test_loops_wound_by_hand_are_never_called_weak(bench, cfg):
    for seed in range(12):
        refuse_a_weak_loop(bench, _references(bench, make_simulated_rig(cfg, seed)))


def test_a_rig_as_noisy_as_b1_accepts_still_gives_references(bench, cfg):
    # 2 mV on the inputs, a tenth of a piece: the leakage the signs rest on is no larger
    for seed in range(4):
        noisy = replace(make_simulated_rig(cfg, seed), noise_v=2e-3)
        references = _references(bench, noisy)
        refuse_a_disc_left_beside(references)
        refuse_a_weak_loop(bench, references)


def test_too_few_discs_never_name_a_weak_loop(bench, rig):
    # how much one disc leaks depends on where it lies, to the millimetre
    weak = with_bad_joint(rig, "row 2", 20.0)
    refuse_a_weak_loop(bench, _references(bench, weak, checks=("B6",)))


# ---- what every class would give -------------------------------------------


def test_the_classes_not_wound_are_expected_as_loud_as_the_rig_makes_them(bench, rig):
    # four classes are wound, twelve are listened to; here the chain gives half the signal
    listener = bench.model.listener
    freqs_hz, quality = listener.freqs_hz, listener.quality
    exact = {
        name: replace(disc, own_hz=freqs_hz[disc.klass], quality=quality[disc.klass])
        for name, disc in rig.discs.items()
    }
    faint = replace(rig, discs=exact, gains=np.full((3, 3), 0.5), placing_mm=0.0)
    expected = expected_on_b2(bench, _references(bench, faint))
    assert sorted(expected) == list(range(12))
    for klass, level in expected.items():
        disc = RigDisc(klass, 75.0, 75.0, freqs_hz[klass], quality[klass])
        record = 0.5 * simulate_scan(rig.model, [disc], klass)[1, 1]
        heard = demodulate(listener, klass, record)[level.offset]
        assert abs(level.phasor) == pytest.approx(abs(heard), rel=0.04)


# ---- tuning ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("own_khz", "expected"),
    [
        (208.9, "3.5 % low, remove 1 turn"),  # 1.9 turns: one, then read again
        (208.3, "3.8 % low, remove 2 turns"),
        (212.7, "1.8 % low, remove 1 turn"),
        (213.6, "1.4 % low, in tune"),
        (219.6, "1.4 % high, in tune"),
        # wound with two turns to spare, a disc starts low: high, its capacitor is doubtful
        (220.6, "1.9 % high, check its capacitor, then wind 1 turn more"),
        (224.6, "3.7 % high, check its capacitor, then wind 2 turns more"),
    ],
)
def test_tuning_advice_never_removes_a_turn_too_many(cfg, own_khz, expected):
    # one turn of 58 is worth 1.8 %
    advice = tuning_advice(cfg, 216.58e3, own_khz * 1e3)
    assert advice.startswith(f"{own_khz} kHz for 216.6 kHz") and expected in advice


@pytest.mark.parametrize("own_khz", [197.1, 238.0])
def test_no_turn_is_wound_or_removed_on_the_disc_of_a_neighbour_class(cfg, own_khz):
    # 9 or 10 % away: following a winding order would spoil a good disc
    advice = tuning_advice(cfg, 216.58e3, own_khz * 1e3)
    assert "too far for a few turns: check which disc is on b2, and its capacitor" in advice


def _tuning_report(bench, rig, placed=True, gain=1, codes=0):
    laid = (Placed("white_king", CENTRE),) if placed else ()
    readings = bench.cfg.cross_loops.acceptance.reference_readings  # as the tune command does
    step = Step("tune", laid, (WHITE_KING,), readings, square=CENTRE)
    text = shifted(rig.record(step, gain), codes)
    return tuning_report(bench, WHITE_KING, parse_scans(bench.cfg, text))


def test_tuning_tells_the_turns_to_remove_and_the_quality(bench, rig):
    target_hz = bench.model.listener.freqs_hz[WHITE_KING]
    text = _tuning_report(bench, with_disc(rig, "white_king", own_hz=0.967 * target_hz))
    assert re.search(r"3\.[23] % low, remove 1 turn \(Q 2\d, \d+\.\d mV\)$", text)


def test_a_disc_that_loses_too_much_is_known_while_tuning(bench, rig):
    # thick wire or a bad joint: known before the other discs are wound
    assert re.search(
        r"\(Q 1[45], below 19: .*wire",
        _tuning_report(bench, with_disc(rig, "white_king", quality=15.0)),
    )


def test_tuning_an_absent_disc_says_what_to_look_at(bench, rig):
    with pytest.raises(RigFault, match="no ringdown near 613 kHz.*capacitor"):
        _tuning_report(bench, rig, placed=False)


def test_tuning_at_the_limit_of_the_input_is_refused(bench, rig):
    with pytest.raises(RigFault, match="limit"):
        _tuning_report(bench, rig, codes=-372)
