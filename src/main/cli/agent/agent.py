"""
agent.py — CAPTURE agents into the store; COPY them from peer machines;
MOUNT the live stores - for every declared provider with a harness adapter (issues/633).

The calculus (rsc/CALCULUS.md): what the corpus holds of an agent is its
sessions; the underlying operation is TRANSPORT — identity-preserving cp,
with the session's class semantics enforced — and capture is that operation
pointed homeward: live projects root → the store. A session is append-only, so a copy supersedes an
existing one iff the existing bytes are a PREFIX of it; anything else is a
loud CONFLICT. A project's memory/ is the room's own: an agent writes it through
tool calls its sessions record, no capture reads it and no copy writes it
(issues/1090). Re-running either direction on an unchanged pair is silence (L1).

Providers and harnesses: a provider's harness (Claude Code for claude,
Antigravity for gemini) keeps a live session store of its own shape, mounted at
ext/mnt/<provider>/code/machine-transport/<machine> per the registry
(rsc/provider/providers.csv, issues/636, issues/853), the address its units have under
stage/data/input and data/input -
HARNESS-OWNED state the provider expires at will. Each shape is one adapter,
src/main/cli/agent/<provider>/harness.py, keeping the contract transport.py
states (issues/633); this driver knows no shape. Transported agents live in the
store, data/input/<provider>/code/machine-transport - a directory inside
data/input, the iCloud tree each room links as data/ by hand, which capture
creates on its first run - keyed <machine>/<project>/..., the project
being Claude Code's encoding of the workspace path in every provider's store.
For claude that is <project>/<session>.jsonl + <project>/<session-uuid>/ (the
eponymous workspace: subagent transcripts and persisted tool-results the log
REFERENCES, moved with log semantics per file); for gemini
<project>/<uuid>/ with the transcripts, the steps, a snapshot of the step
database and the summaries row (the gemini adapter's header states it).
Provenance is spatial and sender-declared: capture takes no destination - it
mirrors every session of every served provider into that provider's store
under <own machine>/, the machine read from the rooted machine-name.txt
binding, which rsc/machine/machines.csv must declare - and copy --from
names the peer machine whose session to continue here. The doctrine: capture is the one
READER of a live store - sweep early, sweep often; copy is the one WRITER
of it, only ever by a user's explicit verb, never a pipeline's, and serves
claude alone: writing into Antigravity's databases is no transport this verb
vouches for. The pipelines source from the store, which the repo owns and the
medium carries.

A provider's store is a git ORIGIN in all but name, and exactly so for append-only
artifacts: a session log contains every prior state of itself as a byte
prefix, so the latest copy IS the whole history and place_log's prefix check
is a fast-forward gate — no commit chain needed, a dumb file store suffices.
Each machine's dir is a single-writer branch (a machine pushes only its own ref);
capture is a fast-forward-only push ('destination is ahead' is the refused
stale force-push). A session reaches another machine only as a copy (issues/1373): a
session of that machine's own, under a new id, its source recorded in its workspace
as copied-from.json, so that two machines continuing one conversation hold two
sessions. Sessions two machines hold under one id, from before, are each machine's
own where each added a turn; a copy that added none is spent, and clean removes it.

    corpus-yoga agent
    corpus-yoga agent list-models
    corpus-yoga agent list-sessions           # each session, where the bare status counts them
    corpus-yoga agent list-drafters           # src/main/cli/agent/drafters.py: main's Signatures against the sessions held
    corpus-yoga agent mount
    corpus-yoga agent capture --provider <provider> --id <uuid-prefix>
    corpus-yoga agent capture --provider <provider>
    corpus-yoga agent copy --id <uuid-prefix> --from <machine|dir>
    corpus-yoga agent capture --all
    corpus-yoga agent clean                   # remove each held copy whose every turn another room holds

capture takes --provider <name> (every session of one provider), --provider
<name> --id <uuid-prefix> (one of them, by uuid prefix, exactly one) or --all;
copy takes --id: a NAMED agent, a named provider's totality,
or the named TOTALITY — git push --all, safe because each per-session placement
independently lands on the lattice (silence / fast-forward / ahead / loud CONFLICT).
What is never accepted is an INFERENCE: no recency guessing, no automatic choice. Where a
copy is read from and written to is the agent noun's status, per peer store held.

The endpoint asymmetry is the model, not an accident: capture takes NO
destination — it pushes this machine's own ref, the only legal one
(single-writer branches). copy must NAME its source ref:
a peer machine under claude's store, or a directory. The two are distinguished by SHAPE, never by lookup: a bare token
is a machine, a path-shaped token (containing '/') is a directory — so meaning
never depends on the CWD.

capture writes to the store immediately (it is not precious).
copy writes into this machine's projects root — harness-owned state —
a file that was not there. Exit 1 on any CONFLICT.

A received agent can be absent from the VS Code sidebar while its log is sound:
the extension's Archived list - `hiddenSessionIds` in its globalState,
machine-global - hides it, whether the user archived it or
`claudeCode.archiveInactiveSessions` did after its idle days. Unarchive it
there, or resume it from the terminal CLI, which does not read that list;
archiving writes nothing to the session's log, so no capture sees it. The
sidebar also counts a session's guid-dir as a session once its .jsonl is gone,
so a session removed on disk is removed with its guid-dir.
"""
import sys
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING
from pathlib import Path
from types import ModuleType
import tier  # the tiers, one home (issues/702)
import facts  # the one printer of a status's facts (issues/753)
import spell
import corpus  # the stage report, and the type of a staged unit
from cache_io import human, size_of  # a size as a reader reads it
from machine import bound_machine
from declared_parser import command_parser
import provider as registry
import transport

