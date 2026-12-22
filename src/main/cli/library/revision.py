"""
revision.py - each earlier revision of each tab of a held claude.ai Doc, replayed from the Claude
Docs connector calls its minting chat's held record holds, at rebuilt/<chat>/<tab>-v<n>.md under
data/output/claude/chat/ (issues/1287, issues/1313).

A tab is a sequence of blocks, each with an id the connector's answers give it. The chat's record
holds each call Claude made - the markdown a tab was created with, and each edit - and each
answer: the tab's revision after it, and an outline of each block it wrote, its id and its h. An
edit replaces, inserts or deletes whole blocks by id, the content markdown, or replaces words a
find names - anywhere in the tab, or within one cell of a table - in place. A call's block edits
make one revision together, and each find one of its own, in the order sent.

The connector parses markdown by CommonMark's rules, and a block's h is the first 8 hex digits of
the SHA-256 of its text as it stands in the tab: a chip - a date, a mention, an embed, a pending
section - and a hard break count as nothing. A chip is carried through the replay as it was sent
and written out only in a revision, as the held export writes it: a date as `Oct 14, 2026`, a
mention of a person as `@<name>`, of a tab as its name, an embed as `*Diagram: <its label>
(<caption>)*`, a pending section as the comment `<!-- pending: <intent> -->`.

A tab's earlier revisions are written only where the replay is checked three ways: every revision
up to the held one is made by a call the record holds, every h an answer gives matches the block
the replay holds, and the last revision replayed equals the held version block for block, each at
exported-doc/<chat>/<doc uuid>/rebuilt/<tab>-v<n>.md beside the Doc's held versions. A revision the
replay cannot vouch for is named at that path with .error.txt appended, with why.
"""
import datetime
import hashlib
import json
import re
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass, field
from pathlib import Path

from markdown_it import MarkdownIt

import facts
import held
import library
import spell
import tier

PARSER = MarkdownIt('commonmark').enable('table').enable('strikethrough')
CHIP = re.compile('(\\w+)')
TOKEN = re.compile(r'<\?claude block (\w+)\?>')
_LEADING = json.JSONDecoder()


def fingerprint(text: str) -> str:
    """A block's h: the first 8 hex digits of the SHA-256 of its text."""
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def marked(source: str) -> str:
    """A source with each chip token as an inline mark of its own, so that a line a chip opens
    parses as a paragraph, as the connector parses it, and never as raw HTML."""
    return TOKEN.sub('\\1', source)


def text_of(source: str) -> str | None:
    """The text a leaf block's source stands as in the tab - a heading's, a paragraph's or a code
    block's - its chips and hard breaks counting as nothing; None for any other block."""
    for token in PARSER.parse(source):
        if token.type == 'inline':
            return CHIP.sub('', ''.join(child.content if child.type in ('text', 'code_inline') else ' ' if child.type == 'softbreak' else ''
                                        for child in token.children or []))
        if token.type in ('fence', 'code_block'):
            return token.content.rstrip('\n')
    return None


def split(source: str) -> list[str]:
    """The top-level blocks of a markdown source, each as its own source."""
    lines = source.strip('\n').split('\n')
    out: list[str] = []
    depth = 0
    for token in PARSER.parse('\n'.join(lines)):
        if depth == 0 and token.map is not None and token.nesting >= 0:
            out.append('\n'.join(lines[token.map[0]:token.map[1]]).strip('\n'))
        depth += token.nesting
    return out


def same(left: str, right: str) -> bool:
    """Whether two markdown sources render alike."""
    return PARSER.render(left) == PARSER.render(right)


@dataclass(frozen=True)
class Call:
    """One Claude Docs connector call and its answer."""
    name: str
    given: dict
    answer: dict


def answer_of(block: dict) -> dict:
    """The JSON object a tool result opens with; {} where it opens with none."""
    text = ''.join(item.get('text', '') for item in block.get('content') or [] if isinstance(item, dict))
    start = text.find('{')
    try:
        found = _LEADING.raw_decode(text[start:])[0] if start >= 0 else {}
    except json.JSONDecodeError:
        return {}
    return found if isinstance(found, dict) else {}


