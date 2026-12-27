"""Report of a session of the loop test, in French Markdown: the table of
section 6 of measurements/essai-boucles.md, then what explains it."""

from __future__ import annotations

import math
from collections.abc import Sequence

from loopchecks import Outcome
from loopreferences import Bench, References
from loopwords import french_disc, french_loop


def _verdict(outcome: Outcome) -> str:
    if outcome.passed is None:
        return "à refaire" if outcome.result else "à faire"
    return "réussi" if outcome.passed else "échoué"


def _decimal(text: str) -> str:
    return text.replace(".", ",")


def _disc_rows(bench: Bench, references: References) -> list[str]:
    rows = []
    for name, reference in references.items():
        own = reference.ringdown
        target_hz = bench.model.listener.freqs_hz[reference.klass]
        gap = round(100.0 * (own.own_hz / target_hz - 1.0), 1) + 0.0  # -0.0 becomes 0.0
        rows.append(
            _decimal(
                f"| {french_disc(name)} | {own.own_hz / 1e3:.1f} kHz | {gap:+.1f} % "
                f"| {math.floor(own.quality)} | {1e3 * own.amplitude:.1f} mV |"
            )
        )
    return rows


def _notes(crystal: bool, references: References, empty: tuple[float, str] | None) -> list[str]:
    reversed_loops = {
        loop for ref in references.values() for loop in ref.calibration.reversed_loops
    }
    notes = [
        "- Horloge : quartz de la carte."
        if crystal
        else "- Horloge : oscillateur interne, fréquences à 1 % près. Le quartz n'a pas démarré."
    ]
    if empty is not None:
        share, square = empty
        notes.append(f"- Montage vide : {math.ceil(100.0 * share)} % au plus, sur {square}.")
    if reversed_loops:
        names = [french_loop(name) for name in sorted(reversed_loops)]
        notes.append(f"- Boucles à l'envers, corrigées par le calcul : {', '.join(names)}.")
    return notes


def markdown_report(
    bench: Bench,
    title: str,
    simulated: bool,
    crystal: bool,
    references: References,
    empty: tuple[float, str] | None,
    outcomes: Sequence[Outcome],
) -> str:
    kind = "Séance simulée" if simulated else "Séance"
    checks = [
        f"| {o.check} | {o.criterion} | {o.result} | {_verdict(o)} |".replace("|  |", "| |")
        for o in outcomes
    ]
    lines = [
        f"# {kind} {title}",
        "",
        "| Mesure | Critère | Résultat | Verdict |",
        "|---|---|---|---|",
        *checks,
        "",
        "| Disque | Fréquence propre | Écart à la classe | Q | Signal |",
        "|---|---|---|---|---|",
        *_disc_rows(bench, references),
        "",
        *_notes(crystal, references, empty),
        "",
    ]
    return "\n".join(lines)
