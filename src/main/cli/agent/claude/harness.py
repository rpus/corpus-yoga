"""
harness.py - the Claude Code adapter (issues/633): the live store is the projects
root, <project>/<session>.jsonl beside <project>/<session-uuid>/ (the eponymous
workspace: subagent transcripts and persisted tool results the log references);
the store keeps the same shape under <machine>/<project>/. The session log is
append-only, so a copy supersedes an existing one iff the existing bytes are a
prefix of it; the workspace moves with log semantics per file (agent.py's header
states the calculus). A project's memory/ is the room's own: no capture reads it
and no copy writes it (issues/1090). copy is this adapter's alone: it writes into
the harness-owned projects root, a session of its own.
"""
import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from facts import act, refuse
from transport import LIVE, STAGED, HELD, Log, Relation, Session, current_key, fact, turns_held_elsewhere, turns, keys_of, may_replace, outcome, place_log, place_tree, relate, strings
import tier  # the repository root, which corpus-yoga hands every run (issues/1173)

REPO = tier.REPO

PROVIDER = 'claude'


def _projects(root: Path) -> list[Path]:
    return sorted(d for d in root.glob('-Users-*') if d.is_dir())


def _title(log: Path) -> str:
    """The session's last ai-title record - the title history rides the log, so
    this reads the same on a live and a transported session."""
    title = '(untitled)'
    for line in log.open(errors='replace'):
        if '"ai-title"' in line:
            try:
                title = json.loads(line).get('aiTitle') or title
            except ValueError:
                continue
    return title


def _sessions(root: Path) -> list[Session]:
    out = []
    for proj in _projects(root):
        for f in sorted(proj.glob('*.jsonl')):
            st = f.stat()
            out.append(Session(PROVIDER, f.stem, proj.name, f, lambda log=f: _title(log), st.st_size, st.st_mtime))
    return out


def live_sessions(mount: Path) -> list[Session]:
    return _sessions(mount)


def held_sessions(machine_dir: Path) -> list[Session]:
    return _sessions(machine_dir)


def written(session: Session) -> Iterator[str]:
    """Every string a tool call of the session carried as its input - the commands it
    ran, the files it wrote - in the record's order (issues/631): the session's own log, then
    its subagents', whose logs lie in its companion directory and whose acts are its."""
    companion = session.path.with_suffix('')
    for log in [session.path] + (sorted(companion.rglob('*.jsonl')) if companion.is_dir() else []):
        with log.open() as f:
            for line in f:
                if '"tool_use"' not in line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                content = (record.get('message') or {}).get('content')
                for block in content if isinstance(content, list) else []:
                    if isinstance(block, dict) and block.get('type') == 'tool_use':
                        yield from strings(block.get('input'))


def capture(mount: Path, outbox: Path, held: Path, uuid8: str | None) -> Log:
    if uuid8 is None:
        return capture_all(mount, outbox, held)
    session = pick_session(mount, uuid8)
    return capture_move(session.parent, outbox, held, session)


def model_rows(mount: Path) -> list[tuple[str, str, str, int]]:
    """message.model over every "type":"assistant" record, per project and
    session (subagent transcripts bucketed as 'subagents'): the model is a
    per-record fact, so a mid-session switch shows as a mixed session;
    '<synthetic>' rows are harness-authored records (no model spoke)."""
    rows = []
    for proj in sorted(p for p in mount.iterdir() if p.is_dir()):
        buckets: dict[str, Counter] = {}
        for f in sorted(proj.rglob('*.jsonl')):
            bucket = f.stem[:8] if f.parent == proj else 'subagents'
            for line in f.open(errors='replace'):
                if '"assistant"' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get('type') != 'assistant':
                    continue
                model = (rec.get('message') or {}).get('model') or 'null'
                buckets.setdefault(bucket, Counter())[model] += 1
        for bucket in sorted(buckets):
            for model, n in buckets[bucket].most_common():
                rows.append((proj.name, bucket, model, n))
    return rows


