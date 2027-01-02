"""
history.py - the history of each file a claude.ai chat handed over (issues/1450): one markdown file per
name at data/output/claude/chat/file-history/<chat>/<name>.history.md, made from the chat's held
record, what its last rerun here found of each call (the trace), the files the stores and the
rebuild hold, and the commits of origin/main.

Each version cites the stretch of the conversation it came out of, the calls in it that changed the
file, and the evidence for it and against it. An answer that differs from the rerun's, to a call that
names a file the rerun trusted and none it did not, stands as an entry of its own: a possible gap, a
change the record lacks, since the call may answer otherwise here for another cause. A message is cited by its uuid, a call by its id, with a link to its message's place in the
chat's markdown, and a JSON pointer (RFC 6901) to it in the chat's record, which the jq commands at a
history's top take.

A command's changes are known by rerunning it alone. So a chat with a revision the rerun owes has
its histories made only where a trace of the current inputs stands here, and what stands is left
where none does; a chat that is owed no rerun has them made from its record, which says so.
"""
from __future__ import annotations

import datetime
import functools
import json
import os
import re
import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

import chat_record
import facts
import held
import library
import rerun
import spell
import tier

HISTORY = 'file-history'
SUFFIX = '.history.md'   # appended to the name of the file a history is of
REF = 'origin/main'
SHOWN = 200   # how much of one line of an answer, or of a call's description, a history quotes


@dataclass(frozen=True)
class Ending:
    """Where the rerun left one file handed over: its path, the evidence for its bytes, else the call
    that says otherwise, by its place in the order."""
    path: str
    evidence: str | None = None
    against: int | None = None


@dataclass(frozen=True)
class Trace:
    """The calls of a chat, in the order they were made, and each file handed over, by its uuid;
    `whole` where the commands were rerun, else what the record alone says."""
    calls: list[rerun.Call] = field(default_factory=list)
    endings: dict[str, Ending] = field(default_factory=dict)
    whole: bool = False


def kept(calls: list[rerun.Call], given: dict[str, rerun.Rerun]) -> str:
    """A rerun's trace as its cache holds it: of two answers that differ, the first line of each that
    the other lacks."""
    return json.dumps({
        'calls': [{'at': call.at, 'id': call.id, 'command': call.command, 'whole': call.whole, 'writes': sorted(call.writes), 'copied': call.copied,
                   'hands': call.hands, 'about': call.about, 'agrees': call.agrees, 'ran': call.ran,
                   'want': rerun.line_apart(call.want, None if call.agrees else call.have),
                   'have': None if call.agrees else rerun.line_apart(call.have, call.want)} for call in calls],
        'endings': {uuid: {'path': made.path, 'evidence': made.evidence, 'against': made.against} for uuid, made in given.items()}}, sort_keys=True)


def trace_path(uuid: str, inputs: Path) -> Path:
    """Where the trace of a chat's last rerun here stands, beside the digest of what it read."""
    return inputs / f'{uuid}.trace.json'


def traced(path: Path) -> Trace:
    """The trace a rerun left."""
    read = json.loads(path.read_text())
    return Trace([rerun.Call(**{**call, 'writes': set(call['writes'])}) for call in read['calls']],
                 {uuid: Ending(**ending) for uuid, ending in read['endings'].items()}, True)


class Recorded:
    """The sandbox of a chat no command of which is rerun: it holds what the record's own writes and
    edits give, and a command changes nothing in it and answers as one that failed."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def write(self, path: str, data: bytes) -> None:
        self.files[path] = data

    def read(self, path: str) -> bytes | None:
        return self.files.get(path)

    def copy(self, source: str, target: str) -> None:
        if source in self.files:
            self.files[target] = self.files[source]

    def run(self, command: str, epoch: int | None, merged: bool) -> rerun.Answer:
        return rerun.Answer(1, b'', b'')

    def dated(self, epoch: int | None) -> None:
        pass

    def tree(self) -> dict[str, str]:
        return {}

    def written(self) -> dict[str, str]:
        return {}


def recorded(record: dict) -> Trace:
    """The trace the record alone gives."""
    given, tally = rerun.rerun(record, Recorded())
    return Trace(tally.calls, {uuid: Ending(made.path) for uuid, made in given.items()})


@dataclass(frozen=True)
class Commit:
    """The first commit of origin/main to hold a file's bytes, and where."""
    sha: str
    on: str
    path: str


