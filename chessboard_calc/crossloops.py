"""Whole-board simulation of the crossed loops (ADR 0011).

Eight row loops send, eight column loops listen, up to 32 pieces ring.
Every piece is magnetically coupled to every other one: two close pieces
of the same class trade energy, and one of them can fall silent. The
modes of the whole network are solved exactly, never piece by piece.

The model leaves out interference and the joints between tiles, which
only the loop test measures (measurements/essai-boucles.md).
"""

from __future__ import annotations

import enum
import itertools
import math
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np

from .config import BoardConfig, Color, PieceType
from .loopdecode import (
    EMPTY,
    Listener,
    identify,
    make_listener,
    mode_phasors,
    reference_phasors,
    signal_share,
)
from .loopfield import (
    Disc,
    DiscCoupling,
    LoopSet,
    board_heights_mm,
    board_loops,
    disc_coupling,
    loop_disc_mutual_uH,
    piece_disc,
    row_leakage,
)
from .resonance import frequency_plan
from .winding import disc_quality

_BACK_RANK = (
    PieceType.ROOK, PieceType.KNIGHT, PieceType.BISHOP, PieceType.QUEEN,
    PieceType.KING, PieceType.BISHOP, PieceType.KNIGHT, PieceType.ROOK,
)  # fmt: skip
_FEWEST_PIECES = 8
_BOARDS_PER_BATCH = 25


def scan_time_s(cfg: BoardConfig) -> float:
    """Time to read the 64 squares once: every row sends every class, as many
    times as the columns need to share the converters."""
    scan, grid = cfg.cross_loops.scan, cfg.plateau.grid
    listening_us = 1e6 * scan.samples(cfg.mcu.sysclk_mhz) / scan.sample_rate_hz(cfg.mcu.sysclk_mhz)
    around_us = scan.blanking_us + listening_us + scan.settle_us
    bursts_us = [1e6 * scan.burst_cycles / line.f0_hz for line in frequency_plan(cfg).lines]
    every_class_us = sum(burst + around_us for burst in bursts_us)
    return grid * math.ceil(grid / scan.converters) * every_class_us * 1e-6


class Stance(enum.StrEnum):
    """How the pieces stand on a simulated board."""

    START = "start"  # starting position, every piece leaning to the edge of its square
    ADVERSE = "adverse"  # random squares, same leaning
    RANDOM = "random"  # random squares, random leaning


@dataclass(frozen=True)
class Pieces:
    """One entry per piece on the board."""

    row: np.ndarray
    column: np.ndarray
    klass: np.ndarray
    x_mm: np.ndarray
    y_mm: np.ndarray
    lift_mm: np.ndarray
    own_hz: np.ndarray
    quality: np.ndarray


@dataclass(frozen=True)
class Modes:
    """Free oscillations of a coupled network of resonators."""

    poles: np.ndarray  # [mode]
    shapes: np.ndarray  # [piece, mode]: current of each piece
    drives: np.ndarray  # [mode, piece]: effect of a unit drive on each piece


@dataclass(frozen=True)
class BoardModel:
    loops: LoopSet
    disc: Disc
    coupling: DiscCoupling
    inductance_uH: float
    heights_mm: tuple[float, float]
    listener: Listener
    reference: np.ndarray
    rows_inverse: np.ndarray
    columns_inverse: np.ndarray
    noise: np.ndarray  # [class], one standard deviation of a raw phasor


@dataclass(frozen=True)
class Errors:
    missed: int
    phantom: int
    misread: int


@dataclass(frozen=True)
class Tally:
    boards: int = 0
    faulty_boards: int = 0
    missed: int = 0
    phantom: int = 0
    misread: int = 0
    weakest_piece: float = float("inf")
    strongest_empty: float = float("-inf")

    def __add__(self, other: Tally) -> Tally:
        return Tally(
            boards=self.boards + other.boards,
            faulty_boards=self.faulty_boards + other.faulty_boards,
            missed=self.missed + other.missed,
            phantom=self.phantom + other.phantom,
            misread=self.misread + other.misread,
            weakest_piece=min(self.weakest_piece, other.weakest_piece),
            strongest_empty=max(self.strongest_empty, other.strongest_empty),
        )


