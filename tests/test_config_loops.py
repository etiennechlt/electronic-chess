"""The trial values of the crossed loops: what the schema must refuse, and
the physical sense of what it accepts."""

import copy

import pytest
from pydantic import ValidationError

from chessboard_calc.config import BoardConfig, PieceType


def _with(raw: dict, path: str, value) -> dict:
    """Copy of the raw config with one value of cross_loops replaced."""
    changed = copy.deepcopy(raw)
    node = changed["cross_loops"]
    *parents, leaf = path.split(".")
    for key in parents:
        node = node[key]
    node[leaf] = value
    return changed


def test_sampling_rate_follows_the_converter_clock(cfg):
    # 170 MHz / 4 = 42.5 MHz, 19 cycles per sample: 2.2368 Msps, 224 samples in 100 us
    scan = cfg.cross_loops.scan
    assert scan.sample_rate_hz(cfg.mcu.sysclk_mhz) == pytest.approx(2_236_842, abs=1)
    assert scan.samples(cfg.mcu.sysclk_mhz) == 224


def test_every_piece_class_has_a_base_wider_than_the_disc(cfg):
    loops = cfg.cross_loops
    assert set(loops.base_d_mm) == set(PieceType)
    assert min(loops.base_d_mm.values()) > loops.disc.outer_d_mm


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        ("loop.mean_width_mm", 60.0, "wider than a square"),
        ("disc.core_d_mm", 17.0, "core"),
        ("disc.outer_d_mm", 30.0, "base"),
        ("disc.height_mm", 0.15, "slot"),
        ("rig.row_pins", ["D7", "D8", "Z9"], "Z9"),
        ("rig.column_pins", ["A1", "A3", "D7"], "twice"),
        ("rig.column_pins", ["A1", "A3"], "one pin per loop"),
        ("scan.presence_threshold", 1.5, "presence_threshold"),
        ("scan.offset_steps", 12, "odd"),
        ("scan.burst_cycles", 0, "burst_cycles"),
        ("scan.converters", 0, "converters"),
        ("scan.tuning_tol_pct", 3.0, "offset_span_pct"),
        ("tolerances.q_spread_pct", 100.0, "q_spread_pct"),
        ("base_d_mm", {"pawn": 28.0}, "six piece types"),
        ("acceptance.placements", 18, "multiple of 4"),
        ("acceptance.placements", 0, "multiple of 4"),
        ("rig.wiring.rest_divider_ohm", [10000.0, 2200.0], "rest_v"),
        ("rig.wiring.series_w", 0.25, "series_w"),
    ],
)
def test_inconsistent_values_are_refused(raw_config_dict, path, value, message):
    with pytest.raises(ValidationError, match=message):
        BoardConfig.model_validate(_with(raw_config_dict, path, value))