def calls(conversation: dict) -> list[Call]:
    """Each Claude Docs connector call a chat's record holds, with its answer, in the order made."""
    asked: dict[str, tuple[str, dict]] = {}
    out: list[Call] = []
    for message in conversation.get('chat_messages') or []:
        for block in message.get('content') or []:
            name = block.get('name') or ''
            if 'Claude_Docs' not in name:
                continue
            if block.get('type') == 'tool_use':
                asked[block.get('id')] = (name.rsplit('__', 1)[-1], block.get('input') or {})
            elif block.get('type') == 'tool_result' and block.get('tool_use_id') in asked:
                out.append(Call(*asked[block['tool_use_id']], answer_of(block)))
    return out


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


def outline(xml: str) -> dict[int, list[ElementTree.Element]]:
    """Each op's blocks in an answer's outline, by the op's index."""
    try:
        root = ElementTree.fromstring(f'<outline>{xml}</outline>')
    except ElementTree.ParseError:
        return {}
    return {int(doc.get('op', 0)): list(doc) for doc in root}


@dataclass
class Block:
    id: str
    source: str
    chips: dict


@dataclass
class Tab:
    """One tab as the replay holds it: its blocks, its revision, each revision written out, and
    what the replay could not vouch for, by the revision it first fails at."""
    node: str
    file: str
    session: str
    blocks: list[Block] = field(default_factory=list)
    revision: int = 0
    revisions: dict[int, str] = field(default_factory=dict)
    failed: dict[int, str] = field(default_factory=dict)

    def full(self, block: str) -> str:
        return self.session + block if block.startswith('.') else block


@dataclass
class Names:
    """What a chip is written out as: each person by their user id and the reader as `me`, each
    tab by its file, each drawing's label by its node."""
    people: dict[str, str] = field(default_factory=dict)
    tabs: dict[str, str] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)
    lids: dict[str, str] = field(default_factory=dict)


def written(source: str, chips: dict, names: Names) -> str:
    """A block's source with each chip written out as the held export writes it."""
    def chip(match: re.Match) -> str:
        said = chips.get(match.group(1)) or {}
        kind = said.get('type')
        if kind == 'date' and isinstance(said.get('value'), str):
            day = datetime.date.fromisoformat(said['value'])
            return f'{day:%b} {day.day}, {day.year}'
        user, ref = said.get('user'), said.get('ref')
        if kind == 'mention' and isinstance(user, str) and user:
            return '@' + names.people.get(user, user)
        if kind == 'mention' and isinstance(ref, str) and ref:
            return names.tabs.get(ref, ref)
        if kind == 'embed':
            return f"*Diagram: {names.labels.get(said.get('ref', ''), '')} ({said.get('caption', '')})*"
        if kind == 'pending':
            return f"<!-- pending: {said.get('intent', '')} -->"
        return match.group(0)
    return CHIP.sub(chip, source)


