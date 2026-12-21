"""
folder.py - make a folder hold exactly the files given, touching only what differs. Common code at
the root of src/main, imported by name.
"""
from pathlib import Path


def reconcile(out_dir, files: dict, identity=None, same=None) -> tuple:
    """Make out_dir hold EXACTLY {relative-name: content}, each content text or bytes, touching only
    what changed. A file whose content already matches is left untouched — its
    mtime preserved — so re-running is silence on disk (L1) and a synced
    filesystem (iCloud) re-uploads only genuine changes; a differing or absent
    file is written; an existing file absent from `files` is removed (the orphan
    a rename would otherwise strand — the one thing the old wholesale rmtree got
    right), and with it any folder beneath out_dir that it leaves empty. Reconciling rather than wiping also keeps the previous output intact
    to diff against: you cannot check parity against a directory you deleted
    first.

    A renumber is a rename, not a prune (issues/419): with `identity` (a callable
    text -> id, e.g. conv_id), a departing file whose identity survives under
    an arriving name counts as RENAMED — routine, by design, ordinals being
    presentation — while a departing identity absent from the arrivals is a
    true prune, returned BY NAME so the caller can state its because; a bare
    count is indistinguishable from data loss at exactly the moment it matters.
    With `same` (a callable (name, held, content) -> bool), a held file it calls the same as its
    content stands untouched though its bytes differ - a declared latitude, never a guess.
    Returns (written, unchanged, renamed, pruned_names)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = unchanged = renamed = 0
    pruned = []
    for name, content in files.items():
        target = out_dir / name
        held = (target.read_bytes() if isinstance(content, bytes) else target.read_text()) if target.is_file() else None
        if held is not None and (held == content or (same is not None and same(name, held, content))):
            unchanged += 1
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content)
        written += 1
    keep = set(files)
    arriving_ids = ({identity(content) for content in files.values()} - {None}
                    if identity else set())
    for f in out_dir.rglob('*'):
        if f.is_file() and f.name != '.DS_Store' and str(f.relative_to(out_dir)) not in keep:
            departing_id = identity(f.read_text()) if identity else None
            if departing_id is not None and departing_id in arriving_ids:
                renamed += 1
            else:
                pruned.append(str(f.relative_to(out_dir)))
            f.unlink()
    for d in sorted((d for d in out_dir.rglob('*') if d.is_dir()), key=lambda d: len(d.parts), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    return written, unchanged, renamed, pruned
