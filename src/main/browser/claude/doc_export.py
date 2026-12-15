"""
doc_export.py - the export of one captured Doc version as the docExport family judges it (issues/1277):
each tab's revision and the constructs its Markdown export kept as text, and each construct the
export dropped, one entry for each it dropped, a dropped widget paired with a drawing the version
keeps - its code and its picture, named only where the version holds the file. The datum is
written where the validate step names, with source.sha256 beside it naming the version's files
it was built from, as the stage reads a converted datum's verdict as the unit's own.

Usage:
  src/run_python_script.sh src/main/browser/claude/doc_export.py <version-directory> <docExport.json>
"""
import hashlib
import json
import sys
from pathlib import Path


def _drawing(version: Path, embed: dict) -> dict:
    """A drawing the export names, with each of its files the version holds."""
    drawing = {'widget': embed.get('widget')}
    for role in ('code', 'image'):
        if isinstance(embed.get(role), str) and (version / embed[role]).is_file():
            drawing[role] = embed[role]
    return drawing


def kept(version: Path) -> dict:
    """The datum: per tab, its revision, its notes by what the export did - kept as text or
    dropped - and each dropped construct, a widget paired in order with a drawing the tab's
    embeds name, null where none is left to pair."""
    exported = json.loads((version / 'export.json').read_text())
    tabs = {}
    for tab, record in exported.get('tabs', {}).items():
        notes: dict[str, list] = {}
        for note in record.get('notes', []):
            notes.setdefault(note.get('code'), []).append(note)
        drawings = [_drawing(version, embed) for embed in record.get('embeds', [])]
        dropped = []
        for note in notes.get('dropped', []):
            for _ in range(note.get('count', 1)):
                pair = drawings.pop(0) if note.get('construct') == 'widget' and drawings else None
                dropped.append({'construct': note.get('construct'), 'drawing': pair})
        tabs[tab] = {'rev': record.get('rev'), 'notes': notes, 'dropped': dropped}
    return {'tabs': tabs}


def source(version: Path) -> str:
    """The digest of the version's files as the stage reads a directory unit's (src/main/corpus.py
    own_digests): each file's path within it and its digest, a line each, in path order."""
    lines = ''.join(f'{f.relative_to(version).as_posix()} {hashlib.sha256(f.read_bytes()).hexdigest()}\n'
                    for f in sorted(version.rglob('*')) if f.is_file() and f.name != '.DS_Store')
    return hashlib.sha256(lines.encode()).hexdigest()


def main(argv: list[str]) -> int:
    version, out = Path(argv[0]), Path(argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(kept(version), ensure_ascii=False, indent=1) + '\n')
    (out.parent / 'source.sha256').write_text(source(version) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
