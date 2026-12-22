"""
files_from_output.py

Produces the data-files JSON table, one row per file per chat, from what data/output/claude/chat
holds for each chat: every folder beneath it - each file store's copy (issues/1348), the rerun's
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
  file  <kind>/<path>: the folder beneath data/output/claude/chat, then the path within the chat's
        folder there.

Usage:
    python files_from_output.py <data/output/claude/chat> <data-chats.json>

Output is JSON written to stdout; pipe through format_table.py as normal.
"""

import json
import sys
from pathlib import Path


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(f'Usage: {sys.argv[0]} <data/output/claude/chat> <data-chats.json>')

    output = Path(sys.argv[1])
    chats = json.loads(Path(sys.argv[2]).read_text())
    column = {name: i for i, name in enumerate(chats['columns'])}
    ordinal_by_uuid8 = {row[column['uuid']][:8]: row[column['chat']] for row in chats['rows']}

    rows: set[tuple[int, str]] = set()
    for kind in sorted(output.iterdir()) if output.is_dir() else []:
        for chat_dir in sorted(kind.iterdir()) if kind.is_dir() else []:
            if not chat_dir.is_dir():
                continue
            ordinal = ordinal_by_uuid8.get(chat_dir.name.rsplit('-', 1)[-1])
            if ordinal is None:
                print(f'files_from_output: {kind.name}/{chat_dir.name} not in this table - omitted', file=sys.stderr)
                continue
            for path in sorted(chat_dir.rglob('*')):
                if path.is_file() and path.name != '.DS_Store':
                    rows.add((ordinal, f'{kind.name}/{path.relative_to(chat_dir).as_posix()}'))

    print(json.dumps({'columns': ['chat', 'file'], 'rows': [list(row) for row in sorted(rows)]}))


if __name__ == '__main__':
    main()
