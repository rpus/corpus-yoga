"""
rerun.py - each file Claude handed over in a chat, as its own sandbox calls make it when rerun
(issues/1318, issues/1335).

A chat's calls - in the order they were made, one sandbox for every branch - are rerun in a fresh
sandbox per chat, its uploads in place: a write writes its text, an edit applies where its old text
is found once, a present copies each file to the path its result hands it over at, and a command
runs at its call's own time, SOURCE_DATE_EPOCH set to it, and what a call makes or changes has that
time after it. The record is the oracle, call by call: a
command whose answer differs from the record's untrusts each file it wrote, its bytes changed or
not; a file any other command leaves with an untrusted file's bytes is untrusted as its copy; what a
command the record says failed changed here is put back where a later answer says so (undone); an edit whose outcome
differs from the record's untrusts its file, and a view showing a line the file does not hold
untrusts the file; a later write of the whole text trusts it again. A file handed over is taken as
the rerun leaves it, with its evidence: exact where every byte came from the record's own text,
consistent where a command whose answer matched the record's made it, suggested where a copy the person saved stands in
for bytes the rerun could not make, consistent with every answer that bears on it (vetted). A command no record answers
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
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Protocol

import facts
import tier

DECLARATION = tier.REPO / 'rsc' / 'sandbox' / 'sandbox.json'
NAMING = tier.REPO / 'rsc' / 'naming' / 'sandbox_upload_names.csv'
EXACT, CONSISTENT, SUGGESTED = 'exact', 'consistent', 'suggested'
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


def _paged_apart(held: bytes, made: bytes, calls: tuple[Window, ...]) -> str | None:
    """How two PDFs differ beyond their identifier and the times the call that made them could have
    written, a PDF's time a whole second cut short. None where nothing does."""
    identifier = re.compile(rb'/ID \[<[0-9A-Fa-f]+> <[0-9A-Fa-f]+>\]')
    dated = re.compile(rb'(/(CreationDate|ModDate) \(D:)(\d{14})(?=Z\))')
    if dated.sub(rb'\1', identifier.sub(b'', held)) != dated.sub(rb'\1', identifier.sub(b'', made)):
        return facts.phrase('other bytes')
    for (_, element, theirs), (_, _, ours) in zip(dated.findall(held), dated.findall(made)):
        if theirs == ours:
            continue
        try:
            wrote, clock = (datetime.datetime.strptime(at.decode(), '%Y%m%d%H%M%S').replace(tzinfo=datetime.timezone.utc) for at in (theirs, ours))
        except ValueError:
            return facts.phrase('other bytes')
        of = [call for call in calls if math.ceil(call.start.timestamp()) == clock.timestamp()]
        if not of:
            return facts.phrase('other bytes')
        if not any(call.start.replace(microsecond=0) <= wrote <= call.end for call in of):
            return facts.phrase('{element} of {member} is {time}, outside its call - {start} to {end}', element=element.decode(), member='the PDF',
                                time=theirs.decode(), start=of[0].start.isoformat(), end=of[-1].end.isoformat())
    return None


def difference(held: bytes, made: bytes, name: str, latitude: dict[str, str] | None = None, calls: tuple[Window, ...] = ()) -> str | None:
    """What differs between two makings of a file, `made` the rerun's, beyond the latitude
    rsc/sandbox/sandbox.json declares for its kind; None where nothing does. A zip member's time is a
    file's modification time, which no sandbox holds fixed: under that latitude two zips are the same
    where their members are, in order, by name, kind, attributes, extra field, comment and content. A
    time a command writes into a member the kind's `written_time` names is the same where it lies in
    the interval of the call that wrote it, of `calls` (issues/1337), and so are a PDF's two dates,
    its identifier, made from them, left out."""
    if held == made:
        return None
    latitude = latitude if latitude is not None else declared()['latitude']
    kind = latitude.get(Path(name).suffix.lower())
    if kind == 'date and identifier':
        return _paged_apart(held, made, calls)
    if kind != 'zip member time':
        return facts.phrase('other bytes')
    import io
    import zipfile
    written = declared()['written_time'].get(Path(name).suffix.lower(), {})
    try:
        with zipfile.ZipFile(io.BytesIO(held)) as before, zipfile.ZipFile(io.BytesIO(made)) as after:
            theirs, ours = before.infolist(), after.infolist()
            names = [member.filename for member in theirs], [member.filename for member in ours]
            if sorted(names[0]) != sorted(names[1]) or before.comment != after.comment:
                return facts.phrase('other members')
            moved = names[0] != names[1]
            members = list(zip(*(sorted(side, key=lambda member: member.filename) if moved else side for side in (theirs, ours))))
            for old, new in members:
                fields = ('compress_type', 'external_attr', 'extra', 'comment')
                if any(getattr(old, field) != getattr(new, field) for field in fields):
                    return facts.phrase('member {member} differs', member=old.filename)
                was, now = before.read(old), after.read(new)
                if was != now:
                    apart = (_written_apart(was, now, old.filename, written[old.filename], calls) if old.filename in written
                             else facts.phrase('member {member} differs', member=old.filename))
                    if apart is not None:
                        return apart
            if moved:
                return facts.phrase('the same members in another order')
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
    def dated(self, epoch: int | None) -> None: ...
    def tree(self) -> dict[str, str]: ...
    def written(self) -> dict[str, str]: ...


