"""
archive_components.py — copy the non-conversation components of a bulk export
(memories.json, projects/, users.json) verbatim into the batch's cache/ directory.

A bulk export is a synchronised snapshot of FOUR components. The pipeline
derives everything conversations-related into cache/pipeline/run/claude/chat/bulk-export/<batch>/ (json/,
markdown/, extracted_*, presentation/), but the other three components used to
exist only inside data/input/. Copying them beside the derived content makes the cache
batch directory the complete processed record of the snapshot — one root to
read, index, or serve any component. Copies are byte-verbatim: these are
data, not projections (bulk exports are the only log of chat memories).

    cache/pipeline/run/claude/chat/bulk-export/<batch>/memories/memories.json
    cache/pipeline/run/claude/chat/bulk-export/<batch>/projects/<uuid>.json
    cache/pipeline/run/claude/chat/bulk-export/<batch>/users/users.json

This stage owns those three subtrees (wiped and rewritten each run). A missing
component in the export is reported and skipped, not an error (older export
vintages may lack one).

Usage:
    src/run_python_script.sh src/main/export/archive_components.py \
      --export data/input/claude/chat/bulk-export/<batch> [--out-dir <override>]
"""
import argparse
import shutil
import sys
from pathlib import Path
import tier  # the tiers, one home (issues/702)
import corpus
from facts import halt

SCRIPT_DIR = Path(__file__).resolve().parent
CACHE_DIR = corpus.store_cache('export')

COMPONENTS = ['memories.json', 'projects', 'users.json']


def archive(export_dir: Path, out_dir: Path) -> None:
    copied, absent = [], []
    for name in COMPONENTS:
        src = export_dir / name
        dest = out_dir / src.stem if src.suffix else out_dir / name
        if dest.exists():
            shutil.rmtree(dest)  # this stage owns the three component subtrees
        if not src.exists():
            absent.append(name)
            continue
        if src.is_dir():
            shutil.copytree(src, dest)
        else:
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / src.name)
        copied.append(name)
    note = f' ({", ".join(absent)} absent in export — skipped)' if absent else ''
    print(f'archived {", ".join(copied) or "nothing"} to {out_dir}{note}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--export', dest='chat_export', required=True)
    ap.add_argument('--out-dir', default=None)
    args = ap.parse_args()

    export_dir = Path(args.chat_export).resolve()
    if not export_dir.is_dir():
        halt(f'not a directory: {export_dir}')
    out_dir = Path(args.out_dir) if args.out_dir else CACHE_DIR / export_dir.name
    out_dir.mkdir(parents=True, exist_ok=True)
    archive(export_dir, out_dir)


if __name__ == '__main__':
    main()