@functools.lru_cache(maxsize=1)
def commits() -> dict[str, Commit]:
    """Each file origin/main has held, by the id git gives its bytes; none where git answers not."""
    got = subprocess.run(['git', '-C', str(tier.REPO), '-c', 'core.quotePath=false', 'log', REF, '--reverse', '--raw', '--no-abbrev', '--no-renames',
                          '--format=@%H %cs'], capture_output=True, text=True, errors='surrogateescape')
    out: dict[str, Commit] = {}
    sha = on = ''
    for line in got.stdout.splitlines() if got.returncode == 0 else []:
        if line.startswith('@'):
            sha, on = line[1:].split(' ')
        elif line.startswith(':'):
            fields, path = line.split('\t', 1)
            out.setdefault(fields.split(' ')[3], Commit(sha, on, path))
    return out


def blob(data: bytes) -> str:
    """The id git gives a file's bytes."""
    import hashlib
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def when(stamp: str) -> str:
    """A time as a history writes it, to the second."""
    return stamp[:19].replace('T', ' ')


def quoted(text: str) -> str:
    """One line of what a chat holds, as a history quotes it: cut where it is long, in a code span no
    backtick of its own closes."""
    line = ' '.join(text.split())
    line = line if len(line) <= SHOWN else line[:SHOWN] + ' [...]'
    fence = '`' * (max((len(run) for run in ''.join(c if c == '`' else ' ' for c in line).split()), default=0) + 1)
    return f'{fence} {line} {fence}' if '`' in line else f'`{line}`'


@dataclass(frozen=True)
class Changed:
    """What one version was made by: each call that changed the file, oldest first, and under which
    path the file stood at each call before the handover."""
    calls: tuple[int, ...]
    stood: dict[int, str]


def made_by(calls: list[rerun.Call], path: str, place: int) -> Changed:
    """The calls a file handed over at a call was made by, back to the one that wrote it whole: a copy
    is followed to what it was copied from, and stands for the file's making only where no call made that."""
    out: list[int] = []
    stood: dict[int, str] = {}
    copy: int | None = None
    for n in range(place, -1, -1):
        call = calls[n]
        stood[n] = path
        if path not in call.writes:
            continue
        source = call.copied.get(path)
        if source is None:
            out.append(n)
            if call.whole == path:
                break
            continue
        path = stood[n] = source
        copy = n
        if path in call.writes:   # changed and copied by one command
            out.append(n)
    if not out and copy is not None:
        out.append(copy)
    return Changed(tuple(sorted(set(out))), stood)


