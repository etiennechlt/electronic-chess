"""Whole-board simulation of the crossed loops (ADR 0011)."""

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from chessboard_calc.__main__ import main
from chessboard_calc.config import PieceType
from chessboard_calc.crossloops import (
    Pieces,
    Stance,
    compare,
    draw_pieces,
    make_board_model,
    network_modes,
    piece_phasors,
    read_board,
    run_campaign,
    scan_time_s,
    simulate,
)
from chessboard_calc.loopdecode import EMPTY, demodulate, identify
from chessboard_calc.winding import disc_quality

BLACK_PAWN, BLACK_KNIGHT = 0, 1
WHITE_PAWN, WHITE_KING = 6, 11


def _with_larger_discs(cfg):
    """The same wire and slot, wound to the same 45 uH on 24 mm."""
    loops = cfg.cross_loops
    disc = loops.disc.model_copy(update={"turns": 34, "outer_d_mm": 24.0, "core_d_mm": 19.4})
    return cfg.model_copy(update={"cross_loops": loops.model_copy(update={"disc": disc})})


def _weaker_of_two_twins(cfg):
    """Least share of two black pawns leaning on each other, 30 mm apart,
    over the tunings the config accepts."""
    model, pitch = make_board_model(cfg), cfg.pitch.plateau_mm
    row, column, klass = np.array([3, 3]), np.array([3, 4]), np.full(2, BLACK_PAWN)
    own_hz, apart = model.listener.freqs_hz[klass], np.array([1.0, -1.0])
    tolerance = cfg.cross_loops.scan.tuning_tol_pct / 100.0
    shares = [
        read_board(
            model,
            Pieces(
                row=row,
                column=column,
                klass=klass,
                x_mm=(column + 0.5) * pitch + 10.0 * apart,
                y_mm=(row + 0.5) * pitch,
                lift_mm=np.zeros(2),
                own_hz=own_hz * (1.0 + detuning * apart),
                quality=model.listener.quality[klass],
            ),
        )[klass, row, column]
        for detuning in np.linspace(-tolerance, tolerance, 13)
    ]
    return float(np.min(shares))


def _centred(cfg, model, squares):
    """Perfect pieces {(row, column): class} in the middle of their squares."""
    rows, columns = (np.array(axis) for axis in zip(*squares, strict=True))
    klass, pitch = np.array(list(squares.values())), cfg.pitch.plateau_mm
    return Pieces(
        row=rows,
        column=columns,
        klass=klass,
        x_mm=(columns + 0.5) * pitch,
        y_mm=(rows + 0.5) * pitch,
        lift_mm=np.zeros(len(klass)),
        own_hz=model.listener.freqs_hz[klass],
        quality=model.listener.quality[klass],
    )


def test_two_coupled_twins_ring_at_two_split_frequencies():
    # f0 / sqrt(1 +- k) with f0 = 216.6 kHz and k = -1 %: 215.5 and 217.7 kHz
    factors = np.array([[1.0, -0.01], [-0.01, 1.0]])
    modes = network_modes(factors, np.full(2, 216.6e3), np.full(2, 1e6))
    ringing = np.sort(modes.poles.imag[modes.poles.imag > 0]) / (2 * np.pi)
    assert ringing == pytest.approx([215.53e3, 217.69e3], rel=1e-4)


def test_coupled_pieces_match_a_direct_integration_of_their_circuits(cfg):
    # Two black pawns coupled by -0.45 %, 1 % apart in tuning, driven unequally.
    listener = make_board_model(cfg).listener
    factors = np.array([[1.0, -0.0045], [-0.0045, 1.0]])
    own, quality, drive = np.array([216.6e3, 218.8e3]), np.array([36.0, 45.0]), np.array([1.0, 0.8])
    w0, w = 2 * np.pi * own, 2 * np.pi * listener.freqs_hz[BLACK_PAWN]
    burst_end = listener.burst_s[BLACK_PAWN]
    times = burst_end + listener.blanking_s + listener.time_s
    inverse = np.linalg.inv(factors)

    def slope(current, charge, source):
        return inverse @ (source - w0 / quality * current - w0 * w0 * charge)

    def circuit(t, state, driven):
        source = drive * np.cos(w * t) if driven else 0.0 * drive
        return np.concatenate([slope(state[:2], state[2:], source), state[:2]])

    options = {"rtol": 1e-9, "atol": 1e-16, "max_step": 1e-7}
    burst = solve_ivp(circuit, (0, burst_end), np.zeros(4), args=(True,), **options)
    free = solve_ivp(
        circuit, (burst_end, times[-1]), burst.y[:, -1], t_eval=times, args=(False,), **options
    )
    heard = np.array([slope(s[:2], s[2:], 0.0) for s in free.y.T]).T
    expected = demodulate(listener, BLACK_PAWN, heard)

    got = piece_phasors(listener, network_modes(factors, own, quality), drive[None, :])
    assert np.abs(got[BLACK_PAWN][:, 0] - expected).max() < 2e-3 * np.abs(expected).max()


