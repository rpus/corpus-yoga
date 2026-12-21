"""
layout.py (corpus-yoga layout) - where a checkout's files stand, as rsc/layout.csv declares them
(issues/1169).

    corpus-yoga layout                  # status: each declared directory - what it holds, how long it lasts,
                                        # which commands write and read it - and what stands undeclared

rsc/layout.csv is the layout's one home: a row per directory (or file), its tier, what it holds and
how long it lasts. A segment written <command> stands for a command's name, <verb> for one of its
verbs, and any other <name> for any one segment. Which commands write and read a directory is
never declared there: it is read from the r, w and consumes rows of src/main/cli/*/*.json, each
path given to the most specific row it stands under. The machine-local roots - the machine-local
rows whose parent is no machine-local row - are what .gitignore anchors, and the status names
whatever stands at the checkout's root, or directly within a directory whose children are
declared, that no row names and git neither tracks nor ignores by an unanchored pattern.
"""
import csv
import fnmatch
import json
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
    path: str      # as declared: a directory ends in /, a file does not
    tier: str
    holds: str
    lasts: str

    @property
    def segments(self) -> tuple[str, ...]:
        return tuple(self.path.rstrip('/').split('/'))


def rows() -> list[Row]:
    with DECLARATION.open(newline='') as f:
        return [Row(r['path'], r['tier'], r['holds'], r['lasts']) for r in csv.DictReader(f)]


def commands() -> dict[str, set[str]]:
    """Each command, with its verbs - the names a <command> and a <verb> segment stand for."""
    found: dict[str, set[str]] = {}
    for declared in CLI.glob('*/*.json'):
        found.setdefault(declared.parent.name, set())
        if declared.stem != declared.parent.name:
            found[declared.parent.name].add(declared.stem)
    return found


def _matches(pattern: tuple[str, ...], segments: tuple[str, ...], named: dict[str, set[str]]) -> bool:
    """Whether a path's leading segments are the pattern's: a literal segment matches itself,
    <command> a command's name, <verb> a verb of the command before it, any other <name> any one."""
    if len(segments) < len(pattern):
        return False
    for at, (want, got) in enumerate(zip(pattern, segments)):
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
    """The most specific row a repo-relative path stands under, itself included; None where none."""
    declared = rows() if declared is None else declared
    named = commands() if named is None else named
    segments = tuple(path.strip('/').split('/'))
    under = [r for r in declared if _matches(r.segments, segments, named)]
    return max(under, key=lambda r: (len(r.segments), not any(s.startswith('<') for s in r.segments))) if under else None


def leads_to(path: str, declared: list[Row] | None = None, named: dict[str, set[str]] | None = None) -> bool:
    """Whether some row names a deeper path beginning with this one - a directory to descend
    into, where the row it stands under is too shallow to type it."""
    declared = rows() if declared is None else declared
    named = commands() if named is None else named
    segments = tuple(path.strip('/').split('/'))
    return any(len(r.segments) > len(segments) and _matches(r.segments[:len(segments)], segments, named) for r in declared)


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
    """The machine-local roots: each machine-local row whose parent is no machine-local row - what
    .gitignore anchors, written as it anchors them."""
    declared = rows() if declared is None else declared
    local = {r.path.rstrip('/') for r in declared if r.tier == 'machine-local'}
    return sorted(p for p in local if not any(p.startswith(q + '/') for q in local))


def _unanchored() -> list[str]:
    """.gitignore's unanchored patterns - names ignored wherever they stand, never a root."""
    lines = [line.strip() for line in (REPO / '.gitignore').read_text().splitlines()]
    return [line.rstrip('/').removeprefix('**/') for line in lines if line and not line.startswith(('#', '/'))]


def _tracked_at(directory: str) -> set[str]:
    """The names git tracks directly within a repo-relative directory ('' for the root)."""
    listed = subprocess.run(['git', '-C', str(REPO), 'ls-files', '--', directory or '.'], capture_output=True, text=True).stdout.split()
    depth = len(Path(directory).parts) if directory else 0
    return {Path(p).parts[depth] for p in listed if len(Path(p).parts) > depth}


