"""Mutual inductances of the crossed loops, against closed forms worked out
by hand or a different physical route (never the module's own output)."""

import math

import numpy as np
import pytest
from scipy.integrate import dblquad
from scipy.special import ellipe, ellipk

from chessboard_calc.loopfield import (
    LoopSet,
    board_heights_mm,
    board_loops,
    disc_coupling,
    disc_mutual_uH,
    loop_disc_mutual_uH,
    loop_mutual_uH,
    make_disc,
    piece_disc,
    rectangle_bz,
    rig_heights_mm,
    rig_loops,
)

MU0_UH_PER_MM = 4.0e-4 * math.pi
SINGLE_TURN = LoopSet(count=3, pitch_mm=50.0, widths_mm=(30.0,), spans_mm=((0.0, 400.0),))


def test_disc_links_the_area_enclosed_by_each_turn():
    # turns spread evenly from radius 3 to 8: N * pi * (8^2 + 8*3 + 3^2) / 3
    disc = make_disc(turns=69, outer_d_mm=16.0, core_d_mm=6.0)
    assert disc.weight_mm2.sum() == pytest.approx(7008.9, rel=1e-3)


def test_small_disc_above_a_loop_sees_the_axial_field():
    # Field on the axis of a 400 x 30 mm turn, 5.3 mm above its plane, with
    # half sides a, b: mu0 a b / (pi sqrt(a2+b2+z2)) (1/(a2+z2) + 1/(b2+z2)),
    # that is 2.3782e-5 T/A, times 10 turns over 4.5815 mm2 in all.
    disc = make_disc(turns=10, outer_d_mm=1.0, core_d_mm=0.5)
    got = loop_disc_mutual_uH(SINGLE_TURN, disc, [200.0], [75.0], 5.3)
    assert got[1, 0] == pytest.approx(1.0896e-4, rel=2e-3)


def test_neighbouring_loops_read_a_disc_with_the_opposite_sign():
    # Two 400 mm wires at +-15 mm plus the short ends, 5.3 mm below. In units
    # of mu0/4pi per mm: 0.23633 + 0.00149 over the loop, and one square away
    # 0.02906 - 0.05501 + 0.00137, so -10.34 %, equally on both sides.
    disc = make_disc(turns=10, outer_d_mm=1.0, core_d_mm=0.5)
    below, own, above = loop_disc_mutual_uH(SINGLE_TURN, disc, [200.0], [75.0], 5.3)[:, 0]
    assert below == pytest.approx(above, rel=1e-6)
    assert below / own == pytest.approx(-0.1034, abs=0.0005)


def test_heights_apply_disc_by_disc():
    disc = make_disc(turns=10, outer_d_mm=1.0, core_d_mm=0.5)
    both = loop_disc_mutual_uH(SINGLE_TURN, disc, [200.0, 200.0], [75.0, 75.0], [5.3, 9.0])
    alone = loop_disc_mutual_uH(SINGLE_TURN, disc, [200.0], [75.0], 9.0)
    assert both[1, 0] > both[1, 1]
    assert both[1, 1] == pytest.approx(alone[1, 0])


def test_distant_discs_couple_like_two_dipoles():
    # -mu0 m^2 / (4 pi d^3), m = 7008.9 mm2 of turns times area, d = 200 mm
    got = disc_mutual_uH(69, 16.0, 6.0, np.array([200.0]))[0]
    assert got == pytest.approx(-6.141e-4, rel=0.01)


def test_close_discs_match_the_flux_of_the_exact_loop_field():
    # Two single 8 mm rings 20 mm apart: the in-plane field of a ring is known
    # through elliptic integrals; its flux through the other ring is the mutual.
    a, d = 8.0, 20.0

    def field(rho):
        m = 4 * a * rho / (a + rho) ** 2
        spread = (a * a - rho * rho) / (a - rho) ** 2
        return MU0_UH_PER_MM / (2 * math.pi * (a + rho)) * (ellipk(m) + spread * ellipe(m))

    flux, _ = dblquad(
        lambda r, phi: r * field(math.sqrt(d * d + r * r + 2 * d * r * math.cos(phi))),
        0.0, 2 * math.pi, 0.0, a, epsrel=1e-6,
    )  # fmt: skip
    thin_ring = disc_mutual_uH(1, 2 * a + 0.01, 2 * a - 0.01, np.array([d]))[0]
    assert thin_ring == pytest.approx(flux, rel=2e-3)


