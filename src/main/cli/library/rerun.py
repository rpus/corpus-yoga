"""
rerun.py - each file Claude handed over in a chat, as its own sandbox calls make it when rerun
(issues/1318, issues/1335).

A chat's calls - in the order they were made, one sandbox for every branch - are rerun in a fresh
sandbox per chat, its uploads in place: a write writes its text, an edit applies where its old text
is found once, a present copies each file to the path its result hands it over at, and a command
runs at its call's own time, SOURCE_DATE_EPOCH set to it. The record is the oracle, call by call: a
command whose answer differs from the record's untrusts each file it changed, an edit whose outcome
differs from the record's untrusts its file, and a view showing a line the file does not hold
untrusts the file; a later write of the whole text trusts it again. A file handed over is taken as
the rerun leaves it, with its evidence: exact where every byte came from the record's own text,
consistent where a command whose answer matched the record's made it. A command no record answers
for - one the record holds no result of - is never guessed at.

The sandbox is an interface (Sandbox): sandbox.Docker reruns in the declared container; the dev
gate's checks give an in-memory one.
"""
from __future__ import annotations

import datetime
import json
import math
import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import facts
import tier

DECLARATION = tier.REPO / 'rsc' / 'sandbox' / 'sandbox.json'
NAMING = tier.REPO / 'rsc' / 'naming' / 'sandbox_upload_names.csv'
EXACT, CONSISTENT = 'exact', 'consistent'
HOME = '/home/claude'
VIEWED = re.compile(r'^\s*(\d+)\t(.*)$')


def absolute(path: str, working: str = HOME) -> str:
    """A path a command names, as the sandbox resolves it from the working directory."""
    return posixpath.normpath(path if path.startswith('/') else f'{working}/{path}')


def said(block: dict) -> str:
    """The text a tool result says."""
    content = block.get('content')
    if isinstance(content, str):
        return content
    return ''.join(item.get('text', '') for item in content or [] if isinstance(item, dict))


def handed(block: dict) -> list[tuple[str, str | None]]:
    """Each file a tool result hands over, by path and the file's uuid."""
    out = [(item['file_path'], item.get('uuid')) for item in block.get('content') or []
           if isinstance(item, dict) and item.get('type') == 'local_resource' and item.get('file_path')]
    return out + [(delivered['path'], delivered.get('file_uuid')) for delivered in block.get('file_deliveries') or [] if delivered.get('path')]


def ordered(conversation: dict) -> list[tuple[dict, dict]]:
    """Each tool result the record holds, with the call it answers, in the order the calls were
    made: the call's start_timestamp, else its message's created_at - one sandbox serves every
    branch."""
    calls: dict[str, dict] = {}
    events: list[tuple[str, int, dict]] = []
    for message in conversation.get('chat_messages') or []:
        for block in message.get('content') or []:
            if block.get('type') == 'tool_use':
                calls[block.get('id') or ''] = block
            if block.get('type') in ('tool_use', 'tool_result'):
                events.append((message.get('created_at') or '', len(events), block))

    def when(event: tuple[str, int, dict]) -> tuple[str, int, int]:
        at, seq, block = event
        use = block if block.get('type') == 'tool_use' else calls.get(block.get('tool_use_id') or '', {})
        return (use.get('start_timestamp') or at, 0 if block is use else 1, seq)

    return [(calls.get(block.get('tool_use_id') or '', {}), block) for _, _, block in sorted(events, key=when)
            if block.get('type') == 'tool_result']

def declared() -> dict:
    """The sandbox as rsc/sandbox/sandbox.json declares it."""
    return json.loads(DECLARATION.read_text())


def rules() -> dict[str, dict]:
    """The rules of rsc/naming/sandbox_upload_names.csv, by id."""
    import csv
    with NAMING.open(newline='') as fh:
        return {row['id']: row for row in csv.DictReader(fh)}


def upload_name(name: str) -> str:
    """The name an uploaded file has at the sandbox's uploads directory by rule v1: each space and
    each dot before the last dot an underscore."""
    rule = rules()['v1']
    return re.sub(rule['pattern'], rule['replacement'], name)