REPO = tier.REPO


if TYPE_CHECKING:                 # named for the status's shape; imported where it is used
    import drafters


def served() -> list[tuple[dict, Path, ModuleType]]:
    """Every declared provider the verb serves: its row, its mount and its
    adapter - a provider without an adapter is declared and not served, and a
    served provider whose mount is absent is named where a census or capture
    would otherwise omit it in silence."""
    out = []
    for row in registry.providers():
        mount_path = registry.mount(row)
        adapter = transport.adapter(row['provider'])
        if mount_path is not None and adapter is not None:
            out.append((row, mount_path, adapter))
    return out


def own_outbox(provider: str) -> Path | None:
    """The remote this machine writes for a provider:
    data/input/<provider>/code/machine-transport/<its machine-name.txt binding>.
    data/input is the iCloud tree each room links as data/ by hand; the
    provider's store inside it is a directory this verb creates, being what it
    is declared to write. None where data/input is absent: a sweep states the
    skip and what to do rather than stopping between providers."""
    medium = tier.DATA / 'input'
    if not medium.is_dir():
        print(f'{provider}: ' + facts.phrase('{medium} is missing - link data/ to the shared iCloud tree (corpus-yoga status shows the convention), then run this again; skipped',
                                               medium=medium.relative_to(REPO)), file=sys.stderr)
        return None
    # the outbox is the stage twin of the store, stage/data/input/...: a capture writes it,
    # and reads of the store only the held unit at the address it would write, the baseline
    # where the stage holds no copy (L10, issues/850); corpus-yoga agent promote relates each
    # staged session to the held one and writes what extends it (issues/687)
    out = tier.STAGE_INPUT / transport.store(provider).relative_to(tier.DATA / 'input') / bound_machine()
    out.mkdir(parents=True, exist_ok=True)
    return out


def peer_bundle(name: str) -> Path:
    """A source for copy: a MACHINE NAME or a DIRECTORY, distinguished by shape,
    never by lookup — machines are names (bare tokens, resolved under claude's store,
    loud error if absent), places are paths (anything containing '/' or starting
    '~'; a scratch dir beside you is spelled ./like-this). A bare token never
    consults the CWD, so what a command means cannot depend on where you stand."""
    if '/' in name or name.startswith('~'):
        return Path(name).expanduser()
    store = transport.store('claude')
    machine = store / name
    if not machine.is_dir():
        machines = sorted(d.name for d in store.iterdir() if d.is_dir()) if store.is_dir() else []
        facts.refuse(facts.act('agent', 'copy'), facts.phrase('no {store}/{name}/ - machines present {machines}; a directory source is path-shaped, ./{name}',
                                                              store=store.relative_to(REPO), name=name, machines=', '.join(machines) or '(none)'))
    return machine


