"""
library.py (corpus-yoga library) - the durable artifact library: its uuid-keyed directories, and
its status - the files Claude handed over in claude.ai conversations, as the held records name
them, against what the library holds (issues/1245).

    corpus-yoga library                 # status: each conversation lacking a file, in one line, and
                                        # the capture that fetches what it lacks, by the names it writes
    corpus-yoga library --id <prefix>   # one conversation: each revision it lacks, by its uuid, with
                                        # the address that serves it and each name read for it

A file is handed over by a tool call whose result names it: `present_files` as a `local_resource`
(its uuid, path, name and type), `SendUserFile` as `file_deliveries` (its uuid and path) - the
latter in the API capture alone, the export writing that result with no deliveries. A path handed
over n times is n revisions, each with its own uuid, in the order the record hands them over.

Where a file stands says how it came to be held (issues/1273, issues/1300). The browser capture
keeps each file it fetches in the store of its species under data/input/claude/chat, through the
stage, one folder per conversation: an upload the person attached under uploaded-file, at its
name; the n-th revision of a name Claude presented under presented-file, at <stem>-v<n><ext>, from
the account's organization's files request (issues/1247); and the answer claude.ai gave where it
refused a revision under download-refusal, at <stem>-v<n><ext>.txt, no copy of it. In a conversation's
library directory, a copy the person saved stands at the top or in a folder of the person's own,
and a bare name is that revision where the name was handed over once, and held, which revision
unknown, where more than once. A file any other name holds whose bytes are a revision the record
rebuilds is that revision, identified. Nothing here fetches: the capture of each conversation
lacking a revision is offered under now:, and corpus-yoga browser rebuild, which remakes
data/output/claude/{chat,code}/rebuilt/ whole from what data/input holds - each refused revision
the record rebuilds at rebuilt/<chat>/<stem>-v<n><ext>, each it does not at that path with
.error.txt appended, holding why (issues/1313) - wherever what it would write differs from what
stands, read by content. A capture and the store read nothing under data/output.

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
import functools
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from declared_parser import command_parser
import facts
import folder
import held
import spell
import tier  # the tiers, one home (issues/702)

REPO = tier.REPO
LIBRARY = tier.DATA / 'output' / 'artifacts' / 'claude' / 'chat' / 'downloaded'
INPUT = tier.DATA / 'input'
OUTPUT = tier.DATA / 'output' / 'claude'
MARKDOWN = tier.DATA / 'output' / 'markdown'   # what the verbs remake from claude.ai's chats and sessions, each kind in its folder (issues/1301)
UPLOADED, PRESENTED, REFUSED = 'uploaded-file', 'presented-file', 'download-refusal'   # the stores a capture keeps a conversation's files in, one per species


def species_dir(root: Path, species: str, uuid: str, side: str = 'chat') -> Path:
    """Where an input tree - data/input, or the stage's - keeps one conversation's files of a
    species: claude/<side>/<species>/<uuid>."""
    return root / 'claude' / side / species / uuid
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


def canonical_dir(uuid: str, dressing: str, root: Path = LIBRARY) -> Path:
    """The folder a conversation's files are placed in under root: its dressing, then its uuid8."""
    return root / f'{dressing}-{uuid[:8]}'


def dir_for(uuid: str, dressing: str, root: Path = LIBRARY) -> Path:
    """The library dir for this conversation, renamed to carry the CURRENT
    presentation dressing (the batch's "<ordinal>-<slug>" name) if it exists
    under stale dressing; else the path a new one should be created at."""
    canonical = canonical_dir(uuid, dressing, root)
    existing = find(uuid, root)
    if existing is None:
        return canonical
    if existing != canonical:
        existing.rename(canonical)  # dressing refresh — identity (the suffix) unchanged
    return canonical


def dressing(markdown: Path) -> dict[str, str]:
    """Each conversation's dressing, "<ordinal>-<slug>", by its uuid: the name of its markdown
    file in its own channel of the corpus under `markdown`, where the collate names it - so that a
    Claude Code session's folder reads as its file in claude/code/conversations does, and no
    chat captured renumbers it; {} where no corpus stands."""
    if not markdown.is_dir():
        return {}
    from markdown_projection import corpus_index
    return {cid: stem.rsplit('/', 1)[-1] for _n, stem, _title, cid in corpus_index(str(markdown))}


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
    `deliveries` where the record is the API capture, which writes SendUserFile's file_deliveries and
    lists on Claude's messages the files Claude made - each such file one handing, once by its uuid
    with the tool result that presents it (issues/1307)."""
    messages = conversation.get('chat_messages') or []
    uuid = conversation.get('uuid', '')

    def presented(message: dict) -> list[Handing]:
        at = message.get('created_at') or ''
        out: list[Handing] = []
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

    handed = {handing.uuid for message in messages for handing in presented(message) if handing.uuid}
    out: list[Handing] = []
    for message in messages:
        out += presented(message)
        if deliveries and message.get('sender') == 'assistant':
            for item in message.get('files') or []:
                if item.get('file_name') and item.get('file_uuid') and item['file_uuid'] not in handed:
                    handed.add(item['file_uuid'])
                    out.append(Handing(uuid, item['file_name'], item['file_uuid'], message.get('created_at') or ''))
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


REBUILT = 'rebuilt'
SANDBOX_OUTPUT, SANDBOX_WORKING, UNKNOWN_KIND = 'sandbox-output', 'sandbox-working', 'unknown-kind'   # where the files a chat's sandbox held stand (issues/1314)
RERUN_KINDS = (REBUILT, SANDBOX_OUTPUT, SANDBOX_WORKING, UNKNOWN_KIND)
RERUN_INPUTS = tier.verb_cache('browser', 'rebuild')   # the digest of what each chat's last rerun read here, by the chat's uuid
UNCAPTURABLE = 'uncapturable'
REFUSAL = '.txt'
ERROR = '.error.txt'   # appended to the path a revision the record cannot rebuild would stand at, holding why


def rebuilt_root(output: Path, side: str) -> Path:
    """Where corpus-yoga browser rebuild remakes its revisions for one side - a chat's, or a Claude
    Code session's - one folder per conversation or session (issues/1313)."""
    return output / side / REBUILT


