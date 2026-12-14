"""
doc.py - a claude.ai Doc's text, captured one revision at a time into
stage/data/input/claude/chat/doc/<uuid>/rev-<n>/ (issues/1276). Called by capture.py for a claude
capture.

The content host serves a Doc's editor, not its text; the Claude Docs connector reads a Doc and
exports each tab. So a capture starts a `claude -p` session allowed the connector's read and
export alone, and reads both answers from the session's own output stream: the session writes
nothing, and every file is written here. The version is the export's revision, `rev`, which the
connector names and the listing's updated_at does not follow; a Doc whose tabs carry revisions of
their own is named by the highest.
"""
import base64
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

import facts
import send

CONNECTOR = 'claude.ai Claude Docs'
READ = 'mcp__claude_ai_Claude_Docs__read'
EXPORT = 'mcp__claude_ai_Claude_Docs__export'
BOUND = 600
TOKEN = re.compile('token', re.I)
PROMPT = ('Using only the Claude Docs connector: read the project {uuid} to list its tabs, then export every tab '
          'as markdown, one export per tab. Do nothing else, and say nothing about the content.')


@dataclass(frozen=True)
class Tab:
    """One tab as its export answered: its name, its revision, its text, and what the export
    noted of it."""
    name: str
    rev: int
    text: bytes
    notes: list


@dataclass(frozen=True)
class Exported:
    """What a session's output stream holds of one Doc: the session, the read answer, and each
    tab by its id."""
    session: str
    read: dict
    tabs: dict[str, Tab]

    @property
    def rev(self) -> int:
        return max(tab.rev for tab in self.tabs.values())


def argv(uuid: str) -> list[str]:
    """The arguments the declared send is run with, for one Doc."""
    return [PROMPT.format(uuid=uuid), '--output-format', 'stream-json', '--verbose', '--allowedTools', f'{READ},{EXPORT}']


def said(block: dict) -> str:
    """The text a tool result says."""
    content = block.get('content')
    return content if isinstance(content, str) else ''.join(item.get('text', '') for item in content or [] if isinstance(item, dict))


def exported(lines: Iterable[str]) -> Exported:
    """What a session's output stream holds of one Doc: each read and export answer, matched to
    its call. A Doc read but no tab exported, or a tab the read names that no export answered, is
    an error naming what is missing; a session that started without the connector, an error
    naming how it signed in."""
    session, calls, read, tabs = '', {}, None, {}
    connected, signed_in = False, '?'
    for line in lines:
        if not line.strip():
            continue
        event = json.loads(line)
        session = session or event.get('session_id', '')
        if event.get('type') == 'system' and event.get('subtype') == 'init':
            connected = any(server.get('name') == CONNECTOR and server.get('status') == 'connected' for server in event.get('mcp_servers') or [])
            signed_in = event.get('apiKeySource') or '?'
        for block in (event.get('message') or {}).get('content') or []:
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'tool_use':
                calls[block.get('id')] = block
                continue
            call = calls.get(block.get('tool_use_id'))
            if block.get('type') != 'tool_result' or call is None or block.get('is_error'):
                continue
            # the connector's answer is a JSON value, which guidance in prose can follow
            answer, _ = json.JSONDecoder().raw_decode(said(block).lstrip() or '{}')
            if not isinstance(answer, dict) or answer.get('verdict') != 'allow':
                continue
            if call['name'] == READ:
                read = answer['value']
            elif call['name'] == EXPORT and (call.get('input') or {}).get('format') == 'markdown':
                data = answer['data']
                text = base64.b64decode(data['bytes_b64'])
                if len(text) != data['bytes']:
                    raise ValueError(facts.phrase('the export of tab {tab} decoded to {got} bytes where it says {bytes}',
                                                  tab=call['input']['file'], got=len(text), bytes=data['bytes']))
                tabs[call['input']['file']] = Tab(data['name'], int(answer['rev']), text, data.get('notes') or [])
    if read is None and not connected:
        raise ValueError(facts.phrase('the session {session} started without the claude.ai Claude Docs connector - it signed in by {signed_in}',
                                      session=session or '?', signed_in=signed_in))
    if read is None:
        raise ValueError(facts.phrase('the session {session} read no Doc', session=session or '?'))
    missing = sorted(set(read.get('tabs') or {}) - set(tabs))
    if missing:
        raise ValueError(facts.phrase('the session {session} exported no tab {tabs}', session=session, tabs=', '.join(missing)))
    return Exported(session, read, tabs)


def revisions(roots: tuple[Path, ...], uuid: str) -> set[int]:
    """The revisions of a Doc held under each root, by their folders."""
    return {int(folder.name.removeprefix('rev-')) for root in roots for folder in (root / uuid).glob('rev-*')
            if folder.name.removeprefix('rev-').isdigit()}


def stripped(node):
    """The answer with every field named for a token removed, at any depth."""
    if isinstance(node, dict):
        return {key: stripped(value) for key, value in node.items() if not TOKEN.search(key)}
    if isinstance(node, list):
        return [stripped(value) for value in node]
    return node


def write_version(root: Path, uuid: str, listed: dict, got: Exported) -> Path:
    """One captured revision at <root>/<uuid>/rev-<n>/: the listing's entry as listed.json, the read
    answer as read.json, each without a field named for a token, what each tab's export said of it as export.json, and each tab's
    Markdown as <tab>.md."""
    out = root / uuid / f'rev-{got.rev}'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'listed.json').write_text(json.dumps(stripped(listed), indent=1, ensure_ascii=False) + '\n')
    (out / 'read.json').write_text(json.dumps(stripped(got.read), indent=1, ensure_ascii=False) + '\n')
    (out / 'export.json').write_text(json.dumps({'session': got.session, 'tabs': {
        tab: {'name': kept.name, 'rev': kept.rev, 'bytes': len(kept.text), 'notes': kept.notes} for tab, kept in sorted(got.tabs.items())}},
        indent=1, ensure_ascii=False) + '\n')
    for tab, kept in got.tabs.items():
        (out / f'{tab}.md').write_bytes(kept.text)
    return out


@dataclass(frozen=True)
class Captured:
    """One Doc's capture: the session that exported it, its revision, and the folder written -
    None where a held version already has the revision."""
    session: str
    rev: int
    written: Path | None


def session(uuid: str) -> subprocess.CompletedProcess:
    """The declared send: a `claude -p` session that reads the Doc and exports every tab, its
    output stream returned."""
    return send.process('doc-export', *argv(uuid), capture_output=True, text=True, timeout=BOUND, stdin=subprocess.DEVNULL)


def capture(uuid: str, listed: dict, root: Path, held: tuple[Path, ...],
            start: Callable[[str], subprocess.CompletedProcess] = session) -> Captured:
    """One Doc's current revision, exported by the session `start` runs and written at
    <root>/<uuid>/rev-<n>/, where no folder of `held` or `root` has that revision."""
    done = start(uuid)
    lines = str(done.stdout or '').splitlines()
    if done.returncode != 0 and not lines:
        raise RuntimeError(facts.phrase('the session exited {code} - {why}', code=done.returncode, why=(done.stderr or '').strip()[:200]))
    got = exported(lines)
    if got.rev in revisions((root,) + held, uuid):
        return Captured(got.session, got.rev, None)
    return Captured(got.session, got.rev, write_version(root, uuid, listed, got))
