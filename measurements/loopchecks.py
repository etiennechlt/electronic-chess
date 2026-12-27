"""Verdict of each check of the loop test, from its recordings and from the
references of the session, worded in French for the report.

A check fails when the design misses its mark. Recordings spoilt at the
bench prove nothing: the fault is named, and the check is to be done again.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
from looplink import Scan
from loopreferences import (
    Bench,
    Recordings,
    References,
    expected_on_b2,
    measure_on_b2,
    measure_shares,
    widest_pair,
)
from loopsteps import (
    CENTRE,
    DISCS_OF,
    ONE_PER_CLASS,
    PAWNS,
    SITUATIONS,
    Step,
    check_steps,
    square_index,
)
from loopwatch import Spoilt, discs_laid, discs_read, own_frequencies, share_of, watch
from loopwords import french_disc, khz, percent

from chessboard_calc.config import BoardConfig
from chessboard_calc.resonance import frequency_plan


@dataclass(frozen=True)
class Outcome:
    check: str
    criterion: str
    result: str
    passed: bool | None  # None: not recorded yet, or spoilt at the bench as `result` says
    values: Mapping[str, float] = field(default_factory=dict)


_Finding = tuple[bool, str, dict[str, float]]  # passed, result, values
_Share = tuple[float, str]  # signal of a disc, its French name and where it was


def _criterion(cfg: BoardConfig, check: str) -> str:
    limits = cfg.cross_loops.acceptance
    piece = percent(limits.piece_min)
    return {
        "B0": f"Q d'au moins {limits.quality_min:g}",
        "B1": f"au moins {limits.snr_min_db:g} dB",
        "B2": f"au moins {piece}",
        "B3": f"moins de {percent(limits.empty_max)} sur b2, pions à {piece} au moins",
        "B4": f"au moins {piece} chacun",
        "B5": f"aucune erreur sur {limits.placements} poses",
        "B6": f"moins de {limits.cell_shift_max_hz / 1e3:g} kHz",
    }[check]


# ---- verdicts --------------------------------------------------------------


def _judge_b0(
    bench: Bench, steps: Sequence[Step], recordings: Recordings, references: References
) -> _Finding:
    quality = {name: references[name].ringdown.quality for name in DISCS_OF["B0"]}
    worst = min(quality, key=quality.__getitem__)
    lowest, highest = quality[worst], max(quality.values())
    return (
        lowest >= bench.cfg.cross_loops.acceptance.quality_min,
        f"Q de {math.floor(lowest)} à {math.floor(highest)}, au pire {french_disc(worst)}",
        {"quality_min": lowest, "quality_max": highest},
    )


def _decibels(signal: float, noise: float) -> float:
    return math.inf if noise == 0.0 else 20.0 * math.log10(signal / noise)


def _judge_b1(
    bench: Bench, steps: Sequence[Step], recordings: Recordings, references: References
) -> _Finding:
    """The pawn on b2 gives the signal left in each situation. The bands of
    the eleven other classes only hold noise, set against that same signal:
    wound or not, each of them will be a piece of the board."""
    limits, signals, margins = bench.cfg.cross_loops.acceptance, [], []
    levels = expected_on_b2(bench, {name: references[name] for name in ONE_PER_CLASS})
    pieces = [french_disc(f"{line.color}_{line.piece}") for line in frequency_plan(bench.cfg).lines]
    pawn = references[PAWNS[0]].klass
    for step, (_, label) in zip(steps, SITUATIONS.values(), strict=True):
        scans = recordings[step.name]
        heard = {klass: measure_on_b2(bench, scans, klass, levels[klass]) for klass in levels}
        signal = float(heard[pawn].mean())
        signals.append((signal, label))
        margins += [
            (_decibels(signal, float(shares.std(ddof=1))), f"{pieces[klass]}, {label}")
            for klass, shares in heard.items()
        ]
    (faintest, where), (snr_db, noisiest) = min(signals), min(margins)
    values = {"snr_db": snr_db, "signal": faintest}
    if faintest < limits.piece_min:
        return False, f"signal tombé à {percent(faintest)} ({where})", values
    return snr_db >= limits.snr_min_db, f"{math.floor(snr_db)} dB au pire ({noisiest})", values


def _shares(
    bench: Bench, steps: Sequence[Step], recordings: Recordings, references: References
) -> list[_Share]:
    """Every disc laid in these steps, on its own square."""
    return [
        (
            share_of(bench, item, recordings[step.name], references),
            f"{french_disc(item.disc)}, {step.name}",
        )
        for step in steps
        for item in step.placed
    ]


def _judge_b2(
    bench: Bench, steps: Sequence[Step], recordings: Recordings, references: References
) -> _Finding:
    shares = _shares(bench, steps, recordings, references)
    (weakest, where), (loudest, _) = min(shares), max(shares)
    return (
        weakest >= bench.cfg.cross_loops.acceptance.piece_min,
        f"{math.floor(100.0 * weakest)} à {percent(loudest)}, au pire {where}",
        {"piece_min": weakest, "piece_max": loudest},
    )


def _judge_b3(
    bench: Bench, steps: Sequence[Step], recordings: Recordings, references: References
) -> _Finding:
    limits, (step,), centre = bench.cfg.cross_loops.acceptance, steps, square_index(CENTRE)
    empty = max(
        float(measure_shares(bench, recordings[step.name], references[name])[centre])
        for name in PAWNS
    )
    weakest, where = min(_shares(bench, steps, recordings, references))
    return (
        empty < limits.empty_max and weakest >= limits.piece_min,
        f"{percent(empty)} sur b2, pions à {percent(weakest)} au moins ({where})",
        {"empty": empty, "piece_min": weakest},
    )


def _judge_b4(
    bench: Bench, steps: Sequence[Step], recordings: Recordings, references: References
) -> _Finding:
    weakest, where = min(_shares(bench, steps, recordings, references))
    return (
        weakest >= bench.cfg.cross_loops.acceptance.piece_min,
        f"{percent(weakest)} au moins ({where})",
        {"piece_min": weakest},
    )


def _is_misread(bench: Bench, step: Step, scans: Sequence[Scan], references: References) -> bool:
    """Whether any of the nine squares shows something else than its disc."""
    names = DISCS_OF["B5"]
    read = discs_read(bench, names, scans, references)
    return not np.array_equal(read, discs_laid(bench, names, step.placed))


def _judge_b5(
    bench: Bench, steps: Sequence[Step], recordings: Recordings, references: References
) -> _Finding:
    wrong = [s.name for s in steps if _is_misread(bench, s, recordings[s.name], references)]
    if not wrong:
        return True, "aucune erreur", {"errors": 0}
    text = f"{len(wrong)} erreur{'s' * (len(wrong) > 1)} sur {len(steps)} poses : "
    return False, text + ", ".join(wrong), {"errors": len(wrong)}


def _judge_b6(
    bench: Bench, steps: Sequence[Step], recordings: Recordings, references: References
) -> _Finding:
    (king,) = DISCS_OF["B6"]
    alone_hz, beside_hz = (
        own_frequencies(bench, step, recordings[step.name], references)[king] for step in steps
    )
    shift_hz = abs(beside_hz - alone_hz)
    return (
        shift_hz < bench.cfg.cross_loops.acceptance.cell_shift_max_hz,
        khz(100.0 * math.floor(shift_hz / 100.0)),
        {"shift_hz": shift_hz},
    )


_JUDGES = {
    "B0": _judge_b0,
    "B1": _judge_b1,
    "B2": _judge_b2,
    "B3": _judge_b3,
    "B4": _judge_b4,
    "B5": _judge_b5,
    "B6": _judge_b6,
}


def judge(bench: Bench, check: str, recordings: Recordings, references: References) -> Outcome:
    """Verdict of one check on the recordings of its steps, by step name."""
    criterion = _criterion(bench.cfg, check)
    steps = check_steps(bench.cfg, check, widest_pair(references))
    try:
        for step in steps:
            watch(bench, check, step, recordings[step.name], references)
    except Spoilt as fault:
        return Outcome(check, criterion, fault.french, None)
    passed, result, values = _JUDGES[check](bench, steps, recordings, references)
    return Outcome(check, criterion, result, passed, values)


def pending(cfg: BoardConfig, check: str) -> Outcome:
    """A check whose steps are not all recorded."""
    return Outcome(check, _criterion(cfg, check), "", None)