def make_board_model(cfg: BoardConfig) -> BoardModel:
    loops, disc = board_loops(cfg), piece_disc(cfg)
    heights, listener = board_heights_mm(cfg), make_listener(cfg)
    centers = [loops.center_mm(i) for i in range(loops.count)]
    rows, columns = (row_leakage(loops, disc, height, centers) for height in heights)
    reference = reference_phasors(listener)
    middle, square = len(listener.offsets) // 2, loops.count // 2
    centred = np.abs(reference[:, middle]) * rows[square, square] * columns[square, square]
    return BoardModel(
        loops=loops,
        disc=disc,
        coupling=disc_coupling(cfg),
        inductance_uH=cfg.resonator.L_target_uH,
        heights_mm=heights,
        listener=listener,
        reference=reference,
        rows_inverse=np.linalg.inv(rows),
        columns_inverse=np.linalg.inv(columns),
        noise=cfg.cross_loops.tolerances.noise_pct / 100.0 * centred,
    )


def network_modes(factors: np.ndarray, own_hz: np.ndarray, quality: np.ndarray) -> Modes:
    """Modes of resonators coupled by `factors`: mutual over self-inductance,
    ones on the diagonal. States are the currents, then the charges."""
    count, w0 = len(own_hz), 2.0 * np.pi * own_hz
    inverse = np.linalg.inv(factors)
    dynamics = np.block(
        [
            [-inverse * (w0 / quality), -inverse * w0**2],
            [np.eye(count), np.zeros((count, count))],
        ]
    )
    poles, vectors = np.linalg.eig(dynamics)
    drives = np.linalg.inv(vectors)[:, :count] @ inverse
    return Modes(poles=poles, shapes=vectors[:count], drives=drives)


def piece_phasors(listener: Listener, modes: Modes, drive: np.ndarray) -> np.ndarray:
    """Phasors [class, offset, burst, piece] of each piece, for bursts that
    drive the pieces by `drive` [burst, piece]."""
    heard = mode_phasors(listener, modes.poles)
    return np.einsum("bp,mp,kdm,qm->kdbq", drive, modes.drives, heard, modes.shapes, optimize=True)


def _coupling_factors(model: BoardModel, pieces: Pieces) -> np.ndarray:
    apart = np.hypot(
        pieces.x_mm[:, None] - pieces.x_mm[None, :], pieces.y_mm[:, None] - pieces.y_mm[None, :]
    )
    same = np.eye(len(pieces.klass), dtype=bool)
    mutual = model.coupling.mutual_uH(np.where(same, 1.0, apart)) / model.inductance_uH
    return np.where(same, 1.0, mutual)


def read_board(
    model: BoardModel,
    pieces: Pieces,
    row_gain: np.ndarray | float = 1.0,
    column_gain: np.ndarray | float = 1.0,
    noise: np.ndarray | float = 0.0,
) -> np.ndarray:
    """Shares [class, row, column] read by a full scan.

    Gains are per loop, `noise` is added to the raw phasors
    [class, 1, row, column].
    """
    x, y, disc = pieces.x_mm, pieces.y_mm, model.disc
    row_height, column_height = (height + pieces.lift_mm for height in model.heights_mm)
    rows = loop_disc_mutual_uH(model.loops, disc, x, y, row_height).T * row_gain
    columns = loop_disc_mutual_uH(model.loops, disc, y, x, column_height).T * column_gain
    modes = network_modes(_coupling_factors(model, pieces), pieces.own_hz, pieces.quality)
    phasors = piece_phasors(model.listener, modes, rows.T) @ columns + noise
    return np.stack(
        [
            signal_share(heard, reference, model.rows_inverse, model.columns_inverse)
            for heard, reference in zip(phasors, model.reference, strict=True)
        ]
    )


def _class_indices(cfg: BoardConfig) -> dict[tuple[PieceType, Color], int]:
    return {(line.piece, line.color): k for k, line in enumerate(frequency_plan(cfg).lines)}


def _starting_position(cfg: BoardConfig) -> list[tuple[int, int, int]]:
    """(row, column, class) of the 32 pieces, white on the first two rows."""
    index, last = _class_indices(cfg), cfg.plateau.grid - 1
    squares = []
    for column, officer in enumerate(_BACK_RANK):
        squares += [
            (0, column, index[officer, Color.WHITE]),
            (1, column, index[PieceType.PAWN, Color.WHITE]),
            (last - 1, column, index[PieceType.PAWN, Color.BLACK]),
            (last, column, index[officer, Color.BLACK]),
        ]
    return squares


