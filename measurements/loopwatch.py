"""What spoils a recording at the bench: a wire that slipped out, two discs
exchanged, a reference grown old. None of it says anything of the design.

A step is watched as soon as it is recorded, so that the person mends and
records it again at once. The report tells the same faults, in French.
"""

from __future__ import annotations

import contextlib
import itertools
import math
from collections.abc import Sequence
from dataclasses import replace

import numpy as np
from looplink import Scan
from loopreferences import (
    SAME_DISC_PCT,
    Bench,
    Reference,
    References,
    find_ringdown,
    mean_volts,
    measure_on_b2,
    measure_shares,
    refuse_clipping,
    volts_of,
)
from loopsteps import DISCS_OF, Placed, Step, check_steps, square_index
from loopwords import french_disc, french_loop, khz, percent

from chessboard_calc.loopdecode import EMPTY, demodulate, identify
from chessboard_calc.looprig import LOOP_NAMES, RigFault, loops_over, loudest_square

_LOUDEST_PLAUSIBLE = 1.7  # B2 to B4 read 1.6 at most on a rig the setup accepts
_SILENT = 0.045  # of a disc: even beside it, a sound loop hears 6 % at least
_NOISE_MARGIN = 2.5  # deviations between what a loop is measured to hear and what it may hear


class Spoilt(RigFault):
    """A recording no verdict can rest on."""

    def __init__(self, text: str, french: str) -> None:
        super().__init__(text)
        self.french = french


# ---- what a step shows -----------------------------------------------------


def own_frequencies(
    bench: Bench, step: Step, scans: Sequence[Scan], references: References
) -> dict[str, float]:
    """Own frequency under each disc of a step, for those that ring."""
    own_hz = {}
    for item in step.placed:
        klass = references[item.disc].klass
        record = mean_volts(bench, scans, klass)[square_index(item.square)]
        with contextlib.suppress(ValueError):
            own_hz[item.disc] = find_ringdown(bench, record, klass).own_hz
    return own_hz


def share_of(bench: Bench, item: Placed, scans: Sequence[Scan], references: References) -> float:
    """Signal of a disc on the square it was laid on."""
    return float(measure_shares(bench, scans, references[item.disc])[square_index(item.square)])


def discs_read(
    bench: Bench, names: Sequence[str], scans: Sequence[Scan], references: References
) -> np.ndarray:
    """Which of these discs each square shows, as its place in `names`."""
    shares = np.stack([measure_shares(bench, scans, references[name]) for name in names])
    return identify(shares, bench.cfg.cross_loops.scan.presence_threshold)


def discs_laid(bench: Bench, names: Sequence[str], placed: Sequence[Placed]) -> np.ndarray:
    """The same, when every disc is read where it lies."""
    squares = bench.cfg.cross_loops.rig.squares
    laid = np.full((squares, squares), EMPTY)
    for item in placed:
        laid[square_index(item.square)] = names.index(item.disc)
    return laid


# ---- faults ----------------------------------------------------------------


def _refuse_an_absent_disc(step: Step, item: Placed, share: float) -> None:
    """Where a disc is missing, only the leakage of the others is left."""
    if share < _SILENT:
        raise Spoilt(
            f"{item.disc} is not heard on {item.square}: is it there, and every wire in its place?",
            f"{french_disc(item.disc)} non entendu sur {item.square} ({step.name}) : "
            "disque ou fil déplacé",
        )


def _refuse_an_old_reference(step: Step, name: str, share: float) -> None:
    """No place on the rig is that much better than the middle of b2: the
    reference was taken before a joint was mended, or the disc changed."""
    if share > _LOUDEST_PLAUSIBLE:
        raise Spoilt(
            f"{name} reads {share:.0%} of its reference, which is worth nothing any more: stop "
            f"with Ctrl-C, then run {name} --again",
            f"{percent(share)} ({french_disc(name)}, {step.name}) : référence à refaire",
        )


def _refuse_another_disc(step: Step, name: str, own_hz: float, reference: Reference) -> None:
    """A disc alone keeps the frequency of its reference wherever it lies."""
    expected_hz = reference.ringdown.own_hz
    if abs(own_hz / expected_hz - 1.0) > SAME_DISC_PCT / 100.0:
        raise Spoilt(
            f"{name} rings at {own_hz / 1e3:.1f} kHz, its reference at {expected_hz / 1e3:.1f} "
            "kHz: check which disc this is, and its last turn",
            f"{french_disc(name)} sonne à {khz(own_hz)}, sa référence à {khz(expected_hz)} "
            f"({step.name}) : autre disque, ou spire défaite",
        )


def _exchanged(step: Step, one: str, other: str) -> Spoilt:
    return Spoilt(
        f"{one} and {other} are exchanged",
        f"{french_disc(one)} et {french_disc(other)} échangés ({step.name})",
    )


def _refuse_exchanged_twins(step: Step, own_hz: dict[str, float], references: References) -> None:
    """Close discs of one class pull one another's frequency: only two of them
    that an exchange explains better give it away."""

    def gap(disc: str, reference: str) -> float:
        return abs(own_hz[disc] / references[reference].ringdown.own_hz - 1.0)

    for one, other in itertools.combinations(own_hz, 2):
        in_place, exchanged = gap(one, one) + gap(other, other), gap(one, other) + gap(other, one)
        if in_place - exchanged > SAME_DISC_PCT / 100.0:
            raise _exchanged(step, one, other)


