"""The hand-wound corner a1 to c3 of the loop test: its circuit, and what
its recordings mean.

The circuit half predicts the voltages of the three converter inputs, so
the whole measuring chain can be tried before anything is wound. The
other half turns recordings, real or predicted, into the share each
square reads of the same disc lying alone on b2.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.linalg import expm

from .config import BoardConfig
from .loopdecode import Listener, demodulate, make_listener, reference_phasors, signal_share
from .loopfield import (
    Disc,
    DiscCoupling,
    LoopSet,
    disc_coupling,
    loop_disc_mutual_uH,
    loop_mutual_uH,
    piece_disc,
    rig_heights_mm,
    rig_loops,
    round_wire_gmr_mm,
    row_leakage,
)
from .physics import RHO_CU_OHM_M
from .resonance import frequency_plan

ROW_NAMES, COLUMN_NAMES = "123", "abc"
LOOP_NAMES = (*(f"row {name}" for name in ROW_NAMES), *(f"column {name}" for name in COLUMN_NAMES))
_CENTRE = 1  # b2, the square of the reference disc
_WEAKEST_ANSWER = 0.3  # of the expected leakage, below which a loop is faulty
_MOST_DOUBT = 0.3  # of that leakage left to the noise, above which nothing is concluded
_SIGNAL_OVER_REST = 3.0  # loudest square against the median one, for a disc to be there


class RigFault(Exception):
    """The rig does not behave like the circuit it should be."""


@dataclass(frozen=True)
class RigDisc:
    klass: int
    x_mm: float
    y_mm: float
    own_hz: float
    quality: float


@dataclass(frozen=True)
class RigModel:
    loops: LoopSet
    disc: Disc
    coupling: DiscCoupling
    heights_mm: tuple[float, float]
    listener: Listener
    reference: np.ndarray
    rows_uH: np.ndarray  # leakage tables [loop, square]
    columns_uH: np.ndarray
    rows_inverse: np.ndarray
    columns_inverse: np.ndarray
    burst_periods_s: np.ndarray
    burst_cycles: int
    drive_v: float
    loop_inductance_uH: np.ndarray  # [6, 6]: three rows, then three columns
    loop_resistance_ohm: np.ndarray
    input_capacitance_uF: float
    disc_inductance_uH: float


@dataclass(frozen=True)
class Calibration:
    """What the reference disc alone on b2 teaches about one class."""

    klass: int
    gain: complex  # measured over modelled response
    rows: np.ndarray  # how strongly each loop answers for its coupling, the middle one
    columns: np.ndarray  # being 1; negative when wound backwards

    @property
    def signs(self) -> np.ndarray:
        """Sign [row, column] each square is heard with."""
        return np.outer(np.sign(self.rows), np.sign(self.columns))

    @property
    def reversed_loops(self) -> tuple[str, ...]:
        rows = _backwards(self.rows, LOOP_NAMES[: len(ROW_NAMES)])
        columns = _backwards(self.columns, LOOP_NAMES[len(ROW_NAMES) :])
        return (*rows, *columns)


def _backwards(answers: Sequence[float], names: Sequence[str]) -> list[str]:
    """Loops wound against the others. Answers only compare each loop with
    the middle one, which is the odd one out when both others disagree."""
    negative = np.asarray(answers) < 0
    if 2 * negative.sum() > len(names):
        negative = ~negative
    return [name for name, wrong in zip(names, negative, strict=True) if wrong]


def burst_ticks(cfg: BoardConfig) -> tuple[int, ...]:
    """Period of the burst of each class, in ticks of the core clock."""
    clock_hz = cfg.mcu.sysclk_mhz * 1e6
    return tuple(round(clock_hz / line.f0_hz) for line in frequency_plan(cfg).lines)


def loop_wire_ohm(cfg: BoardConfig) -> float:
    loop, wire_mm = cfg.cross_loops.loop, cfg.cross_loops.disc.wire_mm
    side_mm = cfg.plateau.grid * cfg.pitch.plateau_mm - 2.0 * loop.edge_clearance_mm
    length_m = 2.0 * loop.turns * (side_mm + loop.mean_width_mm) * 1e-3
    return RHO_CU_OHM_M * length_m / (math.pi * (wire_mm / 2.0 * 1e-3) ** 2)


def _loop_inductances_uH(cfg: BoardConfig, loops: LoopSet) -> np.ndarray:
    """Every loop with every other one: rows first, then columns."""
    gmr = round_wire_gmr_mm(cfg.cross_loops.disc.wire_mm)
    row_height, column_height = rig_heights_mm(cfg)
    gap, pairs = column_height - row_height, range(loops.count)

    def table(separation_mm: float, crossed: bool) -> np.ndarray:
        return np.array(
            [
                [loop_mutual_uH(loops, i, loops, j, separation_mm, gmr, crossed) for j in pairs]
                for i in pairs
            ]
        )

    parallel, crossing = table(0.0, False), table(gap, True)
    return np.block([[parallel, crossing], [crossing.T, parallel]])


def make_rig_model(cfg: BoardConfig) -> RigModel:
    rig, loops, disc = cfg.cross_loops.rig, rig_loops(cfg), piece_disc(cfg)
    heights, listener, wire = rig_heights_mm(cfg), make_listener(cfg), loop_wire_ohm(cfg)
    centers = [loops.center_mm(i) for i in range(loops.count)]
    rows, columns = (row_leakage(loops, disc, height, centers) for height in heights)
    driven = rig.driver.r_out_ohm + rig.driver.r_series_ohm + wire
    return RigModel(
        loops=loops,
        disc=disc,
        coupling=disc_coupling(cfg),
        heights_mm=heights,
        listener=listener,
        reference=reference_phasors(listener),
        rows_uH=rows,
        columns_uH=columns,
        rows_inverse=np.linalg.inv(rows),
        columns_inverse=np.linalg.inv(columns),
        burst_periods_s=np.array(burst_ticks(cfg)) / (cfg.mcu.sysclk_mhz * 1e6),
        burst_cycles=cfg.cross_loops.scan.burst_cycles,
        drive_v=rig.driver.v,
        loop_inductance_uH=_loop_inductances_uH(cfg, loops),
        loop_resistance_ohm=np.repeat([driven, wire + rig.input.r_ohm], loops.count),
        input_capacitance_uF=rig.input.c_nF * 1e-3,
        disc_inductance_uH=cfg.resonator.L_target_uH,
    )


def signal_over_metal(cfg: BoardConfig, sheet_mm: float) -> float:
    """What a metal sheet `sheet_mm` below the column loops leaves of the
    signal of a black pawn on b2.

    The eddy currents of the sheet mirror each loop, the other way round:
    both loops couple less with the disc, and the row loop, less inductive,
    takes a little more current.
    """
    if sheet_mm <= 0.0:
        raise ValueError(f"the sheet lies below the loops, not at {sheet_mm} mm")
    model, gmr = make_rig_model(cfg), round_wire_gmr_mm(cfg.cross_loops.disc.wire_mm)
    (row_mm, column_mm), centre = model.heights_mm, [model.loops.center_mm(_CENTRE)]

    def coupling(height_mm: float) -> float:
        mutuals = loop_disc_mutual_uH(model.loops, model.disc, centre, centre, height_mm)
        return float(mutuals[_CENTRE, 0])

    def left(height_mm: float, image_mm: float) -> float:
        return 1.0 - coupling(height_mm + image_mm) / coupling(height_mm)

    row_image_mm = 2.0 * (sheet_mm + column_mm - row_mm)
    own_uH = float(model.loop_inductance_uH[_CENTRE, _CENTRE])
    mirrored_uH = loop_mutual_uH(model.loops, _CENTRE, model.loops, _CENTRE, row_image_mm, gmr)
    omega = 2.0 * math.pi * frequency_plan(cfg).lines[0].f0_hz * 1e-6
    ohm = float(model.loop_resistance_ohm[_CENTRE])
    drive = abs(ohm + 1j * omega * own_uH) / abs(ohm + 1j * omega * (own_uH - mirrored_uH))
    return left(row_mm, row_image_mm) * left(column_mm, 2.0 * sheet_mm) * drive


def _network(
    model: RigModel, discs: Sequence[RigDisc]
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Inductances (uH), resistances (ohm) and elastances (1/uF) of the row
    loops, the column loops and the discs, in that order."""
    loops, count = model.loops.count, len(discs)
    x, y = np.array([d.x_mm for d in discs]), np.array([d.y_mm for d in discs])
    inductance = np.zeros((2 * loops + count, 2 * loops + count))
    inductance[: 2 * loops, : 2 * loops] = model.loop_inductance_uH
    if count:
        to_rows = loop_disc_mutual_uH(model.loops, model.disc, x, y, model.heights_mm[0])
        to_columns = loop_disc_mutual_uH(model.loops, model.disc, y, x, model.heights_mm[1])
        to_loops = np.vstack([to_rows, to_columns])
        inductance[: 2 * loops, 2 * loops :] = to_loops
        inductance[2 * loops :, : 2 * loops] = to_loops.T
        apart = np.hypot(x[:, None] - x[None, :], y[:, None] - y[None, :])
        same = np.eye(count, dtype=bool)
        between = model.coupling.mutual_uH(np.where(same, 1.0, apart))
        inductance[2 * loops :, 2 * loops :] = np.where(same, model.disc_inductance_uH, between)
    w0 = 2.0 * np.pi * np.array([d.own_hz for d in discs]) * 1e-6  # per us
    reactance = w0 * model.disc_inductance_uH
    losses = reactance / np.array([d.quality for d in discs]) if count else reactance
    resistance = np.concatenate([model.loop_resistance_ohm, losses])
    inputs = np.full(loops, 1.0 / model.input_capacitance_uF)
    elastance = np.concatenate([np.zeros(loops), inputs, w0 * reactance])
    return inductance, resistance, elastance


