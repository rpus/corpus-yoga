"""
copy_data.py <folder> - a copy of this checkout's data brought into a worktree of it, for `corpus-yoga
test prepare --data`, so that a test that changes data changes nothing outside the worktree
(issues/1439, issues/1443); and the refusals a worktree meets (`refuse_linked`, `refuse_beyond`).

A checkout's data may be a link to a folder it shares, and a copy of a link writes through it. So
each root is copied from where it leads, and the copy is kept only where no link within it leads
outside the worktree.
"""
import importlib
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import beyond
import facts
import spell
import tier

WHOLE = ('data', 'stage', 'fetch', 'machine-name.txt')   # each copied whole
BY_COMMAND = 'cache'   # copied a command's directory at a time, since a worktree's own gate keeps its cache there


@dataclass
class Copied:
    """Each root as it now stands here, by its name."""
    copied: dict[str, str]
    not_copied: str = facts.phrase('ext - its links lead to the live stores')


def refuse_linked(act: str, declared: dict) -> None:
    """Refuse an act in a worktree where a path its declaration names is, or stands beneath, a link
    that rsc/layout.csv says should be none, through which it would write into another checkout."""
    if tier.is_clone(tier.REPO):
        return
    layout = importlib.import_module('layout.layout')
    rows, commands = layout.rows(), layout.commands()
    links = [path for row in rows for path in layout.out_of_place(row, rows, commands) if (tier.REPO / path).is_symlink()]
    paths = [path.rstrip('/') + '/' for key in ('r', 'w', 'consumes') for path in declared.get(key, [])]
    linked = [link for link in links if any(path.startswith(link + '/') or f'{link}/'.startswith(path) for path in paths)]
    if linked:
        facts.refuse(act, facts.phrase("{names} in this folder is a link, and what is written through it lands outside; {act}, run in the checkout, makes a worktree with a copy of its data", names=', '.join(linked), act=spell.line('test', 'prepare', 'COMMIT', **{'in': 'DIR', 'data': True})))


def refuse_beyond(act: str, declared: dict) -> None:
    """Refuse an act in a worktree that would change what stands outside it, by its own declaration."""
    places = beyond.refused(declared)
    if places:
        facts.refuse(act, facts.phrase('what it changes stands outside this folder - {places}', places=', '.join(places)))


class NotCopied(Exception):
    """A root that was not copied whole - its name, and the first thing cp said of it."""


def leading_outside(top: Path, root: Path) -> list[Path]:
    """Each link at or under top that leads outside root, or nowhere."""
    beneath = [Path(folder) / name for folder, folders, files in os.walk(top) for name in (*folders, *files)]
    home = root.resolve()
    return [path for path in (top, *beneath) if path.is_symlink() and not path.resolve().is_relative_to(home)]


def sources(checkout: Path, root: Path) -> list[Path]:
    """What is copied, each by its path within the checkout."""
    commands = sorted(p.name for p in (checkout / BY_COMMAND).iterdir() if p.is_dir()) if (checkout / BY_COMMAND).is_dir() else []
    return ([Path(name) for name in WHOLE if (checkout / name).exists()]
            + [Path(BY_COMMAND) / name for name in commands if not os.path.lexists(root / BY_COMMAND / name)])


def copy(checkout: Path, root: Path) -> tuple[dict[str, str], list[Path]]:
    """Each root copied from where it leads: what was copied, and the links in it that lead outside,
    where any does and nothing is kept."""
    copied: dict[str, str] = {}
    outside: list[Path] = []
    whole = False
    try:
        for within in sources(checkout, root):
            here = root / within
            here.parent.mkdir(exist_ok=True)
            copied[within.as_posix()] = facts.phrase('a copy of its own, no link in it leads outside the worktree')
            # -c clones the files where the volume can, so the copy takes no room until it is changed
            done = subprocess.run(['cp', '-Rc', str((checkout / within).resolve()), str(here)], stderr=subprocess.PIPE, text=True)
            if done.returncode:
                raise NotCopied(within.as_posix(), (done.stderr.strip().splitlines() or [f'cp exited {done.returncode}'])[0])
            outside += leading_outside(here, root)
        whole = not outside
    finally:
        if not whole:
            for here in (root / within for within in copied):
                if here.is_dir() and not here.is_symlink():
                    shutil.rmtree(here)
                else:
                    here.unlink(missing_ok=True)
    return copied, outside


def main() -> int:
    [folder] = sys.argv[1:]
    act = facts.act('test', 'prepare')
    root = Path(folder)
    if not (tier.REPO / 'data').is_dir():
        facts.refuse(act, facts.phrase('this checkout holds no data to copy'))
    try:
        copied, outside = copy(tier.REPO, root)
    except NotCopied as failed:
        name, why = failed.args
        facts.refuse(act, facts.phrase('nothing kept; {name} was not copied whole - {why}', name=name, why=why))
    if outside:
        facts.refuse(act, facts.phrase('nothing kept; {n} link(s) in the data lead outside the copy, the first {link}', n=len(outside), link=outside[0].relative_to(root)))
    facts.say(Copied(copied))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
