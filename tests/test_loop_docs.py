"""The documents of the loop test repeat numbers for whoever holds the
soldering iron. Every one of them is checked here against
config/board.yaml, or against the simulation it comes from."""

import math
import re
import statistics
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
_BITS_PER_BYTE = 10  # on a serial link: start, eight bits, stop
sys.path.insert(0, str(ROOT / "measurements"))
sys.path.insert(0, str(ROOT / "mechanical"))

from loop_breadboard import BRIDGES, hole_mm, nucleo_wires, strip  # noqa: E402
from loop_rig import BODIES, part_parameters  # noqa: E402
from loopchecks import judge, pending  # noqa: E402
from loopfaults import rewound  # noqa: E402
from looplink import SQUARES, format_scan, parse_scans  # noqa: E402
from loopreferences import Bench, make_references, measure_shares, widest_pair  # noqa: E402
from loopsim import make_simulated_rig  # noqa: E402
from loopsteps import (  # noqa: E402
    CHECKS,
    DISCS_OF,
    PAWNS,
    check_steps,
    reference_steps,
    rig_discs,
    square_index,
)

from chessboard_calc.crossloops import scan_time_s  # noqa: E402
from chessboard_calc.loopfield import loop_disc_mutual_uH, rig_loops  # noqa: E402
from chessboard_calc.looprig import (  # noqa: E402
    loop_wire_ohm,
    make_rig_model,
    signal_over_metal,
    simulate_scan,
)
from chessboard_calc.physics import RHO_CU_OHM_M  # noqa: E402
from chessboard_calc.resonance import frequency_plan  # noqa: E402
from chessboard_calc.winding import disc_quality, disc_winding, turn_worth  # noqa: E402

PIECES_OF_A_SET = 34  # with one spare queen on each side
NOISE_HELD_PCT = 3.0  # what one reading may carry without an error, ADR 0011

FRENCH_CLASS = {
    "black_pawn": "Pion noir",
    "white_pawn": "Pion blanc",
    "white_knight": "Cavalier blanc",
    "white_king": "Roi blanc",
}


@pytest.fixture(scope="module")
def plan():
    return (ROOT / "measurements" / "essai-boucles.md").read_text(encoding="utf-8")


