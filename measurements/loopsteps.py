"""The steps of the loop test (measurements/essai-boucles.md): which disc
goes where, and what is recorded.

Steps are data, shared by the instructions given at the bench, by the
simulated rig and by the analysis.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import numpy as np

from chessboard_calc.config import BoardConfig
from chessboard_calc.looprig import COLUMN_NAMES, ROW_NAMES
from chessboard_calc.resonance import frequency_plan

CHECKS = ("B0", "B1", "B2", "B3", "B4", "B5", "B6")
CENTRE, CORNER, AROUND = "b2", "a1", ("a2", "c2", "b1", "b3")
PAWNS = ("black_pawn_1", "black_pawn_2", "black_pawn_3", "black_pawn_4")
ONE_PER_CLASS = ("black_pawn_1", "white_pawn", "white_knight", "white_king")
DISCS_OF = {  # discs each check relies on
    "B0": (*PAWNS, "white_pawn", "white_knight", "white_king"),
    "B1": ONE_PER_CLASS,
    "B2": PAWNS[:1],
    "B3": PAWNS,
    "B4": PAWNS,
    "B5": ("white_pawn", "white_knight"),
    "B6": ("white_king",),
}
SITUATIONS = {  # of B1: what to do, and its name in the report
    "battery": ("laptop on its battery, phone and chargers away", "batterie"),
    "mains": ("laptop on its mains charger", "secteur"),
    "phone": ("phone using WiFi beside the cardboard, never under it", "téléphone"),
    "charger": ("USB charger at work 20 cm from the rig", "chargeur USB"),
}


@dataclass(frozen=True)
class Placed:
    disc: str
    square: str
    toward: str | None = None  # square the disc leans to, None when centred


@dataclass(frozen=True)
class Step:
    name: str
    placed: tuple[Placed, ...]
    classes: tuple[int, ...]
    readings: int = 1
    square: str | None = None  # the only one recorded, None for all nine
    note: str = ""

    @property
    def asked(self) -> tuple[int, ...]:
        """Class of every scan of this step, in the order of the recording."""
        return tuple(klass for klass in self.classes for _ in range(self.readings))


def rig_discs(cfg: BoardConfig) -> dict[str, int]:
    """Class of every disc wound for the test, by name."""
    classes = [(line.color, line.piece) for line in frequency_plan(cfg).lines]
    discs = {}
    for entry in cfg.cross_loops.rig.discs:
        name = f"{entry.color}_{entry.piece}"
        names = [f"{name}_{i + 1}" for i in range(entry.count)] if entry.count > 1 else [name]
        discs.update(dict.fromkeys(names, classes.index((entry.color, entry.piece))))
    return discs


def reference_steps(cfg: BoardConfig, checks: Sequence[str]) -> list[Step]:
    """Each disc the checks use, alone on b2."""
    klass, readings = rig_discs(cfg), cfg.cross_loops.acceptance.reference_readings
    return [
        Step(f"reference-{name}", (Placed(name, CENTRE),), (klass[name],), readings)
        for name in klass
        if any(name in DISCS_OF[check] for check in checks)
    ]


def wiring_step(cfg: BoardConfig, disc: str) -> Step:
    """A disc in the corner, where two swapped outer loops show: b2 lies in
    the middle of them all and hears no difference."""
    klass, averaged = rig_discs(cfg)[disc], cfg.cross_loops.acceptance.averaged
    return Step("wiring", (Placed(disc, CORNER),), (klass,), averaged)


def empty_step(cfg: BoardConfig) -> Step:
    """The rig without any disc, heard for every class of the test."""
    classes = tuple(dict.fromkeys(rig_discs(cfg).values()))
    return Step("empty", (), classes, cfg.cross_loops.acceptance.averaged)


def _b5_steps(cfg: BoardConfig, classes: tuple[int, ...]) -> Iterator[Step]:
    acceptance = cfg.cross_loops.acceptance
    pawn, knight = DISCS_OF["B5"]
    orders = {"pawn-knight": (pawn, knight), "knight-pawn": (knight, pawn)}
    for order, (left, right) in orders.items():
        for stance in ("centred", "leaning"):
            lean = stance == "leaning"
            placed = (
                Placed(left, "b2", "c2" if lean else None),
                Placed(right, "c2", "b2" if lean else None),
            )
            for attempt in range(1, acceptance.placements // 4 + 1):
                name = f"B5-{order}-{stance}-{attempt}"
                note = "lift both discs and put them back" if attempt > 1 else ""
                yield Step(name, placed, classes, acceptance.averaged, note=note)


def check_steps(cfg: BoardConfig, check: str, pair: tuple[str, str] | None) -> list[Step]:
    """The steps of one check, none for B0, which only judges the
    references. `pair` names the two pawns of B4."""
    acceptance, discs = cfg.cross_loops.acceptance, rig_discs(cfg)
    classes = tuple(dict.fromkeys(discs[name] for name in DISCS_OF[check]))
    averaged = acceptance.averaged
    if check == "B0":
        return []
    if check == "B1":
        alone = (Placed(PAWNS[0], CENTRE),)
        every_class = tuple(range(len(frequency_plan(cfg).lines)))
        return [
            Step(f"B1-{name}", alone, every_class, acceptance.readings, CENTRE, note)
            for name, (note, _) in SITUATIONS.items()
        ]
    if check == "B2":
        return [
            Step(f"B2-toward-{square}", (Placed(PAWNS[0], CENTRE, square),), classes, averaged)
            for square in AROUND
        ]
    if check == "B3":
        placed = tuple(Placed(p, s, CENTRE) for p, s in zip(PAWNS, AROUND, strict=True))
        return [Step("B3-surrounded", placed, classes, averaged)]
    if check == "B4":
        first, second = pair or PAWNS[:2]
        return [
            Step(
                f"B4-{direction}",
                (Placed(first, square, CENTRE), Placed(second, CENTRE, square)),
                classes,
                averaged,
            )
            for direction, square in (("row", "a2"), ("column", "b1"))
        ]
    if check == "B5":
        return list(_b5_steps(cfg, classes))
    king = (Placed("white_king", "a2"),)
    notes = {"without": "no cell near the rig", "with": "18650 cell along column a, as B6 says"}
    return [
        Step(f"B6-{name}-cell", king, classes, acceptance.readings, note=note)
        for name, note in notes.items()
    ]


def instruction(cfg: BoardConfig, step: Step) -> str:
    """What the person at the bench has to do before a step."""
    lean = cfg.cross_loops.acceptance.lean_mm
    where = [
        f"{item.disc} centred on {item.square}"
        if item.toward is None
        else f"{item.disc} on {item.square}, {lean:g} mm toward {item.toward}"
        for item in step.placed
    ]
    note = f" ({step.note})" if step.note else ""
    return f"{step.name}: {'; '.join(where) or 'no disc on the rig'}{note}"


def square_index(square: str) -> tuple[int, int]:
    return ROW_NAMES.index(square[1]), COLUMN_NAMES.index(square[0])


def position_mm(cfg: BoardConfig, item: Placed, lean_mm: float) -> tuple[float, float]:
    """Centre of a disc, along the row loops then along the column loops."""

    def centre(square: str) -> np.ndarray:
        row, column = square_index(square)
        return (np.array([column, row]) + 0.5) * cfg.pitch.plateau_mm

    at = centre(item.square)
    if item.toward is not None:
        way = centre(item.toward) - at
        at = at + lean_mm * way / np.hypot(*way)
    return float(at[0]), float(at[1])