def _after_burst(
    dynamics: np.ndarray, drive: np.ndarray, half_period_us: float, model: RigModel
) -> np.ndarray:
    """States [state, row] at the end of a square burst on each row, high first."""
    size, rows = dynamics.shape[0], drive.shape[1]
    block = np.zeros((size + rows, size + rows))
    block[:size, :size], block[:size, size:] = dynamics, drive * model.drive_v
    step = expm(block * half_period_us)
    free, pushed = step[:size, :size], step[:size, size:]
    state = np.zeros((size, rows))
    for _ in range(model.burst_cycles):
        state = free @ (free @ state + pushed)
    return state


def simulate_scan(
    model: RigModel, discs: Sequence[RigDisc], klass: int, start_delay_s: float = 0.0
) -> np.ndarray:
    """Voltages [row, column, sample] of the converter inputs, around their
    rest voltage, after a burst of `klass` on each row in turn.

    The square burst is solved exactly, half period by half period. Idle
    rows stay connected to their driver. `start_delay_s` is the latency
    of the converter.
    """
    inductance, resistance, elastance = _network(model, discs)
    size, loops = len(resistance), model.loops.count
    inverse = np.linalg.inv(inductance)
    dynamics = np.block(  # currents in A, charges in uC, times in us
        [[-inverse * resistance, -inverse * elastance], [np.eye(size), np.zeros((size, size))]]
    )
    drive = np.vstack([inverse[:, :loops], np.zeros((size, loops))])
    state = _after_burst(dynamics, drive, model.burst_periods_s[klass] * 0.5e6, model)

    wait_us = (model.listener.blanking_s + start_delay_s) * 1e6
    poles, vectors = np.linalg.eig(dynamics)
    weights = np.linalg.solve(vectors, state)
    ringing = np.exp(np.outer(poles, wait_us + model.listener.time_s * 1e6))
    charges = vectors[size + loops : size + 2 * loops]
    volts = np.einsum("cm,mr,mt->rct", charges, weights, ringing, optimize=True).real
    return -volts / model.input_capacitance_uF


