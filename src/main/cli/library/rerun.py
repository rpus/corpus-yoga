"""
rerun.py - each file Claude handed over in a chat, as its own sandbox calls make it when rerun
(issues/1318): the second rebuild strategy beside rebuild.py's reading.

A chat's calls - rebuild.ordered's order, one sandbox for every branch - are rerun in a fresh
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
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import facts
import rebuild
import tier

DECLARATION = tier.REPO / 'rsc' / 'sandbox' / 'sandbox.json'
NAMING = tier.REPO / 'rsc' / 'naming' / 'sandbox_upload_names.csv'
EXACT, CONSISTENT = 'exact', 'consistent'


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
    said = json.dumps([block.get('input') for message in conversation.get('chat_messages') or []
                       for block in message.get('content') or [] if block.get('type') == 'tool_use'], ensure_ascii=False)
    return {found.expand(rule['replacement'].replace('{name}', name.replace('\\', '\\\\'))) for found in pattern.finditer(said)}


def uploads(conversation: dict, held: Path, into: Path) -> None:
    """Stage what the chat's sandbox held at its uploads directory into `into`: each upload held
    under `held`, by each name the sandbox gave it, and each attachment whose text the record
    holds, by its own name."""
    import shutil
    for path in sorted(held.iterdir()) if held.is_dir() else []:
        if path.is_file():
            for name in {upload_name(path.name)} | prefixed_names(conversation, path.name):
                shutil.copyfile(path, into / name)
    for message in conversation.get('chat_messages') or []:
        for attachment in message.get('attachments') or []:
            if attachment.get('file_name') and attachment.get('extracted_content'):
                (into / attachment['file_name']).write_text(attachment['extracted_content'])


def difference(held: bytes, made: bytes, name: str, latitude: dict[str, str] | None = None) -> str | None:
    """What differs between two makings of a file beyond the latitude rsc/sandbox/sandbox.json
    declares for its kind; None where nothing does. A zip member's time is a file's modification
    time, which no sandbox holds fixed: under that latitude two zips are the same where their
    members are, in order, by name, kind, attributes, extra field, comment and content."""
    if held == made:
        return None
    latitude = latitude if latitude is not None else declared()['latitude']
    if latitude.get(Path(name).suffix.lower()) != 'zip member time':
        return facts.phrase('other bytes')
    import io
    import zipfile
    try:
        with zipfile.ZipFile(io.BytesIO(held)) as before, zipfile.ZipFile(io.BytesIO(made)) as after:
            members = list(zip(before.infolist(), after.infolist()))
            if len(before.infolist()) != len(after.infolist()) or before.comment != after.comment:
                return facts.phrase('other members')
            for old, new in members:
                fields = ('filename', 'compress_type', 'external_attr', 'extra', 'comment')
                if any(getattr(old, field) != getattr(new, field) for field in fields) or before.read(old) != after.read(new):
                    return facts.phrase('member {member} differs', member=old.filename)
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
    """The call's own time, in seconds since 1970, where the record holds it."""
    stamp = use.get('start_timestamp')
    return int(datetime.datetime.fromisoformat(stamp.replace('Z', '+00:00')).timestamp()) if stamp else None


def recorded(use: dict, block: dict, how: dict) -> Answer | None:
    """The answer the record holds for a command, in the tool's form; None where it holds none
    the rerun can compare."""
    said = rebuild.said(block)
    if how.get('answer') == 'merged':
        return Answer(None, said.removesuffix(how.get('suffix', '')).encode(), b'')
    try:
        answer = json.loads(said)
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
    for use, block in rebuild.ordered(conversation):
        how: dict = tools.get(use.get('name') or '') or {}
        given, failed = use.get('input') or {}, bool(block.get('is_error'))
        does = how.get('does')
        if does == 'write' and not failed and given.get(how['path']) and isinstance(given.get(how['text']), str):
            path = rebuild.absolute(given[how['path']])
            sandbox.write(path, given[how['text']].encode())
            state.made(path, EXACT)
        elif does == 'edit' and given.get(how['path']):
            path = rebuild.absolute(given[how['path']])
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
            path = rebuild.absolute(given[how['path']])
            held = sandbox.read(path)
            if held is not None:
                lines = held.decode(errors='replace').split('\n')
                for shown in filter(None, (rebuild.VIEWED.match(line) for line in rebuild.said(block).splitlines())):
                    n, text = int(shown.group(1)), shown.group(2)
                    if n > len(lines) or lines[n - 1] != text:
                        tally.views_otherwise += 1
                        state.spoil(path, facts.phrase('a view the record holds shows line {n} other than the rerun', n=n))
                        break
        elif does == 'present' and not failed:
            sources = [path for path in given.get(how['paths']) or [] if isinstance(path, str)]
            targets = [path for path, _ in rebuild.handed(block)]
            if len(sources) == len(targets):
                for source, target in zip(sources, targets):
                    source, target = rebuild.absolute(source), rebuild.absolute(target)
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
        for path, uuid in rebuild.handed(block):
            if uuid:
                path = rebuild.absolute(path)
                data = sandbox.read(path)
                why = state.untrusted.get(path) if data is not None else facts.phrase('the rerun leaves no file at its path')
                out[uuid] = Rerun(path, data if why is None else None, state.evidence.get(path, EXACT) if why is None else None, why)
    return out, tally
