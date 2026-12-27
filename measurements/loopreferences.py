"""Recordings of the loop rig that the checks are measured against: the wires
in their right place, each disc alone on b2, the rig left empty.

A share is relative to the same disc lying alone on b2, recorded at the
start of the session. A recording nothing can be measured against raises
a RigFault, for the person at the bench to mend at once.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Self

import numpy as np
from looplink import SQUARES, Scan
from loopsteps import CENTRE, PAWNS, Step, rig_discs, square_index

from chessboard_calc.config import BoardConfig
from chessboard_calc.loopdecode import demodulate
from chessboard_calc.looprig import (
    Calibration,
    RigDisc,
    RigFault,
    RigModel,
    calibrate,
    make_rig_model,
    refuse_a_misplaced_disc,
    rig_shares,
    simulate_scan,
    to_volts,
)
from chessboard_calc.resonance import frequency_plan
from chessboard_calc.ringdown import Ringdown, fit_ringdown
from chessboard_calc.winding import turn_worth

SAME_DISC_PCT = 0.3  # own frequencies read twice on one disc, at most
_WEAK_LOOP = 0.80  # of what the others answer; loops within 5 % of each other stay above
_DISCS_TO_COMPARE_LOOPS = 4  # what one disc leaks varies with each millimetre off centre


@dataclass(frozen=True)
class Bench:
    cfg: BoardConfig
    model: RigModel

    @classmethod
    def from_config(cls, cfg: BoardConfig) -> Self:
        return cls(cfg, make_rig_model(cfg))


@dataclass(frozen=True)
class Level:
    """What a disc gives on b2, alone there."""

    offset: int  # own frequency it is heard best at, among those searched
    phasor: complex


@dataclass(frozen=True)
class Reference:
    """One disc alone on b2."""

    klass: int
    calibration: Calibration
    ringdown: Ringdown
    level: Level


Recordings = Mapping[str, Sequence[Scan]]
References = Mapping[str, Reference]


# ---- recordings ------------------------------------------------------------


def volts_of(bench: Bench, scans: Iterable[Scan], klass: int) -> np.ndarray:
    """Voltages [scan, row, column, sample] of the scans of one class."""
    return np.array(
        [to_volts(bench.cfg, scan.grid(), scan.gain) for scan in scans if scan.klass == klass]
    )


def mean_volts(bench: Bench, scans: Iterable[Scan], klass: int) -> np.ndarray:
    return volts_of(bench, scans, klass).mean(axis=0)


def is_clipped(cfg: BoardConfig, scan: Scan) -> bool:
    """Whether the converter was driven to either end of its range."""
    top = 2**cfg.cross_loops.rig.input.adc_bits - 1
    return any(codes.min() <= 0 or codes.max() >= top for codes in scan.codes.values())


def refuse_clipping(bench: Bench, scans: Iterable[Scan]) -> None:
    if any(is_clipped(bench.cfg, scan) for scan in scans):
        rest_v = bench.cfg.cross_loops.rig.input.rest_v
        raise RigFault(
            f"an input of the converter is at its limit: check the rest point ({rest_v:g} V), "
            "then try a lower --gain"
        )


def find_ringdown(bench: Bench, record: np.ndarray, klass: int) -> Ringdown:
    rate_hz = bench.cfg.cross_loops.scan.sample_rate_hz(bench.cfg.mcu.sysclk_mhz)
    return fit_ringdown(record, rate_hz, guess_hz=bench.model.listener.freqs_hz[klass])


# ---- references ------------------------------------------------------------


def tuning_advice(cfg: BoardConfig, target_hz: float, own_hz: float) -> str:
    """How far a disc is from its class, and what to do about it. The turns
    to spare make it start low; further than twice as many, no capacitor of
    the right value explains it, and winding would spoil the disc."""
    gap, turn = own_hz / target_hz - 1.0, turn_worth(cfg)
    text = f"{own_hz / 1e3:.1f} kHz for {target_hz / 1e3:.1f} kHz, {100.0 * abs(gap):.1f} %"
    text += " high, " if gap > 0 else " low, "
    if abs(gap) <= cfg.cross_loops.scan.tuning_tol_pct / 100.0:
        return text + "in tune"
    if abs(gap) > 2 * cfg.cross_loops.disc.spare_turns * turn:
        return text + "too far for a few turns: check which disc is on b2, and its capacitor"
    if gap > 0:
        count = max(1, round(gap / turn))
        return text + f"check its capacitor, then wind {count} turn{'s' * (count > 1)} more"
    count = max(1, int(-gap / turn))  # rounded down: a turn removed is lost
    return text + f"remove {count} turn{'s' * (count > 1)}"


def tuning_report(bench: Bench, klass: int, scans: Sequence[Scan]) -> str:
    """What to do with a disc of `klass`, heard alone on b2."""
    refuse_clipping(bench, scans)
    codes = np.mean([scan.codes[CENTRE] for scan in scans], axis=0)
    try:
        found = find_ringdown(bench, to_volts(bench.cfg, codes, scans[0].gain), klass)
    except ValueError as fault:
        raise RigFault(f"{fault}: check the capacitor, its two joints and the loops") from fault
    advice = tuning_advice(bench.cfg, bench.model.listener.freqs_hz[klass], found.own_hz)
    least = bench.cfg.cross_loops.acceptance.quality_min
    lossy = f", below {least:g}: check the wire, its layers and the joints"
    quality = f"Q {math.floor(found.quality)}{lossy if found.quality < least else ''}"
    return f"{advice} ({quality}, {1e3 * found.amplitude:.1f} mV)"


def _refuse_a_foreign_disc(bench: Bench, name: str, klass: int, own_hz: float) -> None:
    """A disc of another class, or not tuned yet, would make every share wrong."""
    freqs_hz = bench.model.listener.freqs_hz
    gaps = np.abs(own_hz / freqs_hz - 1.0)
    allowed = (bench.cfg.cross_loops.scan.tuning_tol_pct + SAME_DISC_PCT) / 100.0
    if gaps[klass] <= allowed:
        return
    nearest = int(gaps.argmin())
    if gaps[nearest] <= allowed:
        line = frequency_plan(bench.cfg).lines[nearest]
        raise RigFault(
            f"{name} rings at {own_hz / 1e3:.0f} kHz, like a {line.color}_{line.piece}: "
            "check which disc is on b2, and its capacitor"
        )
    advice = tuning_advice(bench.cfg, freqs_hz[klass], own_hz)
    raise RigFault(f"{name} is out of tune ({advice}): if it is the right disc, tune it first")


def _own_ringdown(bench: Bench, record: np.ndarray, klass: int) -> Ringdown | None:
    """Ringdown of whatever disc lies on b2, None when nothing rings. The
    other classes are only searched when the expected one is not there."""
    freqs_hz = bench.model.listener.freqs_hz

    def search(guess: int) -> Ringdown | None:
        try:
            return find_ringdown(bench, record, guess)
        except ValueError:
            return None

    own, span = search(klass), bench.cfg.cross_loops.scan.offset_span_pct / 100.0
    if own and abs(own.own_hz / freqs_hz[klass] - 1.0) <= span:
        return own
    others = (search(guess) for guess in range(len(freqs_hz)) if guess != klass)
    return next(filter(None, others), own)


def make_reference(bench: Bench, name: str, scans: Sequence[Scan]) -> Reference:
    """What a disc alone on b2 gives, or a RigFault when it cannot serve."""
    klass = rig_discs(bench.cfg)[name]
    refuse_clipping(bench, scans)
    volts = volts_of(bench, scans, klass)
    record = volts.mean(axis=0)[square_index(CENTRE)]
    ringdown = _own_ringdown(bench, record, klass)
    if ringdown:  # first: the wrong disc also looks like a bad connection
        _refuse_a_foreign_disc(bench, name, klass, ringdown.own_hz)
    calibration = calibrate(bench.model, volts, klass)
    if not ringdown:
        raise RigFault("nothing rings on b2: check the disc, its capacitor and the loops")
    phasors = demodulate(bench.model.listener, klass, record)
    loudest = int(np.abs(phasors).argmax())
    return Reference(klass, calibration, ringdown, Level(loudest, complex(phasors[loudest])))


def make_references(bench: Bench, recordings: Recordings) -> dict[str, Reference]:
    return {
        name: make_reference(bench, name, recordings[f"reference-{name}"])
        for name in rig_discs(bench.cfg)
        if f"reference-{name}" in recordings
    }


def widest_pair(references: References) -> tuple[str, str] | None:
    """The two black pawns whose own frequencies differ most."""
    own_hz = {name: references[name].ringdown.own_hz for name in PAWNS if name in references}
    if len(own_hz) < 2:
        return None
    return min(own_hz, key=own_hz.__getitem__), max(own_hz, key=own_hz.__getitem__)


def refuse_a_disc_left_beside(references: References) -> None:
    """Raises a RigFault naming a reference recorded with a second disc on
    the rig: a loop wound backwards is so for every disc, never for one."""
    reversed_loops = {name: set(r.calibration.reversed_loops) for name, r in references.items()}
    ((usual, count),) = Counter(map(frozenset, reversed_loops.values())).most_common(1)
    if 2 * count <= len(references):
        return  # nobody can tell which one is odd
    for name, own in reversed_loops.items():
        if own != usual:
            raise RigFault(
                f"{name} hears {' and '.join(sorted(own ^ usual))} the other way round than the "
                f"other discs do: was another disc left on the rig? Then run {name} --again"
            )


# ---- against the circuit model ---------------------------------------------


def _predicted_scan(bench: Bench, klass: int, own_hz: float, quality: float) -> np.ndarray:
    """Voltages [row, column, sample] the circuit model gives for a disc on b2."""
    row, column = (np.array(square_index(CENTRE)) + 0.5) * bench.cfg.pitch.plateau_mm
    disc = RigDisc(klass, float(column), float(row), own_hz, quality)
    return simulate_scan(bench.model, [disc], klass)


def expected_on_b2(bench: Bench, references: References) -> dict[int, Level]:
    """The level of every class. Those not wound for the test take the level
    the model predicts, scaled like the recorded classes on either side."""
    listener = bench.model.listener
    middle, count = len(listener.offsets) // 2, len(listener.freqs_hz)

    def predicted(klass: int) -> complex:
        scan = _predicted_scan(bench, klass, listener.freqs_hz[klass], listener.quality[klass])
        return complex(demodulate(listener, klass, scan[square_index(CENTRE)])[middle])

    model = [predicted(klass) for klass in range(count)]
    recorded = {reference.klass: reference for reference in references.values()}
    known = sorted(recorded)
    ratios = [abs(recorded[klass].level.phasor / model[klass]) for klass in known]
    scale = np.interp(range(count), known, ratios)
    levels = {klass: Level(middle, model[klass] * float(scale[klass])) for klass in range(count)}
    return levels | {klass: reference.level for klass, reference in recorded.items()}


def _answers(bench: Bench, reference: Reference) -> np.ndarray:
    """How strongly the rows then the columns answer that disc, over what the
    model predicts: ones on a rig wound as planned."""
    own, klass = reference.ringdown, reference.klass
    predicted = calibrate(
        bench.model, _predicted_scan(bench, klass, own.own_hz, own.quality)[None], klass
    )
    measured = reference.calibration
    ratios = [measured.rows / predicted.rows, measured.columns / predicted.columns]
    return np.abs(np.concatenate(ratios))


def refuse_a_weak_loop(bench: Bench, references: References) -> None:
    """Raises a RigFault naming a loop far weaker than the others. Every
    reference goes through row 2 and column b: a bad joint there would make
    all the other squares look loud, and blame the references later."""
    if len(references) < _DISCS_TO_COMPARE_LOOPS:
        return
    answers = np.mean([_answers(bench, reference) for reference in references.values()], axis=0)
    row_1, _, row_3, column_a, _, column_c = answers
    outer = {"row 1": row_1, "row 3": row_3, "column a": column_a, "column c": column_c}
    total = sum(outer.values())
    strength = {name: 3.0 * own / (total - own) for name, own in outer.items()}
    # the middle loops are the ones compared to: weak, they show in both their neighbours
    strength["row 2"] = (column_a + column_c) / (row_1 + row_3)
    strength["column b"] = (row_1 + row_3) / (column_a + column_c)
    weakest = min(strength, key=strength.__getitem__)
    if strength[weakest] < _WEAK_LOOP:
        raise RigFault(
            f"{weakest} answers {strength[weakest]:.0%} of what the other loops do: check its "
            "joints and its resistor, then start again with run --again"
        )


# ---- before and after them -------------------------------------------------


def check_wiring(bench: Bench, step: Step, scans: Sequence[Scan]) -> None:
    """Raises a RigFault when the disc in the corner is heard elsewhere."""
    (placed,), (klass,) = step.placed, step.classes
    refuse_clipping(bench, scans)
    refuse_a_misplaced_disc(bench.model, mean_volts(bench, scans, klass), klass, placed.square)


# ---- shares ----------------------------------------------------------------


def measure_shares(bench: Bench, scans: Iterable[Scan], reference: Reference) -> np.ndarray:
    """Share [row, column] of a disc that each square shows."""
    volts = mean_volts(bench, scans, reference.klass)
    return rig_shares(bench.model, volts, reference.calibration)


def measure_on_b2(bench: Bench, scans: Iterable[Scan], klass: int, level: Level) -> np.ndarray:
    """Every reading of one class on b2, as a share of a disc of that class:
    all it takes when the other squares are not recorded."""
    own = [scan for scan in scans if scan.klass == klass]
    volts = to_volts(bench.cfg, np.array([scan.codes[CENTRE] for scan in own]), own[0].gain)
    phasors = demodulate(bench.model.listener, klass, volts)[level.offset]
    return (phasors / level.phasor).real


def loudest_when_empty(
    bench: Bench, scans: Sequence[Scan], references: References
) -> tuple[float, str]:
    """Largest share the empty rig shows for any class, and its square."""
    shares = [np.abs(measure_shares(bench, scans, reference)) for reference in references.values()]
    loudest = np.max(shares, axis=0)
    return float(loudest.max()), SQUARES[int(loudest.argmax())]


def check_empty(bench: Bench, scans: Sequence[Scan], references: References) -> None:
    """Raises a RigFault when the board would see a piece on the empty rig."""
    refuse_clipping(bench, scans)
    share, square = loudest_when_empty(bench, scans, references)
    if share > bench.cfg.cross_loops.scan.presence_threshold:
        raise RigFault(
            f"{share:.0%} of a disc is still heard on {square}: take every disc away, or look "
            "for what disturbs the rig"
        )