def folder_name(uuid: str, dressing: dict[str, str]) -> str:
    """A conversation's or session's folder: its dressing, then its uuid8 - its uuid8 alone where
    the corpus's markdown names it nowhere."""
    return f'{dressing[uuid]}-{uuid[:8]}' if uuid in dressing else uuid[:8]


def rebuilt_at(output: Path, side: str, uuid: str, own: str, text: str | bytes | None, dressing: dict[str, str]) -> Path:
    """Where a revision stands in the rebuild's folders: at its own name where the record rebuilds
    it, else at that name with .error.txt appended."""
    path = rebuilt_root(output, side) / folder_name(uuid, dressing) / own
    return path if text is not None else path.with_name(path.name + ERROR)


@dataclass(frozen=True)
class Shelf:
    """What one conversation's files are, by where each stands: each file by its path within the
    conversation's files - a file of its library directory at its path there, an upload or a
    revision Claude presented at its name, claude.ai's answer to a refused revision at
    download-refusal/<stem>-v<n><ext>.txt; the names held, at any depth outside rebuilt/, uncapturable/ and
    download-refusal/; the names rebuilt; and the names refused."""
    files: dict[str, Path] = field(default_factory=dict)
    names: frozenset[str] = frozenset()
    rebuilt: frozenset[str] = frozenset()
    refused: frozenset[str] = frozenset()


def shelf(directory: Path | None, uuid: str | None = None, *roots: Path, side: str = 'chat') -> Shelf:
    """What one conversation's files are: its library directory's, read with each store a capture
    keeps them in under each input tree given - data/input's, where a promote took them, and the
    stage's, where a capture is to see what it has fetched already - a path within a later one read
    over the same path within an earlier."""
    sources = [(directory, '')] + [(species_dir(root, species, uuid, side), f'{REFUSED}/' if species == REFUSED else '')
                                   for root in roots if uuid is not None for species in (UPLOADED, PRESENTED, REFUSED)]
    files = {prefix + p.relative_to(base).as_posix(): p for base, prefix in sources if base is not None and base.is_dir()
             for p in sorted(base.rglob('*')) if p.is_file()}
    if not files:
        return Shelf()
    folder = lambda within: within.split('/', 1)[0] if '/' in within else None  # noqa: E731
    return Shelf(files,
                 frozenset(p.name for within, p in files.items() if folder(within) not in (REBUILT, UNCAPTURABLE, REFUSED)),
                 frozenset(within.split('/', 1)[1] for within in files if folder(within) == REBUILT),
                 frozenset(within.split('/', 1)[1].removesuffix(REFUSAL) for within in files
                           if folder(within) == REFUSED and within.endswith(REFUSAL)))


def revision_name(name: str, n: int) -> str:
    """The name the n-th revision of a file handed over is held under: <stem>-v<n><ext>."""
    path = Path(name)
    return f'{path.stem}-v{n}{path.suffix}'


CLAUDE = 'https://claude.ai'


def refusal_file(own: str) -> str:
    """The name the answer a refused revision was given is kept under in the refusal store."""
    return f'{own}{REFUSAL}'


def refusal_name(own: str) -> str:
    """Where the answer a refused revision was given stands within the conversation's files."""
    return f'{REFUSED}/{refusal_file(own)}'


def unvouched_name(own: str) -> str:
    """Where a revision the record's replay cannot vouch for is named, with why, within its library
    directory."""
    return f'{UNCAPTURABLE}/{own}{REFUSAL}'


def rebuilt_name(own: str) -> str:
    """Where a revision rebuilt from the held record stands within its library directory."""
    return f'{REBUILT}/{own}'


def refusal_text(address: str, status: int, message: str, at: str) -> str:
    """The record of one refusal: the answer claude.ai gave, the address asked, and when."""
    return f'answered: {status} {message}'.rstrip() + f'\naddress: {address}\non: {at}\n'


def refusal_answer(path: Path) -> str:
    """The answer one refusal record holds, with when it was given."""
    fields = dict(line.split(': ', 1) for line in path.read_text().splitlines() if ': ' in line)
    return facts.phrase('{answered} on {at}', answered=fields.get('answered', ''), at=fields.get('on', ''))


def file_request(org: str, uuid: str) -> str:
    """The request that serves a file handed over to the person's signed-in page (issues/1247)."""
    return f'/api/organizations/{org}/files/{uuid}/contents'


FILES_API = 'files-api'   # the record's download_source for a file claude.ai's files API serves


@dataclass(frozen=True)
class Upload:
    """One file the person attached, as the conversation's record names it: its name; the asset the
    record addresses it at - the document original where one exists, else the image preview - and,
    where it addresses none, the file's uuid where the record says claude.ai's files API serves it."""
    name: str
    asset: str | None
    served: str | None

    def address(self, org: str | None) -> str | None:
        """The request that serves it to the signed-in page; None where the record gives no route, or
        the route needs the organization and none is given."""
        return self.asset or (file_request(org, self.served) if self.served and org else None)

    @property
    def routed(self) -> bool:
        return self.asset is not None or self.served is not None


def uploads_of(conversation: dict) -> list[Upload]:
    """Each file one conversation's record says the person attached - listed on one of the person's
    messages, never Claude's (issues/1307) - once by its uuid, in the record's order, under the name it
    is held at: the first upload of a name at the name, each later one at <stem>-v<n><ext>. An
    attachment carries its text inline (extracted_content) and is no upload."""
    out: list[Upload] = []
    seen: set[str] = set()
    uploads_of_name: dict[str, int] = {}
    for message in conversation.get('chat_messages') or []:
        if message.get('sender') != 'human':
            continue
        for item in message.get('files') or []:
            name, uuid = item.get('file_name'), item.get('file_uuid')
            if not name or uuid is not None and uuid in seen:
                continue
            if uuid is not None:
                seen.add(uuid)
            uploads_of_name[name] = uploads_of_name.get(name, 0) + 1
            asset = ((item.get('document_asset') or {}).get('url') or item.get('preview_url')
                     or (item.get('thumbnail_asset') or {}).get('url'))
            out.append(Upload(name if uploads_of_name[name] == 1 else revision_name(name, uploads_of_name[name]), asset,
                              uuid if not asset and item.get('download_source') == FILES_API else None))
    return out