def digitize(
    cfg: BoardConfig,
    volts: np.ndarray,
    rng: np.random.Generator,
    gain: int = 1,
    noise_v: float | None = None,
) -> np.ndarray:
    """Converter codes of those voltages, with the rest voltage and noise."""
    rig = cfg.cross_loops.rig.input
    spread = rig.noise_mv * 1e-3 if noise_v is None else noise_v
    top = 2**rig.adc_bits
    seen = gain * (rig.rest_v + volts) + rng.normal(0.0, spread, volts.shape)
    return np.clip(np.rint(seen / rig.adc_vref_v * top), 0, top - 1).astype(int)


def to_volts(cfg: BoardConfig, codes: np.ndarray, gain: int) -> np.ndarray:
    rig = cfg.cross_loops.rig.input
    return np.asarray(codes) * rig.adc_vref_v / 2**rig.adc_bits / gain


def loops_over(square: str) -> tuple[str, str]:
    """The two loops that cross on a square."""
    return f"row {square[1]}", f"column {square[0]}"


def loudest_square(model: RigModel, scan: np.ndarray, klass: int) -> str:
    """Where a lone disc of `klass` is heard, from a scan [row, column, sample]."""
    loudness = np.abs(demodulate(model.listener, klass, scan)).max(axis=0)
    row, column = np.unravel_index(loudness.argmax(), loudness.shape)
    return f"{COLUMN_NAMES[column]}{ROW_NAMES[row]}"


