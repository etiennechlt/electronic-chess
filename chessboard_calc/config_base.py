"""What every configuration model shares: the piece vocabulary and a strict,
immutable base class."""

from __future__ import annotations

import enum

from pydantic import BaseModel, ConfigDict


class PieceType(enum.StrEnum):
    PAWN = "pawn"
    KNIGHT = "knight"
    BISHOP = "bishop"
    ROOK = "rook"
    QUEEN = "queen"
    KING = "king"


class Color(enum.StrEnum):
    WHITE = "white"
    BLACK = "black"


class StrictModel(BaseModel):
    """Unknown keys are refused and values never change after loading."""

    model_config = ConfigDict(extra="forbid", frozen=True)