class Chat:
    """One chat as its histories cite it: its messages in the order they were made, the calls each
    holds, and the markdown the corpus gives it."""

    def __init__(self, record: dict, address: tuple[Path, str], folder: Path, markdown: Path) -> None:
        self.record, within = address
        self.asked: dict[str, str] = {}      # the pointer to each call in the record, by the call's id
        self.answered: dict[str, str] = {}   # and to its answer
        for n, message in enumerate(record.get('chat_messages') or []):
            for m, block in enumerate(message.get('content') or []):
                pointer = f'{within}/chat_messages/{n}/content/{m}'
                if block.get('type') == 'tool_use':
                    self.asked[block.get('id') or ''] = pointer
                elif block.get('type') == 'tool_result':
                    self.answered[block.get('tool_use_id') or ''] = pointer
        messages = sorted(enumerate(record.get('chat_messages') or []), key=lambda each: (each[1].get('created_at') or '', each[0]))
        self.messages = [message for _, message in messages]
        self.folder, self.markdown = folder, markdown
        text = markdown.read_text() if markdown.is_file() else ''
        self.anchored = {message['uuid'] for message in self.messages if message.get('uuid') and f'<a id="{message["uuid"]}">' in text}
        self.uses = {block.get('id'): (n, block) for n, message in enumerate(self.messages)
                     for block in message.get('content') or [] if block.get('type') == 'tool_use'}
        self.handed: dict[str, int] = {}
        for n, message in enumerate(self.messages):
            for block in message.get('content') or []:
                if block.get('type') == 'tool_result':
                    for _, uuid in rerun.handed(block):
                        self.handed.setdefault(uuid or '', n)
            for item in message.get('files') or [] if message.get('sender') == 'assistant' else []:
                self.handed.setdefault(item.get('file_uuid') or '', n)

    def file(self, path: Path) -> str:
        """A link to a file, from the chat's folder of histories."""
        return f'[{path.name}]({quote(os.path.relpath(path, self.folder))})'

    def message(self, n: int) -> str:
        """A message, by its uuid, linked where the chat's markdown holds it."""
        message = self.messages[n]
        uuid = message.get('uuid') or ''
        said = f'{when(message.get("created_at") or "")} {uuid}'
        return f'[{said}]({quote(os.path.relpath(self.markdown, self.folder))}#{uuid})' if uuid in self.anchored else said

    def call(self, call: rerun.Call, answer: bool = False) -> str:
        """A call, by its id and when it was made, linked to the message that holds it, with the pointer
        to it in the record, or to its answer."""
        pointer = (self.answered if answer else self.asked).get(call.id)
        return self._linked(call) + (f' `{pointer}`' if pointer else '')

    def _linked(self, call: rerun.Call) -> str:
        n, _ = self.uses.get(call.id, (None, {}))
        said = f'{when(call.at)} {call.id}'.strip()
        uuid = self.messages[n].get('uuid') if n is not None else None
        return f'[{said}]({quote(os.path.relpath(self.markdown, self.folder))}#{uuid})' if uuid in self.anchored else said

    def does(self, call: rerun.Call) -> str:
        """What a call was made for, as Claude described it, else the first line of its command."""
        _, use = self.uses.get(call.id, (None, {}))
        given = use.get('input') or {}
        said = given.get('description') or use.get('message') or next(iter((given.get('command') or '').strip().splitlines()), '')
        return f'{use.get("name") or ""} {quoted(said)}' if said else use.get('name') or ''


def _shown(chat: Chat, asked: rerun.Call | None, answered: rerun.Call | None) -> list[str]:
    """The commands that show a call and an answer the history cites, each with the pointer of one it
    does: for an answer whose line it quotes by number, that line alone."""
    at = lambda pointer: f'getpath("{pointer}" | split("/")[1:] | map(tonumber? // .))'   # noqa: E731
    typed = lambda flag, program: '    ' + f'jq {flag}{shlex.quote(program)} {shlex.quote(held.shown(chat.record, folder=False))}'   # noqa: E731
    out: list[str] = []
    if asked is not None and asked.id in chat.asked:
        out += ['', facts.phrase('To show a call, give its pointer to this, from the root of the checkout'), '', typed('', at(chat.asked[asked.id]) + ' | .input')]
    if answered is not None and answered.id in chat.answered:
        text = at(chat.answered[answered.id]) + ' | .content[].text? // empty | (fromjson | .stdout + .stderr)? // .'
        numbered = re.match(r'\s*(\d+)[\t:]', answered.want or '') if not answered.agrees else None
        said = facts.phrase('To show an answer, give its pointer to this')
        if numbered is not None:
            text += f' | split("\\n")[] | select(test("^\\\\s*{numbered[1]}[\\\\t:]"))'
            said = facts.phrase('To show one line of an answer that numbers its lines, here line {n}, give its pointer and the number to this', n=numbered[1])
        out += ['', said, '', typed('-r ', text)]
    return out


