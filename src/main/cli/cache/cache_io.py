"""
cache_io.py - what under cache/ and pycache/ nothing keeps, and how a size is read.

The cache is declared nowhere (issues/1338): what a verb keeps there stands at
cache/<command>/<verb>/, which follows from its name, and a declaration that reads another verb's
names that verb. What stands at the address of a verb the command tree holds is kept, by the
typed rows of rsc/layout.csv (issues/1333), and everything else is residue. STDLIB-ONLY.
"""
import importlib
import facts
from pathlib import Path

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
