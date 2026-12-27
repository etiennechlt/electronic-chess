"""The recordings of one session of the loop test: a folder with one text
file per step, all from the same source, through the same gain and on the
same loops and discs.
"""

from __future__ import annotations

import datetime
import itertools
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from looplink import LinkError, Scan, parse_reply
from loopsteps import Step, instruction

from chessboard_calc.config import BoardConfig


class SessionError(Exception):
    """The folder of the session cannot be used as it is."""


@dataclass(frozen=True)
class _Note:
    """First line of a recording."""

    source: str
    gain: int
    wound: str  # the loops and discs, as config/board.yaml gave them that day
    time: str  # ISO, to the second: sorts as text


@dataclass(frozen=True)
class Session:
    cfg: BoardConfig
    folder: Path
    source: str  # "board" or "simulation"
    gain: int

    @classmethod
    def open(
        cls, cfg: BoardConfig, folder: Path, source: str | None = None, gain: int | None = None
    ) -> Self:
        """The session of a folder, continued as it was started. Refused before
        anything is recorded when the source, the gain or the windings changed."""
        if folder.exists() and not folder.is_dir():
            raise SessionError(f"{folder} is a file: give a folder to --session")
        notes = [_read_note(path) for path in sorted(folder.glob("*.csv"))]
        if not notes:
            return cls(cfg, folder, source or "board", gain or 1)
        if len({(note.source, note.gain, note.wound) for note in notes}) > 1:
            raise SessionError(f"{folder} mixes recordings of several sources, gains or windings")
        former, elsewhere = notes[0], "choose another folder with --session"
        if source not in (None, former.source):
            raise SessionError(f"{folder} holds recordings from the {former.source}: {elsewhere}")
        if gain not in (None, former.gain):
            raise SessionError(
                f"{folder} was recorded with a gain of {former.gain}: leave --gain out, or "
                f"{elsewhere}"
            )
        if former.wound != _wound(cfg):
            raise SessionError(
                f"{folder} was recorded with {former.wound}, config/board.yaml now gives "
                f"{_wound(cfg)}: {elsewhere}"
            )
        return cls(cfg, folder, former.source, former.gain)

    def path(self, name: str) -> Path:
        return self.folder / f"{name}.csv"

    def has(self, steps: Iterable[Step]) -> bool:
        return all(self.path(step.name).exists() for step in steps)

    def is_older(self, name: str, than: Iterable[str]) -> bool:
        """Whether a recording was made before one of those it is measured against."""
        made = _read_note(self.path(name)).time
        return any(made < _read_note(self.path(other)).time for other in than)

    def names(self) -> list[str]:
        """Every step recorded."""
        return sorted(path.stem for path in self.folder.glob("*.csv"))

    def save(self, step: Step, text: str) -> None:
        now = datetime.datetime.now().isoformat(timespec="microseconds")  # to tell which came first
        made = f"source={self.source} gain={self.gain} {_wound(self.cfg)} time={now}"
        note = f"# {made} {instruction(self.cfg, step)}"
        self.folder.mkdir(parents=True, exist_ok=True)
        draft = self.path(step.name).with_suffix(".tmp")
        draft.write_text(f"{note}\r\n{text}", encoding="ascii", newline="")
        draft.replace(self.path(step.name))  # at once: never half a recording

    def load(self, steps: Sequence[Step]) -> dict[str, list[Scan]]:
        return {step.name: self._read(step) for step in steps}

    def _read(self, step: Step) -> list[Scan]:
        path = self.path(step.name)
        text = path.read_text(encoding="ascii", errors="replace")
        try:
            return parse_reply(self.cfg, text, step.asked, self.gain, step.square)
        except LinkError as fault:
            raise SessionError(
                f"{path}: {fault}. Delete this file to record the step again"
            ) from fault

    def archive(self, names: Iterable[str]) -> None:
        """Moves recordings about to be made anew into a replaced-<n> folder."""
        paths = [path for name in names if (path := self.path(name)).exists()]
        if not paths:
            return
        folders = (self.folder / f"replaced-{number}" for number in itertools.count(1))
        aside = next(folder for folder in folders if not folder.exists())
        aside.mkdir()
        for path in paths:
            path.rename(aside / path.name)


def _wound(cfg: BoardConfig) -> str:
    """What was wound by hand: recordings mean nothing on another winding."""
    loop, disc = cfg.cross_loops.loop, cfg.cross_loops.disc
    loops = f"{loop.turns}x{loop.mean_width_mm:g}mm"
    return f"loops={loops} discs={disc.turns}x{disc.wire_mm:g}mm"


def _read_note(path: Path) -> _Note:
    with path.open(encoding="ascii", errors="replace") as file:
        note = re.match(
            r"# source=(\w+) gain=(\d+) (loops=\S+ discs=\S+) time=(\S+) ", file.readline()
        )
    if note is None:
        raise SessionError(f"{path} is not a recording of the loop test: move it away")
    return _Note(note[1], int(note[2]), note[3], note[4])


def latest_folder(data: Path) -> Path:
    """Folder of the last step recorded, whatever its name."""
    recordings = list(data.glob("*/*.csv"))
    if not recordings:
        raise SessionError(f"nothing recorded in {data}: start with the run command")
    return max(recordings, key=lambda path: path.stat().st_mtime).parent