def pick_session(root: Path, uuid8: str) -> Path:
    """The session to move, by IDENTITY: the --id uuid prefix must match
    exactly one .jsonl across the root's projects (root is a projects root or
    a machine's store dir — both nest <project>/<session>.jsonl). No recency
    guessing, no automatic choice, ever — capture moves an agent, and which
    agent is never the tool's call."""
    matches = [s for p in sorted(d for d in root.glob('-Users-*') if d.is_dir())
               for s in sorted(p.glob('*.jsonl')) if s.stem.startswith(uuid8)]
    if not matches:
        refuse(act('agent', 'copy'), f'no session matching {uuid8!r} in {root}')
    if len(matches) > 1:
        refuse(act('agent', 'copy'), f'{uuid8!r} is ambiguous here - it matches '
               + ', '.join(f'{s.parent.name}/{s.stem}' for s in matches))
    return matches[0]


def place_session(src: Path, dest: Path, apply: bool) -> tuple[Relation, str]:
    return place_log(src.read_bytes(), dest, apply)


def _capture_session(src_proj: Path, dest_proj: Path, held_projs: list[Path], session: Path, log: Log) -> None:
    """Mirror one session (log + workspace) into its project dir in the stage, said into
    the log under its outcome by its address, <project>/<session> (issues/857). Where the stage
    holds no copy, the held one under the first of held_projs - the project's own name, then
    the names a rename left (issues/1058) - is the baseline (issues/850), and a session another
    room's store dir holds with every turn of it is that room's, kept (issues/1071, issues/1373): a log the store
    holds identical or ahead is not staged and its workspace is not read, one that
    diverges from the held copy is a CONFLICT, as the promote would say, and one that
    extends it is written to the stage."""
    data = session.read_bytes()
    staged_log = dest_proj / session.name
    held_log = next((held / session.name for held in held_projs if (held / session.name).exists()), held_projs[0] / session.name)
    against_store = not staged_log.exists() and held_log.exists()
    existing = held_log.read_bytes() if against_store else staged_log.read_bytes() if staged_log.exists() else None
    relation = relate(data, existing)
    peer = turns_held_elsewhere(held_projs[0].parent, session.name, data) if relation not in (Relation.IDENTICAL, Relation.AHEAD) else None
    if peer is not None:
        log.say('kept', f'{src_proj.name}/{session.name}',
                {f"{HELD} holds it as {peer[0]}'s": f'{len(data)} bytes here, {peer[1].stat().st_size} there'}, 'session')
        return
    if may_replace(relation):
        staged_log.parent.mkdir(parents=True, exist_ok=True)
        staged_log.write_bytes(data)
    which = outcome(relation)
    log.say(which, f'{src_proj.name}/{session.name}', fact(relation, data, existing, LIVE, HELD if against_store else STAGED), 'session')
    if against_store and which != 'wrote':
        return
    placed = place_tree(src_proj / session.stem, dest_proj / session.stem, True, LIVE, STAGED)
    if placed is not None:
        log.say(placed[0], f'{src_proj.name}/{session.stem}/', placed[1])


def capture_move(src_proj: Path, outbox: Path, held: Path, session: Path) -> Log:
    """Mirror ONE named session into the stage: <outbox>/<project>/."""
    log = Log(STAGED)
    _capture_session(src_proj, outbox / src_proj.name, [held / k for k in keys_of(src_proj.name)], session, log)
    return log


def capture_all(src_root: Path, outbox: Path, held: Path) -> Log:
    """git push --all, whole stable: mirror EVERY project's sessions into
    <outbox>/<project>/. The projects root is
    harness-owned and expires at Anthropic's pleasure; the store is the
    durable home, so the sweep covers every project, not just this repo's -
    and it is MONOTONE: a project absent from the projects root is left in
    the store untouched (outliving the harness is the point). Safe by the
    prefix lattice per session: silence, fast-forward, ahead-no-op, or a
    per-session CONFLICT - idempotent throughout."""
    log = Log(STAGED)
    for proj in _projects(src_root):
        for s in sorted(proj.glob('*.jsonl')):
            _capture_session(proj, outbox / proj.name, [held / k for k in keys_of(proj.name)], s, log)
    return log