def organization() -> str | None:
    """The account's organization, as corpus-yoga browser fetch last recorded it; None where no
    fetch has."""
    from account import record
    listing = record('claude')
    return json.loads(listing.read_text()).get('org') if listing.is_file() else None


@dataclass(frozen=True)
class Rebuilt:
    """What the rerun left for one revision in its chat's folder of data/output/claude/chat/rebuilt:
    its bytes, else why it cannot remake them."""
    data: bytes | None
    why: str | None


def rebuilt_in(chat: Path | None) -> dict[str, Rebuilt]:
    """Each revision the rerun left in a chat's folder, by its own name: its file's bytes, else the
    why its .error.txt holds."""
    out: dict[str, Rebuilt] = {}
    for path in sorted(chat.iterdir()) if chat is not None and chat.is_dir() else []:
        if path.is_file() and path.name.endswith(ERROR):
            out.setdefault(path.name.removesuffix(ERROR), Rebuilt(None, path.read_text().strip()))
        elif path.is_file():
            out[path.name] = Rebuilt(path.read_bytes(), None)
    return out


@dataclass(frozen=True)
class Placed:
    """One revision of a file handed over, against what its library directory holds: which
    revision of how many, the name its own is held under, whether the bare name is held, whether
    a capture was refused it, what the rerun left for it, and the names that hold it - its own,
    the bare name of a file handed over once, the rerun's remaking, or a file whose bytes it is."""
    handing: Handing
    n: int
    of: int
    own: str
    bare: bool
    level: bool
    refused: bool = False
    rebuilt: Rebuilt | None = None

    @property
    def rebuildable(self) -> bool:
        """Whether the rerun remade it."""
        return self.rebuilt is not None and self.rebuilt.data is not None

    @property
    def wanted(self) -> bool:
        """Whether a capture would fetch it: neither held nor refused."""
        return not self.level and not self.refused

    @property
    def to_rebuild(self) -> bool:
        """Whether the rerun owes it: refused, not held, and nothing the rerun left stands for it."""
        return not self.level and self.refused and self.rebuilt is None

    @property
    def lost(self) -> bool:
        """Whether nothing holds it: refused, and the rerun left why it cannot remake it."""
        return not self.level and self.refused and self.rebuilt is not None and self.rebuilt.data is None


def identified(store: Shelf, by_name: dict[str, list[Placed]]) -> dict[str, Placed | None]:
    """Each file the directory holds outside rebuilt/ and uncapturable/ whose bytes are a revision
    the rerun remade, by its path within the directory, with that revision - but for the bare
    name of a file handed over once, which is that revision by name; and each bare name of a file
    handed over more than once, with None where its bytes are none of them."""
    texts: dict[bytes, Placed] = {}
    for placings in by_name.values():
        for placing in placings:
            if placing.rebuilt is not None and placing.rebuilt.data is not None:
                texts.setdefault(placing.rebuilt.data, placing)
    sizes = {len(text) for text in texts}
    out: dict[str, Placed | None] = {}
    for within, path in store.files.items():
        if within.split('/', 1)[0] in (REBUILT, UNCAPTURABLE, REFUSED) and '/' in within:
            continue
        found = texts.get(path.read_bytes()) if path.stat().st_size in sizes else None
        if found is not None and found.own != path.name and not (found.of == 1 and path.name == found.handing.name):
            out[within] = found
        elif found is None and len(by_name.get(path.name, [])) > 1 and any(p.rebuildable for p in by_name[path.name]):
            out[within] = None
    return out


def placed(handings: list[Handing], store: Shelf, rebuilds: dict[str, Rebuilt] | None = None) -> dict[str, list[Placed]]:
    """Each file one conversation handed over, by the name it is written under, as its revisions
    placed against what its library directory holds: numbered across every path that handed the
    name over, in the order they were handed over, since the library holds files by name; a
    revision held at its own name, rebuilt, remade by the rerun - `rebuilds` what it left, by own
    name - or identified by its bytes is level, and a bare name is the one revision of a file
    handed over once; a revision whose refusal record stands was refused."""
    rebuilds = rebuilds or {}
    by_name: dict[str, list[Handing]] = {}
    for handing in handings:
        by_name.setdefault(handing.name, []).append(handing)
    first: dict[str, list[Placed]] = {}
    for name, revisions in by_name.items():
        bare = name in store.names
        first[name] = [Placed(handing, n, len(revisions), revision_name(name, n), bare,
                              revision_name(name, n) in store.names or revision_name(name, n) in store.rebuilt or bare and len(revisions) == 1
                              or (rebuilds.get(revision_name(name, n)) or Rebuilt(None, None)).data is not None,
                              revision_name(name, n) in store.refused, rebuilds.get(revision_name(name, n)))
                       for n, handing in enumerate(revisions, 1)]
    known = {placing.own for found in identified(store, first).values() if found is not None for placing in [found]}
    return {name: [Placed(p.handing, p.n, p.of, p.own, p.bare, p.level or p.own in known, p.refused, p.rebuilt) for p in placings]
            for name, placings in first.items()}


@dataclass
class Revision:
    """One revision of a file handed over that the library does not hold: its name, which revision
    of how many, when it was handed over, the address that serves it where the account's
    organization is recorded, and what each name read for it in the conversation's library
    directory holds."""
    title: str
    revision: str
    handed_over: str
    address: str | None
    standing: held.Standing


