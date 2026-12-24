"""
accumulate.py — the CALCULUS `accumulate` operation, once.

    deposit a state under its stamp iff it differs from the nearest earlier
    deposit; deposits are immutable and outlive their producers; a same-stamp
    content mismatch is a CONFLICT.

Two stores accumulate: the chat-memory library (memories.py) and the
per-conversation summary store (summaries.py). Before this module they
each carried their own copy of the rule; the drift between them cost 196 redundant
summary deposits (issues/22). One implementation removes the class of bug —
including the writer/detector split, since the summary twin-detector evaluates the
SAME nearest_earlier_deposit the writer does, so it can never under-report what the
writer would refuse.

Why nearest-earlier, and not a folder-wide content set: these stores record a
TRAJECTORY, not a set. An unchanged reading deposits nothing, and each deposit is
named by the snapshot that FIRST exhibited it — so the store is the sequence of
changes, not the values ever produced. Given that:

  - a repeat with NOTHING between it and its twin is not an event: the reading
    never changed, and a fresh stamp would assert a change that did not happen
    (identical by construction) — suppress;
  - a repeat AFTER an intervening different reading IS an event: the oracle went
    to B and returned to A (identical by coincidence) — deposit, because a
    trajectory that omits the return is a false trajectory.

Nearest-earlier states exactly that distinction, so position is not a proxy here —
it is the semantics. A folder-wide set would erase every return.

Both stores stand under data/input, so a deposit reaches them as every other input does: it
is staged, by the export's capture or by the noun's own deposit verb, and corpus-yoga export
promote takes it into the store (issues/1350). The nearest earlier deposit is therefore sought
in the store and the stage together - `beside` names the one the deposit is not written to.
"""
import csv
from collections import Counter
from pathlib import Path
from typing import Callable, Iterable

import tier  # the repository root, which corpus-yoga hands every run (issues/1173)
from vintage import export_time   # the one export-ordering authority


def current_stamp_format() -> str:
    """The format a deposit is named in: the current row of rsc/naming/memory_deposit_vintages.csv."""
    with open(tier.REPO / 'rsc' / 'naming' / 'memory_deposit_vintages.csv') as f:
        return next(row['strptime'] for row in csv.DictReader(f) if row['status'] == 'current')


def deposits_in(*stores: Path, suffix: str) -> list[Path]:
    """The deposit files the stores hold, in the order of their stamps."""
    return sorted((p for store in stores for p in store.glob(f'*{suffix}')), key=lambda p: p.name)


def nearest_earlier_deposit(*stores: Path, stamp: str, suffix: str) -> Path | None:
    """The deposit with the greatest stamp STRICTLY before `stamp`, or None.
    Strict '<' so a deposit is never its own nearest-earlier - the writer (skips a
    reading identical to it) and the twin-detector (flags a deposit identical to
    it) must read this the same way, or the detector under-reports."""
    earlier = [p for p in deposits_in(*stores, suffix=suffix) if p.stem < stamp]
    return earlier[-1] if earlier else None


def accumulate(store: Path, stamp: str, content: str, *, suffix: str, beside: tuple[Path, ...] = ()) -> str:
    """Deposit `content` under `stamp` into `store` iff it differs from the nearest earlier
    deposit, there or beside. Returns one of:

      'deposited' - a new deposit was written;
      'unchanged' - nothing written: either the same stamp already holds this
                    content (idempotent re-run), or the nearest earlier deposit
                    is identical (the reading has not changed);
      'conflict'  - the same stamp already holds DIFFERENT content; nothing is
                    written and the existing deposit is left untouched (deposits
                    are immutable). The caller reports and fails the run.

    Reporting stays with the caller - each store speaks its own vocabulary."""
    name = f'{stamp}{suffix}'
    standing = [place / name for place in (store, *beside) if (place / name).exists()]
    if standing:
        return 'unchanged' if all(p.read_text() == content for p in standing) else 'conflict'
    prior = nearest_earlier_deposit(store, *beside, stamp=stamp, suffix=suffix)
    if prior is not None and prior.read_text() == content:
        return 'unchanged'
    store.mkdir(parents=True, exist_ok=True)
    (store / name).write_text(content)
    return 'deposited'


def stage(exports: Iterable[Path], states: Callable[[Path], Iterable[tuple[str, str]]], *, held: Path, staged: Path,
          suffix: str) -> tuple[Counter, list[str]]:
    """Each export's states, in the order of the exports' snapshots, deposited into the stage where
    neither the store nor the stage holds them: how many fell each way, and each conflict's address
    beneath the store. `states` gives an export's (folder beneath the store, content) pairs."""
    fell: Counter = Counter()
    conflicts: list[str] = []
    stamp_format = current_stamp_format()
    timed = sorted((taken, export) for export in exports if (taken := export_time(export.name)) is not None)
    for taken, export in timed:
        stamp = taken.strftime(stamp_format)
        for folder, content in states(export):
            result = accumulate(staged / folder, stamp, content, suffix=suffix, beside=(held / folder,))
            fell[result] += 1
            if result == 'conflict':
                conflicts.append((Path(folder) / f'{stamp}{suffix}').as_posix())
    return fell, conflicts