def test_coupling_curve_interpolates_the_exact_mutual(cfg):
    curve, disc = disc_coupling(cfg), cfg.cross_loops.disc
    distances = np.array([28.3, 41.7, 77.0, 333.0])
    exact = disc_mutual_uH(disc.turns, disc.outer_d_mm, disc.core_d_mm, distances)
    assert curve.mutual_uH(distances) == pytest.approx(exact, rel=5e-3)


def test_single_turn_inductance_matches_the_textbook_rectangle():
    # Round wire of radius r, sides w and h (Grover): (mu0/pi) [w ln(2w/r) +
    # h ln(2h/r) - 1.75 (w+h) + 2 sqrt(w2+h2) - w asinh(w/h) - h asinh(h/w)]
    # gives 0.9384 uH for 400 x 30 mm in 0.3 mm wire.
    gmr = 0.15 * math.exp(-0.25)
    got = loop_mutual_uH(SINGLE_TURN, 0, SINGLE_TURN, 0, separation_mm=0.0, gmr_mm=gmr)
    assert got == pytest.approx(0.9384, rel=2e-3)


@pytest.mark.parametrize("crossed", [False, True])
def test_loop_to_loop_mutual_is_the_flux_of_one_through_the_other(crossed):
    # Neumann filaments on one side, Biot-Savart field summed over the area of
    # the second loop on the other. 7.7 mm apart keeps the sum well behaved.
    gap, step = 7.7, 0.5
    got = loop_mutual_uH(SINGLE_TURN, 0, SINGLE_TURN, 1, gap, gmr_mm=0.1, crossed=crossed)
    along, across = np.arange(step / 2, 400.0, step), 60.0 + np.arange(step / 2, 30.0, step)
    u, v = np.meshgrid(along, across)
    x, y = (v, u) if crossed else (u, v)
    flux = rectangle_bz(x, y, gap, 0.0, 400.0, 10.0, 40.0).sum() * step * step
    assert got == pytest.approx(flux, rel=0.01)


def test_board_loops_cover_the_play_area_in_two_tiles(cfg):
    loops = board_loops(cfg)
    assert loops.count == 8
    assert loops.spans_mm == ((0.5, 199.5), (200.5, 399.5))
    assert np.mean(loops.widths_mm) == pytest.approx(34.0)
    assert max(loops.widths_mm) - min(loops.widths_mm) == pytest.approx(3.0)


def test_rig_loops_are_continuous_and_wound_with_the_disc_wire(cfg):
    loops = rig_loops(cfg)
    assert (loops.count, loops.spans_mm) == (3, ((0.5, 399.5),))
    # turns touch: 0.20 mm of copper plus 0.05 mm of enamel, three gaps, both sides
    assert max(loops.widths_mm) - min(loops.widths_mm) == pytest.approx(1.5)


def test_heights_stack_wood_felt_base_and_half_the_winding(cfg):
    # 3.0 + 0.5 + 0.8 + 0.5 mm to the row loops, the board below for the columns
    assert board_heights_mm(cfg) == pytest.approx((4.8, 6.4))
    # the rig adds half a wire, then 2 mm of cardboard and one wire
    assert rig_heights_mm(cfg) == pytest.approx((4.925, 7.175))


def test_piece_disc_uses_the_trial_winding(cfg):
    # turns spread from radius 4 to 8: 58 * pi * (8^2 + 8*4 + 4^2) / 3
    assert piece_disc(cfg).weight_mm2.sum() == pytest.approx(6802.6, rel=1e-3)