def lacking_revision(placing: Placed, org: str | None, read: 'Reading | None' = None) -> Revision:
    """A revision the library does not hold, with the names read for it and its address."""
    handing, name = placing.handing, placing.handing.name
    found = {placing.own: held.nothing(), name: facts.phrase('held, which revision unknown') if placing.bare else held.nothing()}
    if placing.to_rebuild and read is not None:
        found[refusal_name(placing.own)] = refusal_answer(read.at(refusal_name(placing.own)))
        found[rebuilt_name(placing.own)] = held.nothing()
    address = (facts.phrase('none - the record names no uuid') if handing.uuid is None
               else None if org is None else CLAUDE + file_request(org, handing.uuid))
    return Revision(name, facts.phrase('{n} of {of}', n=placing.n, of=placing.of), handing.at, address, held.Standing(found, False))


@dataclass(frozen=True)
class Reading:
    """One held conversation against its library directory: the directory, or the pattern that
    finds it where none is, what it holds, each file handed over, its revisions placed, and the
    paths within the directory the earlier revisions of a Doc it minted stand at."""
    uuid: str
    key: str
    directory: Path | None
    folder: Path
    store: Shelf
    by_name: dict[str, list[Placed]]
    kept: frozenset[str] = frozenset()
    staged: Path = tier.STAGE_INPUT   # the input tree a capture fetches the conversation's files into
    uploads: tuple[Upload, ...] = ()

    def placings(self) -> list[Placed]:
        return [placing for placings in self.by_name.values() for placing in placings]

    def wanted(self) -> list[Placed]:
        """The revisions a capture would fetch."""
        return [placing for placing in self.placings() if placing.wanted]

    def lacking(self) -> list[Placed]:
        """The revisions nothing holds that a capture would fetch or the rerun owes."""
        return [placing for placing in self.placings() if placing.wanted or placing.to_rebuild]

    def to_rebuild(self) -> list[Placed]:
        return [placing for placing in self.placings() if placing.to_rebuild]

    def refused(self) -> list[Placed]:
        """The revisions nothing holds, claude.ai refused, and the rerun cannot remake."""
        return [placing for placing in self.placings() if placing.lost]

    def identified(self) -> dict[str, Placed | None]:
        return identified(self.store, self.by_name)

    def uploads_lacking(self) -> list[Upload]:
        """The uploads nothing holds and no refusal answers."""
        return [upload for upload in self.uploads if upload.name not in self.store.files and upload.name not in self.store.refused]

    def uploads_unrouted(self) -> list[Upload]:
        """The uploads nothing holds that the record gives no route to."""
        return [upload for upload in self.uploads_lacking() if not upload.routed]

    def uploads_refused(self) -> list[Upload]:
        """The uploads nothing holds that claude.ai refused."""
        return [upload for upload in self.uploads if upload.name not in self.store.files and upload.name in self.store.refused]

    def unexplained(self) -> list[str]:
        """Each file the directory holds, by its path within it, that no record explains."""
        names = set(self.by_name) | {placing.own for placing in self.placings()} | {upload.name for upload in self.uploads}
        records = {name for placing in self.placings() for name in (refusal_name(placing.own), rebuilt_name(placing.own))} | {
            refusal_name(upload.name) for upload in self.uploads}
        known = {within for within, found in self.identified().items() if found is not None}
        return [within for within, path in self.store.files.items()
                if within not in records and within not in known and within not in self.kept and (within.split('/', 1)[0] in (REBUILT, UNCAPTURABLE, REFUSED) or path.name not in names)]

    def at(self, within: str) -> Path:
        """Where a path within the conversation's files stands: the file held there, wherever the
        store keeps it, else that path in its library directory."""
        return self.store.files.get(within) or (self.directory or self.folder) / within


def refused_revision(placing: Placed, read: Reading) -> Revision:
    """A revision a capture was refused and the rerun cannot remake, with the answer its record
    holds and why the rerun cannot remake it."""
    record = refusal_name(placing.own)
    kept = read.store.files.get(record)
    handing = placing.handing
    why = placing.rebuilt.why if placing.rebuilt is not None and placing.rebuilt.why else facts.phrase('no call the record holds writes its text')
    return Revision(handing.name, facts.phrase('{n} of {of}', n=placing.n, of=placing.of), handing.at, None,
                    held.Standing({record: refusal_answer(kept) if kept is not None else held.nothing(),
                                   rebuilt_name(placing.own): facts.phrase('not rebuildable - {why}', why=why)}, False))


def record_of(uuid: str, captures: Path) -> dict | None:
    """A conversation's held API capture, the record that holds its tool calls."""
    path = captures / uuid / f'{uuid}.json'
    record = json.loads(path.read_text()) if path.is_file() else None
    return record if isinstance(record, dict) else None


def reading(uuid: str, title: str, handings: list[Handing], library: Path | None, captures: Path = CAPTURES, kept: frozenset[str] = frozenset(),
            captured: Path = INPUT, staged: Path | None = tier.STAGE_INPUT, record: dict | None = None, rebuilt: Path | None = None) -> Reading:
    """A conversation's handings against what it holds: the files a capture fetched and a promote
    took into the stores, the ones a capture has fetched into the stage - which a capture fetches no
    more and the promote takes - where `staged` is given, and its library directory where `library`
    is; `record` is the conversation's API capture where the caller holds it, else the one held
    under `captures`; `rebuilt` is the chat's folder of data/output/claude/chat/rebuilt, whose
    files the rerun left, where it is given."""
    directory = find(uuid, library) if library is not None else None
    store = shelf(directory, uuid, *(root for root in (captured, staged) if root is not None))
    record = record if record is not None else record_of(uuid, captures)
    rebuilds = rebuilt_in(rebuilt) if handings else {}
    folder = directory or (library / f'*-{uuid[:8]}' if library is not None else rebuilt_root(OUTPUT, 'chat') / uuid)
    return Reading(uuid, f'{uuid[:8]} {title}'.rstrip(), directory, folder, store, placed(handings, store, rebuilds), kept,
                   staged if staged is not None else tier.STAGE_INPUT, tuple(uploads_of(record)) if record is not None else ())


