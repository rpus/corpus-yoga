"""
layout.py (corpus-yoga layout) - where a checkout's files stand, as rsc/layout.csv declares them
(issues/1169).

    corpus-yoga layout                  # status: each declared directory - what it holds, how long it lasts,
                                        # which commands write and read it - and what stands undeclared

rsc/layout.csv is the layout's one home: a row per directory (or file), its tier - who holds it: git,
every room, through the medium the row names, or this room alone (issues/1239) - what it holds,
how long it lasts and, where a worktree of the checkout holds none of its own, what stands there instead,
whether the path itself is a link and, for a row ending in **, whether the links beneath it stay inside
its directory or may lead anywhere. A row declares the path it names; one ending in ** declares the directory and
anything beneath it, at any depth, and is where the layout does not look (issues/1346). A segment written <command> stands for a command's name, <verb> for one of its
verbs, and any other <name> for any one segment. Which commands write and read a directory is
never declared there: it is read from the r, w and consumes rows of src/main/cli/*/*.json, each
path given to the most specific row it stands under. The roots git does not hold - the rows git
does not hold whose parent is no such row - are what .gitignore anchors, and the status names
whatever stands at the checkout's root, or within a directory a row names without **, that no
row declares and git neither tracks nor ignores by an unanchored pattern.
"""
import csv
import fnmatch
import os
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from declared_parser import command_parser
import facts
import tier

REPO = tier.REPO
DECLARATION = REPO / 'rsc' / 'layout.csv'
CLI = REPO / 'src' / 'main' / 'cli'
EFFECTS = ('w', 'consumes', 'r')   # a verb's effect on a path, strongest first


@dataclass(frozen=True)
class Row:
    path: str      # as declared: a directory ends in /, or in /** where the row declares all beneath it; a file in neither
    tier: str      # who holds it: git, every room, or this room
    medium: str    # what carries it between the rooms, where every room holds it
    holds: str
    lasts: str
    outside: str = ''   # what stands there, where a worktree of the checkout holds none of its own
    link: str = 'never'   # whether the path itself is a link: always, in a clone - where it may be one - or never
    beneath: str = ''   # for a ** row, where a link beneath its directory may lead: inside the directory, or anywhere

    @property
    def segments(self) -> tuple[str, ...]:
        return tuple(self.name.split('/'))

    @property
    def name(self) -> str:
        """The path the row names, with no slash or ** after it."""
        return self.path.removesuffix('**').rstrip('/')

    @property
    def whole(self) -> bool:
        """Whether the row declares everything beneath its directory."""
        return self.path.endswith('/**')


def rows() -> list[Row]:
    with DECLARATION.open(newline='') as f:
        return [Row(r['path'], r['tier'], r['medium'], r['holds'], r['lasts'], r['outside'], r['link'], r['beneath']) for r in csv.DictReader(f)]


def commands() -> dict[str, set[str]]:
    """Each command, with its verbs - the names a <command> and a <verb> segment stand for."""
    found: dict[str, set[str]] = {}
    for declared in CLI.glob('*/*.json'):
        found.setdefault(declared.parent.name, set())
        if declared.stem != declared.parent.name:
            found[declared.parent.name].add(declared.stem)
    return found


def _declares(row: Row, segments: tuple[str, ...], named: dict[str, set[str]]) -> bool:
    """Whether the row names the path of these segments, or is a ** row over it: a literal segment matches itself,
    <command> a command's name, <verb> a verb of the command before it, any other <name> any one."""
    if len(segments) < len(row.segments) or (len(segments) > len(row.segments) and not row.whole):
        return False
    for at, (want, got) in enumerate(zip(row.segments, segments)):
        if want == '<command>':
            if got not in named:
                return False
        elif want == '<verb>':
            if at == 0 or got not in named.get(segments[at - 1], set()):
                return False
        elif not (want.startswith('<') and want.endswith('>')) and want != got:
            return False
    return True


def row_of(path: str, declared: list[Row] | None = None, named: dict[str, set[str]] | None = None) -> Row | None:
    """The most specific row that declares a repo-relative path; None where none does."""
    declared = rows() if declared is None else declared
    named = commands() if named is None else named
    segments = tuple(path.strip('/').split('/'))
    under = [r for r in declared if _declares(r, segments, named)]
    return max(under, key=lambda r: (len(r.segments), not any(s.startswith('<') for s in r.segments))) if under else None