@dataclass(frozen=True)
class Rerun:
    """One file handed over, as the rerun leaves it: its bytes and their evidence, else why the
    rerun does not give them."""
    path: str
    data: bytes | None
    evidence: str | None
    why: str | None
    rests: tuple[int, ...] = ()   # the calls put back that its bytes rest on, by their place in the order
    against: int | None = None   # where `why` is given, the call that says so, by its place in the order


@dataclass(frozen=True)
class Undone:
    """One call the record says failed that had further effects here, which were put back, and the later
    answer that says so: the record's with them put back, and another with them left in."""
    at: str
    command: str
    want: str
    have: str
    paths: tuple[str, ...]
    settled: str
    answer: str
    otherwise: str


@dataclass
class Call:
    """One call as rerun, against the record: when it was made, by its result's place in the order of
    calls; the files it writes, by the record or as the rerun finds; the file each of them is a copy
    of; each file it hands over, by uuid; and what the record answers beside what the rerun does,
    where the two can be compared."""
    at: str
    id: str = ''
    writes: set[str] = field(default_factory=set)
    command: str = ''
    whole: str | None = None   # the file it writes the whole text of
    further: set[str] = field(default_factory=set)   # the files that stood before it that it changed here, where the record says it failed
    copied: dict[str, str] = field(default_factory=dict)
    hands: dict[str, str] = field(default_factory=dict)
    want: str | None = None
    have: str | None = None
    agrees: bool = True
    ran: bool = True   # whether it did what it was asked in the chat and here
    about: dict[str, bool] = field(default_factory=dict)   # each file it names that stood before it, with whether the rerun trusted it then


def names(command: str, path: str) -> bool:
    """Whether a command's text names a file: by its whole path, or by an ending of it, which a
    command run from another folder writes."""
    for found in re.finditer(r'[\w./~-]*' + re.escape(posixpath.basename(path)) + r'(?![\w-]|\.\w)', command):
        word = found.group().replace('~', HOME, 1) if found.group().startswith('~/') else found.group()
        if word == path or not word.startswith('/') and path.endswith('/' + word.removeprefix('./')):
            return True
    return False


@dataclass
class Tally:
    """What the rerun found of the record's calls."""
    calls: list[Call] = field(default_factory=list)
    commands: int = 0
    matched: int = 0
    untrusting: int = 0
    edits_otherwise: int = 0
    views_otherwise: int = 0


@dataclass
class State:
    """Each path's standing in the rerun: why its bytes are untrusted, or the evidence for them."""
    untrusted: dict[str, str] = field(default_factory=dict)
    against: dict[str, int] = field(default_factory=dict)   # the call that untrusted each, by its place in the order
    evidence: dict[str, str] = field(default_factory=dict)
    rests: dict[str, set[int]] = field(default_factory=dict)

    def made(self, path: str, evidence: str) -> None:
        self.untrusted.pop(path, None)
        self.evidence[path] = evidence

    def spoil(self, path: str, why: str, against: int) -> None:
        self.untrusted[path] = why
        self.against[path] = against
        self.evidence.pop(path, None)

    def follow(self, source: str, target: str) -> None:
        self.rests[target] = set(self.rests.get(source, ()))
        if source in self.untrusted:
            self.spoil(target, self.untrusted[source], self.against[source])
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