@dataclass
class Session:
    """A session in the census: its title as the adapter reads it, its size, its last write."""
    title: str
    size: str
    last_write: str


@dataclass
class Mount:
    """A live store this room does not mount: which rows cannot appear, and what makes them -
    no act where this machine holds no live store to mount."""
    standing: str
    act: facts.Would | None = None


Sessions = dict[str, dict[str, dict[str, dict[str, Session]]]]   # by where - local, then each machine - provider, project and id
Counts = dict[str, dict[str, str]]                               # by where and provider: how many sessions, and their size


@dataclass
class Census:
    sessions: Sessions | str                  # each session, the listing corpus-yoga agent list-sessions says
    mounts: dict[str, Mount] | None = None    # by path
    counts: Counts | str = 'none'             # what the bare status says of them (issues/1004)


@dataclass
class Listing:
    """corpus-yoga agent list-sessions: every session, by where it is, its provider and project."""
    sessions: Sessions | str


def tally(sized: list[tuple[str, str, int]]) -> Counts:
    """The sessions counted by where they are and their provider, each count with the size it
    holds, in the order given - what a reader of the room needs of the census (issues/1004)."""
    held: dict[str, dict[str, list[int]]] = {}
    for where, provider, size in sized:
        held.setdefault(where, {}).setdefault(provider, []).append(size)
    return {where: {provider: facts.phrase('{n} session(s), {size}', n=len(sizes), size=human(sum(sizes))) for provider, sizes in providers.items()}
            for where, providers in held.items()}


def list_agents() -> Census:
    """The sidebar-independent census: every session in each served provider's
    live store and in each machine's dir of that provider's store, dressed with
    its title as the adapter reads it - derived on demand, never stored (L5).
    Framing on stderr; data lines on stdout (pipeable)."""
    rows: list[tuple[transport.Session, str]] = []
    absent: dict[str, Mount] = {}
    for row, mount_path, adapter in served():
        provider = row['provider']
        if mount_path.is_dir():
            rows += [(s, 'local') for s in adapter.live_sessions(mount_path)]
        else:
            # a census that silently omits a side is a lie of absence: say which rows
            # cannot appear and how to make them appear
            live = registry.live_store(row)
            if live is not None and live.is_dir():
                absent[mount_path.relative_to(REPO).as_posix()] = Mount(
                    facts.phrase('absent - no local {provider} rows', provider=provider),
                    facts.Would(spell.line('agent', 'mount'), {mount_path.relative_to(REPO).as_posix(): 1}))
            else:   # mount links only a live store this machine holds, so it is no act here
                absent[mount_path.relative_to(REPO).as_posix()] = Mount(
                    facts.phrase('absent - this machine holds no {provider} live store', provider=provider))
        store = transport.store(provider)
        if store.is_dir():
            for machine in sorted(p for p in store.iterdir() if p.is_dir()):
                rows += [(s, machine.name) for s in adapter.held_sessions(machine)]
    # the facts (issues/753): each session under where it is and its provider - its title, size
    # and last write - the local store first, then each machine's held copies
    where_order = ['local'] + sorted({w for _s, w in rows if w != 'local'})
    sessions: Sessions = {}
    sized: list[tuple[str, str, int]] = []
    for where in where_order:
        for s, w in rows:
            if w == where:
                t = datetime.fromtimestamp(s.mtime).strftime('%Y-%m-%d %H:%M')
                sessions.setdefault(where, {}).setdefault(s.provider, {}).setdefault(s.project, {})[s.id[:8]] = Session(
                    s.title, f'{s.size / 1e6:.1f}M', t)
                sized.append((where, s.provider, s.size))
    return Census(sessions or 'none', absent or None, tally(sized) or 'none')


@dataclass
class Copyable:
    """What corpus-yoga agent copy moves from one peer room, both ends named (issues/1238): how many of its
    sessions the store holds, where they are read, and where a copy is written. The reader names
    the one to copy, so no act is offered."""
    sessions: str
    read_from: str
    written_to: str


def written_to(projects: Path) -> str:
    """This machine's Claude Code sessions, by the path the mount leads to, ~ for the home."""
    target = projects.resolve()
    home = Path.home()
    shown = f'~/{target.relative_to(home).as_posix()}' if target.is_relative_to(home) else str(target)
    return facts.phrase("{path} - this machine's Claude Code sessions", path=shown)