def prefixed_names(conversation: dict, name: str) -> set[str]:
    """Each name the conversation's calls give an upload by rule v2: its name after 8 hex digits."""
    rule = rules()['v2']
    pattern = re.compile(rule['pattern'].replace('{name}', re.escape(name)))
    inputs = json.dumps([block.get('input') for message in conversation.get('chat_messages') or []
                         for block in message.get('content') or [] if block.get('type') == 'tool_use'], ensure_ascii=False)
    return {found.expand(rule['replacement'].replace('{name}', name.replace('\\', '\\\\'))) for found in pattern.finditer(inputs)}


def uploads(conversation: dict, held: Path, into: Path) -> None:
    """Stage what the chat's sandbox held at its uploads directory into `into`: each upload held
    under `held`, by each name the sandbox gave it, and each attachment whose text the record
    holds, by its own name. A preview is no file the sandbox held."""
    import shutil
    from library import PREVIEW
    for path in sorted(held.iterdir()) if held.is_dir() else []:
        if path.is_file() and not path.stem.endswith(PREVIEW):
            for name in {upload_name(path.name)} | prefixed_names(conversation, path.name):
                shutil.copyfile(path, into / name)
    for message in conversation.get('chat_messages') or []:
        for attachment in message.get('attachments') or []:
            if attachment.get('file_name') and attachment.get('extracted_content'):
                (into / attachment['file_name']).write_text(attachment['extracted_content'])


@dataclass(frozen=True)
class Window:
    """The interval the record gives one call: from its start_timestamp to its result's time."""
    start: datetime.datetime
    end: datetime.datetime


def moment(stamp: str) -> datetime.datetime:
    """A time as the record or a file writes it, in UTC."""
    return datetime.datetime.fromisoformat(stamp.replace('Z', '+00:00'))


def windows(conversation: dict) -> tuple[Window, ...]:
    """The interval of each call of a conversation whose record holds both its ends."""
    out = []
    for use, block in ordered(conversation):
        ended = block.get('stop_timestamp') or block.get('start_timestamp')
        if use.get('start_timestamp') and ended:
            out.append(Window(moment(use['start_timestamp']), moment(ended)))
    return tuple(out)


def _written_apart(held: bytes, made: bytes, member: str, elements: list[str], calls: tuple[Window, ...]) -> str | None:
    """How a zip member differs beyond the times the call that wrote it could have written: the
    rerun's clock stands at one call's time throughout it, so the time the rerun wrote names the
    call, and the other copy's must lie in that call's interval. None where nothing does."""
    pattern = re.compile(rb'(<(' + '|'.join(map(re.escape, elements)).encode() + rb')(?:\s[^>]*)?>)([^<]*)(?=</)')
    differs = facts.phrase('member {member} differs', member=member)
    if pattern.sub(rb'\1', held) != pattern.sub(rb'\1', made):
        return differs
    for (_, element, theirs), (_, _, ours) in zip(pattern.findall(held), pattern.findall(made)):
        if theirs == ours:
            continue
        try:
            wrote, clock = moment(theirs.decode()), moment(ours.decode())
            of = [call for call in calls if math.ceil(call.start.timestamp()) == clock.timestamp()]
            within = any(call.start <= wrote <= call.end for call in of)
        except (ValueError, TypeError):
            return differs
        if not of:
            return differs
        if not within:
            return facts.phrase('{element} of {member} is {time}, outside its call - {start} to {end}', element=element.decode(), member=member,
                                time=theirs.decode(), start=of[0].start.isoformat(), end=of[-1].end.isoformat())
    return None