def _gap(trace: Trace, changed: Changed, after: int) -> tuple[int, int | None] | None:
    """The first call after `after` that answers otherwise here, names the file and changed it neither here
    nor by the record, where the rerun trusted it and every other file the call names; with the last
    call before it that changed the file, None where none did."""
    if not trace.whole:
        return None
    for n in sorted(changed.stood):
        call = trace.calls[n]
        if n > after and call.ran and not call.agrees and changed.stood[n] in call.about and all(call.about.values()) and changed.stood[n] not in call.writes:
            return n, max((m for m in changed.calls if m < n), default=None)
    return None


def _size(data: bytes) -> str:
    """How large a file is, its lines counted where it is text."""
    try:
        return facts.phrase('{n} line(s), {bytes} bytes', n=len(data.decode().splitlines()), bytes=len(data))
    except UnicodeDecodeError:
        return facts.phrase('{bytes} bytes', bytes=len(data))


def _evidence(chat: Chat, trace: Trace, read: library.Reading, placing: library.Placed, changed: Changed) -> list[str]:
    """Each thing held that speaks for a version or against it."""
    out: list[str] = []
    ending = trace.endings.get(placing.handing.uuid or '')
    kept_at = read.store.files.get(placing.own) or (read.store.files.get(placing.handing.name) if placing.of == 1 else None)
    data = kept_at.read_bytes() if kept_at is not None else None
    if kept_at is not None and data is not None:
        out.append(facts.phrase('for - downloaded from claude.ai, {size} - {file}', size=_size(data), file=chat.file(kept_at)))
    for within, found in read.identified().items():
        if found is not None and found.own == placing.own:
            out.append(facts.phrase('for - a file held under another name has the bytes of the rebuilt one - {file}', file=chat.file(read.store.files[within])))
    refusal = read.store.files.get(library.refusal_name(placing.own))
    if refusal is not None:
        out.append(facts.phrase('claude.ai does not serve it - {answer} - {file}', answer=library.refusal_answer(refusal), file=chat.file(refusal)))
    if placing.rebuilt is not None and placing.rebuilt.data is not None:
        data = data if data is not None else placing.rebuilt.data
        how = {rerun.EXACT: facts.phrase("every byte from the record's own text"),
               rerun.CONSISTENT: facts.phrase("made by commands that answered here as in the chat"),
               rerun.SUGGESTED: facts.phrase('resting on a copy the person saved')}.get(ending.evidence or '' if ending is not None else '', facts.phrase('by the rerun'))
        out.append(facts.phrase('for - rebuilt, {how}, {size} - {file}', how=how, size=_size(placing.rebuilt.data), file=chat.file(read.folder / placing.own)))
        if (read.folder / (placing.own + library.WORKING)).is_file():
            out.append(facts.phrase('it rests on undoing what a failed command did here - {file}', file=chat.file(read.folder / (placing.own + library.WORKING))))
    elif placing.rebuilt is not None:
        out.append(facts.phrase('against - not rebuilt, {why} - {file}', why=placing.rebuilt.why, file=chat.file(read.folder / (placing.own + library.ERROR))))
        if ending is not None and ending.against is not None:
            call = trace.calls[ending.against]
            out.append(facts.phrase('the answer that says so - at {call} the chat has {want}, where the rerun has {have}',
                                    call=chat.call(call, answer=True), want=quoted(call.want or ''), have=quoted(call.have or '')))
    verdict = read.folder / (placing.own + library.SUGGESTION)
    if verdict.is_file():
        out.append(facts.phrase('a copy the person saved, {verdict} - {file}', verdict=quoted(verdict.read_text().splitlines()[0]), file=chat.file(verdict)))
    if placing.rebuilt is not None and placing.rebuilt.data is not None and trace.whole:
        since = changed.calls[-1] if changed.calls else -1
        agree = [trace.calls[n] for n in sorted(changed.stood) if n > since and trace.calls[n].agrees and trace.calls[n].about.get(changed.stood[n])
                 and (trace.calls[n].want or not trace.calls[n].command)]   # a command that answers nothing says nothing of the file
        if agree:
            out.append(facts.phrase('for - each answer about it before it was handed over is the same here - {calls}', calls=', '.join(chat.call(call, answer=True) for call in agree)))
    same = commits().get(blob(data)) if data else None
    if same is not None:
        out.append(facts.phrase('for - commit {sha} of {on} is the first to hold these bytes, at {path}', sha=same.sha[:10], on=same.on, path=quoted(same.path)))
    return out or [facts.phrase('none held')]


