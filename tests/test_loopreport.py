"""Wording of the French report of the loop test."""

import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "measurements"))

from loopchecks import Outcome, pending  # noqa: E402
from loopreferences import Bench, Level, Reference  # noqa: E402
from loopreport import markdown_report  # noqa: E402

from chessboard_calc.looprig import Calibration  # noqa: E402
from chessboard_calc.ringdown import Ringdown  # noqa: E402

WHITE_KING = 11


@pytest.fixture(scope="module")
def bench(cfg):
    return Bench.from_config(cfg)


@pytest.fixture()
def king(bench):
    own_hz = float(bench.model.listener.freqs_hz[WHITE_KING])
    return Reference(
        klass=WHITE_KING,
        calibration=Calibration(WHITE_KING, 1.0 + 0.0j, (1.0, 1.0, 1.0), (1.0, 1.0, 1.0)),
        ringdown=Ringdown(own_hz=own_hz, quality=26.4, amplitude=0.0133),
        level=Level(offset=6, phasor=1.0 + 0.0j),
    )


def _report(bench, king, **changes):
    options = {
        "title": "2026-12-26",
        "simulated": False,
        "crystal": True,
        "references": {"white_king": king},
        "empty": (0.0142, "c1"),
        "outcomes": [pending(bench.cfg, "B1")],
    }
    return markdown_report(bench, **{**options, **changes})


def test_a_disc_line_uses_french_decimals(bench, king):
    assert "| roi blanc | 612,6 kHz | +0,0 % | 26 | 13,3 mV |" in _report(bench, king)


def test_a_quality_short_of_its_limit_never_shows_the_limit(bench, king):
    poor = replace(king, ringdown=replace(king.ringdown, quality=18.9))
    assert "| 18 |" in _report(bench, poor)


def test_the_empty_rig_is_told_with_its_loudest_square(bench, king):
    # rounded up: "at most" has to stay true
    assert "- Montage vide : 2 % au plus, sur c1." in _report(bench, king)
    assert "Montage vide" not in _report(bench, king, empty=None)


@pytest.mark.parametrize(
    ("passed", "word"), [(True, "réussi"), (False, "échoué"), (None, "à refaire")]
)
def test_a_verdict_is_worded_as_it_was_judged(bench, king, passed, word):
    judged = Outcome("B2", "au moins 70 %", "64 % au pire", passed)
    text = _report(bench, king, outcomes=[judged])
    assert f"| B2 | au moins 70 % | 64 % au pire | {word} |" in text


@pytest.mark.parametrize(
    ("ratio", "gap"), [(0.9999, "+0,0 %"), (0.991, "-0,9 %"), (1.004, "+0,4 %")]
)
def test_a_gap_that_rounds_to_zero_carries_no_minus_sign(bench, king, ratio, gap):
    heard = replace(king.ringdown, own_hz=king.ringdown.own_hz * ratio)
    assert f"| {gap} |" in _report(bench, replace(king, ringdown=heard))


def test_reversed_loops_are_named_once(bench, king):
    wired = replace(king.calibration, rows=(-1.1, 1.0, 0.9), columns=(1.2, 1.0, -0.8))
    pieces = {"white_king": replace(king, calibration=wired), "white_pawn": king}
    text = _report(bench, king, references=pieces)
    assert "- Boucles à l'envers, corrigées par le calcul : colonne c, rangée 1." in text


def test_a_silent_crystal_is_reported(bench, king):
    assert "quartz n'a pas démarré" in _report(bench, king, crystal=False)


def test_a_rehearsal_is_never_taken_for_a_measurement(bench, king):
    assert _report(bench, king).startswith("# Séance 2026-12-26\n")
    assert _report(bench, king, simulated=True).startswith("# Séance simulée 2026-12-26\n")
