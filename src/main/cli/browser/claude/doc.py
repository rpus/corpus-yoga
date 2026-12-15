"""
doc.py - a claude.ai Doc's text, captured one revision at a time into
stage/data/input/claude/chat/exported-doc/<uuid>/rev-<a>.<b>/ (issues/1276). Called by capture.py for a claude
capture.

The content host serves a Doc's editor, not its text; the Claude Docs connector reads a Doc and
exports each tab. So a capture starts a `claude -p` session allowed the connector's read and
export alone, and reads both answers from the session's own output stream: the session writes
nothing, and every file is written here. Each tab's export carries the tab's own revision, `rev`,
which the listing's updated_at does not follow; a version is named by every tab's, in the tabs'
order, rev-<a>.<b>, and is kept only where no held version has every tab at the revision exported.

A tab's Markdown export drops each drawing the tab embeds - a widget, a module whose default
export draws SVG - for a placeholder line. So the session also reads each tab's outline, which
names each embed, and each drawing's code and screenshot: the code is kept at widget/<id>.jsx and
the picture at img/<id>.png, each as read, beside the Markdown, which is kept as exported, and
exportMetadata.json names each drawing's caption, type and files. A drawing's publish counts its own
edits, so a version with drawings is named by each publish as well, rev-<a>.<b>-pub-<p>.
"""
import base64
import html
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
URL = re.compile('https?://', re.I)
EMBED = re.compile(r'<embed\b[^>]*>')
ATTRIBUTE = re.compile(r"(\w+)='([^']*)'")
PROMPT = ('Using only the Claude Docs connector, in the project {uuid}: read the project to list its tabs; for every tab, '
          'export it as markdown, and read its body node (the content id the project read gives the tab) with engine prose '
          'and payload {{"projection":"outline"}}; for every embed an outline names (ref node/<id>), read that node with '
          'engine widget, then read it again with engine widget and payload {{"kind":"screenshot"}}. '
          'Do nothing else, and say nothing about the content.')


@dataclass(frozen=True)
class Tab:
    """One tab as its export answered: its name, its revision, its text, and what the export
    noted of it."""
    name: str
    rev: int
    text: bytes
    notes: list


@dataclass(frozen=True)
class Drawing:
    """One drawing a tab embeds: the caption its embed gives it, its code and publish as read,
    and its picture as the screenshot read answered, with the size it gave."""
    caption: str
    code: str
    pub: int
    picture: bytes
    size: list


@dataclass(frozen=True)
class Exported:
    """What a session's output stream holds of one Doc: the session, the read answer, each tab
    by its id, and each drawing by its id under the tab that embeds it, in the outline's order."""
    session: str
    read: dict
    tabs: dict[str, Tab]
    drawings: dict[str, dict[str, Drawing]]

    @property
    def order(self) -> list[str]:
        listed = self.read.get('tabs') or {}
        return sorted(self.tabs, key=lambda tab: ((listed.get(tab) or {}).get('order') or '', tab))

    @property
    def identity(self) -> dict:
        return {'tabs': {tab: kept.rev for tab, kept in self.tabs.items()},
                'drawings': {drawing: kept.pub for tab in self.drawings.values() for drawing, kept in tab.items()}}

    @property
    def version(self) -> str:
        pubs = [str(kept.pub) for tab in self.order for kept in (self.drawings.get(tab) or {}).values()]
        return 'rev-' + '.'.join(str(self.tabs[tab].rev) for tab in self.order) + ('-pub-' + '.'.join(pubs) if pubs else '')


def argv(uuid: str) -> list[str]:
    """The arguments the declared send is run with, for one Doc."""
    return [PROMPT.format(uuid=uuid), '--output-format', 'stream-json', '--verbose', '--allowedTools', f'{READ},{EXPORT}']


def said(block: dict) -> dict:
    """The connector's answer in a tool result: the first of its texts that opens with a JSON
    object - after the path Claude Code saved an image at, and before any guidance in prose."""
    content = block.get('content')
    texts = [content] if isinstance(content, str) else [item.get('text', '') for item in content or [] if isinstance(item, dict)]
    for text in texts:
        try:
            answer, _ = json.JSONDecoder().raw_decode(text.lstrip())
        except ValueError:
            continue
        if isinstance(answer, dict):
            return answer
    return {}


