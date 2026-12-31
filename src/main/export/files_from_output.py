"""
files_from_output.py

Produces the data-files JSON table, one row per name per chat, from what data/output/claude/chat
holds for each chat: every folder beneath it but the histories of its files - each file store's copy (issues/1348), the rerun's
rebuilt/, each Doc's exported-doc/ - holds one folder per chat, <ordinal>-<slug>-<uuid8>
(src/main/cli/library/library.py). Used by present.sh and present_corpus.py to drive the
index.html tooltip.

The folders are keyed by identity; the presentation tables speak ordinals. This tool performs the
identity-to-presentation join: the uuid8 suffix of each chat's folder is looked up in
data-chats.json (whose uuid column comes from the one naming authority,
markdown_projection.ordered()) to recover the CURRENT ordinal. A folder whose chat is not in the
table is reported on stderr and omitted - never mis-numbered.

Output columns: ["chat", "file"]
  chat  The chat's 1-based ordinal, so it joins to data-chats.chat.
  file  One name the chat's files share, whatever their folder, revision or extension, with the
        extensions it is held under and how many files: `dialogue (.pdf .tex) x24` (name_of).

Usage:
    python files_from_output.py <data/output/claude/chat> <data-chats.json>

Output is JSON written to stdout; pipe through format_table.py as normal.
"""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from facts import halt
from history import HISTORY

REVISION = re.compile(r'-v\d+$')


def name_of(path: Path) -> tuple[str, str]:
    """A file's name, modulo its revision and extension, and its extension: up to three extensions
    taken from the right until what remains ends in -v<n> - a revision's <stem>-v<n><ext>, a
    refusal's <stem>-v<n><ext>.txt, or the rerun's <stem>-v<n><ext>.error.txt - the name that remainder less -v<n> and the extension the one
    nearest it; else the base name less its last extension."""
    stem, taken = path.name, []
    for _ in range(3):
        base, dot, extension = stem.rpartition('.')
        if not dot or not base:
            break
        taken.insert(0, f'.{extension}')
        stem = base
        if REVISION.search(stem):
            return REVISION.sub('', stem), taken[0]
    base, dot, extension = path.name.rpartition('.')
    return (base, f'.{extension}') if dot and base else (path.name, '')


def line(name: str, extensions: set[str], count: int) -> str:
    """One name's line of the tooltip."""
    shown = ' '.join(sorted(extension for extension in extensions if extension))
    return f'{name} ({shown}) x{count}' if shown else f'{name} x{count}'


def main() -> None:
    if len(sys.argv) != 3:
        halt(f'{sys.argv[0]} takes <data/output/claude/chat> <data-chats.json>')

    output = Path(sys.argv[1])
    chats = json.loads(Path(sys.argv[2]).read_text())
    column = {name: i for i, name in enumerate(chats['columns'])}
    ordinal_by_uuid8 = {row[column['uuid']][:8]: row[column['chat']] for row in chats['rows']}

    held: dict[int, dict[str, tuple[set[str], list[str]]]] = defaultdict(dict)
    for kind in sorted(output.iterdir()) if output.is_dir() else []:
        for chat_dir in sorted(kind.iterdir()) if kind.is_dir() and kind.name != HISTORY else []:
            if not chat_dir.is_dir():
                continue
            ordinal = ordinal_by_uuid8.get(chat_dir.name.rsplit('-', 1)[-1])
            if ordinal is None:
                print(f'files_from_output: {kind.name}/{chat_dir.name} not in this table - omitted', file=sys.stderr)
                continue
            for path in sorted(chat_dir.rglob('*')):
                if path.is_file() and path.name != '.DS_Store':
                    name, extension = name_of(path)
                    extensions, files = held[ordinal].setdefault(name, (set(), []))
                    extensions.add(extension)
                    files.append(f'{kind.name}/{path.relative_to(chat_dir).as_posix()}')

    rows = [[ordinal, line(name, extensions, len(files))] for ordinal, names in sorted(held.items())
            for name, (extensions, files) in sorted(names.items(), key=lambda item: item[0].lower())]
    print(json.dumps({'columns': ['chat', 'file'], 'rows': rows}))


if __name__ == '__main__':
    main()
