"""
place_artifact.py - place each held version of each claude.ai artifact a held conversation made
in the artifact library, in the folder of the conversation that made it, under the library root
of the artifact's store (data/output/artifacts/<the store's address under data/input>):
  --unit version: each Doc version, under claude/chat/exported-doc/<chat folder>/<doc uuid>/<version>/
                  (issues/1283);
  --unit live:    each page version, under claude/code/published-page/<session folder>/<page uuid>/<live>/
                  (issues/1265).
The conversation's folder is named by library.dir_for as its folder under downloaded/ is, and made
where it does not stand. A version's records stay in the store.

The chat that minted a Doc is the held chat one of whose tool results reads, as its leading JSON
object, `"created": {"minted": "<doc uuid>"}` - the Claude Docs connector's answer to the call
that made it. A Doc's copy holds each tab under the name its exportMetadata.json holds for it,
and each drawing's files as the store holds them.

The session that published a page is the held Claude Code session one of whose Artifact tool
results reads `Published <file> at <address>`, the address either
https://claude.ai/code/artifact/<page uuid> or https://claude.ai/artifact/<slug>, the slug the one
the page's openResponse.json names in its viewerPath. A page's copy holds each file its
openResponse.json lists, at the path listed.

A version no held conversation made, or more than one, is placed nowhere, and said.

Usage:
  src/run_python_script.sh src/main/browser/claude/place_artifact.py --unit version|live [--input <store>]
"""
import argparse
import json
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import account
import facts
import library
import tier

_LEADING = json.JSONDecoder()
_PUBLISHED = re.compile(r'Published .* at https://claude\.ai/(?:code/)?artifact/([A-Za-z0-9-]+)')


def store_of(unit: str) -> Path:
    """The store whose unit is called so, as the browser pipeline declares it."""
    return tier.DATA / 'input' / account.declared_store(unit)


def library_of(unit: str) -> Path:
    """The library root of that store's artifacts: its address under data/input, under
    data/output/artifacts."""
    return tier.DATA / 'output' / 'artifacts' / account.declared_store(unit)


def sessions_root() -> Path:
    """claude's Claude Code session store, as the agent pipeline declares it."""
    declared = json.loads((tier.REPO / 'src' / 'main' / 'agent' / 'pipeline.json').read_text())['input']
    return tier.REPO / declared.replace('<provider>', 'claude')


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


def published(lines) -> set[str]:
    """The addresses a session's record says it published at: the page uuid or the slug each
    Artifact tool result names after `Published <file> at`."""
    artifact_uses: set[str] = set()
    out: set[str] = set()
    for line in lines:
        if '"Artifact"' not in line and 'Published ' not in line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        message = entry.get('message') if isinstance(entry, dict) else None
        content = message.get('content') if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'tool_use' and block.get('name') == 'Artifact' and isinstance(block.get('id'), str):
                artifact_uses.add(block['id'])
            elif block.get('type') == 'tool_result' and block.get('tool_use_id') in artifact_uses:
                said = block.get('content')
                texts = [said] if isinstance(said, str) else [item.get('text') for item in said or [] if isinstance(item, dict)]
                for text in texts:
                    found = _PUBLISHED.match(text) if isinstance(text, str) else None
                    if found:
                        out.add(found.group(1))
    return out


def publishers(sessions: Path) -> dict[str, set[str]]:
    """Each address's publishing sessions, by the page uuid or slug the address names, over every
    held Claude Code session record (<machine>/<project>/<session uuid>.jsonl)."""
    out: dict[str, set[str]] = {}
    for record in sorted(sessions.glob('*/*/*.jsonl')) if sessions.is_dir() else []:
        with record.open(encoding='utf-8', errors='replace') as lines:
            for address in published(lines):
                out.setdefault(address, set()).add(record.stem)
    return out


def doc_addresses(version: Path) -> set[str]:
    return {version.parent.name}