def history(name: str, title: str, chat: Chat, trace: Trace, read: library.Reading) -> tuple[str, list[str]]:
    """The history of one file of a chat, as markdown, and when each possible gap in it was met."""
    placings = read.by_name[name]
    link = f'[{title or read.uuid}]({quote(os.path.relpath(chat.markdown, chat.folder))})' if chat.markdown.is_file() else title or read.uuid
    out = [f'# {name}', '',
           '- ' + facts.phrase('handed over {n} time(s) in {chat}', n=len(placings), chat=link),
           '- ' + facts.phrase('made by {act} from what is held, never by hand; each time is in UTC', act=spell.line('browser', 'rebuild'))]
    if not trace.whole and any(call.command for call in trace.calls):
        out.append('- ' + facts.phrase("the chat's commands were not rerun, so a change a command made is not listed"))
    top = len(out)
    cited: list[rerun.Call] = []
    differing: list[rerun.Call] = []
    place = {uuid: n for n, call in enumerate(trace.calls) for uuid in call.hands}
    before: int | None = None   # the message that handed over the version before
    paths = {placing.handing.path for placing in placings}
    gaps: list[str] = []
    earlier: dict[str, tuple[int, set[int], int]] = {}   # the version last handed over from each path, the calls that made it, and its handover's place
    for placing in placings:
        uuid = placing.handing.uuid or ''
        at = chat.handed.get(uuid)
        made = made_by(trace.calls, trace.calls[place[uuid]].hands[uuid], place[uuid]) if uuid in place else Changed((), {})
        path = placing.handing.path
        since_version, known, last = earlier.get(path, (None, set[int](), -1))
        gap = _gap(trace, made, last)
        if gap is not None:
            call, since = trace.calls[gap[0]], gap[1]
            gaps.append(when(call.at))
            differing.append(call)
            out += ['', '## ' + facts.phrase('possible gap - before {at}', at=when(call.at)), '',
                    '- ' + facts.phrase('a call that names the file answers otherwise here, and no call the record holds changed the file since {since} - the record may lack a change, or the call may answer otherwise here for another cause',
                                        since=chat.call(trace.calls[since]) if since is not None else facts.phrase('the chat began')),
                    '- ' + facts.phrase('at {call} the chat has {want}, where the rerun has {have}', call=chat.call(call, answer=True), want=quoted(call.want or ''), have=quoted(call.have or ''))]
        out += ['', '## ' + facts.phrase('version {n} - {at}', n=placing.n, at=when(trace.calls[place[uuid]].at if uuid in place else placing.handing.at)), '']
        if len(paths) > 1:
            out.append('- ' + facts.phrase('at {path}, one of the {n} paths the chat handed this name over from', path=quoted(path), n=len(paths)))
        if at is not None:
            begins = 0 if before is None else before + 1
            if begins > at:
                out.append('- ' + facts.phrase('conversation - {message}, which handed over the version before it too', message=chat.message(at)))
            else:
                out.append('- ' + facts.phrase('conversation - from {first} to {last}, {n} message(s), everything since {since}', first=chat.message(begins),
                                               last=chat.message(at), n=at - begins + 1,
                                               since=facts.phrase('the chat began') if before is None else facts.phrase('version {n}', n=placing.n - 1)))
            before = max(at, before if before is not None else -1)
        ending = trace.endings.get(uuid)
        differing += [trace.calls[ending.against]] if ending is not None and ending.against is not None else []
        new = [n for n in made.calls if n not in known]
        out.append('- ' + (facts.phrase('changed by') + ':' if new else facts.phrase('changed by no call the record holds') if since_version is None
                           else facts.phrase('changed by no call the record holds since version {n}', n=since_version)))
        out += [f'  - {chat.call(trace.calls[n])} {chat.does(trace.calls[n])}' for n in new]
        cited += [trace.calls[n] for n in new]
        out.append('- ' + facts.phrase('evidence') + ':')
        out += [f'  - {line}' for line in _evidence(chat, trace, read, placing, made)]
        earlier[path] = placing.n, set(made.calls), place.get(uuid, last)
    numbering = [call for call in differing if re.match(r'\s*\d+[\t:]', call.want or '')]
    out[top:top] = _shown(chat, next(iter(cited), None), next((call for call in numbering + differing + cited if call.want or not call.command), None))
    return '\n'.join(out) + '\n', gaps