def effects() -> list[tuple[str, str, str]]:
    """Each declared effect on a repo path: (the act, its effect - w, consumes or r - the path)."""
    found = []
    for declared in sorted(CLI.glob('*/*.json')):
        d = json.loads(declared.read_text())
        act = declared.parent.name if declared.stem == declared.parent.name else f'{declared.parent.name} {declared.stem}'
        for effect in EFFECTS:
            for path in d.get(effect, []) or []:
                if isinstance(path, str):
                    found.append((act, effect, path.rstrip('/')))
    return found


def roots(declared: list[Row] | None = None) -> list[str]:
    """The roots git does not hold: each row git does not hold whose parent is no such row - what
    .gitignore anchors, written as it anchors them. Git ignores its own directory unasked."""
    declared = rows() if declared is None else declared
    local = {r.name for r in declared if r.tier != 'git' and r.name != '.git'}
    return sorted(p for p in local if not any(p.startswith(q + '/') for q in local))


def _unanchored() -> list[str]:
    """.gitignore's unanchored patterns - names ignored wherever they stand, never a root."""
    lines = [line.strip() for line in (REPO / '.gitignore').read_text().splitlines()]
    return [line.rstrip('/').removeprefix('**/') for line in lines if line and not line.startswith(('#', '/'))]


def _git_says(path: str, patterns: list[str]) -> bool:
    """Whether git tracks the path or something in it, or an unanchored pattern ignores a segment of it -
    where git, not the table, says what stands."""
    if any(fnmatch.fnmatch(segment, pattern) for segment in path.split('/') for pattern in patterns):
        return True
    return subprocess.run(['git', '-C', str(REPO), 'ls-files', '--', path], capture_output=True, text=True).stdout != ''


def stands_declared(path: str, declared: list[Row] | None = None, named: dict[str, set[str]] | None = None) -> bool:
    """Whether a repo-relative path stands where rsc/layout.csv says: a row names it or a ** row lies
    over it, or git says it stands. No other row bears on it."""
    path = path.strip('/')
    return row_of(path, declared, named) is not None or _git_says(path, _unanchored())


def undeclared(declared: list[Row] | None = None, named: dict[str, set[str]] | None = None) -> list[str]:
    """Each repo-relative path that stands at the root, or within a directory a row names without **,
    and that no row declares and git says nothing of."""
    declared = rows() if declared is None else declared
    named = commands() if named is None else named
    found: list[str] = []

    def look(directory: Path) -> None:
        for entry in sorted(directory.iterdir()):
            path = entry.relative_to(REPO).as_posix()
            row = row_of(path, declared, named)
            if row is None:
                found.extend([] if stands_declared(path, declared, named) else [path])
            elif not row.whole and entry.is_dir():
                look(entry)

    look(REPO)
    return found


def _standing(row: Row, declared: list[Row], named: dict[str, set[str]]) -> list[Path]:
    """Each path that stands in this checkout and is the row's own."""
    if '<' not in row.name:
        return [REPO / row.name] if os.path.lexists(REPO / row.name) else []
    return [path for path in sorted(REPO.glob(re.sub('<[^/]+>', '*', row.name))) if row_of(path.relative_to(REPO).as_posix(), declared, named) == row]


def _target(path: Path) -> str:
    return str(path.readlink()).replace(str(Path.home()), '~', 1)


def out_of_place(row: Row, declared: list[Row], named: dict[str, set[str]]) -> dict[str, str]:
    """Each path of a row git does not hold that is a link where the row says none stands, or is none
    where it says one does, with what it is. What is absent is neither."""
    found: dict[str, str] = {}
    for path in _standing(row, declared, named) if row.tier != 'git' else ():
        if path.is_symlink() and (row.link == 'never' or (row.link == 'in a clone' and not tier.is_clone(REPO))):
            found[path.relative_to(REPO).as_posix()] = facts.phrase("a link to {target}, where the checkout's own should stand", target=_target(path))
        elif row.link == 'always' and not path.is_symlink():
            found[path.relative_to(REPO).as_posix()] = facts.phrase("the checkout's own, where a link should stand")
    return found


def leading_out(row: Row, declared: list[Row], named: dict[str, set[str]]) -> dict[str, str]:
    """Each link beneath a row's directory that leads out of it where the row says its links stay
    inside, with where it leads. A directory the medium alone holds is not listed, since listing it
    would download it."""
    found: dict[str, str] = {}
    for top in _standing(row, declared, named) if row.tier != 'git' and row.beneath == 'inside' else ():
        home, waiting = top.resolve(), [top] if top.is_dir() else []
        while waiting:
            with os.scandir(waiting.pop()) as entries:
                for entry in entries:
                    path = Path(entry.path)
                    if entry.is_symlink():
                        if not path.resolve().is_relative_to(home):
                            found[path.relative_to(REPO).as_posix()] = facts.phrase('a link to {target}, which leads out of {directory}', target=_target(path), directory=top.relative_to(REPO).as_posix())
                    elif entry.is_dir() and not held_away(entry):
                        waiting.append(path)
    return found