def fails(answer: Answer, how: dict) -> bool:
    """Whether a recorded answer, in the tool's form, says its command failed."""
    if how.get('answer') == 'merged':
        opening, _, closing = how.get('failed', '').partition('{code}')
        return bool(opening) and re.match(re.escape(opening) + r'[1-9]\d*' + re.escape(closing.rstrip()), answer.out.decode(errors='replace')) is not None
    return bool(answer.code)


def rerun(conversation: dict, sandbox: Sandbox, tools: dict | None = None, plants: dict[int, dict[str, bytes]] | None = None,
          undo: dict[int, set[str]] | None = None) -> tuple[dict[str, Rerun], Tally]:
    """Each file the conversation's record hands over, by the file's uuid, as the rerun in
    `sandbox` leaves it, and what it found of the calls; `plants` is the bytes to put at each path
    before a call, and `undo` the files to put back after one as they stood before it, by the call's
    place in the order."""
    tools = tools if tools is not None else declared()['tool']
    state, tally, out = State(), Tally(), {}
    for place, (use, block) in enumerate(ordered(conversation)):
        how: dict = tools.get(use.get('name') or '') or {}
        call = Call(use.get('start_timestamp') or '', use.get('id') or '')
        tally.calls.append(call)
        for path, data in (plants or {}).get(place, {}).items():
            sandbox.write(path, data)
            state.made(path, SUGGESTED)
            state.rests.pop(path, None)
        given, failed = use.get('input') or {}, bool(block.get('is_error'))
        does = how.get('does')
        if does == 'write' and not failed and given.get(how['path']) and isinstance(given.get(how['text']), str):
            path = absolute(given[how['path']])
            sandbox.write(path, given[how['text']].encode())
            state.made(path, EXACT)
            state.rests.pop(path, None)
            call.writes.add(path)
            call.whole = path
        elif does == 'edit' and given.get(how['path']):
            path = absolute(given[how['path']])
            held = sandbox.read(path)
            text = held.decode(errors='surrogateescape') if held is not None else None
            old, new = given.get(how['old'], ''), given.get(how['new'], '')
            every = str(given.get(how.get('every', ''), '')).lower() == 'true'
            found = text.count(old) if text is not None and old else 0
            applies = found == 1 or (every and found >= 1)
            call.want, call.agrees = facts.phrase('the edit failed') if failed else facts.phrase('the edit was made'), applies != failed
            call.have = facts.phrase('its old text stands {n} time(s) in {path}', n=found, path=path)
            if not failed:
                call.writes.add(path)
            if applies and not failed and text is not None:
                sandbox.write(path, text.replace(old, new).encode(errors='surrogateescape'))
            elif applies == failed:
                tally.edits_otherwise += 1
                state.spoil(path, facts.phrase('an edit the rerun finds its old text {n} times for, which the record answers as {answered}',
                                               n=found, answered=facts.phrase('failed') if failed else facts.phrase('done')), place)
        elif does == 'view' and not failed and given.get(how['path']):
            path = absolute(given[how['path']])
            held = sandbox.read(path)
            if held is not None:
                call.about[path] = path not in state.untrusted
                lines = held.decode(errors='replace').split('\n')
                for shown in filter(None, (VIEWED.match(line) for line in said(block).splitlines())):
                    n, text = int(shown.group(1)), shown.group(2)
                    if n > len(lines) or lines[n - 1] != text:
                        call.want, call.have, call.agrees = f'{n}\t{text}', f'{n}\t{lines[n - 1]}' if n <= len(lines) else '', False
                        tally.views_otherwise += 1
                        state.spoil(path, facts.phrase('a view the record holds shows line {n} other than the rerun', n=n), place)
                        break
        elif does == 'present' and not failed:
            sources = [path for path in given.get(how['paths']) or [] if isinstance(path, str)]
            targets = [path for path, _ in handed(block)]
            if len(sources) == len(targets):
                for source, target in zip(sources, targets):
                    source, target = absolute(source), absolute(target)
                    if source != target:
                        call.writes.add(target)
                        call.copied[target] = source
                        sandbox.copy(source, target)
                        state.follow(source, target)
        elif does == 'run' and isinstance(given.get(how['command']), str):
            want = recorded(use, block, how)
            if want is not None:
                call.command = given[how['command']]
                before, stood = sandbox.tree(), sandbox.written()
                kept = {path: sandbox.read(path) for path in (undo or {}).get(place, ())}
                have = sandbox.run(given[how['command']], epoch(use), how.get('answer') == 'merged')
                for path, data in kept.items():
                    if data is not None:
                        sandbox.write(path, data)
                        state.rests.setdefault(path, set()).add(place)
                after, stands = sandbox.tree(), sandbox.written()
                changed = sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))
                # a copy that leaves a file the bytes it had is a write no comparison of bytes shows
                again = sorted(path for path in after if after[path] == before.get(path) and stood.get(path) != stands.get(path) and path not in kept)
                tally.commands += 1
                sources = {path: same for path in changed + again if path in after
                           for same in [sorted(other for other, digest in before.items() if other != path and digest == after[path])] if same}
                call.writes.update(changed, (path for path in again if path in sources))
                call.copied.update({path: same[0] for path, same in sources.items()})
                call.want, call.have = ((want.out + want.err).decode(errors='replace'), (have.out + have.err).decode(errors='replace'))
                call.agrees = agrees(want, have, how)
                call.ran = have.code == 0 and not fails(want, how)
                call.about = {path: path not in state.untrusted for path in before if names(call.command, path)}
                if fails(want, how) and have.code == 0:
                    call.further = {path for path in changed if path in before and path in after}
                for path, same in sources.items():
                    state.rests[path] = {rested for other in same for rested in state.rests.get(other, ())}
                if call.agrees:
                    tally.matched += 1
                    for path in changed + again:
                        same = sources.get(path, [])
                        # a file the command changed and then copied held these bytes at no time before it
                        alike = same or [other for other in changed if other != path and other in after and after[other] == after.get(path)]
                        doubted = next((other for other in alike if other in state.untrusted), None)
                        if doubted is not None:
                            state.spoil(path, state.untrusted[doubted], state.against[doubted])
                        elif path in changed and (same or path not in state.untrusted):
                            state.made(path, CONSISTENT)
                elif changed or again:
                    tally.untrusting += 1
                    for path in changed + again:
                        state.spoil(path, facts.phrase('a command whose answer differs from the record changed it'), place)
        if call.writes or call.command or place in (plants or {}):
            sandbox.dated(epoch(use))
        for path, uuid in handed(block):
            if uuid:
                path = absolute(path)
                call.hands[uuid] = path
                data = sandbox.read(path)
                why = state.untrusted.get(path) if data is not None else facts.phrase('the rerun leaves no file at its path')
                out[uuid] = Rerun(path, data if why is None else None, state.evidence.get(path, EXACT) if why is None else None, why,
                                  tuple(sorted(state.rests.get(path, ()))), state.against.get(path) if why is not None and data is not None else None)
    return out, tally