class Replay:
    """Every tab of one Doc, replayed from a chat's calls."""

    def __init__(self, doc: str, made: list[Call]):
        self.doc, self.tabs, self.names = doc, {}, Names()
        for call in made:   # each person a mention names, by their user id, the reader as `me`
            for user, name, me in re.findall(r"<mention id='[^']*' user='([^']*)' name='([^']*)'( self='true')?", json.dumps(call.answer, ensure_ascii=False)):
                self.names.people[user] = name
                if me:
                    self.names.people['me'] = name
        for call in made:
            self.take(call)

    def snapshot(self, tab: Tab, revision: int) -> None:
        tab.revision = revision
        tab.revisions[revision] = '\n\n'.join(written(block.source, block.chips, self.names) for block in tab.blocks) + '\n'

    def check(self, tab: Tab, written_out: dict[int, list[ElementTree.Element]]) -> None:
        for elements in written_out.values():
            for element in elements:
                if element.get('h') is None or element.tag not in ('paragraph', 'codeBlock'):
                    continue
                mine = next((block for block in tab.blocks if block.id == tab.full(element.get('id', ''))), None)
                if mine is None or fingerprint(text_of(mine.source) or '') != element.get('h'):
                    tab.failed.setdefault(tab.revision, facts.phrase('block {block} reads otherwise than the connector answered at revision {revision}',
                                                                     block=tab.full(element.get('id', '')), revision=tab.revision))

    def created(self, node: str, file: str, session: str, source: str, chips: dict, answer: dict) -> None:
        tab = self.tabs[node] = Tab(node, file, session)
        tab.blocks = [Block(tab.full(element.get('id', '')), part, chips) for part, element in zip(split(marked(source)), outline(answer.get('xml', '')).get(0, []))]
        self.snapshot(tab, answer.get('rev', 1))
        self.check(tab, outline(answer.get('xml', '')))

    def edited(self, tab: Tab, ops: list[dict], answer: dict) -> None:
        written_out = outline(answer.get('xml', ''))
        grouped = [op for op in ops if (op.get('target') or {}).get('kind') == 'blocks']
        finds = [op for op in ops if (op.get('target') or {}).get('kind') == 'find']
        expected = tab.revision + (1 if grouped else 0) + len(finds)
        if answer.get('rev') != expected:
            tab.failed.setdefault(tab.revision + 1, facts.phrase('the connector answered revision {answered} where the calls the record holds make {made} - an edit no record holds',
                                                                 answered=answer.get('rev'), made=expected))
        revision = tab.revision
        for index, op in enumerate(ops):
            target = op.get('target') or {}
            given = op.get('with') or op.get('source') or {}
            source, chips = marked((given.get('from') or {}).get('content', '')), given.get('blocks') or {}
            if target.get('kind') == 'blocks':
                at = [k for k, block in enumerate(tab.blocks) if block.id in target.get('ids', [])]
                if not at:
                    tab.failed.setdefault(revision + 1, facts.phrase('the edit names a block the replay does not hold'))
                else:
                    new = [] if op.get('op') == 'delete' else [Block(tab.full(element.get('id', '')), part, chips)
                                                               for part, element in zip(split(source), written_out.get(index, []))]
                    if op.get('op') == 'insert':
                        k = at[0] if op.get('side') == 'before' else at[-1] + 1
                        tab.blocks[k:k] = new
                    else:
                        tab.blocks[at[0]:at[-1] + 1] = new
                if op is grouped[-1]:
                    revision += 1
                    self.snapshot(tab, revision)
            elif target.get('kind') == 'find':
                if not self.found(tab, target, source, chips):
                    tab.failed.setdefault(revision + 1, facts.phrase('the words a find names stand nowhere in the replay'))
                revision += 1
                self.snapshot(tab, revision)
        self.check(tab, written_out)

    def found(self, tab: Tab, target: dict, source: str, chips: dict) -> bool:
        """Replace the words a find names, the nth where several stand, within a cell where one is
        named - row and column counted from 0, the header row first; whether they stood."""
        words, nth, within = target.get('text', ''), target.get('nth', 1), target.get('within')
        hits: list[tuple[int, int]] = []
        for k, block in enumerate(tab.blocks):
            if within and block.id != tab.full(within.get('table', '')):
                continue
            start = 0
            while (j := block.source.find(words, start)) >= 0:
                start = j + 1
                if within:
                    line = block.source.count('\n', 0, j)
                    row = line if line == 0 else line - 1
                    column = block.source.split('\n')[line][:j - (block.source.rfind('\n', 0, j) + 1)].count('|') - 1
                    if (row, column) != (within.get('row'), within.get('col')):
                        continue
                hits.append((k, j))
        if len(hits) < nth:
            return False
        k, j = hits[nth - 1]
        block = tab.blocks[k]
        tab.blocks[k] = Block(block.id, block.source[:j] + source + block.source[j + len(words):], {**block.chips, **chips})
        return True

    def patched(self, given: dict) -> None:
        """Each tab a patch names, by its file and by the lid that made it."""
        payload = given.get('payload')
        for patch in (payload.get('patch') or []) if isinstance(payload, dict) else []:
            path = patch.get('path') or []
            value = patch.get('value')
            named = value.get('name') if isinstance(value, dict) else value if path[2:] == ['name'] else None
            if len(path) < 2 or path[0] != 'tabs' or not isinstance(named, str):
                continue
            file = self.names.lids.get(path[1], path[1])
            self.names.tabs[f'file/{file}'] = named
            for lid, minted_file in self.names.lids.items():
                if minted_file == file:
                    self.names.tabs[f'file/{lid}'] = named

    def take(self, call: Call) -> None:
        if call.answer.get('verdict') != 'allow':
            return
        container = call.given.get('container') or {}
        acks = call.answer.get('acks') or []
        if call.name == 'batch' and isinstance(container.get('create'), dict):
            doc = container['create'].get('doc') or {}
            minted_file = next((ack.get('minted') for ack in acks if ack.get('minted')), None)
            node = next((ack for ack in acks if ack.get('id') and ack.get('rev')), None)
            if minted_file and node:
                self.created(node['id'], minted_file, node.get('session', ''), doc.get('markdown', ''), doc.get('blocks') or {}, node)
            return
        if call.name == 'batch':
            for member, ack in zip(call.given.get('batch') or [], acks):
                self.member(member, ack)
            return
        if call.name == 'update':
            self.patched(call.given)
            self.member(call.given, call.answer)

    def member(self, member: dict, ack: dict) -> None:
        given_payload = member.get('payload')
        payload: dict = given_payload if isinstance(given_payload, dict) else {}
        lid = member.get('$lid')
        if ack.get('verdict', 'allow') != 'allow':
            return
        if member.get('engine') == 'widget' and lid:
            label = re.search(r"aria-label='([^']*)'", payload.get('code', ''))
            self.names.lids[f'$lid:{lid}'] = ack.get('id', '')
            self.names.labels[f'node/$lid:{lid}'] = label.group(1) if label else ''
        elif member.get('object') == 'file' and member.get('verb') == 'create' and lid:
            self.names.lids[f'$lid:{lid}'] = ack.get('minted', '')
            self.names.tabs[f'file/$lid:{lid}'] = (payload.get('value') or {}).get('birthName', '')
        elif member.get('engine') == 'prose' and member.get('object') == 'node' and lid and payload.get('source'):
            parent = str((payload.get('parent') or {}).get('id', ''))
            given = payload['source']
            self.created(ack.get('id', ''), self.names.lids.get(parent, parent), ack.get('session', ''),
                         (given.get('from') or {}).get('content', ''), given.get('blocks') or {}, ack)
        elif payload.get('kind') == 'patch':
            self.patched(member)
        elif payload.get('ops'):
            tab = self.tabs.get((member.get('ref') or {}).get('id', ''))
            if tab is not None:
                self.edited(tab, payload['ops'], ack)