def lacking_of(captures: Path = CAPTURES, exports: Path = EXPORTS, captured: Path = INPUT,
               staged: Path = tier.STAGE_INPUT) -> dict[str, dict[Path, int]]:
    """Each held conversation lacking a file a capture can fetch, by the conversation's uuid: each
    store directory that lacks one - its uploads', for each upload the record gives a route to, and
    its presented revisions', for each whose uuid the record names - with how many it lacks."""
    out: dict[str, dict[Path, int]] = {}
    for uuid, (title, handings) in conversations(captures, exports).items():
        read = reading(uuid, title, handings, None, captures, captured=captured, staged=staged)
        counts = {species_dir(captured, species, uuid): n for species, n in (
            (UPLOADED, sum(1 for upload in read.uploads_lacking() if upload.routed)),
            (PRESENTED, sum(1 for placing in read.wanted() if placing.handing.uuid is not None))) if n}
        if counts:
            out[uuid] = counts
    return out


def fetches(read: Reading, org: str | None) -> list[tuple[str, str, Path]]:
    """Each file a capture of the conversation fetches - the one work-list its offer names and the
    capture works: the request that serves it, the name it is held under, and the staged store
    directory it is deposited in - each upload the record routes, then each presented revision
    whose uuid the record names, where the organization addresses it."""
    uploads = [(address, upload.name, species_dir(read.staged, UPLOADED, read.uuid))
               for upload in read.uploads_lacking() for address in [upload.address(org)] if address is not None]
    presented = [(file_request(org, placing.handing.uuid), placing.own, species_dir(read.staged, PRESENTED, read.uuid))
                 for placing in read.wanted() if org is not None and placing.handing.uuid is not None]
    return uploads + presented


def fetch_act() -> facts.Would:
    """The fetch that records the account's organization, which addresses every file handed over."""
    return facts.Would(spell.line('browser', 'fetch', provider='claude'), {'claude account': 1})


def capture_act(read: Reading, org: str | None) -> facts.Would | None:
    """The capture that fetches the revisions one conversation lacks, over the paths it writes them
    at; none where no organization addresses them or none has a uuid."""
    names = {held.shown(directory / name, folder=False): 1 for _, name, directory in fetches(read, org)}
    return facts.Would(spell.line('browser', 'capture', provider='claude', id=read.uuid), names) if names else None


def rerun_inputs(uuid: str, image: str, captures: Path = CAPTURES, captured: Path = INPUT, record: dict | None = None) -> str:
    """The digest of what a chat's rerun reads: the image, the chat's held record - its API
    capture's bytes where one is held, else `record`, the bulk export's - and each upload held for
    it: what the rerun's output is a function of."""
    import hashlib
    digest = hashlib.sha256(image.encode() + b'\0')
    capture = captures / uuid / f'{uuid}.json'
    digest.update(capture.read_bytes() if capture.is_file() else json.dumps(record, sort_keys=True).encode() if record is not None else b'')
    held_uploads = species_dir(captured, UPLOADED, uuid)
    for path in sorted(held_uploads.iterdir()) if held_uploads.is_dir() else []:
        if path.is_file():
            digest.update(b'\0' + path.name.encode() + b'\0' + path.read_bytes())
    return digest.hexdigest()


def chat_folders(output: Path, uuid: str, dressing: dict[str, str]) -> list[Path]:
    """Each folder the rerun remakes for a chat: its refused revisions', and its sandbox's files'."""
    return [output / 'chat' / kind / folder_name(uuid, dressing) for kind in RERUN_KINDS]


def chat_label(output: Path, uuid: str, dressing: dict[str, str]) -> Path:
    """The chat's folders together, as the status names what the rerun owes the chat."""
    return output / 'chat' / '*' / folder_name(uuid, dressing)


def sandbox_at(output: Path, uuid: str, path: str, data: bytes | None, dressing: dict[str, str]) -> Path:
    """Where a file the chat's sandbox held at its end stands: under sandbox-output/<chat>/ by its
    path within the declared outputs folder, under sandbox-working/<chat>/ by its path within the
    declared home, else under unknown-kind/<chat>/ by its whole path - at that path with
    .error.txt appended where its bytes are untrusted."""
    import rerun
    said = rerun.declared()
    kind, within = next(((kind, path[len(root) + 1:]) for kind, root in ((SANDBOX_OUTPUT, said['outputs']), (SANDBOX_WORKING, said['home']))
                         if path.startswith(root + '/')), (UNKNOWN_KIND, path.lstrip('/')))
    at = output / 'chat' / kind / folder_name(uuid, dressing) / within
    return at if data is not None else at.with_name(at.name + ERROR)


def rerun_left(folders: list[Path]) -> str:
    """The digest of what a chat's folders hold: each file's kind of folder, name and bytes."""
    import hashlib
    digest = hashlib.sha256()
    for chat in folders:
        for path in sorted(chat.rglob('*')) if chat.is_dir() else []:
            if path.is_file() and path.name != '.DS_Store':
                digest.update(f'{chat.parent.name}/{path.relative_to(chat).as_posix()}'.encode() + b'\0' + path.read_bytes() + b'\0')
    return digest.hexdigest()


def record_rerun(uuid: str, read: str, folders: list[Path], inputs: Path = RERUN_INPUTS) -> None:
    """Record what a chat's rerun here read, and what its folders held after it."""
    inputs.mkdir(parents=True, exist_ok=True)
    (inputs / uuid).write_text(f'{read}\n{rerun_left(folders)}\n')


def rerun_covers(captures: Path = CAPTURES, exports: Path = EXPORTS, captured: Path = INPUT) -> dict[str, tuple[dict, list[Placed]]]:
    """Each held chat the rerun covers, by its uuid: its record - the API capture where one is
    held, else the bulk export's - with its refused revisions, each a revision a capture was
    refused whose refusal data/input holds; a chat is covered where it has one, or where its record
    holds a call the rerun repeats."""
    import rerun
    import revision
    held_records = revision.records(captures, exports)
    out: dict[str, tuple[dict, list[Placed]]] = {}
    for uuid, (title, handings) in sorted(conversations(captures, exports).items()):
        record = held_records.get(uuid)
        if record is None:
            continue
        read = reading(uuid, title, handings, None, captures, captured=captured, staged=None, record=record)
        wanted = [placing for placing in read.placings() if not placing.level and placing.refused]
        if wanted or rerun.touches(record):
            out[uuid] = (record, wanted)
    return out


