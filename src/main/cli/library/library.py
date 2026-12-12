"""
library.py (corpus-yoga library) - the durable artifact library: its uuid-keyed directories, and
its status - the files Claude handed over in claude.ai conversations, as the held records name
them, against what the library holds (issues/1245).

    corpus-yoga library                 # status: per conversation, each file handed over and each of
                                        # its revisions the library lacks, by uuid and time

A file is handed over by a tool call whose result names it: `present_files` as a `local_resource`
(its uuid, path, name and type), `SendUserFile` as `file_deliveries` (its uuid and path) - the
latter in the API capture alone, the export writing that result with no deliveries. A path handed
over n times is n revisions, each with its own uuid. The library holds files by name, one per name,
so a name it holds stands for one revision it cannot say which; the rest are missing. Nothing here
fetches: the missing are a work-list.

data/output/artifacts/claude/chat/downloaded/ outlives any one export batch, so its directories are
keyed by identity with presentation as dressing: <ordinal>-<slug>-<uuid8>, where
<uuid8> (the first 8 hex digits of the conversation uuid) is the resolution key
and <ordinal>-<slug> is the batch's canonical presentation name — carried for
humans (listings read and sort in conversation order) but never trusted by
machines: ordinals renumber whenever the corpus changes, so dir_for() REFRESHES
the dressing to the current numbering every time a consumer touches the dir.
A dir whose conversation is absent from the current corpus (deleted live) keeps
whatever dressing it last had — or none — the absence of a current number being
itself a signal. Ordinals and slugs contain no hyphens (slug() maps
non-alphanumerics to '_'), so the final hyphen always delimits the uuid8.

Resolution is always by uuid8 suffix (glob "*-<uuid8>"), never by dressing: a
conversation renamed or renumbered simply gets fresh dressing on next touch.

The naming vintages this recognises are recorded as data:
rsc/naming/library_dir_vintages.csv.
"""
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from declared_parser import command_parser
import facts
import tier  # the tiers, one home (issues/702)

REPO = tier.REPO
LIBRARY = tier.DATA / 'output' / 'artifacts' / 'claude' / 'chat' / 'downloaded'
# The pre-issues/421 address. data/output/ is durable and shared, so the store moves
# ONCE by hand; the machinery meets an unmigrated machine with a stated note,
# never a silently empty library.
LIBRARY_OLD = tier.DATA / 'output' / 'artifacts' / 'downloaded'
_noted = False


def migration_note() -> None:
    """Skip-not-fail for the unmigrated machine (issues/421): if the library is
    absent at its address but present at the old one, say so once, with the
    single move as the remedy — then proceed treating the library as absent."""
    global _noted
    if _noted or LIBRARY.is_dir() or not LIBRARY_OLD.is_dir():
        return
    _noted = True
    print('NOTE: the artifact library moved (issues/421): '
          'data/output/artifacts/downloaded -> data/output/artifacts/claude/chat/downloaded\n'
          '    -> run once: mkdir -p data/output/artifacts/claude/chat && '
          'mv data/output/artifacts/downloaded data/output/artifacts/claude/chat/downloaded',
          file=__import__('sys').stderr)


def assert_uuid8_unique(uuids) -> None:
    """The census the dressing scheme rests on: uuid8 (32 bits) is an identity
    key only while no two conversations share a prefix — a property to VERIFY
    against the population, never to purchase from probability (user law,
    2026-07-08; the check is O(n), the failure it prevents is two
    conversations' artifacts silently interleaved in one dir). Exits loudly,
    naming the full colliding uuids — a collision means the scheme needs
    longer prefixes, not a shrug."""
    by_u8: dict[str, set[str]] = {}
    for u in uuids:
        by_u8.setdefault(u[:8], set()).add(u)
    clashes = {u8: us for u8, us in by_u8.items() if len(us) > 1}
    if clashes:
        lines = [f'  {u8}: ' + ', '.join(sorted(us)) for u8, us in sorted(clashes.items())]
        sys.exit('error: uuid8 prefix collision — the library dressing scheme cannot '
                 'key these conversations:\n' + '\n'.join(lines))


def find(uuid: str, root: Path = LIBRARY) -> Path | None:
    """The existing library dir for this conversation, or None. Recognises the
    canonical suffix form AND the short-lived 2026-07-05 uuid8-PREFIX vintage
    ("<uuid8>-<slug>"), so a library pulled at that vintage heals on first touch
    (dir_for renames whatever find returns) instead of silently duplicating —
    the exact bug uuid-keying exists to prevent. (No false positives either way:
    an ordinal prefix is 2-3 digits, never 8 hex + '-'; a slug tail would have
    to equal this conversation's uuid8 exactly.)"""
    migration_note()
    if not root.is_dir():
        return None
    hits = sorted(root.glob(f'*-{uuid[:8]}')) or sorted(root.glob(f'{uuid[:8]}-*'))
    return hits[0] if hits else None


def dir_for(uuid: str, dressing: str, root: Path = LIBRARY) -> Path:
    """The library dir for this conversation, renamed to carry the CURRENT
    presentation dressing (the batch's "<ordinal>-<slug>" name) if it exists
    under stale dressing; else the path a new one should be created at."""
    canonical = root / f'{dressing}-{uuid[:8]}'
    existing = find(uuid, root)
    if existing is None:
        return canonical
    if existing != canonical:
        existing.rename(canonical)  # dressing refresh — identity (the suffix) unchanged
    return canonical


HELD = tier.DATA / 'input' / 'claude' / 'chat'
CAPTURES = HELD / 'API-capture'
EXPORTS = HELD / 'bulk-export'