@dataclass(frozen=True)
class Owed:
    """One earlier revision of a held Doc's tab: the chat that minted the Doc, the Doc, the name it
    is held under, and its text where the replay vouches for it, else why not."""
    chat: str
    doc: str
    title: str
    own: str
    text: str | None
    why: str | None


def store_root() -> Path:
    """claude's store of Doc versions, as the browser pipeline declares it."""
    import account
    return tier.DATA / 'input' / account.declared_store('version')


def records(captures: Path, exports: Path) -> dict[str, dict]:
    """Each held chat's record, by its uuid: the API capture's where one is held, else the bulk
    export's."""
    out: dict[str, dict] = {}
    for export in sorted(exports.glob('*/conversations.json')) if exports.is_dir() else []:
        for conversation in json.loads(export.read_text()):
            if isinstance(conversation, dict) and conversation.get('uuid'):
                out[conversation['uuid']] = conversation
    for record in sorted(captures.glob('*/*.json')) if captures.is_dir() else []:
        conversation = json.loads(record.read_text())
        if isinstance(conversation, dict) and conversation.get('uuid'):
            out[conversation['uuid']] = conversation
    return out


def held_versions(store: Path) -> dict[str, dict[str, tuple[str, int, Path]]]:
    """Each held Doc's tabs, by the Doc's uuid then the tab's file: its name, the highest revision
    any held version holds, and that version's Markdown."""
    out: dict[str, dict[str, tuple[str, int, Path]]] = {}
    for record in sorted(store.glob('*/*/exportMetadata.json')) if store.is_dir() else []:
        for tab, said in (json.loads(record.read_text()).get('tabs') or {}).items():
            kept = out.setdefault(record.parent.parent.name, {}).get(tab)
            if kept is None or said.get('rev', 0) > kept[1]:
                out[record.parent.parent.name][tab] = (said.get('name', ''), said.get('rev', 0), record.parent / f'{tab}.md')
    return out