def undone(run: Callable[[dict[int, set[str]]], tuple[dict[str, Rerun], list[Call]]]) -> tuple[
        dict[str, Rerun], list[Call], dict[int, set[str]], dict[int, Undone]]:
    """The rerun with what a call the record says failed changed here put back, for each such call that a
    later answer settles: the first whose answer turns on it is the record's with the files put back
    and not with them as the call left them. Where none does they stay as it left them, untrusted. `run`
    reruns the chat with the files it is given put back. With the calls as rerun, the files put back
    by call, and each such call with the answer that settles it."""
    putting: dict[int, set[str]] = {}
    given, calls = run(putting)
    found: dict[int, Undone] = {}
    last = lambda answer: next((line.strip() for line in reversed((answer or '').splitlines()) if line.strip()), '')   # noqa: E731
    for place in range(len(calls)):
        call = calls[place]
        if not call.further:
            continue
        trying = {**putting, place: call.further}
        left, after = run(trying)
        turns = next((n for n in range(place + 1, len(calls)) if _bearing(calls[n], after[n])), None)
        if turns is None or not after[turns].agrees or calls[turns].agrees:
            continue
        found[place] = Undone(call.at, call.command.strip().split('\n')[0], last(call.want), last(call.have), tuple(sorted(call.further)),
                              after[turns].at, line_apart(after[turns].have, calls[turns].have), line_apart(calls[turns].have, after[turns].have))
        putting, given, calls = trying, left, after
    return given, calls, putting, found