def picture(block: dict) -> bytes | None:
    """The PNG a tool result carries as an image block, decoded; None where it carries none."""
    for item in block.get('content') or []:
        if isinstance(item, dict) and item.get('type') == 'image' and (item.get('source') or {}).get('media_type') == 'image/png':
            return base64.b64decode(item['source']['data'])
    return None


def embeds(outline: str) -> dict[str, str]:
    """Each drawing an outline's embeds name, by its node id, with the caption each gives it."""
    found = {}
    for element in EMBED.findall(outline):
        attributes = {name: html.unescape(value) for name, value in ATTRIBUTE.findall(element)}
        if attributes.get('ref', '').startswith('node/'):
            found[attributes['ref'].removeprefix('node/')] = attributes.get('caption', '')
    return found


def exported(lines: Iterable[str]) -> Exported:
    """What a session's output stream holds of one Doc: each read and export answer, matched to
    its call. A Doc read but no tab exported, a tab the read names that no export answered, a tab
    whose export dropped more drawings than its outline names, or a drawing named whose code or
    picture was not read, is an error naming what is missing; a session that started without the
    connector, an error naming how it signed in."""
    session, calls, read, files, tabs = '', {}, None, [], {}
    outlines: dict[str, str] = {}
    codes: dict[str, dict] = {}
    pictures: dict[str, tuple[bytes, list]] = {}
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
            answer = said(block)
            if answer.get('verdict') != 'allow':
                continue
            given = call.get('input') or {}
            ref, engine, payload = given.get('ref') or {}, given.get('engine'), given.get('payload') or {}
            if call['name'] == READ and ref.get('object') == 'project':
                read, files = answer['value'], answer.get('files') or []
            elif call['name'] == READ and engine == 'prose' and payload.get('projection') == 'outline':
                outlines[ref.get('id', '')] = (answer.get('data') or {}).get('xml') or ''
            elif call['name'] == READ and engine == 'widget' and payload.get('kind') == 'screenshot':
                drawn = picture(block)
                if drawn is not None:
                    value = answer.get('value') or {}
                    pictures[ref.get('id', '')] = (drawn, [value.get('width'), value.get('height')])
            elif call['name'] == READ and engine == 'widget':
                codes[ref.get('id', '')] = answer.get('value') or {}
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
    bodies = {(file.get('content') or {}).get('id'): file.get('id') for file in files}
    named = {bodies[body]: embeds(outline) for body, outline in outlines.items() if body in bodies}
    drawings: dict[str, dict[str, Drawing]] = {}
    for tab, kept in tabs.items():
        dropped = sum(note.get('count') or 0 for note in kept.notes if note.get('code') == 'dropped' and note.get('construct') == 'widget')
        if dropped > len(named.get(tab) or {}):
            raise ValueError(facts.phrase('the export of tab {tab} dropped {dropped} drawing(s) where its outline, as session {session} read it, names {named}',
                                          tab=tab, dropped=dropped, session=session, named=len(named.get(tab) or {})))
        for drawing, caption in (named.get(tab) or {}).items():
            for what, read_of in (('code', codes), ('picture', pictures)):
                if drawing not in read_of:
                    raise ValueError(facts.phrase('the session {session} read no {what} of the drawing {drawing}', session=session, what=what, drawing=drawing))
            drawn, size = pictures[drawing]
            drawings.setdefault(tab, {})[drawing] = Drawing(caption, codes[drawing].get('code') or '', int(codes[drawing].get('pub') or 0), drawn, size)
    return Exported(session, read, tabs, drawings)


def held(roots: tuple[Path, ...], uuid: str) -> list[dict]:
    """Each held version of a Doc under the roots, as the revision of each of its tabs and the
    publish of each drawing they embed."""
    identities = []
    for root in roots:
        for version in sorted((root / uuid).glob('rev-*')):
            recorded = version / 'exportMetadata.json'
            if not recorded.is_file():
                continue
            tabs = json.loads(recorded.read_text())['tabs']
            identities.append({'tabs': {tab: kept['rev'] for tab, kept in tabs.items()},
                               'drawings': {drawn['widget']: drawn['pub'] for kept in tabs.values() for drawn in kept.get('embeds') or []}})
    return identities


