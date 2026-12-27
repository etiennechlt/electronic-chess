"""Loop test at the bench (measurements/essai-boucles.md).

    python measurements/loops.py tune black_pawn           own frequency of a disc
    python measurements/loops.py run                       the whole test, step by step
    python measurements/loops.py run B3 --again            one check, recorded anew
    python measurements/loops.py run black_pawn_2 --again  a disc, and the checks it serves
    python measurements/loops.py report                    table of the last session, in French
    python measurements/loops.py run --simulate            rehearsal without hardware

Raw recordings go to measurements/data/loops/<date>, one file per step. An
interrupted session resumes where it stopped. What is recorded anew stays
in a replaced-<n> folder.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import functools
import sys
import tempfile
import termios
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

from loopchecks import Outcome, judge, pending
from looplink import Board, LinkError, Scan, parse_reply
from loopreferences import (
    Bench,
    References,
    check_empty,
    check_wiring,
    loudest_when_empty,
    make_reference,
    make_references,
    refuse_a_disc_left_beside,
    refuse_a_weak_loop,
    tuning_report,
    widest_pair,
)
from loopreport import markdown_report
from loopsession import Session, SessionError, latest_folder
from loopsim import make_simulated_rig
from loopsteps import (
    CENTRE,
    CHECKS,
    DISCS_OF,
    Placed,
    Step,
    check_steps,
    empty_step,
    instruction,
    reference_steps,
    rig_discs,
    wiring_step,
)
from loopwatch import Spoilt, watch

from chessboard_calc.config import BoardConfig, load_config
from chessboard_calc.looprig import RigFault
from chessboard_calc.resonance import frequency_plan

DATA = Path(__file__).resolve().parent / "data" / "loops"
GAINS = (1, 2, 4, 8)
ATTEMPTS = 3  # recordings of a step before giving up
DOTS = 10  # shown while a step is recorded
STOPPED = 130  # exit status of an interrupted command
STATES = {True: "passed", False: "FAILED", None: "no verdict, the report says why"}

Record = Callable[[Step, int], str]


# ---- at the bench ----------------------------------------------------------


def _ask(prompt: str) -> str:
    """The answer to a prompt. Keys pressed before it showed are dropped: an
    Enter too many would record the next step before its discs are laid."""
    if sys.stdin.isatty():
        termios.tcflush(sys.stdin, termios.TCIFLUSH)
    return input(prompt)


def _scan_step(board: Board, step: Step, gain: int) -> str:
    """Every scan a step asks for, as text. The screen follows: when it stays
    still, people press Enter again or take the disc away."""
    texts, total, end = [], len(step.asked), " stopped"
    print("  recording, touch nothing ", end="", flush=True)
    try:
        for count, klass in enumerate(step.asked, start=1):
            texts.append(board.scan(klass, gain, step.square))
            new_dots = count * DOTS // total - (count - 1) * DOTS // total
            print("." * new_dots, end="", flush=True)
        end = " done"
    finally:
        print(end)
    return "".join(texts)


@contextlib.contextmanager
def _recorder(cfg: BoardConfig, args: argparse.Namespace) -> Iterator[Record]:
    """Records a step: on the board once its discs are placed, or on paper."""
    if args.simulate:
        yield make_simulated_rig(cfg).record
        return
    with Board(cfg, args.port) as board:

        def record(step: Step, gain: int) -> str:
            _ask(f"{instruction(cfg, step)}\n  then press Enter ")
            return _scan_step(board, step, gain)

        yield record


# ---- run -------------------------------------------------------------------


def _record_missing(
    session: Session,
    record: Record,
    step: Step,
    verify: Callable[[list[Scan]], object],
) -> None:
    """Records a step unless it already is. Nothing is saved until the reply
    is sound and `verify` raises no RigFault: the person mends, then repeats.
    A check that stays spoilt is kept as it is: it gets no verdict, and the
    session goes on."""
    if session.has([step]):
        return
    for attempt in range(1, ATTEMPTS + 1):
        text = record(step, session.gain)
        try:
            verify(parse_reply(session.cfg, text, step.asked, session.gain, step.square))
        except (LinkError, RigFault) as fault:
            if attempt < ATTEMPTS:
                print(f"  {fault}. Once fixed, record it again.")
                continue
            if not isinstance(fault, Spoilt):
                raise SessionError(f"{step.name}: {fault}") from fault
            print(f"  {fault}. It is kept as it is.")
        session.save(step, text)
        return


def _prepare(bench: Bench, session: Session, record: Record, checks: Sequence[str]) -> References:
    """What the checks are measured against. The wires come first: once they
    are moved, what was recorded before is worth nothing."""
    references = reference_steps(bench.cfg, checks)
    wiring = wiring_step(bench.cfg, references[0].placed[0].disc)
    _record_missing(session, record, wiring, lambda scans: check_wiring(bench, wiring, scans))
    for step in references:
        disc = step.placed[0].disc
        _record_missing(
            session, record, step, lambda scans, disc=disc: make_reference(bench, disc, scans)
        )
    measured = make_references(bench, session.load(references))
    refuse_a_disc_left_beside(measured)
    refuse_a_weak_loop(bench, measured)
    _record_missing(
        session,
        record,
        empty_step(bench.cfg),
        lambda scans: check_empty(bench, scans, measured),
    )
    return measured


def _named_checks(named: Sequence[str]) -> list[str]:
    """The checks named and those a named disc serves, or all of them."""
    return [
        check
        for check in CHECKS
        if not named or check in named or set(named).intersection(DISCS_OF[check])
    ]


def _replaced(cfg: BoardConfig, session: Session, named: Sequence[str]) -> list[str]:
    """Names of the recordings that --again sets aside."""
    if not named:
        return session.names()
    discs = [f"reference-{name}" for name in named if name in rig_discs(cfg)]
    return discs + [step.name for c in _named_checks(named) for step in check_steps(cfg, c, None)]


def _stale(session: Session, check: str, steps: Sequence[Step]) -> list[str]:
    """Recordings of a check made before one of its references was made anew:
    with a disc that has changed since, or with another pair of pawns."""
    references = [step.name for step in reference_steps(session.cfg, [check])]
    recorded = [step.name for step in steps if session.has([step])]
    return [name for name in recorded if session.is_older(name, references)]


def _run(bench: Bench, args: argparse.Namespace, folder: Path) -> int:
    source = "simulation" if args.simulate else "board"
    session = Session.open(bench.cfg, folder, source, args.gain)
    checks = _named_checks(args.named)
    print(f"Recordings in {folder}")
    with _recorder(bench.cfg, args) as record:
        if args.again:
            session.archive(_replaced(bench.cfg, session, args.named))
        measured = _prepare(bench, session, record, checks)
        for check in checks:
            steps = check_steps(bench.cfg, check, widest_pair(measured))
            session.archive(_stale(session, check, steps))
            for step in steps:
                verify = functools.partial(watch, bench, check, step, references=measured)
                _record_missing(session, record, step, verify)
            outcome = judge(bench, check, session.load(steps), measured)
            print(f"{check}: {STATES[outcome.passed]}")
    return _report(bench, session)


# ---- report ----------------------------------------------------------------


def _outcomes(bench: Bench, session: Session, measured: References) -> list[Outcome]:
    outcomes = []
    for check in CHECKS:
        steps = check_steps(bench.cfg, check, widest_pair(measured))
        is_ready = session.has([*steps, *reference_steps(bench.cfg, [check])]) and not _stale(
            session, check, steps
        )
        outcomes.append(
            judge(bench, check, session.load(steps), measured)
            if is_ready
            else pending(bench.cfg, check)
        )
    return outcomes


def _report(bench: Bench, session: Session) -> int:
    steps = [step for step in reference_steps(bench.cfg, CHECKS) if session.has([step])]
    if not steps:
        raise SessionError(f"no disc measured in {session.folder}: start with the run command")
    recorded = session.load(steps)
    measured, empty = make_references(bench, recorded), empty_step(bench.cfg)
    silence = session.load([empty])[empty.name] if session.has([empty]) else None
    text = markdown_report(
        bench,
        title=session.folder.name,
        simulated=session.source == "simulation",
        crystal=all(scan.crystal for scans in recorded.values() for scan in scans),
        references=measured,
        empty=loudest_when_empty(bench, silence, measured) if silence else None,
        outcomes=_outcomes(bench, session, measured),
    )
    (session.folder / "rapport.md").write_text(text, encoding="utf-8")
    print(f"\n{text}")
    return 0


# ---- tune ------------------------------------------------------------------


def _tune(bench: Bench, args: argparse.Namespace) -> int:
    cfg, gain, klass = bench.cfg, args.gain or 1, _piece_names(bench.cfg).index(args.piece)
    readings = cfg.cross_loops.acceptance.reference_readings
    step = Step("tune", (Placed(args.piece, CENTRE),), (klass,), readings, CENTRE)
    with Board(cfg, args.port) as board:
        while _ask(f"{args.piece} alone on {CENTRE}, then Enter (q to stop) ").strip() != "q":
            text = _scan_step(board, step, gain)
            try:
                scans = parse_reply(cfg, text, step.asked, gain, CENTRE)
                print(f"  {tuning_report(bench, klass, scans)}")
            except (LinkError, RigFault) as fault:
                print(f"  {fault}")
    return 0


# ---- command line ----------------------------------------------------------


def _piece_names(cfg: BoardConfig) -> list[str]:
    return [f"{line.color}_{line.piece}" for line in frequency_plan(cfg).lines]


def _options() -> argparse.ArgumentParser:
    """Options understood before the command as after it: those left out say
    nothing, so that neither place hides what the other one gave."""
    options = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    options.add_argument("--port", help="serial port of the Nucleo, found alone when omitted")
    options.add_argument("--gain", type=int, choices=GAINS, help="internal amplifier, 1 at first")
    options.add_argument("--session", type=Path, help="folder of the recordings, else by date")
    options.add_argument("--simulate", action="store_true", help="rehearse without hardware")
    return options


def _command_line(cfg: BoardConfig) -> argparse.ArgumentParser:
    title = __doc__.split("\n")[0]
    parser = argparse.ArgumentParser(prog="loops.py", description=title, parents=[_options()])
    parser.set_defaults(port=None, gain=None, session=None, simulate=False, named=[], again=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, help: str) -> argparse.ArgumentParser:
        return commands.add_parser(name, help=help, parents=[_options()])

    tune = command("tune", "own frequency of a disc laid on b2")
    tune.add_argument("piece", choices=_piece_names(cfg))
    run = command("run", "guided session, all checks unless some are named")
    run.add_argument(
        "named", nargs="*", metavar="CHECK", help=f"{' '.join(CHECKS)}, or a disc with --again"
    )
    run.add_argument("--again", action="store_true", help="record anew what is named, or all")
    command("report", "table of the last session, in French")
    return parser


def _parse(cfg: BoardConfig, words: Sequence[str] | None) -> argparse.Namespace:
    parser, discs = _command_line(cfg), list(rig_discs(cfg))
    args = parser.parse_args(words)
    for name in args.named:
        if name not in CHECKS and name not in discs:
            parser.error(f"unknown check {name}, choose among {' '.join([*CHECKS, *discs])}")
        if name in discs and not args.again:
            parser.error(f"{name} is a disc: add --again to measure it anew")
    if args.again and "B0" in args.named:
        parser.error("B0 judges references: name the disc instead, as in run white_king --again")
    if args.command == "tune" and args.simulate:
        parser.error("tune needs the board: a simulated disc has nothing to tune")
    return args


def _execute(cfg: BoardConfig, args: argparse.Namespace) -> int:
    bench, today = Bench.from_config(cfg), datetime.date.today().isoformat()
    if args.command == "tune":
        return _tune(bench, args)
    if args.command == "report":
        return _report(bench, Session.open(cfg, args.session or latest_folder(DATA)))
    if args.simulate and args.session is None:
        with tempfile.TemporaryDirectory() as folder:
            return _run(bench, args, Path(folder) / today)
    return _run(bench, args, args.session or DATA / today)


def main(words: Sequence[str] | None = None) -> int:
    cfg = load_config()
    args = _parse(cfg, words)
    try:
        return _execute(cfg, args)
    except (LinkError, RigFault, SessionError) as error:
        print(f"loops: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # of a file, which it names, or else of the serial port
        hint = "" if error.filename else ": is the USB cable of the Nucleo still plugged in?"
        print(f"loops: {error}{hint}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nloops: stopped, the steps recorded so far are kept", file=sys.stderr)
        return STOPPED


if __name__ == "__main__":
    sys.exit(main())