def replayed(conversation: dict, sandbox: Callable[[], AbstractContextManager[Sandbox]], tools: dict | None = None) -> tuple[dict[str, Rerun], dict[int, Undone], list[Call]]:
    """Each file the conversation's record hands over as its rerun leaves it, each call undone in it,
    by its place in the order, and the calls as rerun."""
    def run(undo: dict[int, set[str]]) -> tuple[dict[str, Rerun], list[Call]]:
        with sandbox() as box:
            given, tally = rerun(conversation, box, tools, undo=undo)
        return given, tally.calls
    given, calls, _, found = undone(run)
    return given, found, calls


@dataclass(frozen=True)
class Suggestion:
    """A copy of a file the person saved, by the name of the revision they suggest it is, that
    revision's uuid, and its bytes."""
    own: str
    uuid: str
    data: bytes


@dataclass(frozen=True)
class Verdict:
    """Whether a suggestion is consistent with every answer the record holds that bears on it, and what
    says so: an answer it agrees with, else the first it differs from. `defect` where the rerun's own
    candidate is accepted too and the two differ, which the acceptance cannot tell apart. `later` is
    the first answer after the file is next changed that does not fit an accepted one: the copy is wrong
    or the record lacks a change between the two, which it cannot tell apart, so it rejects nothing."""
    accepted: bool
    why: str
    defect: bool = False
    later: str | None = None


def line_apart(said_by: str | None, other: str | None) -> str:
    """The first line one answer holds that the other does not."""
    lines = set((other or '').splitlines())
    return next((line.strip() for line in (said_by or '').splitlines() if line not in lines), (said_by or '').strip().split('\n')[0])


def _origin(calls: list[Call], path: str, place: int) -> tuple[str, int, int]:
    """Where a file handed over at a call got its bytes: the path they were copied from, however many
    copies back, the call before which that path held them, and the last call before that to write it,
    -1 where none does."""
    path = calls[place].copied.get(path, path)
    while True:
        wrote = max((n for n in range(place) if path in calls[n].writes), default=-1)
        if wrote < 0 or path not in calls[wrote].copied:
            return path, place, wrote
        path, place = calls[wrote].copied[path], wrote


def _bearing(before: Call, planted: Call) -> bool:
    """Whether a call's answer depends on what was planted: the rerun answers otherwise with it."""
    return before.have != planted.have or before.agrees != planted.agrees


def _misfit(before: list[Call], planted: list[Call], path: str, at: int) -> str | None:
    """The first call from `at`, until one writes the whole file, that changes the planted file or turns
    on it and is not answered as the record has it; None where each is."""
    for n in range(at, len(planted)):
        if planted[n].whole == path:
            return None
        if not planted[n].agrees and (path in planted[n].writes or _bearing(before[n], planted[n])):
            return facts.phrase('a later answer does not fit it - the call at {at} answers "{have}", where the record answers "{want}"; either this copy is wrong or the record lacks a change made between them',
                                at=planted[n].at, have=line_apart(planted[n].have, planted[n].want), want=line_apart(planted[n].want, planted[n].have))
    return None