COPIED_FROM = 'copied-from.json'   # in a copy's workspace: the session it was copied from, and how much of it


def copy(session: Path, room: str, dest_root: Path, new: str) -> Path:
    """One session another room holds, placed in the projects root as a session of this room's own
    (issues/1373): under the id `new`, each record's sessionId that id, its workspace beside it, and
    COPIED_FROM there - the room and session it was copied from, and the length, digest and records
    of what was copied, so that the source's own bytes are read back by the one substitution. A
    last line still being written is left out. The source is read and never written, and a session
    standing at `new` is refused. A project the room holds under a key a former path of the checkout
    gave is written under the current key (issues/1058)."""
    import hashlib
    import re
    old = session.stem
    whole = session.read_bytes()
    data = whole[:whole.rfind(b'\n') + 1]
    dest = dest_root / current_key(session.parent.name)
    log, workspace = dest / f'{new}.jsonl', dest / new
    if log.exists() or workspace.exists():
        raise FileExistsError(log)
    own = re.compile(rb'("sessionId"\s*:\s*")' + re.escape(old.encode()) + b'"')

    def renamed(held: bytes) -> bytes:
        return own.sub(lambda found: found.group(1) + new.encode() + b'"', held)
    workspace.mkdir(parents=True)
    source = session.with_suffix('')
    for path in sorted(source.rglob('*')) if source.is_dir() else []:
        if path.is_file() and path.name not in ('.DS_Store', COPIED_FROM):
            target = workspace / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(renamed(path.read_bytes()) if path.suffix == '.jsonl' else path.read_bytes())
    (workspace / COPIED_FROM).write_text(json.dumps({
        'room': room, 'session': old, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
        'records': sum(1 for line in data.splitlines() if line.strip())}, indent=1) + '\n')
    log.write_bytes(renamed(data))      # last: a copy that stops earlier leaves no session to continue
    return log


@dataclass
class Spent:
    """A held copy of a session that says nothing another room's copy does not."""
    path: Path            # the session's log; its workspace stands beside it
    keeper: Path          # the other room's copy, which holds every turn of it and more
    size: int
    digest: str


def spent(store: Path) -> list[Spent]:
    """Each session a room's store dir holds whose every turn another room's copy of it holds, that
    copy holding more, and whose workspace files that copy's workspace holds, identical or longer
    (issues/1373). Two copies of the same turns are neither spent, nor are two that part, nor two one
    room holds under two of its projects: its next capture would write the removed one again."""
    import hashlib
    by_name: dict[str, list[Path]] = {}
    for log in sorted(store.glob('*/-Users-*/*.jsonl')):
        by_name.setdefault(log.name, []).append(log)
    out = []
    for copies in (copies for copies in by_name.values() if len(copies) > 1):
        data = {log: log.read_bytes() for log in copies}
        spoken = {log: turns(held) for log, held in data.items()}
        for log in copies:
            keeper = max((other for other in copies if other.parents[1] != log.parents[1] and spoken[log] < spoken[other] and _workspace_held(log, other)), key=lambda other: len(spoken[other]), default=None)
            if keeper is not None:
                out.append(Spent(log, keeper, len(data[log]), hashlib.sha256(data[log]).hexdigest()))
    return out


def _workspace_held(log: Path, other: Path) -> bool:
    """Whether every file of a session's workspace stands in another copy's, identical or longer."""
    own, theirs = log.with_suffix(''), other.with_suffix('')
    return all((theirs / path.relative_to(own)).is_file()
               and relate(path.read_bytes(), (theirs / path.relative_to(own)).read_bytes()) in (Relation.IDENTICAL, Relation.AHEAD)
               for path in (sorted(own.rglob('*')) if own.is_dir() else []) if path.is_file() and path.name != '.DS_Store')