@dataclass(frozen=True)
class Handing:
    """One file handed over, once: a revision of its path."""
    conversation: str        # the conversation's uuid
    path: str                # where the harness wrote it
    uuid: str | None         # the file's own uuid; None where the record names none
    at: str                  # when the message that handed it over was created

    @property
    def name(self) -> str:
        return Path(self.path).name


def handings_of(conversation: dict, deliveries: bool) -> list[Handing]:
    """Every file one conversation's record says Claude handed over, in the record's order;
    `deliveries` where the record writes SendUserFile's file_deliveries (the API capture)."""
    out: list[Handing] = []
    uuid = conversation.get('uuid', '')
    for message in conversation.get('chat_messages') or []:
        at = message.get('created_at') or ''
        for block in message.get('content') or []:
            if block.get('type') != 'tool_result':
                continue
            for item in block.get('content') or []:
                if isinstance(item, dict) and item.get('type') == 'local_resource' and item.get('file_path'):
                    out.append(Handing(uuid, item['file_path'], item.get('uuid'), at))
            if deliveries:
                for delivered in block.get('file_deliveries') or []:
                    if delivered.get('path'):
                        out.append(Handing(uuid, delivered['path'], delivered.get('file_uuid'), at))
    return out


def conversations(captures: Path, exports: Path) -> dict[str, tuple[str, list[Handing]]]:
    """Each held conversation's name and handings, by uuid: the API capture's where one is held,
    since it alone writes SendUserFile's deliveries, joined by file uuid with every held export's."""
    out: dict[str, tuple[str, list[Handing]]] = {}
    for record in sorted(captures.glob('*/*.json')) if captures.is_dir() else []:
        conversation = json.loads(record.read_text())
        if isinstance(conversation, dict) and conversation.get('uuid'):
            out[conversation['uuid']] = (conversation.get('name') or '', handings_of(conversation, True))
    for export in sorted(exports.glob('*/conversations.json')) if exports.is_dir() else []:
        for conversation in json.loads(export.read_text()):
            uuid = conversation.get('uuid')
            if not uuid:
                continue
            name, held = out.get(uuid, (conversation.get('name') or '', []))
            known = {h.uuid for h in held if h.uuid}
            held = held + [h for h in handings_of(conversation, False) if h.uuid not in known or h.uuid is None and not known]
            out[uuid] = (name, held)
    return out


def library_names(directory: Path | None) -> set[str]:
    """The names one library directory holds, at any depth."""
    return {p.name for p in directory.rglob('*') if p.is_file()} if directory is not None else set()


def revision(handing: Handing) -> str:
    return facts.phrase('{uuid} at {at}', uuid=handing.uuid or facts.phrase('no uuid in the record'), at=handing.at)


@dataclass
class Status:
    """Bare corpus-yoga library: what the records say Claude handed over, against what the
    library holds, each revision it lacks, and each file it holds that no record explains."""
    library: str = facts.named('library')
    lacking: dict[str, str] | str | None = None
    unexplained: dict[str, str] | str | None = None
    conversations: dict[str, dict] | str | None = None


def status_facts(captures: Path = CAPTURES, exports: Path = EXPORTS, library: Path = LIBRARY) -> Status:
    held_conversations = conversations(captures, exports)
    revisions = names = held = 0
    by_conversation: dict[str, dict] = {}
    lacking_by_conversation: dict[str, str] = {}
    unexplained_by_conversation: dict[str, str] = {}
    handing_conversations = 0
    found: set[Path] = set()
    for uuid, (title, handings) in sorted(held_conversations.items(), key=lambda kv: kv[0]):
        key = f'{uuid[:8]} {title}'.rstrip()
        directory = find(uuid, library)
        if directory is not None:
            found.add(directory)
        in_library = library_names(directory)
        by_path: dict[str, list[Handing]] = {}
        for h in handings:
            by_path.setdefault(h.path, []).append(h)
        if by_path:
            handing_conversations += 1
        lacking: dict[str, object] = {}
        missing = missing_files = 0
        for path, revs in by_path.items():
            names += 1
            revisions += len(revs)
            name = Path(path).name
            if name in in_library:
                held += 1
                missing += len(revs) - 1
                if len(revs) > 1:
                    lacking[name] = {facts.phrase('one held, which unknown - {n} revisions', n=len(revs)): [revision(r) for r in revs]}
            else:
                missing += len(revs)
                missing_files += 1
                lacking[name] = [revision(r) for r in revs]
        unexplained = sorted(in_library - {Path(path).name for path in by_path})
        if unexplained:
            lacking[facts.phrase('held, which no record explains')] = unexplained
            unexplained_by_conversation[key] = facts.phrase('{n} held, which no record explains', n=len(unexplained))
        if lacking:
            by_conversation[key] = lacking
        if missing:
            lacking_by_conversation[key] = facts.phrase(
                '{missing_files} of {files} files missing - {missing} of {revisions} revisions',
                missing_files=missing_files, files=len(by_path), missing=missing, revisions=sum(len(revs) for revs in by_path.values()))
    for directory in sorted(d for d in library.iterdir() if d.is_dir() and d not in found) if library.is_dir() else []:
        unheld = sorted(library_names(directory))
        if unheld:
            unexplained_by_conversation[directory.name] = facts.phrase('{n} held - no record holds its conversation', n=len(unheld))
            by_conversation[directory.name] = {facts.phrase('held, which no record explains'): unheld}
    said = facts.phrase('{held} of {names} files held by name - {revisions} revisions handed over in {conversations} conversations',
                        held=held, names=names, revisions=revisions, conversations=handing_conversations)
    return Status(said, lacking_by_conversation or facts.phrase('none'), unexplained_by_conversation or facts.phrase('none'),
                  by_conversation or facts.phrase('none'))


def main() -> int:
    command_parser('library').parse_args()
    facts.say_standing(status_facts())
    return 0


if __name__ == '__main__':
    sys.exit(main())