def _loop_loudness(bench: Bench, scans: Sequence[Scan], reference: Reference) -> np.ndarray:
    """The least, then the most, that each row then each column hears of a
    disc once the noise is allowed for, against b2."""
    klass = reference.klass
    each = demodulate(bench.model.listener, klass, volts_of(bench, scans, klass))
    mean, noise = np.abs(each.mean(axis=1)), each.std(axis=1) / math.sqrt(each.shape[1])
    margin = _NOISE_MARGIN * noise
    squares = np.stack([mean - margin, mean + margin]).max(axis=1)
    rows, columns = squares.max(axis=2), squares.max(axis=1)
    return np.concatenate([rows, columns], axis=1) / abs(reference.level.phasor)


def _refuse_a_silent_loop(
    bench: Bench, step: Step, scans: Sequence[Scan], references: References
) -> None:
    """With discs around b2, every loop hears one of them or its leakage: one
    that hears nothing came loose after the references. A loop lying over a
    disc must surely hear it. The others hear it through those, so they come
    after, and are only accused of being quieter than the noise explains."""
    each = [_loop_loudness(bench, scans, references[item.disc]) for item in step.placed]
    at_least, at_most = np.max(each, axis=0)
    loudest = at_least.max()
    if loudest < _SILENT:
        raise Spoilt(
            "no disc is heard on the rig: forgotten, or a wire came out",
            f"aucun disque entendu ({step.name}) : disque oublié, ou fil débranché",
        )
    over_a_disc = {name for item in step.placed for name in loops_over(item.square)}
    is_over = np.array([name in over_a_disc for name in LOOP_NAMES])
    unheard, quiet = is_over & (at_least < _SILENT), ~is_over & (at_most < _SILENT * loudest)
    silent = [*np.flatnonzero(unheard), *np.flatnonzero(quiet)]
    if silent:
        name = LOOP_NAMES[silent[0]]
        raise Spoilt(
            f"{name} is silent: a wire came out, or a disc is missing",
            f"{french_loop(name)} muette ({step.name}) : fil débranché, ou disque oublié",
        )


# ---- each check ------------------------------------------------------------


def _watch_b1(bench: Bench, step: Step, scans: Sequence[Scan], references: References) -> None:
    (item,) = step.placed
    reference = references[item.disc]
    share = float(measure_on_b2(bench, scans, reference.klass, reference.level).mean())
    _refuse_an_absent_disc(step, item, share)
    _refuse_an_old_reference(step, item.disc, share)


def _watch_pawns(bench: Bench, step: Step, scans: Sequence[Scan], references: References) -> None:
    """B2 to B4: one pawn, or several of them close together."""
    _refuse_a_silent_loop(bench, step, scans, references)
    shares = {item: share_of(bench, item, scans, references) for item in step.placed}
    for item, share in shares.items():
        _refuse_an_absent_disc(step, item, share)
    own_hz = own_frequencies(bench, step, scans, references)
    if len(step.placed) == 1:
        for name, freq_hz in own_hz.items():
            _refuse_another_disc(step, name, freq_hz, references[name])
    _refuse_exchanged_twins(step, own_hz, references)
    for item, share in shares.items():
        _refuse_an_old_reference(step, item.disc, share)


def _watch_b5(bench: Bench, step: Step, scans: Sequence[Scan], references: References) -> None:
    """The two discs change places halfway: the hand may go on as before. A
    square that reads nothing may lack its disc; one that reads the other
    piece is the very error B5 looks for."""
    _refuse_a_silent_loop(bench, step, scans, references)
    names, (one, other) = DISCS_OF["B5"], step.placed
    placed = (replace(one, disc=other.disc), replace(other, disc=one.disc))
    read = discs_read(bench, names, scans, references)
    if np.array_equal(read, discs_laid(bench, names, placed)):
        raise _exchanged(step, one.disc, other.disc)
    for item in step.placed:
        if read[square_index(item.square)] == EMPTY:
            _refuse_an_absent_disc(step, item, share_of(bench, item, scans, references))


def _watch_b6(bench: Bench, step: Step, scans: Sequence[Scan], references: References) -> None:
    (item,) = step.placed
    reference, king = references[item.disc], french_disc(item.disc)
    own_hz = own_frequencies(bench, step, scans, references)
    if not own_hz:
        raise Spoilt(
            f"{item.disc} is not heard on {item.square}", f"{king} non entendu ({step.name})"
        )
    record = mean_volts(bench, scans, reference.klass)
    heard = loudest_square(bench.model, record, reference.klass)
    if heard != item.square:
        raise Spoilt(
            f"{item.disc} is heard on {heard}, not on {item.square}",
            f"{king} entendu sur {heard}, non sur {item.square} ({step.name})",
        )
    without_cell, _ = check_steps(bench.cfg, "B6", None)
    if step == without_cell:  # what the cell shifts is for B6 to judge
        _refuse_another_disc(step, item.disc, own_hz[item.disc], reference)


_WATCHES = {
    "B1": _watch_b1,
    "B2": _watch_pawns,
    "B3": _watch_pawns,
    "B4": _watch_pawns,
    "B5": _watch_b5,
    "B6": _watch_b6,
}


def watch(
    bench: Bench, check: str, step: Step, scans: Sequence[Scan], references: References
) -> None:
    """Raises Spoilt when what was recorded for this step cannot be judged."""
    try:
        refuse_clipping(bench, scans)
    except RigFault as fault:
        raise Spoilt(str(fault), f"signal écrêté ({step.name})") from fault
    _WATCHES[check](bench, step, scans, references)
