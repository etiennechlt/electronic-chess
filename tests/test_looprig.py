"""Circuit model of the hand-wound rig, and what a scan of it means.

The voltages expected here were computed with ngspice on the same circuit
(three driven loops, coupled discs, three loops into 100 ohm and 1 nF),
sampled at the instants of the converter. They hold for the first disc
and loops of the plan, given the Q written next to them.
"""

import numpy as np
import pytest

from chessboard_calc.looprig import (
    RigDisc,
    RigFault,
    burst_ticks,
    calibrate,
    digitize,
    make_rig_model,
    rig_shares,
    signal_over_metal,
    simulate_scan,
    to_volts,
)

BLACK_PAWN, WHITE_PAWN, WHITE_KNIGHT, WHITE_KING = 0, 6, 7, 11
A, B, C = 25.0, 75.0, 125.0  # centres of the squares, mm


@pytest.fixture(scope="module")
def rig(cfg):
    return make_rig_model(cfg)


@pytest.fixture(scope="module")
def spiced(cfg):
    """The rig as ngspice knew it."""
    crossed = cfg.cross_loops
    first = {"turns": 69, "wire_mm": 0.30, "core_d_mm": 6.0, "height_mm": 2.0}
    disc = crossed.disc.model_copy(update=first)
    loop = crossed.loop.model_copy(update={"mean_width_mm": 30.0})
    crossed = crossed.model_copy(update={"disc": disc, "loop": loop})
    return make_rig_model(cfg.model_copy(update={"cross_loops": crossed}))


def _pawn(x=B, y=B, own_hz=216_580.0, quality=30.0):
    return RigDisc(klass=BLACK_PAWN, x_mm=x, y_mm=y, own_hz=own_hz, quality=quality)


def test_burst_periods_are_whole_ticks_of_the_core_clock(cfg):
    # 170 MHz over 216.58 kHz and 612.59 kHz: 784.9 and 277.5 ticks
    ticks = burst_ticks(cfg)
    assert (len(ticks), ticks[BLACK_PAWN], ticks[WHITE_KING]) == (12, 785, 278)


def test_centred_pawn_matches_ngspice(spiced):
    volts = simulate_scan(spiced, [_pawn(quality=43.0)], BLACK_PAWN) * 1e3
    own = [-7.263, -8.990, -7.489, -3.341, 1.939, 6.452, 8.603, 7.657]
    leak = [0.803, 0.964, 0.780, 0.320, -0.247, -0.718, -0.927, -0.802]
    assert volts[1, 1, :8] == pytest.approx(own, abs=0.06)
    assert volts[1, 0, :8] == pytest.approx(leak, abs=0.02)
    assert volts[1, 1].std() == pytest.approx(3.5355, rel=0.01)


def test_white_king_matches_ngspice(spiced):
    own_hz = spiced.listener.freqs_hz[WHITE_KING]
    volts = simulate_scan(spiced, [RigDisc(WHITE_KING, B, B, own_hz, 106.0)], WHITE_KING) * 1e3
    own = [-19.198, -4.092, 20.087, -1.934, -19.173, 7.588, 16.599, -12.382]
    assert volts[1, 1, :8] == pytest.approx(own, abs=0.25)


def test_two_close_pawns_match_ngspice(spiced):
    # 30 mm apart and 1.1 % apart in tuning: their coupling shapes the sum
    pair = [_pawn(x=60.0, quality=43.0), _pawn(x=90.0, own_hz=219_000.0, quality=43.0)]
    volts = simulate_scan(spiced, pair, BLACK_PAWN) * 1e3
    own = [-4.985, -5.438, -3.918, -1.005, 2.226, 4.602, 5.277, 4.033]
    assert volts[1, 1, :8] == pytest.approx(own, abs=0.06)
    assert volts[1].std(axis=1) == pytest.approx([0.904, 2.022, 0.958], rel=0.02)


def test_empty_rig_is_silent_once_the_burst_has_died_out(rig):
    for klass in (BLACK_PAWN, WHITE_KING):
        assert np.abs(simulate_scan(rig, [], klass)).max() < 1e-6


def _noisy(scan, noise_v, count=10, seed=0):
    """That scan recorded several times through a noisy input."""
    return scan + np.random.default_rng(seed).normal(0.0, noise_v, (count, *scan.shape))


def test_calibration_makes_the_reference_disc_read_one(rig):
    reference = simulate_scan(rig, [_pawn()], BLACK_PAWN)
    shares = rig_shares(rig, reference, calibrate(rig, reference[None], BLACK_PAWN))
    assert shares[1, 1] == pytest.approx(1.0)
    assert np.abs(np.delete(shares.ravel(), 4)).max() < 0.05


def test_calibration_absorbs_gain_delay_and_reversed_loops(rig):
    # Half the signal, a converter 0.4 us late, row 1 and column c wound
    # backwards: the shares must not move.
    signs = np.outer([-1, 1, 1], [1, 1, -1])[..., None]

    def measured(discs):
        return 0.5 * signs * simulate_scan(rig, discs, BLACK_PAWN, start_delay_s=0.4e-6)

    moved = [_pawn(x=B + 10.0)]
    ideal = rig_shares(
        rig,
        simulate_scan(rig, moved, BLACK_PAWN),
        calibrate(rig, simulate_scan(rig, [_pawn()], BLACK_PAWN)[None], BLACK_PAWN),
    )
    calibration = calibrate(rig, measured([_pawn()])[None], BLACK_PAWN)
    assert calibration.reversed_loops == ("row 1", "column c")
    assert rig_shares(rig, measured(moved), calibration) == pytest.approx(ideal, abs=0.02)