def root(output: Path) -> Path:
    """Where the histories stand, one folder per chat."""
    return output / 'chat' / HISTORY


def histories(dressing: dict[str, str], image: str | None, captures: Path = library.CAPTURES, exports: Path = library.EXPORTS, captured: Path = library.INPUT,
              output: Path = library.OUTPUT, inputs: Path = library.RERUN_INPUTS, markdown: Path = library.MARKDOWN,
              only: str | None = None) -> tuple[dict[Path, str], set[str], dict[Path, list[str]]]:
    """Each history as it is made now, by its path - of the chat `only` names, where it names one -
    the chats whose histories cannot be made here, by the first 8 characters of their uuids: each with
    a revision the rerun owes and no trace here of what is now held; and each history that holds a
    possible gap, with when each was met."""
    out: dict[Path, str] = {}
    gaps: dict[Path, list[str]] = {}
    left: set[str] = set()
    for uuid, (title, handings) in sorted(library.conversations(captures, exports).items()):
        if not handings or only is not None and uuid != only:
            continue
        named = library.folder_name(uuid, dressing)
        rebuilt = library.rebuilt_root(output, 'chat')
        stands = rebuilt / named if (rebuilt / named).is_dir() else library.dressed_otherwise(uuid, rebuilt) or rebuilt / named
        read = library.reading(uuid, title, handings, captures, captured, None, rebuilt=stands, exports=exports)
        if any(placing.refused for placing in read.placings()):
            path = trace_path(uuid, inputs)
            digest = (inputs / uuid).read_text().split()[0] if (inputs / uuid).is_file() else None
            if image is None or not path.is_file() or digest != library.rerun_inputs(uuid, image, captures, captured, exports):
                left.add(uuid[:8])
                continue
            trace = traced(path)
            record = chat_record.record(uuid, captures, exports)
        else:
            record = chat_record.record(uuid, captures, exports)
            trace = recorded(record) if record is not None else Trace()
        address = chat_record.address(uuid, captures, exports)
        if record is None or address is None:
            continue
        chat = Chat(record, address, root(output) / named, markdown / 'claude' / 'chat' / 'conversations' / f'{named}.md')
        for name in read.by_name:
            path = chat.folder / f'{name}{SUFFIX}'
            out[path], met = history(name, title, chat, trace, read)
            if met:
                gaps[path] = met
    return out, left, gaps


def standing(output: Path, left: set[str]) -> dict[Path, str]:
    """Each history that stands of a chat whose histories cannot be made here, which is left as it is."""
    base = root(output)
    return {path: path.read_text() for folder in (sorted(base.iterdir()) if base.is_dir() else []) if folder.is_dir() and folder.name[-8:] in left
            for path in sorted(folder.rglob('*')) if path.is_file() and path.name != '.DS_Store'}