def rerun_owed(dressing: dict[str, str], image: str, captures: Path = CAPTURES, exports: Path = EXPORTS, captured: Path = INPUT,
               output: Path = OUTPUT, inputs: Path = RERUN_INPUTS, only: str | None = None) -> dict[Path, dict[str, int]]:
    """What the rerun owes each chat it covers - the chat `only` names, where it names one: never
    rerun here, where no rerun has recorded what it read; rerun from other inputs, where the image,
    the record or an upload has changed since; not standing, each refused revision whose file and
    .error.txt are both absent from its folder of rebuilt/; else not what the last rerun here left,
    where the chat's folders hold other files or bytes than it recorded; and each folder holding a
    file the rerun no longer makes, with how many, as no longer rebuilt."""
    out: dict[Path, dict[str, int]] = {}
    root = rebuilt_root(output, 'chat')
    named: set[Path] = set()
    covered: set[str] = set()
    for uuid, (record, wanted) in rerun_covers(captures, exports, captured).items():
        if only is not None and uuid != only:
            continue
        covered.add(folder_name(uuid, dressing))
        folder = root / folder_name(uuid, dressing)
        label = chat_label(output, uuid, dressing)
        named.update(path for placing in wanted for path in (folder / placing.own, folder / (placing.own + ERROR)))
        recorded = (inputs / uuid).read_text().split() if (inputs / uuid).is_file() else None
        absent = sum(1 for placing in wanted if not (folder / placing.own).is_file() and not (folder / (placing.own + ERROR)).is_file())
        if recorded is None:
            out[label] = {facts.phrase('never rerun here'): 1}
        elif recorded[0] != rerun_inputs(uuid, image, captures, captured, record):
            out[label] = {facts.phrase('rerun from other inputs'): 1}
        elif absent:
            out[folder] = {facts.phrase('not standing'): absent}
        elif recorded[1:] != [rerun_left(chat_folders(output, uuid, dressing))]:
            out[label] = {facts.phrase('not what the last rerun here left'): 1}
    stale = facts.phrase('no longer rebuilt')
    for kind in RERUN_KINDS:
        within = output / 'chat' / kind
        within = within / folder_name(only, dressing) if only is not None else within
        for path in sorted(within.rglob('*')) if within.is_dir() else []:
            chat = path.relative_to(output / 'chat' / kind).parts[0] if path.is_relative_to(output / 'chat' / kind) else ''
            gone = path not in named if kind == REBUILT else chat not in covered
            if path.is_file() and path.name != '.DS_Store' and gone:
                said = out.setdefault(path.parent, {})
                said[stale] = said.get(stale, 0) + 1
    return out


def chat_reruns(dressing: dict[str, str], rerun_chat, captures: Path = CAPTURES, exports: Path = EXPORTS,
                captured: Path = INPUT, output: Path = OUTPUT, image: str = '') -> tuple[dict[Path, bytes], dict[str, tuple[str, list[Path]]]]:
    """What the rerun writes for each chat it covers (issues/1318, issues/1335, issues/1314): each
    refused revision's bytes as the chat's calls rerun leave them, at rebuilt/<chat>/<stem>-v<n><ext>,
    and each file the chat's calls made or changed that its sandbox held at the chat's end, where
    sandbox_at places it - each else why not, at that path with .error.txt appended. `rerun_chat`
    reruns one conversation's record, the chats taken one at a time; with each chat rerun, by its
    uuid, the digest of what it read and its folders."""
    out: dict[Path, bytes] = {}
    read_inputs: dict[str, tuple[str, list[Path]]] = {}
    for uuid, (record, wanted) in rerun_covers(captures, exports, captured).items():
        result = rerun_chat(record, species_dir(captured, UPLOADED, uuid))
        read_inputs[uuid] = (rerun_inputs(uuid, image, captures, captured, record), chat_folders(output, uuid, dressing))
        for placing in wanted:
            got = result.given.get(placing.handing.uuid) if placing.handing.uuid else None
            data = got.data if got is not None else None
            why = got.why if got is not None else facts.phrase('no call the record holds writes its text')
            out[rebuilt_at(output, 'chat', uuid, placing.own, data, dressing)] = data if data is not None else f'{why}\n'.encode()
        for path, made in result.left.items():
            out[sandbox_at(output, uuid, path, made.data, dressing)] = made.data if made.data is not None else f'{made.why}\n'.encode()
    return out, read_inputs


def write_reruns(reruns: dict[Path, bytes], read_inputs: dict[str, tuple[str, list[Path]]], output: Path = OUTPUT,
                 inputs: Path = RERUN_INPUTS) -> dict[str, str | None]:
    """Make each of the chat side's folders the rerun remakes hold exactly the rerun's files, in
    place - a file the same up to the declared latitude standing untouched - and record what each
    chat's rerun read; each file that stood before, by its path within the chat side, with how the
    rerun's differs, or None where it is the same up to the latitude."""
    import rerun
    side = output / 'chat'
    why: dict[str, str | None] = {}
    for kind in RERUN_KINDS:
        root = side / kind
        files = {path.relative_to(root).as_posix(): data for path, data in reruns.items() if path.is_relative_to(root)}
        why.update({f'{kind}/{name}': rerun.difference((root / name).read_bytes(), files[name], name) for name in files if (root / name).is_file()})
        if files or root.is_dir():
            folder.reconcile(root, files, same=lambda name, held_bytes, data: rerun.difference(held_bytes, data, name) is None)
    for uuid, (digest, chats) in read_inputs.items():
        record_rerun(uuid, digest, chats, inputs)
    return why


