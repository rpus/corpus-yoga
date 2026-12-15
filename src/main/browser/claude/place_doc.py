"""
place_doc.py - place each held version of each claude.ai Doc in the artifact library, in the
folder of the chat that minted the Doc (issues/1283):
data/output/artifacts/claude/chat/exported-doc/<chat folder>/<doc uuid>/<version>/, the chat's
folder named by library.dir_for as its folder under downloaded/ is, and made where it does not
stand. Each tab stands under the name the capture's exportMetadata.json holds for it, each
drawing's files as the store holds them; the version's records stay in the store.

The chat that minted a Doc is the held chat one of whose tool results reads, as its leading JSON
object, `"created": {"minted": "<doc uuid>"}` - the Claude Docs connector's answer to the call
that made it. A Doc no held chat mints, or more than one, is placed nowhere, and said.

Usage:
  src/run_python_script.sh src/main/browser/claude/place_doc.py [--input <doc store>]
"""
import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
import facts
import library
import tier

STORE = tier.DATA / 'input' / 'claude' / 'chat' / 'exported-doc'
EXPORTED_DOC = library.LIBRARY.parent / 'exported-doc'
_LEADING = json.JSONDecoder()


def minted(conversation: dict) -> set[str]:
    """The Docs a conversation's record says it minted: each tool result whose text opens with a
    JSON object carrying created.minted."""
    out: set[str] = set()
    for message in conversation.get('chat_messages') or []:
        for block in message.get('content') or []:
            if block.get('type') != 'tool_result':
                continue
            for item in block.get('content') or []:
                text = item.get('text') if isinstance(item, dict) else None
                if not isinstance(text, str) or not text.startswith('{'):
                    continue
                try:
                    answer, _ = _LEADING.raw_decode(text)
                except ValueError:
                    continue
                created = answer.get('created') if isinstance(answer, dict) else None
                if isinstance(created, dict) and isinstance(created.get('minted'), str):
                    out.add(created['minted'])
    return out


def minters(captures: Path, exports: Path) -> dict[str, set[str]]:
    """Each Doc's minting chats, by the Doc's uuid, over every held chat record: the API captures
    and the bulk exports' conversations, a chat held in both counted once."""
    out: dict[str, set[str]] = {}

    def read(conversation: object) -> None:
        if isinstance(conversation, dict) and conversation.get('uuid'):
            for doc in minted(conversation):
                out.setdefault(doc, set()).add(conversation['uuid'])
    for record in sorted(captures.glob('*/*.json')) if captures.is_dir() else []:
        read(json.loads(record.read_text()))
    for export in sorted(exports.glob('*/conversations.json')) if exports.is_dir() else []:
        for conversation in json.loads(export.read_text()):
            read(conversation)
    return out


def contents(version: Path) -> dict[str, Path]:
    """What a version's library copy holds, by its path within the copy: each tab's Markdown
    under the tab's name, each drawing's files where the store holds them. A tab name that is
    not one file's name, or that two tabs share, cannot stand, and raises."""
    record = json.loads((version / 'exportMetadata.json').read_text())
    out: dict[str, Path] = {}
    for tab, said in record['tabs'].items():
        name = said['name']
        if '/' in name or name in ('', '.', '..') or name in out:
            raise ValueError(facts.phrase('tab {tab} is named {name!r}, which cannot stand as one file of its own', tab=tab, name=name))
        out[name] = version / f'{tab}.md'
        for embed in said.get('embeds') or []:
            for kept in (embed.get('code'), embed.get('image')):
                if kept:
                    out[kept] = version / kept
    return out


@dataclass
class Placed:
    placed: dict[str, str] | None = None
    unplaced: dict[str, str] | None = None


def place(store: Path, minting: dict[str, set[str]], dressing: dict[str, str], root: Path) -> Placed:
    """Copy each version the store holds into its minting chat's folder under root, writing only
    a file absent or differing, and say each version's outcome."""
    placed: dict[str, str] = {}
    unplaced: dict[str, str] = {}
    for version in sorted(store.glob('*/*/')) if store.is_dir() else []:
        doc = version.parent.name
        label = f'{doc} / {version.name}'
        chats = sorted(minting.get(doc, set()))
        if len(chats) != 1:
            unplaced[label] = (facts.phrase('no held chat mints it - placed nowhere') if not chats else
                               facts.phrase('{count} held chats mint it ({chats}) - placed nowhere', count=len(chats), chats=', '.join(chats)))
            continue
        try:
            held = contents(version)
        except ValueError as refused:
            unplaced[label] = str(refused)
            continue
        target = library.dir_for(chats[0], dressing.get(chats[0], ''), root) / doc / version.name
        written = 0
        for name, source in held.items():
            copy = target / name
            body = source.read_bytes()
            if copy.is_file() and copy.read_bytes() == body:
                continue
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(body)
            written += 1
        at = target.relative_to(tier.REPO) if target.is_relative_to(tier.REPO) else target
        placed[str(at)] = (facts.phrase('placed - {written} of {count} files written', written=written, count=len(held)) if written
                           else facts.phrase('placed already - {count} files', count=len(held)))
    return Placed(placed or None, unplaced or None)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', default=str(STORE))
    arguments = parser.parse_args()
    store = Path(arguments.input)
    said = place(store, minters(library.CAPTURES, library.EXPORTS), library.dressing(tier.DATA / 'output' / 'markdown'), EXPORTED_DOC)
    facts.say(said)
    return 0


if __name__ == '__main__':
    sys.exit(main())
