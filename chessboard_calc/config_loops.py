"""Schema of the cross_loops section of config/board.yaml (ADR 0011).

Row loops send a burst, column loops listen to the ringdown of the
pieces. The section is on trial until the loop test passes
(measurements/essai-boucles.md): it holds the board values, the hand-wound
rig that checks them and the pass marks of that test.
"""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import model_validator

from .config_base import Color, PieceType, StrictModel


class LoopCfg(StrictModel):
    turns: int
    turn_pitch_mm: float
    mean_width_mm: float
    edge_clearance_mm: float
    tile_squares: int


class DiscCfg(StrictModel):
    """The flat winding of a piece, the same for the twelve classes."""

    turns: int
    spare_turns: int
    wire_mm: float
    core_d_mm: float
    outer_d_mm: float
    height_mm: float
    base_floor_mm: float

    @model_validator(mode="after")
    def _can_be_wound(self) -> DiscCfg:
        if not 0.0 < self.core_d_mm < self.outer_d_mm:
            raise ValueError("disc core must be smaller than its outer diameter")
        if not 0.0 < self.wire_mm < self.height_mm:
            raise ValueError("disc wire does not enter a slot of height_mm")
        return self


class ScanCfg(StrictModel):
    burst_cycles: int
    blanking_us: float
    listen_us: float
    settle_us: float
    converters: int
    adc_clock_div: int
    adc_cycles_per_sample: int
    presence_threshold: float
    tuning_tol_pct: float
    offset_span_pct: float
    offset_steps: int
    window_decay_ratio: float

    @model_validator(mode="after")
    def _usable(self) -> ScanCfg:
        if not 0.0 < self.presence_threshold < 1.0:
            raise ValueError("presence_threshold is a share of a centred piece, within (0, 1)")
        if self.offset_steps % 2 == 0:
            raise ValueError("offset_steps must be odd, so the class frequency itself is tried")
        if self.burst_cycles < 1:
            raise ValueError("burst_cycles: a burst lasts one period at least")
        if self.converters < 1:
            raise ValueError("converters: one column at least is listened to at a time")
        if self.tuning_tol_pct >= self.offset_span_pct:
            raise ValueError("offset_span_pct must reach past every disc accepted as in tune")
        return self

    def sample_rate_hz(self, sysclk_mhz: float) -> float:
        return sysclk_mhz * 1e6 / self.adc_clock_div / self.adc_cycles_per_sample

    def samples(self, sysclk_mhz: float) -> int:
        return round(self.listen_us * 1e-6 * self.sample_rate_hz(sysclk_mhz))


class ToleranceCfg(StrictModel):
    """Defects the simulations draw at random."""

    gain_pct: float
    lift_mm: float
    noise_pct: float
    q_spread_pct: float
    lean_max_mm: float

    @model_validator(mode="after")
    def _every_disc_still_rings(self) -> ToleranceCfg:
        if not 0.0 <= self.q_spread_pct < 100.0:
            raise ValueError("q_spread_pct must stay within [0, 100)")
        return self


class RigDriverCfg(StrictModel):
    part: str
    v: float
    r_out_ohm: float
    r_series_ohm: float


class RigInputCfg(StrictModel):
    """Column loop to converter input, resting at a small fixed voltage."""

    r_ohm: float
    c_nF: float
    rest_v: float
    noise_mv: float
    adc_vref_v: float
    adc_bits: int


class RigDiscCfg(StrictModel):
    piece: PieceType
    color: Color
    count: int


class RigWiringCfg(StrictModel):
    series_w: float
    pulldown_ohm: float
    rest_divider_ohm: tuple[float, float]
    decoupling_nF: float
    bulk_uF: float


class LoopRigCfg(StrictModel):
    """The hand-wound corner a1 to c3 of the loop test."""

    squares: int
    support_mm: float
    placing_mm: float
    row_pins: tuple[str, ...]
    column_pins: tuple[str, ...]
    console_baud: int
    driver: RigDriverCfg
    input: RigInputCfg
    wiring: RigWiringCfg
    discs: tuple[RigDiscCfg, ...]

    @model_validator(mode="after")
    def _one_pin_per_loop(self) -> LoopRigCfg:
        pins = self.row_pins + self.column_pins
        if len(self.row_pins) != self.squares or len(self.column_pins) != self.squares:
            raise ValueError(f"one pin per loop: {self.squares} rows and {self.squares} columns")
        if len(set(pins)) != len(pins):
            raise ValueError(f"rig pin used twice in {pins}")
        return self

    @model_validator(mode="after")
    def _wiring_holds_its_voltage_and_its_heat(self) -> LoopRigCfg:
        upper, lower = self.wiring.rest_divider_ohm
        rest_v = self.input.adc_vref_v * lower / (upper + lower)
        if abs(rest_v / self.input.rest_v - 1.0) > 0.05:
            raise ValueError(f"rest_divider_ohm gives {rest_v:.2f} V, not rest_v")
        driver = self.driver
        stuck_a = driver.v / (driver.r_out_ohm + driver.r_series_ohm)
        if stuck_a**2 * driver.r_series_ohm > self.wiring.series_w:
            raise ValueError("series_w: a driver stuck high would burn its resistor")
        return self


class LoopAcceptanceCfg(StrictModel):
    """Pass marks of the loop test, checks B0 to B6."""

    quality_min: float
    readings: int
    reference_readings: int
    averaged: int
    snr_min_db: float
    lean_mm: float
    piece_min: float
    empty_max: float
    placements: int
    cell_shift_max_hz: float

    @model_validator(mode="after")
    def _same_count_per_arrangement(self) -> LoopAcceptanceCfg:
        if self.placements < 4 or self.placements % 4:
            raise ValueError("placements must be a multiple of 4: two orders, centred then leaning")
        return self


class CrossLoopsCfg(StrictModel):
    loop: LoopCfg
    disc: DiscCfg
    base_d_mm: dict[PieceType, float]
    scan: ScanCfg
    tolerances: ToleranceCfg
    rig: LoopRigCfg
    acceptance: LoopAcceptanceCfg

    @model_validator(mode="after")
    def _disc_fits_every_base(self) -> CrossLoopsCfg:
        if set(self.base_d_mm) != set(PieceType):
            raise ValueError("base_d_mm must define all six piece types")
        if self.disc.outer_d_mm >= min(self.base_d_mm.values()):
            raise ValueError("the disc does not fit in the smallest base")
        return self

    def check_against_board(self, pitch_mm: float, arduino_pins: Mapping[str, str]) -> None:
        """Consistency with the sections this one borrows from."""
        if self.loop.mean_width_mm >= pitch_mm:
            raise ValueError("cross_loops.loop is wider than a square: neighbours would overlap")
        unknown = [p for p in self.rig.row_pins + self.rig.column_pins if p not in arduino_pins]
        if unknown:
            raise ValueError(f"cross_loops.rig on unknown Arduino pins: {unknown}")