def owed(captures: Path = library.CAPTURES, exports: Path = library.EXPORTS, store: Path | None = None) -> list[Owed]:
    """Each earlier revision of each held Doc's tab, below the revision held, replayed from the
    record of the one held chat that minted the Doc; the store is read only where a held chat
    mints a Doc."""
    out: list[Owed] = []
    making = minters(captures, exports)
    if not making:
        return out
    docs = held_versions(store if store is not None else store_root())
    chats = records(captures, exports)
    for doc, tabs in sorted(docs.items()):
        makers = sorted(making.get(doc, set()))
        if len(makers) != 1:
            continue
        chat = chats.get(makers[0])
        if chat is None:
            continue
        replay = Replay(doc, calls(chat))
        by_file = {tab.file: tab for tab in replay.tabs.values()}
        for file, (name, revision, version) in sorted(tabs.items()):
            tab = by_file.get(file)
            last = tab.revisions.get(revision) if tab else None
            if tab is None:
                broken: tuple[int, str] | None = (1, facts.phrase('the chat that minted the Doc made no call that created this tab'))
            elif tab.failed:
                broken = min(tab.failed.items())
            elif last is None or len(split(last)) != len(split(version.read_text())) or not all(
                    same(mine, kept) for mine, kept in zip(split(last), split(version.read_text()))):
                broken = (1, facts.phrase('the replay of revision {revision} differs from the held version', revision=revision))
            else:
                broken = None
            for n in range(1, revision):
                own = library.revision_name(name, n)
                if broken is None or n < broken[0]:
                    out.append(Owed(chat['uuid'], doc, chat.get('name') or '', own, tab.revisions.get(n) if tab else None, None))
                else:
                    out.append(Owed(chat['uuid'], doc, chat.get('name') or '', own, None, broken[1]))
    return out


def kept_by_chat(owing: list[Owed]) -> dict[str, frozenset[str]]:
    """The paths within each chat's library folder that the Doc revisions it minted explain."""
    out: dict[str, set[str]] = {}
    for owe in owing:
        out.setdefault(owe.chat, set()).update((library.rebuilt_name(owe.own), library.unvouched_name(owe.own)))
    return {chat: frozenset(paths) for chat, paths in out.items()}


def placed_root(output: Path = library.OUTPUT) -> Path:
    """Where pipeline collate places the held Doc versions under output: the store's address under
    data/input, less the provider output already names."""
    import account
    return output.joinpath(*account.declared_store('version').parts[1:])


def placed_at(owe: Owed, dressing: dict[str, str], root: Path) -> Path:
    """Where a revision stands beside its Doc's held versions: <chat folder>/<doc uuid>/rebuilt/<own>
    where the replay vouches for it, else that path with .error.txt appended."""
    path = library.canonical_dir(owe.chat, dressing.get(owe.chat, ''), root) / owe.doc / library.REBUILT / owe.own
    return path if owe.text is not None else path.with_name(path.name + library.ERROR)


def placed(owing: list[Owed], dressing: dict[str, str], root: Path) -> dict[str, bytes]:
    """Each revision owed, by its path under root, with what pipeline collate places there: its text
    where the replay vouches for it, else why not."""
    return {placed_at(owe, dressing, root).relative_to(root).as_posix(): (owe.text if owe.text is not None else f'{owe.why}\n').encode()
            for owe in owing}


def collate_act(owing: list[Owed], dressing: dict[str, str], output: Path = library.OUTPUT) -> facts.Would | None:
    """The collate over each Doc's rebuilt folder whose files would change: how many revisions are
    not standing, and how many stand with other bytes."""
    root = placed_root(output)
    changes: dict[str, dict[str, int]] = {}
    for name, body in sorted(placed(owing, dressing, root).items()):
        path = root / name
        change = facts.phrase('not standing') if not path.is_file() else facts.phrase('other bytes') if path.read_bytes() != body else None
        if change is not None:
            said = changes.setdefault(held.shown(path.parent), {})
            said[change] = said.get(change, 0) + 1
    return facts.Would(spell.line('pipeline', 'collate'), changes) if changes else None


def standing(owing: list[Owed], dressing: dict[str, str], output: Path = library.OUTPUT) -> dict[str, str]:
    """Each minting chat's earlier Doc revisions in one line: how many stand beside their Doc's held
    versions, how many of those the replay vouches for, and how many it cannot."""
    lines: dict[str, str] = {}
    by_chat: dict[str, list[Owed]] = {}
    for owe in owing:
        by_chat.setdefault(owe.chat, []).append(owe)
    for chat, owes in sorted(by_chat.items()):
        stands = [owe for owe in owes if placed_at(owe, dressing, placed_root(output)).is_file()]
        lines[f'{chat[:8]} {owes[0].title}'.rstrip()] = facts.phrase('{held} of {owed} earlier Doc revision(s) held - {rebuilt} rebuilt, {unrebuilt} the record cannot rebuild',
                                                                     held=len(stands), owed=len(owes), rebuilt=sum(1 for owe in stands if owe.text is not None),
                                                                     unrebuilt=sum(1 for owe in owes if owe.text is None))
    return lines