def shown(path: Path) -> str:
    return path.relative_to(REPO).as_posix() if path.is_relative_to(REPO) else str(path)


def peers() -> dict[str, Copyable] | str:
    """Each peer room whose sessions the store holds, with both ends of the copy one of them takes."""
    row = registry.provider('claude')
    projects, adapter = registry.mount(row), transport.adapter('claude')
    if projects is None or adapter is None or not projects.is_dir():
        return facts.phrase('none - the claude store is not mounted')
    store = transport.store('claude')
    held: dict[str, Copyable] = {}
    for room in (sorted(p for p in store.iterdir() if p.is_dir()) if store.is_dir() else []):
        sessions = adapter.held_sessions(room) if room.name != registry.machine() else []
        if sessions:
            held[room.name] = Copyable(facts.phrase('{n} session(s), {size}', n=len(sessions), size=human(sum(s.size for s in sessions))),
                                       facts.phrase("{path} - the store's", path=shown(room)), written_to(projects))
    return held or facts.phrase('none - no peer machine held')


@dataclass
class SpentCopies:
    """Each held copy of a session that says nothing another room's copy does not, by its path, and the
    act that removes them (issues/1373)."""
    copies: dict[str, str]
    act: facts.Would

    def facts(self) -> dict:
        return {**self.copies, 'act': self.act}


def spent_copies() -> SpentCopies | None:
    adapter = transport.adapter('claude')
    found = adapter.spent(transport.store('claude')) if adapter is not None else []
    if not found:
        return None
    return SpentCopies({shown(one.path): facts.phrase('every turn of it stands in {keeper}, which holds more', keeper=shown(one.keeper)) for one in found},
                       facts.Would(spell.line('agent', 'clean'), {shown(one.path): 1 for one in found}))


def clean() -> int:
    """Remove each held copy that says nothing another room's copy does not, its workspace with it, each
    said first with its size, its digest and the copy that keeps its turns."""
    import shutil
    adapter = transport.adapter('claude')
    found = adapter.spent(transport.store('claude')) if adapter is not None else []
    out: dict[str, object] = {}
    for one in found:
        out[shown(one.path)] = {'size': facts.phrase('{n} bytes', n=one.size), 'sha256': one.digest, 'its turns stand in': shown(one.keeper)}
        workspace = one.path.with_suffix('')
        if workspace.is_dir():
            shutil.rmtree(workspace)
        one.path.unlink()
    facts.report({'removed': out} if out else None, facts.act('agent', 'clean') + ': DONE - ' + (
        facts.phrase('did remove {n} held session(s) whose every turn another room holds', n=len(found)) if found
        else facts.phrase('no held session stands spent')))
    return 0


def copy(source: str, uuid8: str) -> int:
    """One peer room's session placed in this machine's Claude Code as a session of its own."""
    import uuid
    projects, claude = _claude()
    bundle = peer_bundle(source)
    session = claude.pick_session(bundle, uuid8)
    placed = claude.copy(session, bundle.name, projects, str(uuid.uuid4()))
    facts.report({'read from': shown(session), 'written to': f'{written_to(projects).split(" - ")[0]}/{placed.parent.name}/{placed.name}'},
                 facts.act('agent', 'copy') + ': DONE - ' + facts.phrase("did write session {new}, a copy of {room}'s {old} - claude --resume {new} continues it",
                                                                        new=placed.stem, room=bundle.name, old=session.stem))
    return 0