def _parents(declared: list[Row]) -> list[str]:
    """Each directory whose children are declared, one by one - the root, and for each row the
    directory its first placeholder stands in, or its parent where it holds none."""
    def parent(r: Row) -> str:
        held = [at for at, s in enumerate(r.segments) if s.startswith('<')]
        return '/'.join(r.segments[:held[0] if held else -1])
    return [''] + sorted({parent(r) for r in declared if len(r.segments) > 1} - {''})


def stands_declared(path: str, declared: list[Row] | None = None, named: dict[str, set[str]] | None = None) -> bool:
    """Whether a repo-relative path stands where rsc/layout.csv says: each of its leading entries that
    stands in a directory whose children are declared is named by a row of its own depth, unless git
    tracks it or an unanchored pattern ignores it - beneath which git, not the table, says."""
    declared = rows() if declared is None else declared
    named = commands() if named is None else named
    parents = set(_parents(declared))
    patterns = _unanchored()
    segments = path.strip('/').split('/')
    for depth in range(1, len(segments) + 1):
        parent = '/'.join(segments[:depth - 1])
        if parent not in parents:
            continue
        entry = segments[depth - 1]
        if entry in _tracked_at(parent) or any(fnmatch.fnmatch(entry, p) for p in patterns):
            return True
        row = row_of('/'.join(segments[:depth]), declared, named)
        if (row is None or len(row.segments) < depth) and not leads_to('/'.join(segments[:depth]), declared, named):
            return False
    return row_of(path, declared, named) is not None


def undeclared(declared: list[Row] | None = None, named: dict[str, set[str]] | None = None) -> list[str]:
    """Each repo-relative path that stands at the root, or directly within a declared directory whose
    children are declared, and that no row names - neither tracked by git nor ignored by an
    unanchored pattern."""
    declared = rows() if declared is None else declared
    named = commands() if named is None else named
    found = []
    for parent in _parents(declared):
        where = REPO / parent if parent else REPO
        if not where.is_dir():
            continue
        found += [rel for entry in sorted(where.iterdir())
                  if not stands_declared(rel := f'{parent}/{entry.name}' if parent else entry.name, declared, named)]
    return found


@dataclass
class Directory:
    tier: str
    holds: str
    lasts: str
    found: str | None = None
    writes: list[str] | None = None
    reads: list[str] | None = None


@dataclass
class Status:
    """Bare corpus-yoga layout: each declared directory with what it holds, how long it lasts and
    which acts write and read it, then each path that stands undeclared."""
    layout: str = facts.named('layout')
    directories: dict[str, Directory] | None = None
    undeclared: dict[str, str] | str | None = None
    now: dict | str | None = None


def _found(row: Row) -> str | None:
    """What a machine-local row is in this checkout - a directory, a file, a link and where to, or absent."""
    if row.tier != 'machine-local' or any(s.startswith('<') for s in row.segments):
        return None
    path = REPO / row.path.rstrip('/')
    if path.is_symlink():
        return facts.phrase('a link to {target}', target=path.readlink())
    if path.is_dir():
        return facts.phrase('a directory')
    if path.exists():
        return facts.phrase('a file')
    return facts.phrase('absent')


def status_facts() -> Status:
    declared, named = rows(), commands()
    writes: dict[str, set[str]] = {}
    reads: dict[str, set[str]] = {}
    for act, effect, path in effects():
        row = row_of(path, declared, named)
        if row is not None:
            (reads if effect == 'r' else writes).setdefault(row.path, set()).add(f'corpus-yoga {act}')
    directories = {r.path.rstrip('/'): Directory(r.tier, r.holds, r.lasts, _found(r), sorted(writes.get(r.path, ())) or None,
                                     sorted(reads.get(r.path, ())) or None) for r in declared}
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