def draw_pieces(cfg: BoardConfig, stance: Stance, rng: np.random.Generator) -> Pieces:
    """Random board of that stance, with the tolerances of the config."""
    tolerances, scan = cfg.cross_loops.tolerances, cfg.cross_loops.scan
    start = _starting_position(cfg)
    row, column, klass = np.array(start).T
    if stance is not Stance.START:
        count = rng.integers(_FEWEST_PIECES, len(start) + 1)
        klass = klass[rng.permutation(len(start))[:count]]
        row, column = np.divmod(rng.permutation(cfg.plateau.grid**2)[:count], cfg.plateau.grid)

    lines, pitch, count = frequency_plan(cfg).lines, cfg.pitch.plateau_mm, len(klass)
    base = np.array([cfg.cross_loops.base_d_mm[lines[k].piece] for k in klass])
    play = np.minimum((pitch - base) / 2.0, tolerances.lean_max_mm)

    def lean() -> np.ndarray:
        if stance is Stance.RANDOM:
            return play * rng.uniform(-1.0, 1.0, count)
        return play * rng.choice([-1.0, 1.0], count)

    detuning = scan.tuning_tol_pct / 100.0 * rng.uniform(-1.0, 1.0, count)
    losses = 1.0 + tolerances.q_spread_pct / 100.0 * rng.uniform(-1.0, 1.0, count)
    return Pieces(
        row=row,
        column=column,
        klass=klass,
        x_mm=(column + 0.5) * pitch + lean(),
        y_mm=(row + 0.5) * pitch + lean(),
        lift_mm=tolerances.lift_mm * rng.random(count),
        own_hz=np.array([lines[k].f0_hz for k in klass]) * (1.0 + detuning),
        quality=disc_quality(cfg)[klass] * losses,
    )


def compare(truth: np.ndarray, read: np.ndarray) -> Errors:
    occupied, seen = truth != EMPTY, read != EMPTY
    return Errors(
        missed=int(np.sum(occupied & ~seen)),
        phantom=int(np.sum(~occupied & seen)),
        misread=int(np.sum(occupied & seen & (truth != read))),
    )


def _read_one_board(
    cfg: BoardConfig, model: BoardModel, stance: Stance, rng: np.random.Generator
) -> Tally:
    pieces, size = draw_pieces(cfg, stance, rng), model.loops.count
    spread = cfg.cross_loops.tolerances.gain_pct / 100.0
    row_gain, column_gain = (1.0 + spread * rng.uniform(-1.0, 1.0, size) for _ in range(2))
    real, imaginary = rng.normal(size=(2, len(model.noise), 1, size, size))
    noise = model.noise[:, None, None, None] * (real + 1j * imaginary)
    shares = read_board(model, pieces, row_gain, column_gain, noise)

    truth = np.full((size, size), EMPTY)
    truth[pieces.row, pieces.column] = pieces.klass
    errors = compare(truth, identify(shares, cfg.cross_loops.scan.presence_threshold))
    return Tally(
        boards=1,
        faulty_boards=int(errors != Errors(0, 0, 0)),
        missed=errors.missed,
        phantom=errors.phantom,
        misread=errors.misread,
        weakest_piece=float(shares[pieces.klass, pieces.row, pieces.column].min()),
        strongest_empty=float(shares.max(axis=0)[truth == EMPTY].max()),
    )


def simulate(
    cfg: BoardConfig, stance: Stance, boards: int, seed: int | np.random.SeedSequence
) -> Tally:
    """Read `boards` random boards and count the errors."""
    model, rng = make_board_model(cfg), np.random.default_rng(seed)
    tallies = (_read_one_board(cfg, model, stance, rng) for _ in range(boards))
    return sum(tallies, Tally())


def run_campaign(cfg: BoardConfig, stance: Stance, boards: int, seed: int, jobs: int = 1) -> Tally:
    """Same as `simulate`, in fixed batches shared between processes: the
    result depends on the seed, not on the number of jobs."""
    full, rest = divmod(boards, _BOARDS_PER_BATCH)
    sizes = [_BOARDS_PER_BATCH] * full + ([rest] if rest else [])
    seeds = np.random.SeedSequence(seed).spawn(len(sizes))
    batches = (itertools.repeat(cfg), itertools.repeat(stance), sizes, seeds)
    if jobs == 1:
        return sum(map(simulate, *batches), Tally())
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        return sum(pool.map(simulate, *batches), Tally())


def campaign_table(tallies: Iterable[tuple[Stance, Tally]]) -> str:
    """Markdown table, one line per stance."""
    lines = [
        "| Stance | Boards | Missed | Phantom | Wrong class | Weakest piece | Strongest empty |",
        "|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {stance.value} | {t.boards} | {t.missed} | {t.phantom} | {t.misread} "
        f"| {t.weakest_piece:.2f} | {t.strongest_empty:.2f} |"
        for stance, t in tallies
    ]
    return "\n".join(lines)