def difference(held: bytes, made: bytes, name: str, latitude: dict[str, str] | None = None, calls: tuple[Window, ...] = ()) -> str | None:
    """What differs between two makings of a file, `made` the rerun's, beyond the latitude
    rsc/sandbox/sandbox.json declares for its kind; None where nothing does. A zip member's time is a
    file's modification time, which no sandbox holds fixed: under that latitude two zips are the same
    where their members are, in order, by name, kind, attributes, extra field, comment and content. A
    time a command writes into a member the kind's `written_time` names is the same where it lies in
    the interval of the call that wrote it, of `calls` (issues/1337)."""
    if held == made:
        return None
    latitude = latitude if latitude is not None else declared()['latitude']
    if latitude.get(Path(name).suffix.lower()) != 'zip member time':
        return facts.phrase('other bytes')
    import io
    import zipfile
    written = declared()['written_time'].get(Path(name).suffix.lower(), {})
    try:
        with zipfile.ZipFile(io.BytesIO(held)) as before, zipfile.ZipFile(io.BytesIO(made)) as after:
            members = list(zip(before.infolist(), after.infolist()))
            if len(before.infolist()) != len(after.infolist()) or before.comment != after.comment:
                return facts.phrase('other members')
            for old, new in members:
                fields = ('filename', 'compress_type', 'external_attr', 'extra', 'comment')
                if any(getattr(old, field) != getattr(new, field) for field in fields):
                    return facts.phrase('member {member} differs', member=old.filename)
                was, now = before.read(old), after.read(new)
                if was != now:
                    apart = (_written_apart(was, now, old.filename, written[old.filename], calls) if old.filename in written
                             else facts.phrase('member {member} differs', member=old.filename))
                    if apart is not None:
                        return apart
    except (zipfile.BadZipFile, OSError):
        return facts.phrase('other bytes')
    return None


@dataclass(frozen=True)
class Answer:
    """What a command answered: its exit code (None where it ran out of time) and its output."""
    code: int | None
    out: bytes
    err: bytes


class Sandbox(Protocol):
    def write(self, path: str, data: bytes) -> None: ...
    def read(self, path: str) -> bytes | None: ...
    def copy(self, source: str, target: str) -> None: ...
    def run(self, command: str, epoch: int | None, merged: bool) -> Answer: ...
    def tree(self) -> dict[str, str]: ...


@dataclass(frozen=True)
class Rerun:
    """One file handed over, as the rerun leaves it: its bytes and their evidence, else why the
    rerun does not give them."""
    path: str
    data: bytes | None
    evidence: str | None
    why: str | None


@dataclass
class Tally:
    """What the rerun found of the record's calls."""
    commands: int = 0
    matched: int = 0
    untrusting: int = 0
    edits_otherwise: int = 0
    views_otherwise: int = 0


@dataclass
class State:
    """Each path's standing in the rerun: why its bytes are untrusted, or the evidence for them."""
    untrusted: dict[str, str] = field(default_factory=dict)
    evidence: dict[str, str] = field(default_factory=dict)

    def made(self, path: str, evidence: str) -> None:
        self.untrusted.pop(path, None)
        self.evidence[path] = evidence

    def spoil(self, path: str, why: str) -> None:
        self.untrusted[path] = why
        self.evidence.pop(path, None)

    def follow(self, source: str, target: str) -> None:
        if source in self.untrusted:
            self.spoil(target, self.untrusted[source])
        else:
            self.made(target, self.evidence.get(source, EXACT))


def epoch(use: dict) -> int | None:
    """The call's own time, in whole seconds since 1970 as the sandbox's clock is set, never before the
    call's start; None where the record holds none."""
    stamp = use.get('start_timestamp')
    return math.ceil(moment(stamp).timestamp()) if stamp else None


def recorded(use: dict, block: dict, how: dict) -> Answer | None:
    """The answer the record holds for a command, in the tool's form; None where it holds none
    the rerun can compare."""
    text = said(block)
    if how.get('answer') == 'merged':
        return Answer(None, text.removesuffix(how.get('suffix', '')).encode(), b'')
    try:
        answer = json.loads(text)
    except ValueError:
        return None
    if not isinstance(answer, dict) or 'returncode' not in answer:
        return None
    return Answer(answer.get('returncode'), (answer.get('stdout') or '').encode(), (answer.get('stderr') or '').encode())