def test_every_class_is_recognised_on_its_square_and_nowhere_else(cfg):
    # The closing side of a loop adds 10 % to its two end squares (law of Biot
    # and Savart on its four turns): the corner (0, 0) sits on two of them and
    # reads 22 % higher than inner squares.
    # A disc still answers faintly to the bursts of the next classes.
    model = make_board_model(cfg)
    squares = {(2 * (k // 4), 2 * (k % 4)): k for k in range(12)}
    shares = read_board(model, _centred(cfg, model, squares))
    expected = np.full((8, 8), EMPTY)
    for (row, column), klass in squares.items():
        expected[row, column] = klass
        ends = (row == 0) + (column == 0)
        assert shares[klass, row, column] == pytest.approx(0.945 * 1.105**ends, abs=0.025)
    assert np.array_equal(identify(shares, cfg.cross_loops.scan.presence_threshold), expected)


def test_pieces_lean_towards_the_edge_but_stay_on_their_square(cfg):
    rng = np.random.default_rng(1)
    pieces = draw_pieces(cfg, Stance.START, rng)
    assert len(pieces.klass) == 32
    pitch, bases = cfg.pitch.plateau_mm, cfg.cross_loops.base_d_mm
    lean = np.abs(pieces.x_mm - (pieces.column + 0.5) * pitch)
    pawns = np.isin(pieces.klass, [BLACK_PAWN, WHITE_PAWN])
    assert lean[pawns] == pytest.approx(10.0)  # 11 mm of play, capped at 10
    assert lean[~pawns].min() == pytest.approx((pitch - bases[PieceType.KING]) / 2)
    assert 0.01 < np.abs(pieces.own_hz / 216.6e3 - 1)[pieces.klass == BLACK_PAWN].max() <= 0.0151


def test_the_losses_of_a_piece_stay_around_those_of_its_winding(cfg):
    pieces = draw_pieces(cfg, Stance.START, np.random.default_rng(1))
    ratio = pieces.quality / disc_quality(cfg)[pieces.klass]
    assert 0.80 <= ratio.min() < 0.85 and 1.15 < ratio.max() <= 1.20


def test_starting_position_puts_white_on_the_first_two_rows(cfg):
    pieces = draw_pieces(cfg, Stance.START, np.random.default_rng(0))
    board = np.full((8, 8), EMPTY)
    board[pieces.row, pieces.column] = pieces.klass
    assert set(board[1]) == {WHITE_PAWN} and set(board[6]) == {BLACK_PAWN}
    assert board[0, 4] == WHITE_KING and board[7, 1] == BLACK_KNIGHT
    assert np.all(board[2:6] == EMPTY)


def test_comparison_counts_each_kind_of_error():
    truth = np.array([[3, EMPTY], [5, 7]])
    read = np.array([[3, 2], [EMPTY, 8]])
    errors = compare(truth, read)
    assert (errors.missed, errors.phantom, errors.misread) == (1, 1, 1)


def test_leaning_starting_positions_are_read_without_error(cfg):
    tally = simulate(cfg, Stance.START, boards=12, seed=5)
    assert (tally.boards, tally.missed, tally.phantom, tally.misread) == (12, 0, 0, 0)
    assert tally.weakest_piece > cfg.cross_loops.scan.presence_threshold > tally.strongest_empty


@pytest.mark.parametrize(
    "defect", [{"noise_pct": 40.0}, {"gain_pct": 60.0}, {"lift_mm": 8.0}, {"q_spread_pct": 90.0}]
)
def test_every_defect_of_the_config_weighs_on_the_boards(cfg, defect):
    # one left out by mistake would make the simulation approve anything
    loops = cfg.cross_loops
    tolerances = loops.tolerances.model_copy(update=defect)
    spoiled = cfg.model_copy(
        update={"cross_loops": loops.model_copy(update={"tolerances": tolerances})}
    )
    before, after = (simulate(c, Stance.START, boards=4, seed=5) for c in (cfg, spoiled))
    assert after.weakest_piece < before.weakest_piece - 0.10


def test_larger_discs_silence_their_neighbours(cfg):
    # A first version of this simulation ignored the coupling between pieces
    # and approved 24 mm discs. With it, close pawns take each other's energy.
    enough = cfg.cross_loops.acceptance.piece_min
    assert _weaker_of_two_twins(cfg) > enough + 0.10
    assert _weaker_of_two_twins(_with_larger_discs(cfg)) < enough - 0.10


def test_campaign_gives_the_same_tally_whatever_the_number_of_jobs(cfg):
    alone = run_campaign(cfg, Stance.RANDOM, boards=6, seed=3, jobs=1)
    shared = run_campaign(cfg, Stance.RANDOM, boards=6, seed=3, jobs=2)
    assert alone == shared
    assert alone.boards == 6


def test_the_time_of_a_scan_counts_the_columns_that_wait_for_a_converter(cfg):
    # 8 rows x 12 classes x 4 pairs of columns, each about 1.12 ms: burst, silence, 100 us, rest
    assert scan_time_s(cfg) == pytest.approx(384 * 1.12e-3, rel=0.01)
    crossed = cfg.cross_loops
    scan = crossed.scan.model_copy(update={"converters": 8})
    every_column = cfg.model_copy(update={"cross_loops": crossed.model_copy(update={"scan": scan})})
    assert scan_time_s(every_column) == pytest.approx(scan_time_s(cfg) / 4.0)


def test_command_prints_one_line_per_stance(capsys):
    assert main(["loops", "--boards", "1", "--jobs", "1"]) == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("| ")]
    assert [line.split("|")[1].strip() for line in lines[1:]] == ["start", "adverse", "random"]
