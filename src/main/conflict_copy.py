"""
conflict_copy.py - the copy iCloud Drive makes beside a file it replaced, told by its name
(issues/1320): `<stem> <n><ext>` beside `<stem><ext>`, the grammar rsc/naming/conflict_copy_names.csv
holds. No capture wrote one, so a reader of a unit's folder takes the folder's files through `own`,
and corpus-yoga store names each copy as surplus. A file so named with no original beside it is no
copy. The name alone tells only where the capture chose the unit's names, none of which holds a space
before a number; a unit whose files keep names of their own is told by its record (src/main/corpus.py).

    conflict_copy.py <directory> <glob>     # the directory's own files the glob matches, one per line
"""
import csv
import functools
import re
import sys
from collections.abc import Iterable
from pathlib import Path
import tier  # the repository root, which corpus-yoga hands every run (issues/1173)

NAMING = tier.REPO / 'rsc' / 'naming' / 'conflict_copy_names.csv'


@functools.cache
def _patterns() -> tuple[re.Pattern[str], ...]:
    with NAMING.open(newline='') as rows:
        return tuple(re.compile(row['pattern']) for row in csv.DictReader(rows))


def original(path: Path) -> Path | None:
    """The file this one's name says it is iCloud's copy of, whether or not it stands; None where the
    name says no such thing."""
    for pattern in _patterns():
        named = pattern.match(path.name)
        if named is not None:
            return path.with_name(named['stem'] + (named['ext'] or ''))
    return None


def copies(paths: Iterable[Path]) -> dict[Path, Path]:
    """Each of the paths that is iCloud's copy of another of them, with the one it copies."""
    present = set(paths)
    return {path: of for path in sorted(present) if (of := original(path)) in present and of is not None}


def own(paths: Iterable[Path]) -> list[Path]:
    """The paths, sorted, without iCloud's copies of any of them."""
    present = set(paths)
    return sorted(present - copies(present).keys())


if __name__ == '__main__':
    for found in own(Path(sys.argv[1]).glob(sys.argv[2])):
        print(found)
