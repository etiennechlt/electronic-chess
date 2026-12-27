"""A loop rig that exists only on paper: it records the steps of the test
from the circuit model, in the very text of the firmware.

It rehearses a session without hardware, and gives the values expected
in measurements/essai-boucles.md: its loops are uneven and its discs lie
a little off their marks, as when made by hand. It knows the noise of the
converter and nothing of interference, nor of the cell of B6.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, replace

import numpy as np
from looplink import SQUARES, format_scan
from loopsteps import Step, position_mm, rig_discs

from chessboard_calc.config import BoardConfig
from chessboard_calc.looprig import RigDisc, RigModel, digitize, make_rig_model, simulate_scan
from chessboard_calc.winding import disc_quality


@dataclass(frozen=True)
class SimulatedRig:
    cfg: BoardConfig
    model: RigModel
    discs: Mapping[str, RigDisc]
    rng: np.random.Generator
    lean_mm: float
    placing_mm: float  # how far from its mark a disc lies, at most
    gains: np.ndarray  # [row, column], what each crossing answers; negative: wound backwards
    noise_v: float | None = None  # None: that of the converter

    def laid(self, step: Step) -> list[RigDisc]:
        """The discs of a step, where a hand happens to put them."""
        discs = []
        for item in step.placed:
            x_mm, y_mm = position_mm(self.cfg, item, self.lean_mm)
            off_mm = self.placing_mm * math.sqrt(self.rng.random())
            way = self.rng.uniform(0.0, 2.0 * math.pi)
            x_mm, y_mm = x_mm + off_mm * math.cos(way), y_mm + off_mm * math.sin(way)
            discs.append(replace(self.discs[item.disc], x_mm=x_mm, y_mm=y_mm))
        return discs

    def record(self, step: Step, gain: int) -> str:
        discs = self.laid(step)
        volts = {
            klass: self.gains[..., None] * simulate_scan(self.model, discs, klass)
            for klass in step.classes
        }

        def scan(klass: int) -> str:
            codes = digitize(self.cfg, volts[klass], self.rng, gain, self.noise_v)
            records = zip(SQUARES, codes.reshape(len(SQUARES), -1), strict=True)
            kept = {name: record for name, record in records if step.square in (None, name)}
            return format_scan(self.cfg, klass, gain, kept)

        return "".join(scan(klass) for klass in step.asked)


def make_simulated_rig(cfg: BoardConfig, seed: int = 0) -> SimulatedRig:
    """Discs and loops wound at random within their tolerances."""
    rng, model = np.random.default_rng(seed), make_rig_model(cfg)
    detuning = cfg.cross_loops.scan.tuning_tol_pct / 100.0
    losses = cfg.cross_loops.tolerances.q_spread_pct / 100.0
    uneven = cfg.cross_loops.tolerances.gain_pct / 100.0
    quality = disc_quality(cfg)

    def wind(klass: int) -> RigDisc:
        own, kept = 1.0 + rng.uniform(-1.0, 1.0, 2) * (detuning, losses)
        own_hz = float(model.listener.freqs_hz[klass] * own)
        return RigDisc(klass, 0.0, 0.0, own_hz, float(quality[klass] * kept))

    discs = {name: wind(klass) for name, klass in rig_discs(cfg).items()}
    rows, columns = 1.0 + uneven * rng.uniform(-1.0, 1.0, (2, model.loops.count))
    return SimulatedRig(
        cfg=cfg,
        model=model,
        discs=discs,
        rng=rng,
        lean_mm=cfg.cross_loops.acceptance.lean_mm,
        placing_mm=cfg.cross_loops.rig.placing_mm,
        gains=np.outer(rows, columns),
    )