def page_addresses(version: Path) -> set[str]:
    """A page version's addresses: its uuid, and the slug of its viewerPath."""
    viewer = json.loads((version / 'openResponse.json').read_text()).get('viewerPath')
    slug = viewer.rsplit('/', 1)[-1] if isinstance(viewer, str) and viewer.startswith('/artifact/') else ''
    return {version.parent.name} | ({slug} if slug else set())


def doc_contents(version: Path) -> dict[str, Path]:
    """What a Doc version's library copy holds, by its path within the copy: each tab's Markdown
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


def page_contents(version: Path) -> dict[str, Path]:
    """What a page version's library copy holds: each file its openResponse.json lists, at the
    path listed. A path that leaves the copy, names the answer itself, or is not held, raises."""
    record = json.loads((version / 'openResponse.json').read_text())
    out: dict[str, Path] = {}
    for listed in record.get('files') or []:
        said = listed.get('path') if isinstance(listed, dict) else None
        path = said if isinstance(said, str) else ''
        parts = PurePosixPath(path).parts
        if not parts or parts[0] == '/' or '..' in parts or path == 'openResponse.json' or path in out:
            raise ValueError(facts.phrase("file {path!r} cannot stand within the page's copy", path=path))
        if not (version / path).is_file():
            raise ValueError(facts.phrase('file {path} is listed but not held', path=path))
        out[path] = version / path
    return out


@dataclass(frozen=True)
class Kind:
    """What differs between the artifacts placed: which conversations made one, the addresses
    a version answers to, what its copy holds, and how a version made by none or by many is said."""
    makers: Callable[[], dict[str, set[str]]]
    addresses: Callable[[Path], set[str]]
    contents: Callable[[Path], dict[str, Path]]
    unmade: Callable[[list[str]], str]


KINDS = {
    'version': Kind(lambda: minters(library.CAPTURES, library.EXPORTS), doc_addresses, doc_contents,
                    lambda chats: facts.phrase('no held chat mints it - placed nowhere') if not chats else
                    facts.phrase('{count} held chats mint it ({chats}) - placed nowhere', count=len(chats), chats=', '.join(chats))),
    'live': Kind(lambda: publishers(sessions_root()), page_addresses, page_contents,
                 lambda sessions: facts.phrase('no held session published it - placed nowhere') if not sessions else
                 facts.phrase('{count} held sessions published it ({sessions}) - placed nowhere', count=len(sessions), sessions=', '.join(sessions))),
}


@dataclass
class Placed:
    placed: dict[str, str] | None = None
    unplaced: dict[str, str] | None = None


def place(store: Path, kind: Kind, making: dict[str, set[str]], dressing: dict[str, str], root: Path) -> Placed:
    """Copy each version the store holds into its maker's folder under root, writing only a file
    absent or differing, and say each version's outcome."""
    placed: dict[str, str] = {}
    unplaced: dict[str, str] = {}
    for version in sorted(store.glob('*/*/')) if store.is_dir() else []:
        artifact = version.parent.name
        label = f'{artifact} / {version.name}'
        try:
            makers = sorted(set().union(*(making.get(address, set()) for address in kind.addresses(version))))
            if len(makers) != 1:
                unplaced[label] = kind.unmade(makers)
                continue
            held = kind.contents(version)
        except ValueError as refused:
            unplaced[label] = str(refused)
            continue
        target = library.dir_for(makers[0], dressing.get(makers[0], ''), root) / artifact / version.name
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
    parser.add_argument('--unit', required=True, choices=sorted(KINDS))
    parser.add_argument('--input')
    arguments = parser.parse_args()
    kind = KINDS[arguments.unit]
    store = Path(arguments.input) if arguments.input else store_of(arguments.unit)
    said = place(store, kind, kind.makers(), library.dressing(tier.DATA / 'output' / 'markdown'), library_of(arguments.unit))
    facts.say(said)
    return 0


if __name__ == '__main__':
    sys.exit(main())