def _wires_between(laid: str, heard: str) -> str:
    """Loops to look at when a disc laid on one square is heard on another."""
    pairs = [("columns", laid[0], heard[0]), ("rows", laid[1], heard[1])]
    return " and of ".join(f"{kind} {min(a, b)} and {max(a, b)}" for kind, a, b in pairs if a != b)


def _loop_answers(
    heard: np.ndarray, expected: np.ndarray, noise: np.ndarray, names: Sequence[str]
) -> np.ndarray:
    """Answer of each loop against the one over the disc, from its leakage."""
    scale = heard[_CENTRE] / expected[_CENTRE]
    ratio = (heard / scale).real / expected
    if np.max(noise / np.abs(scale * expected)) > _MOST_DOUBT:
        raise RigFault(
            "the noise hides what the outer loops answer: use --gain 4, or look for "
            "what disturbs the rig"
        )
    for name, value in zip(names, ratio, strict=True):
        if abs(value) < _WEAKEST_ANSWER:
            raise RigFault(
                f"{name} answers {abs(value):.0%} of what a disc on b2 should give: "
                "check its two connections"
            )
    return ratio


def refuse_a_misplaced_disc(model: RigModel, scan: np.ndarray, klass: int, square: str) -> None:
    """Raises a RigFault unless a lone disc of `klass` is heard on `square`."""
    loudness = np.abs(demodulate(model.listener, klass, scan)).max(axis=0)
    if loudness.max() < _SIGNAL_OVER_REST * np.median(loudness):
        raise RigFault(
            "no disc heard above the noise: check its class, its capacitor and the loops, "
            "then try --gain 4"
        )
    heard = loudest_square(model, scan, klass)
    if heard != square:
        raise RigFault(
            f"heard on {heard}, not on {square}: check where the disc lies, and the wires of "
            f"{_wires_between(square, heard)}"
        )


def calibrate(model: RigModel, scans: np.ndarray, klass: int) -> Calibration:
    """Calibration from scans [scan, row, column, sample] of one disc of
    `klass` alone, centred on b2. Raises RigFault when they do not fit."""
    centre = f"{COLUMN_NAMES[_CENTRE]}{ROW_NAMES[_CENTRE]}"
    refuse_a_misplaced_disc(model, scans.mean(axis=0), klass, centre)
    each = demodulate(model.listener, klass, scans)
    phasors = each.mean(axis=1)
    own_offset = np.abs(phasors[:, _CENTRE, _CENTRE]).argmax()
    heard, count = phasors[own_offset], len(scans)
    # of the mean, and of its part in phase with the disc
    noise = each[own_offset].std(axis=0) / math.sqrt(2.0 * max(count - 1, 1))
    rows = _loop_answers(
        heard[:, _CENTRE],
        model.rows_uH[:, _CENTRE],
        noise[:, _CENTRE],
        LOOP_NAMES[: len(ROW_NAMES)],
    )
    columns = _loop_answers(
        heard[_CENTRE],
        model.columns_uH[:, _CENTRE],
        noise[_CENTRE],
        LOOP_NAMES[len(ROW_NAMES) :],
    )
    upright = phasors * np.outer(np.sign(rows), np.sign(columns))
    own = np.einsum(
        "i,dij,j->d", model.rows_inverse[_CENTRE], upright, model.columns_inverse[_CENTRE]
    )
    loudest = int(np.abs(own).argmax())
    return Calibration(
        klass=klass,
        gain=complex(own[loudest] / model.reference[klass, loudest]),
        rows=rows,
        columns=columns,
    )


def rig_shares(model: RigModel, scan: np.ndarray, calibration: Calibration) -> np.ndarray:
    """Share [row, column] of the reference disc read on the nine squares."""
    klass = calibration.klass
    phasors = demodulate(model.listener, klass, scan) * calibration.signs / calibration.gain
    return signal_share(phasors, model.reference[klass], model.rows_inverse, model.columns_inverse)
