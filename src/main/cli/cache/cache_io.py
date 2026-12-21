"""
cache_io.py — the reader for rsc/cache_io.csv, the declared cache/ IO registry.

cache/ is the cache tier: every LIVE subtree is written and/or read by the
machinery. This registry declares, per cache/ subtree, WHO writes it (its
producer command) and WHO reads it (machinery consumers, or `external:<who>`
for a human/browser/shell). Paths are REPO-RELATIVE (`cache/…`), the real thing
you can cd to or rm. What is residue is never read from it: rsc/layout.csv types each level of
the cache (issues/1333), and orphans() keeps what a row of it types. One consumer reads it:

  check  — `corpus-yoga test run`'s check_cache_io blocks the catastrophe: a path READ with
           no WRITER (a cache/ dependency nothing produces) breaks the "cache/ is
           reproducible from data/input/" contract. Written-but-not-read is fine (a
           terminal output — a page a browser reads); only the read side,
           lacking a writer, is fatal.

STDLIB-ONLY.
"""
import csv
import importlib
import facts
import os
from pathlib import Path
import tier  # the repository root, which corpus-yoga hands every run (issues/1173)

REPO = tier.REPO
REGISTRY = REPO / 'rsc' / 'cache_io.csv'
COLUMNS = ('cache_path', 'pipeline', 'written_by', 'read_by', 'note')


def _split(cell: str) -> list[str]:
    return [x.strip() for x in cell.split(';') if x.strip()]


def rows() -> list[dict]:
    """The registry rows, each with parsed written_by / read_by lists. `pipeline`
    names the owning pipeline for a store's cache root (empty for out-of-band
    producers). Raises if the columns drift, or a row's field count isn't exactly
    len(COLUMNS) — an unquoted comma in a cell would otherwise silently truncate the
    note into csv's overflow. The registry is an interface."""
    with REGISTRY.open() as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f'{REGISTRY.relative_to(REPO)}: '
                             f'columns {reader.fieldnames} != {list(COLUMNS)}')
        out = []
        for n, r in enumerate(reader, start=2):  # file line 1 is the header
            overflow = r.get(None)  # csv.DictReader dumps surplus cells here
            if overflow:
                raise ValueError(
                    f'{REGISTRY.relative_to(REPO)} row {n} ({r[COLUMNS[0]]!r}): '
                    f'{len(COLUMNS) + len(overflow)} fields, expected {len(COLUMNS)} — '
                    f'an unquoted comma in a cell? surplus: {overflow}')
            missing = [c for c in COLUMNS if r[c] is None]
            if missing:
                raise ValueError(
                    f'{REGISTRY.relative_to(REPO)} row {n} ({r[COLUMNS[0]]!r}): '
                    f'fewer than {len(COLUMNS)} fields — missing {missing}')
            out.append({'cache_path': r['cache_path'].strip(),
                        'pipeline': r['pipeline'].strip(),
                        'written_by': _split(r['written_by']),
                        'read_by': _split(r['read_by']),
                        'note': r['note'].strip()})
        return out


def pipelines() -> set[str]:
    """The pipeline names the registry tags — cross-checked against PIPELINES."""
    return {r['pipeline'] for r in rows() if r['pipeline']}


BYTECODE = 'pycache'   # where every python the launcher starts keeps its bytecode (src/import_roots.sh, issues/1052)


def stale_bytecode(prefix: Path) -> list[Path]:
    """The bytecode under the prefix whose source no longer stands (issues/1052): python keeps a
    module's bytecode at the prefix, then the source directory's own path, then
    <module>.<interpreter>.pyc - so a directory whose source directory is gone is stale whole,
    returned without descending, and a file whose module is gone is stale alone."""
    found: list[Path] = []

    def visit(d: Path) -> None:
        source = Path(prefix.anchor) / d.relative_to(prefix)
        if not source.is_dir():
            found.append(d)
            return
        for child in sorted(d.iterdir()):
            if child.is_dir():
                visit(child)
            elif child.suffix == '.pyc' and not (source / f'{child.name.split(".")[0]}.py').is_file():
                found.append(child)

    if prefix.is_dir():
        for child in sorted(prefix.iterdir()):
            visit(child) if child.is_dir() else found.append(child)
    return found


def orphans(root: Path) -> list[tuple[Path, str]]:
    """The cache/ entries to remove (issues/865, issues/1333), with why: an entry no row of
    rsc/layout.csv types is an orphan, returned without
    descending, and a directory a row types, or that leads to one - cache/<command>/<verb>/ for a
    verb the command tree holds - is descended into and is an orphan whole where it holds no file
    kept, so that an empty directory, or one holding only orphans, goes in one removal and leaves
    no empty level behind. The status names them and the cleaner removes them."""
    layout = importlib.import_module('layout.layout')
    declared, named = layout.rows(), layout.commands()

    def visit(d: Path) -> tuple[list[tuple[Path, str]], bool]:
        rel = (Path('cache') / d.relative_to(root)).as_posix()
        row = layout.row_of(rel, declared, named)
        typed = row is not None and len(row.segments) > 1
        if d.is_dir() and not d.is_symlink() and (typed or layout.leads_to(rel, declared, named)):
            found = [visit(child) for child in sorted(d.iterdir())]
            if not any(kept for _, kept in found):
                return [(d, facts.phrase('it holds no file a row of rsc/layout.csv types'))], False
            return [orphan for within, _ in found for orphan in within], True
        return ([], True) if typed else ([(d, facts.phrase('no row of rsc/layout.csv types it'))], False)

    return [orphan for child in sorted(root.iterdir()) for orphan in visit(child)[0]] if root.is_dir() else []


def size_of(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob('*') if f.is_file())


def human(n: float) -> str:
    for unit in ('B', 'K', 'M'):
        if n < 1024:
            return f'{n:.0f}{unit}' if unit == 'B' else f'{n:.1f}{unit}'
        n /= 1024
    return f'{n:.1f}G'
