"""French words and numbers of the report of the loop test."""

from __future__ import annotations

import math

_COLOURS = {"black": ("noir", "noire"), "white": ("blanc", "blanche")}
_PIECES = {  # name, whether it is feminine
    "pawn": ("pion", False),
    "knight": ("cavalier", False),
    "bishop": ("fou", False),
    "rook": ("tour", True),
    "queen": ("dame", True),
    "king": ("roi", False),
}
_LOOPS = {"row": "rangée", "column": "colonne"}


def french_disc(name: str) -> str:
    """black_pawn_2 is "pion noir 2", white_queen is "dame blanche"."""
    colour, piece, *rank = name.split("_")
    noun, is_feminine = _PIECES[piece]
    return " ".join([noun, _COLOURS[colour][is_feminine], *rank])


def french_loop(name: str) -> str:
    """row 1 is "rangée 1", column a is "colonne a"."""
    kind, letter = name.split()
    return f"{_LOOPS[kind]} {letter}"


def percent(share: float) -> str:
    """Rounded down, so that a value short of its limit never shows it."""
    return f"{math.floor(100.0 * share + 1e-9)} %"


def khz(freq_hz: float) -> str:
    return f"{freq_hz / 1e3:.1f} kHz".replace(".", ",")