def test_calibration_keeps_how_strongly_each_loop_answers(rig):
    reference = simulate_scan(rig, [_pawn()], BLACK_PAWN)
    plain = calibrate(rig, reference[None], BLACK_PAWN)
    uneven = reference * np.outer([-0.6, 1.0, 1.0], [1.0, 1.0, 1.3])[..., None]
    calibration = calibrate(rig, uneven[None], BLACK_PAWN)
    assert calibration.rows / plain.rows == pytest.approx([-0.6, 1.0, 1.0])
    assert calibration.columns / plain.columns == pytest.approx([1.0, 1.0, 1.3])
    assert calibration.reversed_loops == ("row 1",)


def test_calibration_names_a_loop_that_does_not_answer(rig):
    reference = simulate_scan(rig, [_pawn()], BLACK_PAWN)
    reference[2] *= 0.01
    with pytest.raises(RigFault, match="row 3.*connections"):
        calibrate(rig, _noisy(reference, 0.5e-3), BLACK_PAWN)


@pytest.mark.parametrize("seed", range(4))
def test_noise_is_not_mistaken_for_a_bad_connection(rig, seed):
    # sound wiring, but noise as large as the signal of the disc itself
    reference = simulate_scan(rig, [_pawn()], BLACK_PAWN)
    with pytest.raises(RigFault, match="noise.*--gain") as fault:
        calibrate(rig, _noisy(reference, 20e-3, seed=seed), BLACK_PAWN)
    assert "connections" not in str(fault.value)


@pytest.mark.parametrize(
    ("rows", "columns", "named"),
    [
        ([1, -1, 1], [1, 1, 1], ("row 2",)),
        ([1, 1, 1], [1, -1, 1], ("column b",)),
        ([-1, 1, -1], [1, 1, -1], ("row 2", "column c")),
    ],
)
def test_a_middle_loop_wound_backwards_is_named_alone(rig, rows, columns, named):
    # two outer loops against the middle one: one mistake is likelier than two
    signs = np.outer(rows, columns)[..., None]
    reference = signs * simulate_scan(rig, [_pawn()], BLACK_PAWN)
    calibration = calibrate(rig, reference[None], BLACK_PAWN)
    assert calibration.reversed_loops == named
    assert rig_shares(rig, reference, calibration)[1, 1] == pytest.approx(1.0)


def test_calibration_says_where_a_misplaced_disc_is_heard(rig):
    elsewhere = simulate_scan(rig, [_pawn(x=C)], BLACK_PAWN)
    with pytest.raises(RigFault, match="heard on c2, not on b2.*columns b and c"):
        calibrate(rig, _noisy(elsewhere, 0.5e-3), BLACK_PAWN)


def test_calibration_refuses_an_empty_b2(rig, cfg):
    silence = np.zeros((3, 3, len(rig.listener.time_s)))
    with pytest.raises(RigFault, match="no disc heard"):
        calibrate(rig, _noisy(silence, 0.5e-3), BLACK_PAWN)


def test_white_pawn_and_knight_next_to_each_other_keep_their_class(rig):
    freqs = rig.listener.freqs_hz
    pawn = RigDisc(WHITE_PAWN, B, B, freqs[WHITE_PAWN], 30.0)
    knight = RigDisc(WHITE_KNIGHT, B, B, freqs[WHITE_KNIGHT], 29.0)
    pair = [pawn, RigDisc(WHITE_KNIGHT, C, B, freqs[WHITE_KNIGHT], 29.0)]
    for klass, lone, own_column, other_column in (
        (WHITE_PAWN, pawn, 1, 2),
        (WHITE_KNIGHT, knight, 2, 1),
    ):
        calibration = calibrate(rig, simulate_scan(rig, [lone], klass)[None], klass)
        shares = rig_shares(rig, simulate_scan(rig, pair, klass), calibration)
        assert shares[1, own_column] > 0.75
        assert shares[1, other_column] < 0.0


def test_converter_codes_carry_the_rest_voltage_and_the_gain(cfg):
    # 0.3 V over 3.3 V on 12 bits is 372.4 codes; 10 mV adds 12.4, times 8
    quiet = np.random.default_rng(0)
    volts = np.full((3, 3, 4), 0.010)
    plain = digitize(cfg, volts, quiet, noise_v=0.0)
    assert np.all(plain == 385)
    assert np.all(digitize(cfg, volts, quiet, gain=8, noise_v=0.0) == 3078)
    assert to_volts(cfg, plain, gain=1) == pytest.approx(0.310, abs=0.0005)
    assert to_volts(cfg, np.array([3078]), gain=8) == pytest.approx(0.310, abs=0.0001)


def test_metal_against_the_loops_silences_them_and_far_metal_does_nothing(cfg):
    left = [signal_over_metal(cfg, sheet_mm) for sheet_mm in (0.5, 5.0, 10.0, 20.0, 50.0, 200.0)]
    assert left == sorted(left)
    assert left[0] < 0.03
    assert left[-1] == pytest.approx(1.0, abs=0.01)


def test_metal_must_lie_below_the_loops(cfg):
    with pytest.raises(ValueError, match="below"):
        signal_over_metal(cfg, 0.0)