def stripped(node):
    """The answer with every field named for a token removed, and every URL's query, where a
    credential such as a thumbnail's __frame_t travels, at any depth."""
    if isinstance(node, dict):
        return {key: stripped(value) for key, value in node.items() if not TOKEN.search(key)}
    if isinstance(node, list):
        return [stripped(value) for value in node]
    if isinstance(node, str) and URL.match(node):
        return node.split('?', 1)[0]
    return node


def write_version(root: Path, uuid: str, listed: dict, got: Exported) -> Path:
    """One captured version at <root>/<uuid>/<version>/: the listing's entry as listingEntry.json,
    the read answer as readResponse.json, each stripped, what each tab's export said of it and each
    drawing it embeds as exportMetadata.json, each tab's Markdown as <tab>.md, and each drawing's
    code and picture as widget/<id>.jsx and img/<id>.png."""
    out = root / uuid / got.version
    out.mkdir(parents=True, exist_ok=True)
    embedded = {tab: [{'widget': drawing, 'caption': kept.caption, 'engine': 'widget', 'pub': kept.pub, 'type': 'text/jsx',
                       'draws': 'image/svg+xml', 'code': f'widget/{drawing}.jsx', 'image': f'img/{drawing}.png', 'size': kept.size}
                      for drawing, kept in (got.drawings.get(tab) or {}).items()] for tab in got.tabs}
    for drawings in got.drawings.values():
        for drawing, kept in drawings.items():
            (out / 'widget').mkdir(exist_ok=True)
            (out / 'img').mkdir(exist_ok=True)
            (out / 'widget' / f'{drawing}.jsx').write_bytes(kept.code.encode())
            (out / 'img' / f'{drawing}.png').write_bytes(kept.picture)
    (out / 'listingEntry.json').write_text(json.dumps(stripped(listed), indent=1, ensure_ascii=False) + '\n')
    (out / 'readResponse.json').write_text(json.dumps(stripped(got.read), indent=1, ensure_ascii=False) + '\n')
    (out / 'exportMetadata.json').write_text(json.dumps({'session': got.session, 'tabs': {
        tab: {'name': kept.name, 'rev': kept.rev, 'bytes': len(kept.text), 'notes': kept.notes, 'embeds': embedded[tab]}
        for tab, kept in sorted(got.tabs.items())}},
        indent=1, ensure_ascii=False) + '\n')
    for tab, kept in got.tabs.items():
        (out / f'{tab}.md').write_bytes(kept.text)
    return out


@dataclass(frozen=True)
class Captured:
    """One Doc's capture: the session that exported it, its version, and the folder written -
    None where a held version has every tab and drawing at the revision and publish read."""
    session: str
    version: str
    written: Path | None


def session(uuid: str) -> subprocess.CompletedProcess:
    """The declared send: a `claude -p` session that reads the Doc and exports every tab, its
    output stream returned."""
    return send.process('doc-export', *argv(uuid), capture_output=True, text=True, timeout=BOUND, stdin=subprocess.DEVNULL)


def capture(uuid: str, listed: dict, root: Path, held_in: tuple[Path, ...],
            start: Callable[[str], subprocess.CompletedProcess] = session) -> Captured:
    """One Doc as it stands, exported by the session `start` runs and written at
    <root>/<uuid>/<version>/, where no version held under `held_in` or `root` has every tab and
    drawing at the revision and publish read."""
    done = start(uuid)
    lines = str(done.stdout or '').splitlines()
    if done.returncode != 0 and not lines:
        raise RuntimeError(facts.phrase('the session exited {code} - {why}', code=done.returncode, why=(done.stderr or '').strip()[:200]))
    got = exported(lines)
    if got.identity in held((root,) + held_in, uuid):
        return Captured(got.session, got.version, None)
    return Captured(got.session, got.version, write_version(root, uuid, listed, got))