def agrees(want: Answer, have: Answer, how: dict) -> bool:
    """Whether the rerun answers as the record does, in the tool's form: a merged answer is the
    output, after the tool's failure line where the command failed, its trailing whitespace
    trimmed as the tool trims it."""
    if how.get('answer') == 'merged':
        failed = how.get('failed', '').format(code=have.code).encode() if have.code else b''
        return want.out.rstrip() == (failed + have.out).rstrip()
    return want == have


def rerun(conversation: dict, sandbox: Sandbox, tools: dict | None = None) -> tuple[dict[str, Rerun], Tally]:
    """Each file the conversation's record hands over, by the file's uuid, as the rerun in
    `sandbox` leaves it, and what it found of the calls."""
    tools = tools if tools is not None else declared()['tool']
    state, tally, out = State(), Tally(), {}
    for use, block in ordered(conversation):
        how: dict = tools.get(use.get('name') or '') or {}
        given, failed = use.get('input') or {}, bool(block.get('is_error'))
        does = how.get('does')
        if does == 'write' and not failed and given.get(how['path']) and isinstance(given.get(how['text']), str):
            path = absolute(given[how['path']])
            sandbox.write(path, given[how['text']].encode())
            state.made(path, EXACT)
        elif does == 'edit' and given.get(how['path']):
            path = absolute(given[how['path']])
            held = sandbox.read(path)
            text = held.decode(errors='surrogateescape') if held is not None else None
            old, new = given.get(how['old'], ''), given.get(how['new'], '')
            every = str(given.get(how.get('every', ''), '')).lower() == 'true'
            found = text.count(old) if text is not None and old else 0
            applies = found == 1 or (every and found >= 1)
            if applies and not failed and text is not None:
                sandbox.write(path, text.replace(old, new).encode(errors='surrogateescape'))
            elif applies == failed:
                tally.edits_otherwise += 1
                state.spoil(path, facts.phrase('an edit the rerun finds its old text {n} times for, which the record answers as {answered}',
                                               n=found, answered=facts.phrase('failed') if failed else facts.phrase('done')))
        elif does == 'view' and not failed and given.get(how['path']):
            path = absolute(given[how['path']])
            held = sandbox.read(path)
            if held is not None:
                lines = held.decode(errors='replace').split('\n')
                for shown in filter(None, (VIEWED.match(line) for line in said(block).splitlines())):
                    n, text = int(shown.group(1)), shown.group(2)
                    if n > len(lines) or lines[n - 1] != text:
                        tally.views_otherwise += 1
                        state.spoil(path, facts.phrase('a view the record holds shows line {n} other than the rerun', n=n))
                        break
        elif does == 'present' and not failed:
            sources = [path for path in given.get(how['paths']) or [] if isinstance(path, str)]
            targets = [path for path, _ in handed(block)]
            if len(sources) == len(targets):
                for source, target in zip(sources, targets):
                    source, target = absolute(source), absolute(target)
                    if source != target:
                        sandbox.copy(source, target)
                        state.follow(source, target)
        elif does == 'run' and isinstance(given.get(how['command']), str):
            want = recorded(use, block, how)
            if want is not None:
                before = sandbox.tree()
                have = sandbox.run(given[how['command']], epoch(use), how.get('answer') == 'merged')
                after = sandbox.tree()
                changed = sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))
                tally.commands += 1
                if agrees(want, have, how):
                    tally.matched += 1
                    for path in changed:
                        if path not in state.untrusted:
                            state.made(path, CONSISTENT)
                elif changed:
                    tally.untrusting += 1
                    for path in changed:
                        state.spoil(path, facts.phrase('a command whose answer differs from the record changed it'))
        for path, uuid in handed(block):
            if uuid:
                path = absolute(path)
                data = sandbox.read(path)
                why = state.untrusted.get(path) if data is not None else facts.phrase('the rerun leaves no file at its path')
                out[uuid] = Rerun(path, data if why is None else None, state.evidence.get(path, EXACT) if why is None else None, why)
    return out, tally
