"""The decoder shared by the simulation and the loop test: from sampled
ringdowns to a share of the centred piece, then to a piece class."""

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from chessboard_calc.loopdecode import (
    EMPTY,
    demodulate,
    identify,
    make_listener,
    mode_phasors,
    reference_phasors,
    signal_share,
)
from chessboard_calc.winding import disc_quality

BLACK_PAWN, WHITE_PAWN = 0, 6


def _ringdown(listener, freq_hz, quality, amplitude=1.0):
    t = listener.time_s
    decay = np.pi * freq_hz / quality
    return amplitude * np.exp(-decay * t) * np.cos(2 * np.pi * freq_hz * t)


def _heard_after_a_burst(cfg, listener, klass, own_hz, quality):
    """A lone resonator di/dt + (w0/Q) i + w0^2 q = cos(w t) during the burst,
    then free, integrated step by step. The loops hear di/dt."""
    scan, f_burst = cfg.cross_loops.scan, listener.freqs_hz[klass]
    w_burst, w0 = 2 * np.pi * f_burst, 2 * np.pi * own_hz
    burst_end = scan.burst_cycles / f_burst
    times = burst_end + scan.blanking_us * 1e-6 + listener.time_s

    def circuit(t, state, driven):
        current, charge = state
        drive = np.cos(w_burst * t) if driven else 0.0
        return [drive - w0 / quality * current - w0 * w0 * charge, current]

    options = {"rtol": 1e-9, "atol": 1e-16, "max_step": 1 / f_burst / 40}
    burst = solve_ivp(circuit, (0.0, burst_end), [0.0, 0.0], args=(True,), **options)
    free = solve_ivp(
        circuit, (burst_end, times[-1]), burst.y[:, -1], t_eval=times, args=(False,), **options
    )
    return -w0 / quality * free.y[0] - w0 * w0 * free.y[1]


def test_classes_are_ordered_from_the_black_pawn_to_the_white_king(cfg):
    # 45 uH with 12 nF, 3.9 nF and 1.5 nF: 216.6, 379.9 and 612.6 kHz
    freqs = make_listener(cfg).freqs_hz
    assert len(freqs) == 12
    assert freqs[[0, 6, 11]] / 1e3 == pytest.approx([216.6, 379.9, 612.6], abs=0.1)


def test_the_reference_of_each_class_has_the_losses_of_the_wound_disc(cfg):
    assert make_listener(cfg).quality == pytest.approx(disc_quality(cfg))


def test_rest_voltage_of_the_converter_input_is_ignored(cfg):
    # 0.3 V of bias is sixty times the detected signal of a black pawn
    listener = make_listener(cfg)
    ringdown = _ringdown(listener, listener.freqs_hz[BLACK_PAWN], 50.0, amplitude=0.009)
    plain = demodulate(listener, BLACK_PAWN, ringdown)
    biased = demodulate(listener, BLACK_PAWN, ringdown + 0.3)
    assert np.abs(demodulate(listener, BLACK_PAWN, np.full_like(ringdown, 0.3))).max() < 1e-12
    assert biased == pytest.approx(plain)


@pytest.mark.parametrize("offset_index", [0, 4, 6, 12])
def test_a_mistuned_piece_is_loudest_at_its_own_offset(cfg, offset_index):
    listener = make_listener(cfg)
    own = listener.freqs_hz[WHITE_PAWN] * (1.0 + listener.offsets[offset_index])
    phasors = demodulate(listener, WHITE_PAWN, _ringdown(listener, own, 50.0))
    assert np.abs(phasors).argmax() == offset_index


def test_mode_phasors_match_a_direct_integration_of_the_circuit(cfg):
    listener, own, quality = make_listener(cfg), 384.0e3, 40.0
    heard = _heard_after_a_burst(cfg, listener, WHITE_PAWN, own, quality)
    expected = demodulate(listener, WHITE_PAWN, heard)

    w0 = 2 * np.pi * own
    damping = -w0 / (2 * quality)
    ringing = np.sqrt(w0 * w0 - damping * damping)
    poles = np.array([damping + 1j * ringing, damping - 1j * ringing])
    residues = poles / np.array([2j * ringing, -2j * ringing])  # current per unit drive
    got = mode_phasors(listener, poles)[WHITE_PAWN] @ residues
    assert np.abs(got - expected).max() < 1e-3 * np.abs(expected).max()


@pytest.mark.parametrize(("klass", "offset_index"), [(BLACK_PAWN, 6), (WHITE_PAWN, 9)])
def test_a_reference_piece_reads_exactly_one(cfg, klass, offset_index):
    # index 9 is a piece tuned 1.5 % above its class
    listener = make_listener(cfg)
    quality = listener.quality[klass]
    own = listener.freqs_hz[klass] * (1.0 + listener.offsets[offset_index])
    phasors = demodulate(listener, klass, _heard_after_a_burst(cfg, listener, klass, own, quality))
    ratio = phasors / reference_phasors(listener)[klass]
    assert ratio[offset_index] == pytest.approx(1.0, abs=2e-3)


def test_share_undoes_the_leakage_and_keeps_the_sign():
    # Two loops each way. A piece on (0, 1) with unit phasor leaks -20 % into
    # the other row and -10 % into the other column; a second one is absent.
    rows = np.array([[1.0, -0.2], [-0.2, 1.0]])
    cols = np.array([[1.0, -0.1], [-0.1, 1.0]])
    reference = np.array([1j, 2.0, 1.0])  # per offset
    heard = np.outer(rows[:, 0], cols[:, 1])
    phasors = np.array([0.3, 2.0, 0.4])[:, None, None] * heard  # loudest at offset 1
    share = signal_share(phasors, reference, np.linalg.inv(rows), np.linalg.inv(cols))
    assert share == pytest.approx(np.array([[0.0, 1.0], [0.0, 0.0]]), abs=1e-12)
    flipped = signal_share(-phasors, reference, np.linalg.inv(rows), np.linalg.inv(cols))
    assert flipped[0, 1] == pytest.approx(-1.0)


def test_strongest_class_wins_and_leakage_never_counts():
    shares = np.array(
        [
            [[0.90, 0.05], [-0.80, 0.12]],
            [[0.30, 0.02], [-0.10, 0.40]],
        ]
    )
    assert identify(shares, threshold=0.13).tolist() == [[0, EMPTY], [EMPTY, 1]]