def _number(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def _table_row(text: str, first_cell: str, after: str = "") -> list[str]:
    """Cells of the row of a Markdown table that starts with `first_cell`."""
    rest = text[text.index(after) :]
    row = re.search(rf"^\| {re.escape(first_cell)} \|(.*)\|$", rest, re.M)
    assert row, f"no row {first_cell!r} in the plan"
    return [cell.strip() for cell in row[1].split("|")]


def test_tried_values_are_those_of_the_yaml(cfg, plan):
    crossed = cfg.cross_loops
    loop, disc, scan = crossed.loop, crossed.disc, crossed.scan
    expected = {
        "Boucle": f"{loop.turns} spires jointives, largeur moyenne {_number(loop.mean_width_mm)} "
        f"mm, longueur {_number(cfg.plateau.grid * cfg.pitch.plateau_mm)} mm",
        "Disque bobiné": f"{disc.turns} spires de fil de {_number(disc.wire_mm)} mm, noyau "
        f"{_number(disc.core_d_mm)} mm, hauteur {_number(disc.height_mm)} mm, soit environ "
        f"{_number(disc.outer_d_mm)} mm de diamètre et {_number(cfg.resonator.L_target_uH)} µH",
        "Salve": f"{scan.burst_cycles} périodes à la fréquence de la classe",
        "Silence avant l'écoute": f"{_number(scan.blanking_us)} µs",
        "Écoute": f"{_number(scan.listen_us)} µs",
        "Seuil de présence": f"{100 * scan.presence_threshold:.0f} % d'une pièce centrée",
        "Accord": f"fréquence propre à moins de {_number(scan.tuning_tol_pct)} % de celle de "
        "la classe",
    }
    assert {name: _table_row(plan, name)[0] for name in expected} == expected


def test_discs_are_wound_and_tuned_as_the_yaml_says(cfg, plan):
    disc = cfg.cross_loops.disc
    assert f"Bobiner {disc.turns + disc.spare_turns} spires" in plan
    assert f"environ {100 * turn_worth(cfg):.1f} %".replace(".", ",") in plan
    lines = {f"{line.color}_{line.piece}": line for line in frequency_plan(cfg).lines}
    for name, french in FRENCH_CLASS.items():
        capacitor, frequency = _table_row(plan, french, after="| Classe |")
        assert capacitor == f"{_number(lines[name].cap_nF)} nF"
        assert frequency == f"{lines[name].f0_hz / 1e3:.0f} kHz"


def test_loops_are_laid_where_the_yaml_puts_them(cfg, plan):
    margin = (cfg.pitch.plateau_mm - cfg.cross_loops.loop.mean_width_mm) / 2.0
    assert f"à {_number(margin)} mm des deux bords" in plan


def _free_end_m(plan: str) -> float:
    return int(re.search(r"Laisser (\d+) cm", plan)[1]) / 100.0


def _wire_mm2(cfg) -> float:
    return math.pi / 4.0 * cfg.cross_loops.disc.wire_mm**2


def test_the_wire_bought_is_enough_for_the_rig_then_for_the_pieces(cfg, plan):
    wire = f"Fil émaillé soudable {_number(cfg.cross_loops.disc.wire_mm)} mm"
    spool_m = float(re.search(rf"^\| {wire}, (\d+) m \|", plan, re.M)[1])
    loops_m = rig_loops(cfg).count * 2 * (loop_wire_ohm(cfg) * _wire_mm2(cfg) / RHO_CU_OHM_M / 1e6)
    disc_m = float(disc_winding(cfg).length_m.sum()) + 0.10  # two free ends of 5 cm
    free_ends_m = _free_end_m(plan) * 4 * rig_loops(cfg).count  # two per loop, rows then columns
    rig_m = loops_m + free_ends_m + (len(rig_discs(cfg)) + 3) * disc_m
    (quoted,) = re.findall(r"L'essai en consomme environ (\d+) m", plan)
    assert float(quoted) == pytest.approx(rig_m, rel=0.05)
    assert spool_m > rig_m + (PIECES_OF_A_SET - len(rig_discs(cfg))) * disc_m


def test_the_quality_to_expect_is_that_of_the_winding(cfg, plan):
    quality = disc_quality(cfg)
    (pawn, king) = re.search(
        r"environ (\d+) pour un pion noir, (\d+) pour le\s+roi blanc", plan
    ).groups()
    assert (float(pawn), float(king)) == pytest.approx((quality[0], quality[-1]), abs=0.6)


def test_the_readings_to_average_follow_from_the_noise_allowed(cfg, plan):
    # B1: at the mark, noise is 10 % of a piece; averaging n readings divides it by sqrt(n)
    noise_pct = 100.0 * 10.0 ** (-cfg.cross_loops.acceptance.snr_min_db / 20.0)
    count, once_s = math.ceil((noise_pct / NOISE_HELD_PCT) ** 2), scan_time_s(cfg)
    decision = (ROOT / "docs" / "adr" / "0011-boucles-croisees-tuiles-passives.md").read_text(
        "utf-8"
    )
    for text, told in (
        (plan, r"moyenner (\d+) scans, soit ([\d,]+) s au lieu de ([\d,]+) s"),
        (decision, r"(\d+) scans et ([\d,]+) s au lieu de ([\d,]+) s"),
    ):
        said = re.search(told, re.sub(r"\s+", " ", text))
        assert int(said[1]) == count
        seconds = [float(value.replace(",", ".")) for value in said.groups()[1:]]
        assert seconds == pytest.approx([count * once_s, once_s], rel=0.1)


def test_every_disc_of_the_rig_is_in_the_plan(cfg):
    assert {re.sub(r"_\d$", "", name) for name in rig_discs(cfg)} == set(FRENCH_CLASS)


def test_printed_parts_are_those_of_the_design(cfg, plan):
    sizes, disc = part_parameters(cfg), cfg.cross_loops.disc
    coil_h = disc.height_mm
    for name in BODIES:
        assert f"`{name}`" in plan
    assert f"`test-base` ({len(rig_discs(cfg))} exemplaires)" in plan
    assert f"s'arrêtent à {_number(coil_h)} mm l'une de l'autre" in plan
    assert f"écartées de {_number(coil_h)} mm sur une vis M{_number(disc.core_d_mm)}" in plan
    assert f"son fond de {_number(sizes['floor_t'])} mm" in plan
    assert f"rondelle de carton de {_number(sizes['floor_t'])} mm" in plan
    clamped = sizes["flange_t"] + coil_h + sizes["lid_t"]
    held_in_the_chuck = 15.0
    (screw,) = set(re.findall(r"vis M3 x (\d+)", plan))
    assert float(screw) - clamped >= held_in_the_chuck


def test_loop_ends_reach_the_breadboard_on_soldered_pins(cfg, plan):
    rig = cfg.cross_loops.rig
    ends = 2 * (len(rig.row_pins) + len(rig.column_pins))
    assert f"{ends} broches mâles" in _table_row(plan, "Platine d'essai", after="## 2.")[0]
    steps = plan[plan.index("### Boucles") : plan.index("### Pièces imprimées")]
    assert "broche mâle" in steps and "émail" in steps


def test_the_list_has_every_wire_of_the_breadboard(cfg, plan):
    lot = _table_row(plan, "Platine d'essai", after="## 2.")[0]
    assert f"{len(nucleo_wires(cfg.cross_loops.rig))} fils mâle-mâle de 20 cm" in lot
    assert "un jeu de fils courts rigides" in lot
    lengths = [math.dist(*(hole_mm(hole) for hole in bridge)) for bridge in BRIDGES]
    assert f"{len(BRIDGES)} fils de {min(lengths):.0f} à {max(lengths):.0f} mm" in plan


def test_the_totals_are_the_sums_of_the_list(plan):
    rows = re.findall(r"^\| ([^|]+) \|.*\| ([\d,]+)(?: à ([\d,]+))? EUR \|", plan, re.M)
    prices = {name: [float((bound or low).replace(",", ".")) for bound in (low, high)]
              for name, low, high in rows}
    assert len(prices) == 9
    already_there = ("Platine d'essai", "Carton rigide", "Gabarit de bobinage")
    for told, left_out in (
        (r"Total : \*\*(\d+) à (\d+) EUR hors ports\*\*", ()),
        (r"ou (\d+) à (\d+) EUR si la platine", already_there),
    ):
        bought = [price for name, price in prices.items() if not name.startswith(left_out)]
        figures = [float(figure) for figure in re.search(told, plan).groups()]
        assert figures == pytest.approx([sum(b) for b in zip(*bought, strict=True)], abs=0.51)


def test_the_wires_that_join_a_cut_rail_are_where_the_plan_says(plan):
    joining = [
        pair for pair in BRIDGES
        if pair[0][0] in "BT" and pair[0][:2] == pair[1][:2]
    ]
    assert all(strip(one) != strip(other) for one, other in joining)
    columns = [int(hole[2:]) for pair in joining for hole in pair]
    assert len(joining) == 2
    assert f"Les deux noirs des colonnes {min(columns)} à {max(columns)}" in plan


def test_the_resistance_to_expect_counts_the_free_ends(cfg, plan):
    section_m2 = _wire_mm2(cfg) * 1e-6
    expected = loop_wire_ohm(cfg) + 2.0 * _free_end_m(plan) * RHO_CU_OHM_M / section_m2
    quoted = re.search(r"environ ([\d,]+) ohms? par\s+boucle", plan)[1].replace(",", ".")
    assert float(quoted) == pytest.approx(expected, rel=0.1)


def test_readme_says_what_the_first_check_should_read(cfg):
    readme = (ROOT / "firmware" / "loops" / "README.md").read_text(encoding="utf-8")
    entry = cfg.cross_loops.rig.input
    quoted = int(re.search(r"autour de (\d+)", readme)[1])
    assert quoted == pytest.approx(entry.rest_v / entry.adc_vref_v * 2**entry.adc_bits, rel=0.02)


def test_what_metal_leaves_of_the_signal_is_what_is_computed(cfg, plan):
    quoted = re.search(r"il ne laisse que (.+?)\.\n", plan, re.S)[1]
    figures = re.findall(r"(\d+) %(?: du\s+signal)? à\s+(\d+) mm", quoted)
    assert len(figures) == 4
    for left_pct, sheet_mm in figures:
        assert 100 * signal_over_metal(cfg, float(sheet_mm)) == pytest.approx(int(left_pct), abs=1)


def test_the_decision_warns_of_metal_as_computed(cfg):
    text = re.sub(r"\s+", " ", next((ROOT / "docs/adr").glob("0011-*.md")).read_text("utf-8"))
    told = (
        r"à (\d+) mm sous les boucles retire environ un quart du signal, "
        r"à (\d+) mm les trois quarts"
    )
    far_mm, near_mm = re.search(told, text).groups()
    assert 1 - signal_over_metal(cfg, float(far_mm)) == pytest.approx(0.25, abs=0.03)
    assert 1 - signal_over_metal(cfg, float(near_mm)) == pytest.approx(0.75, abs=0.03)


def test_marks_on_the_wood_are_those_of_the_bases(cfg, plan):
    radius, lean = part_parameters(cfg)["base_d"] / 2.0, cfg.cross_loops.acceptance.lean_mm
    assert f"un repère à {_number(radius)} mm du centre" in plan
    assert f"un autre à {_number(radius + lean)} mm" in plan
    assert radius + lean < cfg.pitch.plateau_mm / 2.0


def test_wiring_uses_the_pins_of_the_yaml(cfg, plan):
    rig, pins = cfg.cross_loops.rig, cfg.bench.arduino_pins
    for pin in rig.row_pins:
        assert f"| {pin} ({pins[pin]}) |" in plan
    named = [f"{pin} ({pins[pin]})" for pin in rig.column_pins]
    assert f"{named[0]}, {named[1]} et {named[2]}" in plan
    assert rig.driver.part in plan
    assert f"{_number(rig.driver.r_series_ohm)} ohms, puis début des boucles de rangée" in plan
    assert f"| {_number(rig.input.r_ohm)} ohms, puis" in plan


def test_readme_shows_the_replies_the_program_gives(cfg):
    readme = (ROOT / "firmware" / "loops" / "README.md").read_text(encoding="utf-8")
    records = dict.fromkeys(SQUARES, [0] * cfg.cross_loops.scan.samples(cfg.mcu.sysclk_mhz))
    header = format_scan(cfg, klass=0, gain=1, codes=records).splitlines()[0]
    assert header in readme
    (identity,) = re.findall(r"^# loops (.+)$", readme, re.M)
    assert set(identity.split()) <= set(header.split())
    assert f"a1,<{len(records['a1'])} codes>,<somme>" in readme


def test_criteria_are_those_the_program_applies(cfg, plan):
    for check in CHECKS:
        criterion = _table_row(plan, check, after="## 6.")[0]
        assert criterion == pending(cfg, check).criterion


def test_the_averages_told_are_those_of_the_yaml(cfg, plan):
    limits, text = cfg.cross_loops.acceptance, re.sub(r"\s+", " ", plan)
    assert (
        f"Chaque référence est la moyenne de {limits.reference_readings} salves par case, "
        f"chaque valeur de B2 à B5 celle de {limits.averaged}" in text
    )
    assert f"{limits.readings} salves pour chacune des douze classes" in text


def test_the_waits_told_are_those_of_the_link(cfg, plan):
    crossed, rig = cfg.cross_loops, make_simulated_rig(cfg, seed=1)
    burst_us = crossed.scan.settle_us + crossed.scan.blanking_us + crossed.scan.listen_us

    def seconds(step):
        bursts = len(step.asked) * (1 if step.square else len(SQUARES))
        link_s = len(rig.record(step, 1)) * _BITS_PER_BYTE / crossed.rig.console_baud
        return link_s + bursts * burst_us * 1e-6

    def waits(*checks):
        return [seconds(step) for check in checks for step in check_steps(cfg, check, PAWNS[:2])]

    told = r"points avance : (\d+) à (\d+) s, (\d+) s pour B6 et (\d+) s pour\s+B1"
    low, high, cell, noise = map(int, re.search(told, plan).groups())
    quick = [*map(seconds, reference_steps(cfg, CHECKS)), *waits("B2", "B3", "B4", "B5")]
    assert (round(min(quick)), round(max(quick))) == (low, high)
    assert {round(wait) for wait in waits("B6")} == {cell}
    assert {round(wait) for wait in waits("B1")} == {noise}


def test_a_finer_wire_helps_the_white_discs_alone(cfg, plan):
    text = re.sub(r"\s+", " ", plan)
    wires = re.search(r"essayer un fil de (0,\d+) à (0,\d+) mm", text).groups()
    least, most = map(int, re.search(r"rend (\d+) à (\d+) points de Q", text).groups())
    gained = np.array(
        [
            disc_quality(rewound(cfg, "disc", wire_mm=float(wire.replace(",", "."))))
            - disc_quality(cfg)
            for wire in wires
        ]
    )
    klass = rig_discs(cfg)
    white = gained[:, [klass[name] for name in ("white_pawn", "white_knight", "white_king")]]
    assert (round(white.min()), round(white.max())) == (least, most)
    assert gained[:, klass["black_pawn_1"]].max() < 0.5


def test_wider_loops_gain_what_the_plan_says_on_shifted_pieces(cfg, plan):
    told = r"élargir les boucles à (\d+) mm.*?y gagne (\d+) points"
    width_mm, points = map(int, re.search(told, plan, re.S).groups())

    def worst_shifted_pawn(tried):
        # the disc alone, tuned right: what the loops answer to 10 mm off centre
        model = make_rig_model(tried)
        centre, shift = model.loops.center_mm(1), tried.cross_loops.tolerances.lean_max_mm
        spots = [(-shift, 0.0), (shift, 0.0), (0.0, -shift), (0.0, shift)]

        def heard(dx, dy):
            place = [centre + dx], [centre + dy]
            row = loop_disc_mutual_uH(model.loops, model.disc, *place, model.heights_mm[0])
            column = loop_disc_mutual_uH(
                model.loops, model.disc, *reversed(place), model.heights_mm[1]
            )
            return float(row[1, 0] * column[1, 0])

        return min(heard(*spot) for spot in spots) / heard(0.0, 0.0)

    gained = worst_shifted_pawn(rewound(cfg, "loop", mean_width_mm=float(width_mm)))
    gained -= worst_shifted_pawn(cfg)
    assert 100 * gained == pytest.approx(points, abs=1.0)


def _recorder(rig, gain=1):
    def recordings(steps):
        return {step.name: parse_scans(rig.cfg, rig.record(step, gain)) for step in steps}

    return recordings


@pytest.fixture(scope="module")
def rehearsal(cfg):
    """Values of a simulated session drawn apart from those of the plan."""
    bench, recordings = Bench.from_config(cfg), _recorder(make_simulated_rig(cfg, seed=1))
    references = make_references(bench, recordings(reference_steps(cfg, CHECKS)))
    pair = widest_pair(references)
    return {
        check: judge(bench, check, recordings(check_steps(cfg, check, pair)), references).values
        for check in CHECKS
    }


def _bounds(cell: str) -> list[float]:
    return [float(value.replace(",", ".")) for value in re.findall(r"-?\d+(?:,\d+)?", cell)]


def test_expected_values_are_those_of_the_simulation(plan, rehearsal):
    model = {check: _table_row(plan, check, after="## 6.")[1] for check in CHECKS}
    half = 0.5  # the plan is rounded to the unit

    low, high = _bounds(model["B0"])
    assert low - half <= rehearsal["B0"]["quality_min"]
    assert rehearsal["B0"]["quality_max"] <= high + half
    low, high = _bounds(model["B1"])
    assert low - half <= rehearsal["B1"]["snr_db"] <= high + half
    low, high = _bounds(model["B2"])
    assert low - half <= 100 * rehearsal["B2"]["piece_min"]
    assert 100 * rehearsal["B2"]["piece_max"] <= high + half
    low, high, pieces = (
        float(n)
        for n in re.match(
            r"(-\d+) à (-\d+) % sur b2, pions à (\d+) % au moins", model["B3"]
        ).groups()
    )
    assert low - half <= 100 * rehearsal["B3"]["empty"] <= high + half
    assert pieces - half <= 100 * rehearsal["B3"]["piece_min"]
    assert _bounds(model["B4"])[0] - half <= 100 * rehearsal["B4"]["piece_min"]
    assert model["B5"] == "aucune erreur" and rehearsal["B5"]["errors"] == 0
    assert rehearsal["B6"]["shift_hz"] < 1e3 * _bounds(model["B6"])[0]


def test_the_defects_simulated_are_those_the_plan_tells(cfg, plan):
    crossed, text = cfg.cross_loops, re.sub(r"\s+", " ", plan)
    assert f"pertes tirées à {_number(crossed.tolerances.q_spread_pct)} % près" in text
    assert f"boucles inégales de {_number(crossed.tolerances.gain_pct)} %" in text
    assert f"disques posés à {_number(crossed.rig.placing_mm)} mm près de leur repère" in text


def test_the_first_peak_is_that_of_the_circuit_model(cfg, plan):
    low, high = map(int, re.search(r"premier pic de (\d+) à (\d+) mV", plan).groups())
    rig = make_simulated_rig(cfg, seed=1)
    for name in rig_discs(cfg):
        disc = replace(rig.discs[name], x_mm=rig.model.loops.center_mm(1))
        disc = replace(disc, y_mm=disc.x_mm)
        heard = simulate_scan(rig.model, [disc], disc.klass)[1, 1]
        assert low <= 1e3 * np.abs(heard).max() <= high


def test_the_noise_at_gain_4_is_that_of_the_simulation(cfg, plan):
    low, high = map(int, re.search(r", (\d+) à (\d+) dB avec\s+un gain de 4", plan).groups())
    bench, recordings = Bench.from_config(cfg), _recorder(make_simulated_rig(cfg, seed=1), gain=4)
    references = make_references(bench, recordings(reference_steps(cfg, ("B0",))))
    outcome = judge(bench, "B1", recordings(check_steps(cfg, "B1", None)), references)
    assert low - 0.5 <= outcome.values["snr_db"] <= high + 0.5


def test_what_b5_reads_is_that_of_the_simulation(cfg, plan):
    low, high = map(int, re.search(r"(\d+) à (\d+) % pour la bonne classe", plan).groups())
    bench, recordings = Bench.from_config(cfg), _recorder(make_simulated_rig(cfg, seed=1))
    references = make_references(bench, recordings(reference_steps(cfg, ("B5",))))
    steps = check_steps(cfg, "B5", None)
    for step, scans in zip(steps, recordings(steps).values(), strict=True):
        shares = {name: measure_shares(bench, scans, references[name]) for name in DISCS_OF["B5"]}
        for item in step.placed:
            heard = {name: 100 * share[square_index(item.square)] for name, share in shares.items()}
            assert low - 0.5 <= heard.pop(item.disc) <= high + 0.5
            assert max(heard.values()) < 0


def test_what_b4_reads_with_the_larger_disc_is_that_of_the_simulation(cfg, plan):
    # the disc of the comparison in ADR 0011: 24 mm, same wire, same 45 uH
    larger = rewound(cfg, "disc", turns=34, outer_d_mm=24.0, core_d_mm=19.4)
    bench = Bench.from_config(larger)

    def worst_pawn(seed):
        recordings = _recorder(make_simulated_rig(larger, seed=seed))
        references = make_references(bench, recordings(reference_steps(larger, ("B4",))))
        steps = check_steps(larger, "B4", widest_pair(references))
        return judge(bench, "B4", recordings(steps), references).values["piece_min"]

    quoted = int(re.search(r"disque de 24 mm, la médiane tombe à (\d+) %", plan)[1])
    # nine rigs, whose median wanders by about 5 points around that of many
    assert 100 * statistics.median(map(worst_pawn, range(9))) == pytest.approx(quoted, abs=8)