@dataclass
class Status:
    sessions: Counts | str                                # by where and provider; corpus-yoga agent list-sessions lists each
    mounts: dict[str, Mount] | None
    drafters: 'drafters.Brief | None'                     # said under its ref and head
    staged: dict[str, corpus.Staged]
    copy: dict[str, Copyable] | str = 'none'         # per peer room held, both ends of a copy (issues/1238)
    spent: SpentCopies | None = None
    bound: bool = True                                  # whether machine-name.txt binds this room

    def facts(self) -> dict:
        brief = self.drafters
        if brief is None and not self.bound:   # no machine binding: the drafters cannot be read against one (issues/758)
            unbound = {'binding': facts.phrase('absent - echo <declared-machine-name> > machine-name.txt binds it, to a name rsc/machine/machines.csv declares')}
            return {'sessions': self.sessions, 'mounts': self.mounts, 'drafters': unbound, 'staged': self.staged, 'copy': self.copy, 'spent': self.spent}
        if brief is None:
            import drafters
            return {'sessions': self.sessions, 'mounts': self.mounts, 'drafters': facts.phrase('none - no Signature on {ref} names a session or a machine', ref=drafters.REF),
                    'staged': self.staged, 'copy': self.copy, 'spent': self.spent}
        return {'sessions': self.sessions, 'mounts': self.mounts, f'drafters on {brief.ref} @ {brief.head}': brief, 'staged': self.staged,
                'copy': self.copy, 'spent': self.spent}


def model_census() -> int:
    """The model per session across every served provider's live store, as each
    adapter reads its records - the copies in the stores are of sessions
    counted here (or on their origin machine), so they are not counted. A
    provider whose record holds the model undecoded says so in the model
    column. Framing on stderr; data lines on stdout (pipeable), derived on
    demand, never stored (L5)."""
    print(f'{"provider":<8}  {"project":<52}  {"session":<9}  {"model":<22}  {"records":>7}', file=sys.stderr)
    for row, mount_path, adapter in served():
        if not mount_path.is_dir():
            continue
        for project, session, model, n in adapter.model_rows(mount_path):
            print(f'{row["provider"]:<8}  {project:<52}  {session:<9}  {model:<22}  {n:>7}')
    return 0


def capture(uuid8: str | None, provider: str | None) -> int:
    """The extent, named: --all is every session of every served provider whose
    mount is present, each into its own store; --provider <name> is every
    session of that provider; --provider <name> --id <uuid-prefix> is one of
    them. A session is named within its provider, as the browser capture names
    a conversation within its provider - a uuid's shape does not say whose it is.
    The log is facts nested by outcome under each provider's address (issues/857), then
    now:, then the one verdict."""
    names = [row['provider'] for row, _, _ in served()]
    if provider is not None and provider not in names:
        facts.refuse(facts.act('agent', 'capture'), facts.phrase('{provider} is not a provider the agent verb serves - served {names}', provider=repr(provider), names=', '.join(names)))
    if uuid8 is not None and provider is None:
        facts.refuse(facts.act('agent', 'capture'), facts.phrase('--id names a session within a provider - say which with --provider'))
    targets = [(row, mount_path, adapter) for row, mount_path, adapter in served()
               if mount_path.is_dir() and (provider is None or row['provider'] == provider)]
    if not targets:
        facts.refuse(facts.act('agent', 'capture'), facts.phrase('no live store mounted - corpus-yoga agent mount creates the symlinks'))
    if uuid8 is not None:
        row, mount_path, adapter = targets[0]
        matches = [s for s in adapter.live_sessions(mount_path) if s.id.startswith(uuid8)]
        if not matches:
            facts.refuse(facts.act('agent', 'capture'), facts.phrase('no {provider} session matching {uuid8} in {mount}', provider=provider, uuid8=repr(uuid8), mount=mount_path.relative_to(REPO)))
        if len(matches) > 1:
            # one session can sit under two projects (the fork a repository rename leaves),
            # so more of the uuid resolves nothing: name each record with its project, and
            # the act that takes them all - --id names one session
            facts.refuse(facts.act('agent', 'capture'), facts.phrase("{uuid8} names {n} records - {records} - --id names one session; to capture every record, take the provider's totality, --provider {provider}",
                                                                     uuid8=repr(uuid8), n=len(matches), records=', '.join(f'{s.project}/{s.id}' for s in matches), provider=row['provider']))
    out: dict[str, object] = {}
    logs: list[transport.Log] = []
    for row, mount_path, adapter in targets:
        name = row['provider']
        outbox = own_outbox(name)
        if outbox is None:
            continue
        log = adapter.capture(mount_path, outbox, transport.store(name) / bound_machine(), uuid8)
        logs.append(log)
        out[str(registry.address(row))] = log.facts() or f'nothing - {transport.LIVE} holds no session'
    # what an act reports (issues/801, issues/896): its facts by outcome and its effect; the launcher
    # replies with now:, the room's standing after the capture
    facts.report(out, transport.verdict('agent capture', logs))
    return sum(log.conflicts for log in logs)

