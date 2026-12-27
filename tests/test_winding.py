"""Losses of a hand-wound disc, against tables, closed forms and a solver
that assumes nothing about where the current flows.

That solver cut every wire into 61 to 91 rings and found the current of
each one from their mutual inductances: its resistances are the ones
expected below.
"""

import math

import numpy as np
import pytest

from chessboard_calc.physics import MU0_H_PER_M, RHO_CU_OHM_M
from chessboard_calc.winding import (
    disc_quality,
    disc_winding,
    skin_factor,
    transverse_loss_w_per_m,
    turn_worth,
    wind,
    winding_inductance_uH,
    winding_resistance_ohm,
)

CLASS_HZ = (216.6e3, 379.9e3, 612.6e3)  # black pawn, white pawn, white king


@pytest.fixture(scope="module")
def thin():
    """58 turns of 0.20 mm wire, 0.25 mm with its enamel, in a 1 mm slot."""
    return wind(turns=58, core_d_mm=8.0, slot_mm=1.0, copper_mm=0.20, wire_mm=0.25)


@pytest.fixture(scope="module")
def thick():
    """The first disc of the plan: thicker wire, six turns side by side."""
    return wind(turns=69, core_d_mm=6.0, slot_mm=2.0, copper_mm=0.30, wire_mm=0.35)


@pytest.mark.parametrize(("x", "ratio"), [(2.0, 1.07816), (3.0, 1.31809), (5.0, 2.04272)])
def test_skin_effect_follows_the_published_table(x, ratio):
    # ber/bei tables: x = radius * sqrt(2 pi f mu0 / rho)
    freq_hz = 100e3
    radius_m = x / math.sqrt(2 * math.pi * freq_hz * MU0_H_PER_M / RHO_CU_OHM_M)
    assert skin_factor(2 * radius_m, freq_hz) == pytest.approx(ratio, abs=2e-5)


def test_a_thin_wire_crossed_by_a_field_loses_what_the_textbook_says():
    # pi w^2 B^2 d^4 / (128 rho), as long as the wire is thin for its frequency
    copper_m, freq_hz = 0.2e-3, 1e3
    expected = math.pi * (2 * math.pi * freq_hz) ** 2 * copper_m**4 / (128 * RHO_CU_OHM_M)
    assert transverse_loss_w_per_m(copper_m, freq_hz) == pytest.approx(expected, rel=1e-4)


def test_one_turn_has_the_inductance_of_the_textbook():
    # mu0 R (ln(8 R / a) - 1.75) with R = 10 mm and a = 0.5 mm: 0.04179 uH
    turn = wind(turns=1, core_d_mm=19.0, slot_mm=1.0, copper_mm=1.0, wire_mm=1.0)
    assert winding_inductance_uH(turn) == pytest.approx(0.04179, abs=1e-5)


def test_turns_fill_the_slot_layer_by_layer(thin):
    radius_mm, height_mm = 1e3 * thin.radius_m, 1e3 * thin.height_m
    assert len(radius_mm) == 58
    assert height_mm[:4] == pytest.approx([-0.375, -0.125, 0.125, 0.375])
    assert height_mm[4:7] == pytest.approx([-0.25, 0.0, 0.25])  # in the grooves below
    assert radius_mm[0] == pytest.approx(4.125)
    distance = np.hypot(
        radius_mm[:, None] - radius_mm[None, :], height_mm[:, None] - height_mm[None, :]
    )
    assert distance[~np.eye(58, dtype=bool)].min() == pytest.approx(0.25)


def test_a_wire_wider_than_the_slot_is_refused():
    with pytest.raises(ValueError, match="slot"):
        wind(turns=5, core_d_mm=8.0, slot_mm=0.2, copper_mm=0.20, wire_mm=0.25)


def test_inductance_matches_the_ring_by_ring_solver(thin):
    assert winding_inductance_uH(thin) == pytest.approx(45.52, rel=0.01)


@pytest.mark.parametrize(
    ("freq_hz", "ohm"), list(zip(CLASS_HZ, (1.995, 3.604, 6.671), strict=True))
)
def test_losses_match_the_ring_by_ring_solver(thin, freq_hz, ohm):
    assert winding_resistance_ohm(thin, freq_hz) == pytest.approx(ohm, rel=0.05)


@pytest.mark.parametrize(
    ("freq_hz", "ohm"), list(zip(CLASS_HZ, (3.747, 8.051, 13.493), strict=True))
)
def test_thick_wire_loses_six_to_twenty_four_times_its_copper_resistance(thick, freq_hz, ohm):
    assert winding_resistance_ohm(thick, freq_hz) == pytest.approx(ohm, rel=0.12)
    copper_ohm = RHO_CU_OHM_M * thick.length_m.sum() / (math.pi * (0.15e-3) ** 2)
    assert ohm / copper_ohm > 6.0


def test_the_disc_reaches_the_inductance_the_capacitors_assume(cfg):
    achieved = winding_inductance_uH(disc_winding(cfg))
    assert achieved == pytest.approx(cfg.resonator.L_target_uH, rel=0.02)


def test_the_disc_leaves_room_for_a_loose_hand(cfg):
    disc, winding = cfg.cross_loops.disc, disc_winding(cfg)
    wire_mm = disc.wire_mm + cfg.resonator.coil.insulation_extra_mm
    tight_mm = 2e3 * winding.radius_m.max() + wire_mm
    assert disc.outer_d_mm - 1.0 < tight_mm < disc.outer_d_mm - 0.4


def test_every_class_passes_b0_with_the_losses_the_simulation_accepts(cfg):
    kept = 1.0 - cfg.cross_loops.tolerances.q_spread_pct / 100.0
    assert kept * min(disc_quality(cfg)) > cfg.cross_loops.acceptance.quality_min


def test_the_last_turn_weighs_more_than_an_average_one(cfg):
    # f follows 1 / turns, or 1.72 % for one of 58, but the last turn is also the widest
    average = 1.0 / cfg.cross_loops.disc.turns
    assert average < turn_worth(cfg) < 1.15 * average


def test_quality_of_the_disc_in_every_class(cfg):
    # 2 pi f L / R with the resistances above: 30.7, 29.8 and 26.0
    quality = disc_quality(cfg)
    assert len(quality) == 12
    assert quality[[0, 6, 11]] == pytest.approx([30.7, 29.8, 26.0], rel=0.05)
