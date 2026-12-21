"""
clean.py - remove the ORPHANED cache/ entries bare corpus-yoga cache names: paths no row of
rsc/layout.csv types (src/main/cli/cache/cache_io.py `orphans`).

cache/ is the workshop - rebuildable derivations, each at cache/<command>/<verb>/, the address of
the verb that writes it (issues/1333). A path under cache/ that stands at no command and verb the
command tree holds is RESIDUE: what a former layout or a renamed verb left. Being derived, an orphan is safe to remove (nothing regenerates it here); and
even a mistaken removal of a LIVE subtree costs only a pipeline re-run, never data - that
is the cache/ contract (rsc/CALCULUS.md, the 'derived' class: always rebuildable).

The verb takes no flag (issues/865), as the stage's and the store's cleaners do (issues/844): what it
would remove is what the status names, and its faces are src/main/cleaner.py's - will
remove: before each act, did or did NOT after, now: and the verdict last (issues/801).

Usage:
    corpus-yoga cache clean
"""
import shutil
import sys
from pathlib import Path
import cleaner  # the one loop every clean verb runs (issues/837)
import tier  # the tiers, one home (issues/702)
from declared_parser import verb_parser
from cache_io import BYTECODE, human, orphans, size_of, stale_bytecode

REPO_ROOT = tier.REPO

REPO = REPO_ROOT
CACHE = tier.CACHE
KINDS = {'orphan': 'orphans'}


def _dispose(path: Path) -> str | None:
    try:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        elif path.exists() or path.is_symlink():
            path.unlink()
    except OSError as e:
        return (e.strerror or str(e)).lower()
    return None if not (path.exists() or path.is_symlink()) else 'still present'


def entries() -> list[cleaner.Entry]:
    """Everything the janitor acts on: each orphan by its path, with its size."""
    return [cleaner.Entry('orphan', p.relative_to(REPO).as_posix(),
                          {'orphan': 'no row of rsc/layout.csv types it', 'size': human(size_of(p))},
                          lambda p=p: _dispose(p), p.relative_to(REPO).as_posix())
            for p in orphans(CACHE)] + [
        cleaner.Entry('orphan', p.relative_to(REPO).as_posix(),
                      {'orphan': 'bytecode whose source no longer stands', 'size': human(size_of(p))},
                      lambda p=p: _dispose(p), p.relative_to(REPO).as_posix())
        for p in stale_bytecode(REPO / BYTECODE)]


def main() -> int:
    verb_parser('cache', 'clean').parse_args()
    return cleaner.clean('cache', entries(), KINDS)


if __name__ == '__main__':
    sys.exit(main())