def _claude() -> tuple[Path, ModuleType]:
    """copy writes into Claude Code's projects root: the one adapter that vouches for a
    write into a live store."""
    row = registry.provider('claude')
    mount_path, adapter = registry.mount(row), transport.adapter('claude')
    assert mount_path is not None and adapter is not None
    if not mount_path.is_dir():
        facts.refuse(facts.act('agent', 'copy'), facts.phrase('{mount} missing - corpus-yoga agent mount creates the symlink', mount=mount_path.relative_to(REPO)))
    return mount_path, adapter


def mount() -> int:
    """The live agent stores mounted at the address their units have under every tier
    root, ext/mnt/<provider>/code/machine-transport/<machine> (issues/636, issues/853): one symlink
    per declared provider whose live store this machine holds, the target from the
    registry row. The links it would create are corpus-yoga agent's status (issues/881); this
    creates them."""
    if registry.machine() == registry.UNBOUND:
        facts.report(None, facts.act('agent', 'mount') + ': NOT DONE - ' + facts.phrase('machine-name.txt binds no machine, and the mount carries the machine; corpus-yoga status says how to bind one'))
        return 1
    verdict = 0
    present = created = 0
    for row in registry.providers():
        live = registry.live_store(row)
        target = registry.mount(row)
        if live is None or target is None:
            print(f'{row["provider"]}: ' + facts.phrase('observes no live store - nothing to mount'))
            continue
        shown = target.relative_to(REPO)
        if not live.is_dir():
            print(f'{shown}: ' + facts.phrase('{live} absent on this machine - nothing to mount', live=row['live_store']))
            continue
        if target.is_symlink() and target.resolve() == live.resolve():
            print(f'{shown}: ' + facts.phrase('the link to {live} is present', live=row['live_store']))
            present += 1
            continue
        if target.exists() or target.is_symlink():
            print(f'{shown}: ' + facts.phrase('exists and is not the link to {live} - not touched; remove it by hand', live=row['live_store']))
            verdict = 1
            continue
        created += 1
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(live)
        print(f'{shown}: ' + facts.phrase('the link to {live} is created', live=row['live_store']))
    # what an act reports (issues/801, issues/896): the effect line, handed up to the launcher's reply
    did = facts.phrase('did create {created}, present {present}', created=created, present=present)
    facts.report(None, facts.act('agent', 'mount') + f': {"NOT DONE" if verdict else "DONE"} - {did}' + ('; ' + facts.phrase('a link at another target is not touched') if verdict else ''))
    return verdict


def main() -> int:
    # Whole surface declared (issues/476, issues/477); the keyword collision on --from
    # (dest) is the tree's one surviving override. The --id|--all
    # exclusivity is the declared 1/-class, enforced at parse — bare noun stays
    # the census: subparsers are not required.
    args = command_parser('agent', overrides={
        'copy': {'--from': {'dest': 'source'}},
    }).parse_args()

    if args.verb is None:
        # bare noun → one shape (issues/759): the census (local + store sessions), the sessions
        # main names as drafters against it (issues/631), the stage's units of the agent's captures
        census = list_agents()
        import drafters
        import machine
        bound = machine.BINDING.exists()
        brief = drafters.brief() if bound else None     # an unbound room reads what needs no machine (issues/758)
        report = corpus.report_facts('agent')
        facts.say_standing(Status(census.counts, census.mounts, brief, report.staged, peers(), spent_copies(), bound))
        return 0
    if args.verb == 'mount':
        return mount()
    if args.verb == 'list-models':
        return model_census()
    if args.verb == 'list-sessions':
        facts.say(Listing(list_agents().sessions))
        return 0
    if args.verb == 'list-drafters':
        import drafters
        return drafters.report()
    if args.verb == 'capture':
        return 1 if capture(args.id, args.provider) else 0
    if args.verb == 'promote':
        return corpus.promote('agent', corpus.extent('agent', args.provider, args.all, args.id))

    if args.verb == 'clean':
        return clean()
    return copy(args.source, args.id)


if __name__ == '__main__':
    sys.exit(main())