def rebuilds(captures: Path = CAPTURES, exports: Path = EXPORTS, captured: Path = INPUT, output: Path = OUTPUT,
             store: Path | None = None, pages: tuple[list, dict[str, str]] | None = None) -> dict[Path, str]:
    """What corpus-yoga browser rebuild writes without the rerun, by path: each page version a
    session's record rebuilds; `pages` is what publish.here reads - the owed page versions and the
    dressing that names each folder - read from the room where none is given."""
    import publish
    page_owing, dressed = pages if pages is not None else publish.here()
    return publish.rebuilds(page_owing, dressed, output, captured)


def rebuild_act(tree: dict[Path, str], output: Path = OUTPUT, within: Path | None = None,
                owed: dict[Path, dict[str, int]] | None = None) -> facts.Would | None:
    """The rebuild over each folder of its output - or of `within` alone - whose files would change,
    read by content: how many it would write that are not standing or stand with other bytes, and how many
    standing there it no longer rebuilds; and each rerun folder `owed` names, with why."""
    changes: dict[str, dict[str, int]] = {held.shown(folder): dict(why) for folder, why in (owed or {}).items()}

    def note(path: Path, change: str) -> None:
        said = changes.setdefault(held.shown(path.parent), {})
        said[change] = said.get(change, 0) + 1
    for path, text in sorted(tree.items()):
        if within is not None and not path.is_relative_to(within):
            continue
        if not path.is_file():
            note(path, facts.phrase('not standing'))
        elif path.read_bytes() != text.encode():
            note(path, facts.phrase('other bytes'))
    root = rebuilt_root(output, 'code')
    for path in sorted(root.rglob('*')) if root.is_dir() else []:
        if path.is_file() and path.name != '.DS_Store' and path not in tree and (within is None or path.is_relative_to(within)):
            note(path, facts.phrase('no longer rebuilt'))
    return facts.Would(spell.line('browser', 'rebuild'), changes) if changes else None


def write_rebuilds(tree: dict[Path, str], output: Path = OUTPUT) -> None:
    """Make the code side's rebuilt folder hold exactly the tree, in place: a file rebuilt to the
    same bytes stands untouched, one with other bytes is written over, and one no longer rebuilt
    goes - never the folder deleted and made again, which a synced folder answers with copies of
    the deleted files beside the new ones."""
    root = rebuilt_root(output, 'code')
    files = {path.relative_to(root).as_posix(): text for path, text in tree.items() if path.is_relative_to(root)}
    if files or root.is_dir():
        folder.reconcile(root, files)


def unaddressed(read: Reading, org: str | None) -> bool:
    """Whether a revision the conversation lacks waits on the organization to be addressed."""
    return org is None and any(placing.handing.uuid is not None for placing in read.wanted())


@dataclass
class Status:
    """Bare corpus-yoga library: what the records say Claude handed over, against what the
    library holds - each conversation lacking a file in one line, and each file it holds that no
    record explains - with the capture of each conversation over the revisions it lacks."""
    library: str = facts.named('library')
    lacking: dict[str, str] | str | None = None
    uncapturable: dict[str, str] | None = None
    unexplained: dict[str, str] | str | None = None
    docs: dict[str, str] | None = None
    published: dict[str, str] | None = None
    acts: facts.Acts | None = None


def status_facts(captures: Path = CAPTURES, exports: Path = EXPORTS, library: Path = LIBRARY, org: str | None = None,
                 pages: tuple[list, dict[str, str]] | None = None, store: Path | None = None, captured: Path = INPUT,
                 staged: Path = tier.STAGE_INPUT, output: Path = OUTPUT, image: str | None = None, inputs: Path = RERUN_INPUTS) -> Status:
    """The library's status over the records and library given; `pages` is what publish.here
    reads - the versions owed and the dressing - read from the room where none is given; `store`
    is the Doc store, the room's where none is given; `output` is where the rebuild remakes its
    revisions; `image` is the sandbox image standing here, the rerun owed only where one is."""
    import publish
    import revision
    owing = revision.owed(captures, exports, store)
    kept = revision.kept_by_chat(owing)
    page_owing, dressed = pages if pages is not None else publish.here()
    revisions = names = held_names = handing_conversations = 0
    lacking_by_conversation: dict[str, str] = {}
    refused_by_conversation: dict[str, str] = {}
    unexplained_by_conversation: dict[str, str] = {}
    acts: list[facts.Would] = []
    waits = False
    found: set[Path] = set()
    for uuid, (title, handings) in sorted(conversations(captures, exports).items(), key=lambda kv: kv[0]):
        read = reading(uuid, title, handings, library, captures, kept.get(uuid, frozenset()), captured, staged,
                       rebuilt=rebuilt_root(output, 'chat') / folder_name(uuid, dressed))
        if read.directory is not None:
            found.add(read.directory)
        if read.by_name:
            handing_conversations += 1
        missing_files = 0
        for placings in read.by_name.values():
            names += 1
            revisions += len(placings)
            if placings[0].bare or any(placing.level for placing in placings):
                held_names += 1
            else:
                missing_files += 1
        lacking = read.lacking()
        uploads = [upload for upload in read.uploads_lacking() if upload.routed]
        missing = ([facts.phrase('{missing_files} of {files} files missing - {missing} of {revisions} revisions',
                                 missing_files=missing_files, files=len(read.by_name), missing=len(lacking),
                                 revisions=sum(len(placings) for placings in read.by_name.values()))] if lacking else []) + (
                   [facts.phrase('{missing} of {uploads} upload(s) missing', missing=len(uploads), uploads=len(read.uploads))] if uploads else [])
        if missing:
            lacking_by_conversation[read.key] = functools.reduce(lambda one, other: facts.phrase('{one} - {other}', one=one, other=other), missing)
        uncapturable = ([facts.phrase("{n} revision(s) refused - claude.ai's answer to each stands in {folder}",
                                      n=len(read.refused()), folder=held.shown(read.at(refusal_name(read.refused()[0].own)).parent))] if read.refused() else []) + (
                        [facts.phrase("{n} upload(s) refused - claude.ai's answer to each stands in {folder}",
                                      n=len(read.uploads_refused()), folder=held.shown(read.at(refusal_name(read.uploads_refused()[0].name)).parent))]
                        if read.uploads_refused() else []) + (
                        [facts.phrase('{n} upload(s) the record gives no route to - {names}', n=len(read.uploads_unrouted()),
                                      names=', '.join(upload.name for upload in read.uploads_unrouted()))] if read.uploads_unrouted() else [])
        if uncapturable:
            refused_by_conversation[read.key] = functools.reduce(lambda one, other: facts.phrase('{one}; {other}', one=one, other=other), uncapturable)
        waits = waits or unaddressed(read, org)
        act = capture_act(read, org)
        if act is not None:
            acts.append(act)
        if read.unexplained():
            unexplained_by_conversation[read.key] = facts.phrase('{n} held, which no record explains', n=len(read.unexplained()))
    for directory in sorted(d for d in library.iterdir() if d.is_dir() and d not in found) if library.is_dir() else []:
        unheld = shelf(directory).files
        if unheld:
            unexplained_by_conversation[directory.name] = facts.phrase('{n} held - no record holds its conversation', n=len(unheld))
    recorded = {read_uuid for read_uuid in conversations(captures, exports)}
    unrecorded = sorted({d.name for root in (captured, staged) for species in (UPLOADED, PRESENTED, REFUSED)
                         for d in (species_dir(root, species, '').iterdir() if species_dir(root, species, '').is_dir() else []) if d.is_dir() and d.name not in recorded})
    for uuid in unrecorded:
        unheld = shelf(None, uuid, captured, staged).files
        if unheld:
            unexplained_by_conversation[uuid] = facts.phrase('{n} held - no record holds its conversation', n=len(unheld))
    if waits:
        acts.append(fetch_act())
    docs = revision.standing(owing, dressed, output)
    collating = revision.collate_act(owing, dressed, output)
    if collating is not None:
        acts.append(collating)
    published, page_acts = publish.standing(page_owing, dressed, output, captured, staged)
    acts += page_acts
    tree = publish.rebuilds(page_owing, dressed, output, captured)
    rebuilding = rebuild_act(tree, output, owed=rerun_owed(dressed, image, captures, exports, captured, output, inputs) if image else None)
    if rebuilding is not None:
        acts.append(rebuilding)
    said = facts.phrase('{held} of {names} files held by name - {revisions} revisions handed over in {conversations} conversations',
                        held=held_names, names=names, revisions=revisions, conversations=handing_conversations)
    return Status(said, lacking_by_conversation or facts.phrase('none'), refused_by_conversation or None, unexplained_by_conversation or facts.phrase('none'),
                  docs or None, published or None, facts.Acts(tuple(acts)) if acts else None)