@dataclass
class Directory:
    tier: str
    holds: str
    lasts: str
    link: str | None = None
    found: str | facts.Finding | dict[str, facts.Finding] | None = None
    on_this_disk: str | None = None
    writes: list[str] | None = None
    reads: list[str] | None = None
    outside_a_worktree: str | None = None


@dataclass
class Status:
    """Bare corpus-yoga layout: each declared directory with what it holds, how long it lasts and
    which acts write and read it, then each path that stands undeclared."""
    layout: str = facts.named('layout')
    directories: dict[str, Directory] | None = None
    undeclared: dict[str, str] | str | None = None
    now: dict | str | None = None


def _found(row: Row, declared: list[Row], named: dict[str, set[str]]) -> str | facts.Finding | dict[str, facts.Finding] | None:
    """What a row git does not hold is in this checkout - a directory, a file, a link and where to, or
    absent - and, as a finding, each path of it that is a link or none against what the row says, and each link that leads out. Within
    an act nothing is a finding: the merge's own worktree links the roots."""
    wrong = {} if os.environ.get(facts.ACT) else {path: facts.Finding(what) for path, what in (out_of_place(row, declared, named) | leading_out(row, declared, named)).items()}
    if wrong:
        return wrong[row.name] if [*wrong] == [row.name] else wrong
    if row.tier == 'git' or any(s.startswith('<') for s in row.segments):
        return None
    path = REPO / row.name
    if path.is_symlink():
        return facts.phrase('a link to {target}', target=_target(path))
    if path.is_dir():
        return facts.phrase('a directory')
    if path.exists():
        return facts.phrase('a file')
    return facts.phrase('absent')


DATALESS = 0x40000000   # macOS's SF_DATALESS: the name stands on the disk, its bytes with the medium alone


def held_away(entry: os.DirEntry) -> bool:
    """Whether the medium alone holds an entry's bytes. Asking downloads nothing."""
    return bool(getattr(entry.stat(follow_symlinks=False), 'st_flags', 0) & DATALESS)


def _on_this_disk(row: Row) -> str | None:
    """For a directory every room holds, how much of it is on this machine's disk, and not with its
    medium alone. A directory the medium alone holds is counted as one and never listed, since
    listing it would download it."""
    path = REPO / row.name
    if not row.medium or not row.whole or not path.is_dir():
        return None
    if not hasattr(os.stat(path), 'st_flags'):
        return facts.phrase('not read - this system does not say what {medium} holds alone', medium=row.medium)
    here = away = 0
    waiting = [path]
    while waiting:
        with os.scandir(waiting.pop()) as entries:
            for entry in entries:
                if held_away(entry):
                    away += 1
                elif entry.is_dir(follow_symlinks=False):
                    waiting.append(Path(entry.path))
                else:
                    here += 1
    if away:
        return facts.phrase('{here} file(s), and {away} file(s) or folder(s) {medium} holds and this disk does not', here=here, away=away, medium=row.medium)
    return facts.phrase('all {here} file(s)', here=here)


def _held_by(row: Row) -> str:
    """Who holds the row's path, as the status says it."""
    return facts.phrase('{tier}, through {medium}', tier=row.tier, medium=row.medium) if row.medium else row.tier


def status_facts() -> Status:
    declared, named = rows(), commands()
    writes: dict[str, set[str]] = {}
    reads: dict[str, set[str]] = {}
    for act, effect, path in effects():
        row = row_of(path, declared, named)
        if row is not None:
            (reads if effect == 'r' else writes).setdefault(row.path, set()).add(f'corpus-yoga {act}')
    directories = {r.path.removesuffix('/'): Directory(_held_by(r), r.holds, r.lasts, r.link if r.link != 'never' else None, _found(r, declared, named), _on_this_disk(r), sorted(writes.get(r.path, ())) or None,
                                     sorted(reads.get(r.path, ())) or None, r.outside or None) for r in declared}
    stray = undeclared(declared, named)
    said = facts.phrase('{n} declared, {stray} undeclared', n=len(declared), stray=len(stray)) if stray else facts.phrase('{n} declared', n=len(declared))
    out = Status(said, directories, {path: facts.phrase('no row of rsc/layout.csv names it') for path in stray} or facts.phrase('none'))
    out.now = facts.now_of(out) or facts.phrase('none - nothing to do')
    return out


def main() -> int:
    command_parser('layout').parse_args()
    facts.say_standing(status_facts())
    return 0


if __name__ == '__main__':
    sys.exit(main())