def vetted(conversation: dict, suggested: list[Suggestion], sandbox: Callable[[], AbstractContextManager[Sandbox]],
           tools: dict | None = None) -> tuple[dict[str, Rerun], dict[str, Verdict], dict[int, Undone], list[Call]]:
    """Each file handed over, as rerun gives it with each accepted suggestion in place, where the rerun
    refuses the file or an answer refuses the rerun's own; and the verdict on each suggestion by its
    name (issues/1334); and each call undone and the calls as rerun, as replayed gives them. A suggestion is planted where
    the revision's bytes last came to stand: before the first call since the file was last written
    whose answer the rerun does not give as the record does and does give once it is planted, else
    straight after that writing. It is accepted where no call from there until the file is next written
    answers otherwise than the record because of it. That is consistency with the record: it never
    shows the bytes are the ones Claude handed over."""
    def run(plants: dict[int, dict[str, bytes]], undo: dict[int, set[str]]) -> tuple[dict[str, Rerun], list[Call]]:
        with sandbox() as box:
            given, tally = rerun(conversation, box, tools, plants, undo)
        return given, tally.calls
    alone, calls, putting_back, found = undone(lambda undo: run({}, undo))
    given, plants, verdicts = alone, dict[int, dict[str, bytes]](), dict[str, Verdict]()
    spans = windows(conversation)
    handed_at = {uuid: place for place, call in enumerate(calls) for uuid in call.hands}

    def tried(suggestion: Suggestion) -> tuple[Verdict, tuple[dict[int, dict[str, bytes]], dict[str, Rerun], list[Call]] | None]:
        place = handed_at.get(suggestion.uuid)
        if place is None:
            return Verdict(False, facts.phrase('no call the record holds hands that revision over')), None
        own = given.get(suggestion.uuid)
        apart = difference(suggestion.data, own.data, suggestion.own, calls=spans) if own is not None and own.data is not None else None
        if own is not None and own.data is not None:
            if apart is None:
                return Verdict(True, facts.phrase('the rerun gives the same file, up to the declared latitude')), None
            if own.data != alone[suggestion.uuid].data:   # made from a suggestion already accepted
                return Verdict(False, facts.phrase("the record's calls make it otherwise - {difference}", difference=apart)), None
        path, before, wrote = _origin(calls, calls[place].hands[suggestion.uuid], place)
        until = next((n for n in range(place + 1, len(calls)) if path in calls[n].writes), len(calls) - 1)
        refused: Verdict | None = None
        for at, turns in [*((n, True) for n in range(wrote + 1, before) if not calls[n].agrees), (wrote + 1, False)]:
            putting = {**plants, at: {**plants.get(at, {}), path: suggestion.data}}
            left, planted = run(putting, putting_back)
            bears = [n for n in range(at, until + 1) if _bearing(calls[n], planted[n])]
            if turns and at not in bears:
                continue   # that answer does not turn on this file
            against = next((n for n in bears if not planted[n].agrees), None)
            if against is not None:
                refusal = Verdict(False, facts.phrase('the call at {at} answers "{have}", where the record answers "{want}"', at=planted[against].at,
                                                   have=line_apart(planted[against].have, planted[against].want),
                                                   want=line_apart(planted[against].want, planted[against].have)))
                if turns and against == at:
                    refused = refused or refusal   # it may have come to stand at a later call
                    continue
                return refused or refusal, None
            stands = left.get(suggestion.uuid)
            if stands is None or stands.data != suggestion.data:
                return Verdict(False, facts.phrase('the calls after it leave other bytes where it is handed over')), None
            agreed = bears[0] if bears else None
            why = (facts.phrase('the call at {at} answers "{want}", as the record does', at=planted[agreed].at,
                                want=line_apart(planted[agreed].want, calls[agreed].have))
                   if agreed is not None else facts.phrase('no answer the record holds turns on it'))
            settles = agreed is not None and not calls[agreed].agrees
            if apart is not None and not settles:
                if own is not None and own.evidence == EXACT:
                    return Verdict(False, facts.phrase("the record's calls make it otherwise - {difference}", difference=apart)), None
                return Verdict(True, facts.phrase("{why}; the rerun's own file is accepted too and differs - {difference}", why=why, difference=apart), True,
                               _misfit(calls, planted, path, at)), None
            return Verdict(True, why, later=_misfit(calls, planted, path, at)), (putting, left, planted)
        return refused or Verdict(False, facts.phrase('no call the record holds hands that revision over')), None

    # one handed over with the file it is made from is judged after it, by when each was last written
    last = {uuid: _origin(calls, calls[place].hands[uuid], place)[2] for uuid, place in handed_at.items()}
    for suggestion in sorted(suggested, key=lambda each: (handed_at.get(each.uuid, -1), last.get(each.uuid, -1), each.own)):
        verdicts[suggestion.own], stood = tried(suggestion)
        if stood is not None:
            plants, given, calls = stood
    return {uuid: replace(made, evidence=SUGGESTED) if made.data is not None and made.data != alone[uuid].data else made
            for uuid, made in given.items()}, verdicts, found, calls