@dataclass
class Conversation:
    """One held conversation asked after: its library directory, said once; each revision it
    lacks, by the file's uuid, with the names read for it there; the files it holds that no record
    explains; and the capture that fetches what it lacks, or the fetch that addresses it."""
    conversation: str
    folder: str
    lacking: dict[str, Revision] | str
    uncapturable: dict[str, Revision] | None = None
    identified: dict[str, str] | None = None
    unexplained: list[str] | None = None
    act: facts.Would | facts.Acts | None = None


@dataclass
class Unresolved:
    """A prefix that names no one held conversation."""
    conversation: facts.Finding


def conversation_facts(prefix: str, captures: Path = CAPTURES, exports: Path = EXPORTS, library: Path = LIBRARY,
                       org: str | None = None, store: Path | None = None, captured: Path = INPUT, staged: Path = tier.STAGE_INPUT,
                       output: Path = OUTPUT, dressed: dict[str, str] | None = None, image: str | None = None,
                       inputs: Path = RERUN_INPUTS) -> Conversation | Unresolved:
    """One conversation's revisions; `dressed` names the rebuild's folders, the room's where none is given."""
    held_conversations = conversations(captures, exports)
    named = [uuid for uuid in held_conversations if uuid.startswith(prefix)]
    if len(named) != 1:
        return Unresolved(facts.Finding(facts.phrase('{id} names {n} held conversation(s) - a prefix names exactly one', id=prefix, n=len(named))))
    title, handings = held_conversations[named[0]]
    import revision
    owing = revision.owed(captures, exports, store)
    kept = revision.kept_by_chat(owing).get(named[0], frozenset())
    dressed = dressed if dressed is not None else dressing(MARKDOWN)
    folder = rebuilt_root(output, 'chat') / folder_name(named[0], dressed)
    read = reading(named[0], title, handings, library, captures, kept, captured, staged, rebuilt=folder)
    by = lambda placing: placing.handing.uuid or facts.phrase('no uuid in the record - {name} at {at}', name=placing.handing.name, at=placing.handing.at)  # noqa: E731
    revisions = {by(placing): lacking_revision(placing, org, read) for placing in read.lacking()}
    refused = {by(placing): refused_revision(placing, read) for placing in read.refused()}
    which = lambda placing: facts.phrase('{name}, revision {n} of {of}', name=placing.handing.name, n=placing.n, of=placing.of)  # noqa: E731
    known = {within: which(found) if found is not None else facts.phrase('none of the {n} revisions rebuilt', n=sum(p.rebuildable for p in read.by_name[Path(within).name]))
             for within, found in read.identified().items()}
    acts = [act for act in (capture_act(read, org) or (fetch_act() if unaddressed(read, org) else None),
                            rebuild_act({}, output, folder, rerun_owed(dressed, image, captures, exports, captured, output, inputs, named[0]) if image else None))
            if act is not None]
    act = acts[0] if len(acts) == 1 else facts.Acts(tuple(acts)) if acts else None
    return Conversation(read.key, held.shown(read.folder), revisions or facts.phrase('none'), refused or None, known or None,
                        read.unexplained() or None, act)


def main() -> int:
    asked = command_parser('library').parse_args().id
    import sandbox
    image = sandbox.tag() if sandbox.answers() and sandbox.stands() else None
    if asked is None:
        facts.say_standing(status_facts(org=organization(), image=image))
        return 0
    said = conversation_facts(asked, org=organization(), image=image)
    facts.say_standing(said)
    return 1 if isinstance(said, Unresolved) else 0


if __name__ == '__main__':
    sys.exit(main())
