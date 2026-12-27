"""Command-line entry point.

python -m chessboard_calc report [--pitch 40|50|all]
python -m chessboard_calc loops [--boards N] [--seed S] [--jobs J]
"""

from __future__ import annotations

import argparse
import sys

from .config import DEFAULT_CONFIG_PATH, BoardConfig, load_config
from .crossloops import Stance, campaign_table, run_campaign, scan_time_s
from .report import full_report


def _report(cfg: BoardConfig, args: argparse.Namespace) -> str:
    if args.pitch == "all":
        return full_report(cfg, list(cfg.pitch.candidates_mm))
    return full_report(cfg, [float(args.pitch)])


def _loops(cfg: BoardConfig, args: argparse.Namespace) -> str:
    tallies = [
        (stance, run_campaign(cfg, stance, args.boards, args.seed, args.jobs)) for stance in Stance
    ]
    return f"{campaign_table(tallies)}\n\nOne scan of the board takes {scan_time_s(cfg):.2f} s."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="chessboard_calc")
    sub = parser.add_subparsers(dest="command", required=True)
    rep = sub.add_parser("report", help="print the resolved parameter tables")
    rep.add_argument("--pitch", default="all", help="a pitch in mm, or 'all' (default)")
    rep.set_defaults(run=_report)
    loops = sub.add_parser("loops", help="simulate whole boards read by crossed loops")
    loops.add_argument("--boards", type=int, default=200, help="boards per stance (default 200)")
    loops.add_argument("--seed", type=int, default=1, help="seed of the random boards")
    loops.add_argument("--jobs", type=int, default=1, help="processes to share the boards between")
    loops.set_defaults(run=_loops)
    for command in (rep, loops):
        command.add_argument("--config", default=DEFAULT_CONFIG_PATH, help="path to board.yaml")
    args = parser.parse_args(argv)

    print(args.run(load_config(args.config), args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
