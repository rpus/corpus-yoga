"""
copy_data.py - `corpus-yoga test copy-data`: a copy of a checkout's data brought into this worktree,
so that a test that changes data changes nothing outside the worktree (issues/1439).

A checkout's data may be a link to a folder it shares, and a copy of a link writes through it. So
each root is copied from where it leads, and the copy is kept only where no link within it leads
outside the worktree. What stands here already is never written over.
"""
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import beyond
import facts
import spell
import tier
from declared_parser import command_parser

WHOLE = ('data', 'stage', 'fetch', 'machine-name.txt')   # each copied whole, and refused where it stands here already
BY_COMMAND = 'cache'   # copied a command's directory at a time, since a worktree's own gate keeps its cache there


@dataclass
class Copied:
    """Each root as it now stands here, by its name."""
    copied: dict[str, str]
    not_copied: str = facts.phrase('ext - its links lead to the live stores')


def refuse_linked(act: str, declared: dict) -> None:
    """Refuse an act in a worktree where a root its declaration names is a link, through which it would
    write into the checkout the link leads to. A clone's own data may be a link to a folder it shares."""
    if not tier.is_worktree(tier.REPO):
        return
    named = {path.split('/')[0] for key in ('r', 'w', 'consumes') for path in declared.get(key, [])}
    linked = [root for root in (*WHOLE, BY_COMMAND) if root in named and (tier.REPO / root).is_symlink()]
    if linked:
        facts.refuse(act, facts.phrase("{names} in this worktree leads to another checkout's; once that link is removed, {act} brings a copy", names=', '.join(linked), act=spell.line('test', 'copy-data')))


def refuse_beyond(act: str, declared: dict) -> None:
    """Refuse an act in a worktree that would change what stands outside it, by its own declaration."""
    places = beyond.refused(declared)
    if places:
        facts.refuse(act, facts.phrase('what it changes stands outside this worktree - {places}', places=', '.join(places)))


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


def refusal(checkout: Path, root: Path) -> str | None:
    """Why nothing may be copied from the checkout into the tree at root; None where it may."""
    if not tier.is_worktree(root):
        return facts.phrase('this is no worktree added from a checkout, so what stands here is not a copy')
    if not (checkout / 'corpus-yoga').is_file() or not (checkout / 'data').is_dir():
        return facts.phrase('{checkout} is no checkout holding data', checkout=checkout)
    if checkout.resolve() == root.resolve():
        return facts.phrase('{checkout} is this worktree itself', checkout=checkout)
    standing = [name for name in (*WHOLE, BY_COMMAND) if os.path.lexists(root / name) and (name != BY_COMMAND or (root / name).is_symlink())]
    if standing:
        return facts.phrase('{names} stands here already', names=', '.join(standing))
    return None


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
            copied[within.as_posix()] = facts.phrase('a copy of its own, no link in it leads outside this worktree')
            # -c clones the files where the volume can, so the copy takes no room until it is changed
            subprocess.run(['cp', '-Rc', str((checkout / within).resolve()), str(here)], check=True)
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
    checkout = Path(getattr(command_parser('test').parse_args(), 'from')).absolute()
    act = facts.act('test', 'copy-data')
    why = refusal(checkout, tier.REPO)
    if why is not None:
        facts.refuse(act, why)
    copied, outside = copy(checkout, tier.REPO)
    if outside:
        facts.refuse(act, facts.phrase('nothing kept; {n} link(s) lead outside this worktree, the first {link}', n=len(outside), link=outside[0].relative_to(tier.REPO)))
    facts.report(Copied(copied), f'{act}: DONE - ' + facts.phrase('a test may change what stands here; {checkout} was only read', checkout=checkout))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
