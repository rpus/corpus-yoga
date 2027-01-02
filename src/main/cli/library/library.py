"""
library.py (corpus-yoga library) - the files Claude handed over in claude.ai conversations, as the
held records name them, against what holds them (issues/1245), and the folders data/output gives
each conversation.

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
refused a revision under download-refusal, at <stem>-v<n><ext>.txt, no copy of it. A bare name
held is that revision where the name was handed over once, and held, which revision unknown,
where more than once. A file any other name holds whose bytes are a revision the record rebuilds
is that revision, identified. Nothing here fetches: the capture of each conversation lacking a
revision is offered under now:, and corpus-yoga browser rebuild, which remakes
data/output/claude/{chat,code}/rebuilt/ whole from what data/input holds - each refused revision
the record rebuilds at rebuilt/<chat>/<stem>-v<n><ext>, each it does not at that path with
.error.txt appended, holding why (issues/1313) - wherever what it would write differs from what
stands, read by content. A capture and the store read nothing under data/output.

A conversation's folder under data/output is keyed by identity with presentation as dressing:
<ordinal>-<slug>-<uuid8>, where <uuid8> (the first 8 hex digits of the conversation uuid) is the
resolution key and <ordinal>-<slug> the corpus's presentation name - carried for humans (listings
read and sort in conversation order) but never trusted by machines: ordinals renumber whenever the
corpus changes, so dir_for() refreshes the dressing to the current numbering every time a
consumer touches the folder. Ordinals and slugs contain no hyphens (slug() maps non-alphanumerics
to '_'), so the final hyphen always delimits the uuid8. Resolution is always by uuid8 suffix (glob
"*-<uuid8>"), never by dressing. The naming vintages this recognises are recorded as data:
rsc/naming/library_dir_vintages.csv.
"""
import functools
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple, TYPE_CHECKING
from declared_parser import command_parser
import chat_record
import facts
import folder
import held
import spell
import tier  # the tiers, one home (issues/702)

if TYPE_CHECKING:
    import rerun

REPO = tier.REPO
INPUT = tier.DATA / 'input'
OUTPUT = tier.DATA / 'output' / 'claude'
MARKDOWN = tier.DATA / 'output' / 'markdown'   # what the verbs remake from claude.ai's chats and sessions, each kind in its folder (issues/1301)
UPLOADED, PRESENTED, REFUSED = 'uploaded-file', 'presented-file', 'download-refusal'   # the stores a capture keeps a conversation's files in, one per species
SUGGESTED = 'suggested-revision'   # the store of the copies the person saved, each under the revision it is of


def species_dir(root: Path, species: str, uuid: str, side: str = 'chat') -> Path:
    """Where an input tree - data/input, or the stage's - keeps one conversation's files of a
    species: claude/<side>/<species>/<uuid>."""
    return root / 'claude' / side / species / uuid
def find(uuid: str, root: Path) -> Path | None:
    """The existing folder for this conversation under root, or None. Recognises the
    canonical suffix form AND the short-lived 2026-07-05 uuid8-PREFIX vintage
    ("<uuid8>-<slug>"), so a folder made at that vintage heals on first touch
    (dir_for renames whatever find returns) instead of silently duplicating.
    (No false positives either way: an ordinal prefix is 2-3 digits, never 8 hex + '-';
    a slug tail would have to equal this conversation's uuid8 exactly.)"""
    if not root.is_dir():
        return None
    hits = sorted(root.glob(f'*-{uuid[:8]}')) or sorted(root.glob(f'{uuid[:8]}-*'))
    return hits[0] if hits else None


def canonical_dir(uuid: str, dressing: str, root: Path) -> Path:
    """The folder a conversation's files are placed in under root: its dressing, then its uuid8."""
    return root / f'{dressing}-{uuid[:8]}'


def store_copies(store: Path, dressing: dict[str, str], root: Path) -> dict[str, Path]:
    """Each file a file store holds at <store>/<conversation uuid>/<path>, by where pipeline collate
    copies it under root: <conversation folder>/<path>, the folder named as canonical_dir names it."""
    out: dict[str, Path] = {}
    for conversation in sorted(store.iterdir()) if store.is_dir() else []:
        if not conversation.is_dir():
            continue
        within = canonical_dir(conversation.name, dressing.get(conversation.name, ''), root)
        for path in sorted(conversation.rglob('*')):
            if path.is_file() and path.name != '.DS_Store':
                out[(within / path.relative_to(conversation)).relative_to(root).as_posix()] = path
    return out


def copies_owed(dressing: dict[str, str], captured: Path = INPUT, output: Path = OUTPUT) -> dict[str, dict[str, int]]:
    """Each folder of each file store's copy under data/output whose files the collate would change
    (issues/1348): how many copies are not standing, how many stand with other bytes, and how many
    stand that no held file gives."""
    import account
    changes: dict[str, dict[str, int]] = {}
    for unit in account.file_units():
        address = account.declared_store(unit)
        root = output.parent / address
        copies = store_copies(captured / address, dressing, root)
        for name, source in copies.items():
            path = root / name
            change = (facts.phrase('not standing') if not path.is_file() else
                      facts.phrase('other bytes') if path.read_bytes() != source.read_bytes() else None)
            if change is not None:
                said = changes.setdefault(held.shown(root / Path(name).parts[0]), {})
                said[change] = said.get(change, 0) + 1
        for path in sorted(root.rglob('*')) if root.is_dir() else []:
            if path.is_file() and path.name != '.DS_Store' and path.relative_to(root).as_posix() not in copies:
                said = changes.setdefault(held.shown(root / path.relative_to(root).parts[0]), {})
                gone = facts.phrase('no held file gives it')
                said[gone] = said.get(gone, 0) + 1
    return changes


def dir_for(uuid: str, dressing: str, root: Path) -> Path:
    """The folder for this conversation under root, renamed to carry the CURRENT
    presentation dressing (the corpus's "<ordinal>-<slug>" name) if it exists
    under stale dressing; else the path a new one should be created at."""
    canonical = canonical_dir(uuid, dressing, root)
    existing = find(uuid, root)
    if existing is None:
        return canonical
    if existing != canonical:
        existing.rename(canonical)  # dressing refresh — identity (the suffix) unchanged
    return canonical


def dressed_otherwise(uuid: str, root: Path) -> Path | None:
    """The conversation's folder under root whatever its dressing, by its uuid8 suffix alone."""
    return next(iter(sorted(root.glob(f'*-{uuid[:8]}'))), None) if root.is_dir() else None


def misnamed(names: dict[str, str], root: Path) -> dict[str, Path]:
    """Each conversation whose folder stands under root by another name than its own, with its own."""
    own = {uuid: canonical_dir(uuid, name, root) for uuid, name in names.items()}
    return {uuid: folder for uuid, folder in own.items() if not folder.is_dir() and dressed_otherwise(uuid, root) is not None}


def redress(names: dict[str, str], root: Path) -> int:
    """Give each folder standing under root its conversation's current name, its files untouched: how
    many were renamed."""
    stale = misnamed(names, root)
    for uuid in stale:
        dir_for(uuid, names[uuid], root)
    return len(stale)


def dressing(markdown: Path) -> dict[str, str]:
    """Each conversation's dressing, "<ordinal>-<slug>", by its uuid: the name of its markdown
    file in its own channel of the corpus under `markdown`, where the collate names it - so that a
    Claude Code session's folder reads as its file in claude/code/conversations does, and no
    chat captured renumbers it; {} where no corpus stands."""
    if not markdown.is_dir():
        return {}
    from markdown_projection import corpus_index
    return {cid: stem.rsplit('/', 1)[-1].removesuffix(f'-{cid[:8]}') for _n, stem, _title, cid in corpus_index(str(markdown))}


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
RERUN_INPUTS = tier.verb_cache('browser', 'rebuild')   # the digest of what each chat's last rerun read here, by the chat's uuid
REFUSAL = '.txt'
SUGGESTION = '.suggestion.txt'   # appended to the path of a revision the person suggested a copy of, holding the verdict on it
WORKING = '.working.txt'   # appended to the path of a remade revision that rests on a call undone, holding which and why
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
    conversation's files - an upload or a revision Claude presented at its name, claude.ai's answer
    to a refused revision at download-refusal/<stem>-v<n><ext>.txt; the names held outside
    download-refusal/; and the names refused."""
    files: dict[str, Path] = field(default_factory=dict)
    names: frozenset[str] = frozenset()
    refused: frozenset[str] = frozenset()


def shelf(uuid: str, *roots: Path, side: str = 'chat') -> Shelf:
    """What one conversation's files are: each store a capture keeps them in under each input tree
    given - data/input's, where a promote took them, and the stage's, where a capture is to see what
    it has fetched already - a path within a later one read over the same path within an earlier."""
    sources = [(species_dir(root, species, uuid, side), f'{REFUSED}/' if species == REFUSED else '')
               for root in roots for species in (UPLOADED, PRESENTED, REFUSED)]
    files = {prefix + p.relative_to(base).as_posix(): p for base, prefix in sources if base.is_dir()
             for p in sorted(base.rglob('*')) if p.is_file()}
    if not files:
        return Shelf()
    refusal = lambda within: within.startswith(f'{REFUSED}/')  # noqa: E731
    return Shelf(files,
                 frozenset(p.name for within, p in files.items() if not refusal(within)),
                 frozenset(within.split('/', 1)[1].removesuffix(REFUSAL) for within in files
                           if refusal(within) and within.endswith(REFUSAL)))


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


def rebuilt_name(own: str) -> str:
    """Where a revision rebuilt from the held record stands within the conversation's files."""
    return f'{REBUILT}/{own}'


SETTLING = frozenset({403, 404, 410})   # the statuses that say claude.ai will not serve a file: any other, as a server's error or a dropped connection, may pass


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
    record addresses the original at, where it does; else the file's uuid, by which claude.ai's files
    API may serve the original; the address of its preview - another image, smaller and of a format
    of its own (issues/1274) - and the original's size, where the record gives them."""
    name: str
    asset: str | None
    served: str | None
    preview: str | None = None
    size: int | None = None

    def address(self, org: str | None) -> str | None:
        """The request that serves the original to the signed-in page; None where the record gives no route, or
        the route needs the organization and none is given."""
        return self.asset or (file_request(org, self.served) if self.served and org else None)

    @property
    def routed(self) -> bool:
        return self.asset is not None or self.served is not None

    def original(self, path: Path) -> bool:
        """Whether a file held under its name is the one attached, by the size the record gives: a file
        of another size is claude.ai's preview, which an earlier capture wrote there (issues/1274)."""
        return self.preview is None or self.size is None or path.stat().st_size == self.size


PREVIEW = '.preview'   # what follows an upload's name in its preview's, before the preview's own format


def image_format(data: bytes) -> str:
    """The suffix of the format an image's bytes declare."""
    signs = ((b'\x89PNG', '.png'), (b'\xff\xd8', '.jpeg'), (b'GIF8', '.gif'))
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return '.webp'
    return next((suffix for sign, suffix in signs if data.startswith(sign)), '.bin')


def misnamed_previews(captured: Path = INPUT, captures: Path = CAPTURES) -> list[tuple[Path, Path]]:
    """Each preview the store of uploads holds under the name of the original (issues/1274), with the
    name that says which it is: what rsc/migration/1274.sh moves."""
    out = []
    root = species_dir(captured, UPLOADED, '')
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        for upload in [upload for _, record in chat_record.captured_one(folder.name, captures) for upload in uploads_of(record)]:
            path = folder / upload.name
            if path.is_file() and not upload.original(path):
                out.append((path, folder / f'{upload.name}{PREVIEW}{image_format(path.read_bytes())}'))
    return out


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
            asset = (item.get('document_asset') or {}).get('url')
            preview = None if asset else item.get('preview_url') or (item.get('thumbnail_asset') or {}).get('url')
            out.append(Upload(name if uploads_of_name[name] == 1 else revision_name(name, uploads_of_name[name]), asset,
                              uuid if not asset and (preview or item.get('download_source') == FILES_API) else None, preview, item.get('size_bytes')))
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
        elif path.is_file() and not path.name.endswith((SUGGESTION, WORKING)):
            out[path.name] = Rebuilt(path.read_bytes(), None)
    return out


@dataclass(frozen=True)
class Placed:
    """One revision of a file handed over, against what the stores hold: which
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
    """Each file the stores hold outside download-refusal/ whose bytes are a revision the rerun
    remade, by its path within the conversation's files, with that revision - but for the bare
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
        if within.startswith(f'{REFUSED}/'):
            continue
        found = texts.get(path.read_bytes()) if path.stat().st_size in sizes else None
        if found is not None and found.own != path.name and not (found.of == 1 and path.name == found.handing.name):
            out[within] = found
        elif found is None and len(by_name.get(path.name, [])) > 1 and any(p.rebuildable for p in by_name[path.name]):
            out[within] = None
    return out


def placed(handings: list[Handing], store: Shelf, rebuilds: dict[str, Rebuilt] | None = None) -> dict[str, list[Placed]]:
    """Each file one conversation handed over, by the name it is written under, as its revisions
    placed against what the stores hold: numbered across every path that handed the name over, in
    the order they were handed over, since a store holds files by name; a revision held at its own
    name, remade by the rerun - `rebuilds` what it left, by own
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
                              revision_name(name, n) in store.names or bare and len(revisions) == 1
                              or (rebuilds.get(revision_name(name, n)) or Rebuilt(None, None)).data is not None,
                              revision_name(name, n) in store.refused, rebuilds.get(revision_name(name, n)))
                       for n, handing in enumerate(revisions, 1)]
    known = {placing.own for found in identified(store, first).values() if found is not None for placing in [found]}
    return {name: [Placed(p.handing, p.n, p.of, p.own, p.bare, p.level or p.own in known, p.refused, p.rebuilt) for p in placings]
            for name, placings in first.items()}


@dataclass
class Revision:
    """One revision of a file handed over that nothing holds: its name, which revision
    of how many, when it was handed over, the address that serves it where the account's
    organization is recorded, and what each name read for it holds."""
    title: str
    revision: str
    handed_over: str
    address: str | None
    standing: held.Standing


def lacking_revision(placing: Placed, org: str | None, read: 'Reading | None' = None) -> Revision:
    """A revision nothing holds, with the names read for it and its address."""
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
    """One held conversation against what holds its files: its folder of the rerun's revisions,
    what the stores hold, each file handed over, and its revisions placed."""
    uuid: str
    key: str
    folder: Path
    store: Shelf
    by_name: dict[str, list[Placed]]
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
        """The uploads nothing holds and no refusal answers, and those whose original claude.ai refused
        and whose preview is neither held nor refused."""
        return [upload for upload in self.uploads if upload.name not in self.store.files
                and (upload.name not in self.store.refused or upload.preview is not None and self.preview_held(upload) is None
                     and upload.name + PREVIEW not in self.store.refused)]

    def preview_held(self, upload: Upload) -> str | None:
        """The name an upload's preview is held under, which says it is one."""
        return next((name for name in self.store.files if name.startswith(f'{upload.name}{PREVIEW}.')), None)

    def uploads_previewed(self) -> list[Upload]:
        """The uploads whose name a file of another size than the original's holds: a preview."""
        return [upload for upload in self.uploads if upload.name in self.store.files and not upload.original(self.store.files[upload.name])]

    def uploads_unrouted(self) -> list[Upload]:
        """The uploads nothing holds that the record gives no route to."""
        return [upload for upload in self.uploads_lacking() if not upload.routed]

    def uploads_refused(self) -> list[Upload]:
        """The uploads nothing holds that claude.ai refused."""
        return [upload for upload in self.uploads if upload.name not in self.store.files and upload.name in self.store.refused]

    def unexplained(self) -> list[str]:
        """Each file the stores hold, by its path within the conversation's files, that no record explains."""
        names = set(self.by_name) | {placing.own for placing in self.placings()} | {upload.name for upload in self.uploads} | {
            held_name for upload in self.uploads for held_name in [self.preview_held(upload)] if held_name is not None}
        records = {name for placing in self.placings() for name in (refusal_name(placing.own), rebuilt_name(placing.own))} | {
            refusal_name(name) for upload in self.uploads for name in (upload.name, upload.name + PREVIEW)}
        known = {within for within, found in self.identified().items() if found is not None}
        return [within for within, path in self.store.files.items()
                if within not in records and within not in known and (within.startswith(f'{REFUSED}/') or path.name not in names)]

    def at(self, within: str) -> Path:
        """Where a path within the conversation's files stands: the file held there, wherever the
        store keeps it, else that path in its folder."""
        return self.store.files.get(within) or self.folder / within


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


def reading(uuid: str, title: str, handings: list[Handing], captures: Path = CAPTURES, captured: Path = INPUT,
            staged: Path | None = tier.STAGE_INPUT, record: dict | None = None, rebuilt: Path | None = None,
            exports: Path = EXPORTS) -> Reading:
    """A conversation's handings against what it holds: the files a capture fetched and a promote
    took into the stores, and the ones a capture has fetched into the stage - which a capture
    fetches no more and the promote takes - where `staged` is given; `record` is the conversation's
    API capture where the caller holds it, else the record chat_record.py chooses; `rebuilt` is the
    chat's folder of data/output/claude/chat/rebuilt, whose files the rerun left, where it is given."""
    store = shelf(uuid, *(root for root in (captured, staged) if root is not None))
    record = record if record is not None else chat_record.record(uuid, captures, exports)
    rebuilds = rebuilt_in(rebuilt) if handings else {}
    folder = rebuilt if rebuilt is not None else rebuilt_root(OUTPUT, 'chat') / uuid
    return Reading(uuid, f'{uuid[:8]} {title}'.rstrip(), folder, store, placed(handings, store, rebuilds),
                   staged if staged is not None else tier.STAGE_INPUT, tuple(uploads_of(record)) if record is not None else ())


def lacking_of(captures: Path = CAPTURES, exports: Path = EXPORTS, captured: Path = INPUT,
               staged: Path = tier.STAGE_INPUT) -> dict[str, dict[Path, int]]:
    """Each held conversation lacking a file a capture can fetch, by the conversation's uuid: each
    store directory that lacks one - its uploads', for each upload the record gives a route to, and
    its presented revisions', for each whose uuid the record names - with how many it lacks."""
    out: dict[str, dict[Path, int]] = {}
    for uuid, (title, handings) in conversations(captures, exports).items():
        read = reading(uuid, title, handings, captures, captured=captured, staged=staged, exports=exports)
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
    store = species_dir(read.staged, UPLOADED, read.uuid)
    uploads = [(address, upload.name, store) if upload.name not in read.store.refused else (str(upload.preview), upload.name + PREVIEW, store)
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


def rerun_inputs(uuid: str, image: str, captures: Path = CAPTURES, captured: Path = INPUT, exports: Path = EXPORTS) -> str:
    """The digest of what a chat's rerun reads: the image, the chat's held record, and each upload and
    each suggested revision held for it - what the rerun's output is a function of."""
    import hashlib
    digest = hashlib.sha256(image.encode() + b'\0')
    record = captures / uuid / f'{uuid}.json'
    exported = None if record.is_file() else chat_record.record(uuid, captures, exports)
    digest.update(record.read_bytes() if record.is_file() else json.dumps(exported, sort_keys=True).encode() if exported is not None else b'')
    held_uploads = species_dir(captured, UPLOADED, uuid)
    for path in sorted(held_uploads.iterdir()) if held_uploads.is_dir() else []:
        if path.is_file():
            digest.update(b'\0' + path.name.encode() + b'\0' + path.read_bytes())
    for name, path in suggestions(uuid, captured).items():
        digest.update(b'\0' + SUGGESTED.encode() + b'\0' + name.encode() + b'\0' + path.read_bytes())
    return digest.hexdigest()


def rerun_left(folder: Path) -> str:
    """The digest of what a chat's folder of rebuilt/ holds: each file's name and bytes."""
    import hashlib
    digest = hashlib.sha256()
    for path in sorted(folder.rglob('*')) if folder.is_dir() else []:
        if path.is_file() and path.name != '.DS_Store':
            digest.update(path.relative_to(folder).as_posix().encode() + b'\0' + path.read_bytes() + b'\0')
    return digest.hexdigest()


def record_rerun(uuid: str, read: str, folder: Path, inputs: Path, trace: str) -> None:
    """Record what a chat's rerun here read, what its folder of rebuilt/ held after it, and what the
    rerun found of each call, which its files' histories are made from (issues/1450)."""
    import history
    inputs.mkdir(parents=True, exist_ok=True)
    history.trace_path(uuid, inputs).write_text(trace)
    (inputs / uuid).write_text(f'{read}\n{rerun_left(folder)}\n')


def rerun_owed(dressing: dict[str, str], image: str, captures: Path = CAPTURES, exports: Path = EXPORTS, captured: Path = INPUT,
               output: Path = OUTPUT, inputs: Path = RERUN_INPUTS, only: str | None = None) -> dict[Path, dict[str, int]]:
    """Each chat folder the rerun owes - of the chat `only` names, where it names one - with how
    many of its refused revisions, and why: never rerun here, where no rerun has recorded what it
    read and what it found of the calls; rerun from other inputs, where the image, the record or an upload has changed since;
    not standing, each whose file and .error.txt are both absent; else not what the last rerun here
    left, where the folder holds other files or bytes than it recorded; and each folder holding a
    file no refused revision names, with how many, as no longer rebuilt."""
    import history
    out: dict[Path, dict[str, int]] = {}
    root = rebuilt_root(output, 'chat')
    named: set[Path] = set()
    for uuid, (title, handings) in sorted(conversations(captures, exports).items()):
        if only is not None and uuid != only:
            continue
        read = reading(uuid, title, handings, captures, captured=captured, staged=None, exports=exports)
        wanted = [placing for placing in read.placings() if not placing.level and placing.refused]
        if not wanted:
            continue
        folder = root / folder_name(uuid, dressing)
        stands = folder if folder.is_dir() else dressed_otherwise(uuid, root) or folder   # by another name, until the rebuild renames it
        named.update(path for placing in wanted for path in (stands / placing.own, stands / (placing.own + ERROR), stands / (placing.own + WORKING)))
        named.update(stands / (name + SUGGESTION) for name in suggestions(uuid, captured))
        recorded = (inputs / uuid).read_text().split() if (inputs / uuid).is_file() and history.trace_path(uuid, inputs).is_file() else None
        absent = sum(1 for placing in wanted if not (stands / placing.own).is_file() and not (stands / (placing.own + ERROR)).is_file())
        if recorded is None:
            out[folder] = {facts.phrase('never rerun here'): len(wanted)}
        elif recorded[0] != rerun_inputs(uuid, image, captures, captured, exports):
            out[folder] = {facts.phrase('rerun from other inputs'): len(wanted)}
        elif absent:
            out[folder] = {facts.phrase('not standing'): absent}
        elif recorded[1:] != [rerun_left(stands)]:
            out[folder] = {facts.phrase('not what the last rerun here left'): len(wanted)}
    within = root / folder_name(only, dressing) if only is not None else root
    for path in sorted(within.rglob('*')) if within.is_dir() else []:
        if path.is_file() and path.name != '.DS_Store' and path not in named:
            said = out.setdefault(path.parent, {})
            said[facts.phrase('no longer rebuilt')] = said.get(facts.phrase('no longer rebuilt'), 0) + 1
    return out


class RerunRead(NamedTuple):
    """What a chat's rerun read: the digest of its inputs, the chat's folder of rebuilt/, and the
    interval the record gives each call; with what it found of each call, as its cache keeps it, and
    its verdict on each suggested revision, by name."""
    digest: str
    folder: Path
    calls: tuple
    trace: str
    verdicts: dict[str, 'rerun.Verdict'] = {}


def suggestions(uuid: str, captured: Path = INPUT) -> dict[str, Path]:
    """Each copy the person saved of a file of a chat, by the name of the revision they suggest it is;
    the README.md beside them is their account, never a suggestion (issues/1334)."""
    store = species_dir(captured, SUGGESTED, uuid)
    return {path.name: path for path in sorted(store.iterdir()) if path.is_file() and path.name not in ('README.md', '.DS_Store')} if store.is_dir() else {}


def suggestion_record(path: Path, verdict: 'rerun.Verdict') -> str:
    """What stands beside a revision a suggestion was made for: the verdict, the answer that says so,
    and where the suggestion came from."""
    account = path.with_name('README.md')
    saved = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(path.stat().st_mtime))
    return ''.join(f'{line}\n' for line in (
        facts.phrase('accepted - {why}', why=verdict.why) if verdict.accepted else facts.phrase('rejected - {why}', why=verdict.why),
        *([verdict.later] if verdict.later else []),
        *([facts.phrase('a defect of the acceptance - two candidates that differ are both consistent with the record')] if verdict.defect else []),
        facts.phrase('accepted means consistent with every answer the record holds that turns on it until the file is next changed, and never that Claude handed over these bytes'),
        facts.phrase('suggested by the person, at {path}', path=held.shown(path, folder=False)),
        facts.phrase('saved {at}, as the file has it', at=saved),
        facts.phrase('their account is {path}', path=held.shown(account, folder=False) if account.is_file() else facts.phrase('none'))))


def working_record(rested: list['rerun.Undone']) -> str:
    """What stands beside a revision that rests on calls undone: each call, what it answered in the chat
    and here, the files put back, the later answer that says so, and what is not known."""
    return ''.join(f'{line}\n' for undone in rested for line in (
        facts.phrase('this file rests on undoing what one command did here - the command at {at} failed in the chat, and had further effects here', at=undone.at),
        facts.phrase('the command begins "{line}"', line=undone.command),
        facts.phrase('in the chat it answered "{want}"', want=undone.want),
        facts.phrase('here it answered "{have}", and changed {paths}, put back as it stood before', have=undone.have, paths=', '.join(undone.paths)),
        facts.phrase('the evidence for that - with it put back, the call at {at} answers "{answer}", as the chat does; with it left in, "{otherwise}"',
                     at=undone.settled, answer=undone.answer, otherwise=undone.otherwise),
        facts.phrase('not known - why the command did otherwise here, and whether it changed anything in the chat before it failed')))


def chat_reruns(dressing: dict[str, str], rerun_chat, captures: Path = CAPTURES, exports: Path = EXPORTS,
                captured: Path = INPUT, output: Path = OUTPUT, image: str = '', vet_chat=None) -> tuple[dict[Path, bytes], dict[str, RerunRead]]:
    """Each revision of a chat a capture was refused - its refusal held in data/input, never the
    stage's - with what the rerun writes for it (issues/1318, issues/1335): its bytes as the
    chat's calls rerun leave them, at rebuilt/<chat>/<stem>-v<n><ext>, else why not, at that path
    with .error.txt appended. `rerun_chat` reruns one conversation's record, the chats taken one at
    a time, and `vet_chat` one that holds suggested revisions, with its verdict on each, which stands
    at the revision's path with .suggestion.txt appended; each gives the calls undone too, and a remade
    revision that rests on one says so at its path with .working.txt appended; with each chat rerun, by its uuid, what it read."""
    import history
    import rerun
    out: dict[Path, bytes] = {}
    read_inputs: dict[str, RerunRead] = {}
    for uuid, (title, handings) in sorted(conversations(captures, exports).items()):
        read = reading(uuid, title, handings, captures, captured=captured, staged=None, exports=exports)
        wanted = [placing for placing in read.placings() if not placing.level and placing.refused]
        record = chat_record.record(uuid, captures, exports) if wanted else None
        given: dict[str, rerun.Rerun] = {}
        verdicts: dict[str, rerun.Verdict] = {}
        found: dict[int, rerun.Undone] = {}
        calls: list[rerun.Call] = []
        saved = suggestions(uuid, captured) if vet_chat is not None and record is not None else {}
        if saved and vet_chat is not None:
            uuids = {placing.own: placing.handing.uuid for placing in read.placings() if placing.handing.uuid}
            given, verdicts, found, calls = vet_chat(record, species_dir(captured, UPLOADED, uuid),
                                       [rerun.Suggestion(name, uuids[name], path.read_bytes()) for name, path in saved.items() if name in uuids])
            verdicts.update({name: rerun.Verdict(False, facts.phrase('the record hands over no revision of that name')) for name in saved if name not in uuids})
            for name, verdict in verdicts.items():
                out[rebuilt_root(output, 'chat') / folder_name(uuid, dressing) / (name + SUGGESTION)] = suggestion_record(saved[name], verdict).encode()
        elif record is not None:
            given, found, calls = rerun_chat(record, species_dir(captured, UPLOADED, uuid))
        if record is not None:
            read_inputs[uuid] = RerunRead(rerun_inputs(uuid, image, captures, captured, exports), rebuilt_root(output, 'chat') / folder_name(uuid, dressing), rerun.windows(record),
                                          history.kept(calls, given), verdicts)
        for placing in wanted:
            got = given.get(placing.handing.uuid) if placing.handing.uuid else None
            data = got.data if got is not None else None
            why = got.why if got is not None else facts.phrase('no call the record holds writes its text')
            out[rebuilt_at(output, 'chat', uuid, placing.own, data, dressing)] = data if data is not None else f'{why}\n'.encode()
            if got is not None and data is not None and (rested := [found[place] for place in got.rests]):
                out[rebuilt_root(output, 'chat') / folder_name(uuid, dressing) / (placing.own + WORKING)] = working_record(rested).encode()
    return out, read_inputs


def write_reruns(reruns: dict[Path, bytes], read_inputs: dict[str, RerunRead], output: Path = OUTPUT,
                 inputs: Path = RERUN_INPUTS) -> dict[str, str | None]:
    """Make the chat side's rebuilt folder hold exactly the rerun's files, in place - a file the
    same up to the declared latitude standing untouched - and record what each chat's rerun read;
    each file that stood before, by its path within the folder, with how the rerun's differs, or
    None where it is the same up to the latitude."""
    import rerun
    root = rebuilt_root(output, 'chat')
    files = {path.relative_to(root).as_posix(): data for path, data in reruns.items()}
    before = {name: (root / name).read_bytes() for name in files if (root / name).is_file()}
    calls = {read.folder.relative_to(root).as_posix(): read.calls for read in read_inputs.values()}

    def differs(name: str, held_bytes: bytes, data: bytes) -> str | None:
        return rerun.difference(held_bytes, data, name, calls=calls.get(Path(name).parent.as_posix(), ()))
    why = {name: differs(name, held_bytes, files[name]) for name, held_bytes in before.items()}
    if files or root.is_dir():
        folder.reconcile(root, files, same=lambda name, held_bytes, data: differs(name, held_bytes, data) is None)
    for uuid, read in read_inputs.items():
        record_rerun(uuid, read.digest, read.folder, inputs, read.trace)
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
    standing there it no longer rebuilds - its histories among them, where `tree` holds those; and each rerun folder `owed` names, with why."""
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
    import history
    for path in (path for root in (rebuilt_root(output, 'code'), history.root(output)) if root.is_dir() for path in sorted(root.rglob('*'))):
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


def file_histories(dressing: dict[str, str], image: str | None, captures: Path = CAPTURES, exports: Path = EXPORTS, captured: Path = INPUT,
                   output: Path = OUTPUT, inputs: Path = RERUN_INPUTS, only: str | None = None) -> tuple[dict[Path, str], dict[Path, list[str]]]:
    """What the folder of histories should hold, by path: each one made now, and each standing one of a
    chat whose histories cannot be made here (issues/1450); and each one made now that holds a possible
    gap, with when each was met."""
    import history
    made, left, gaps = history.histories(dressing, image, captures, exports, captured, output, inputs, only=only)
    return {**history.standing(output, left), **made}, gaps


def write_histories(tree: dict[Path, str], output: Path = OUTPUT) -> int:
    """Make the folder of histories hold exactly the tree, in place; how many were written."""
    import history
    base = history.root(output)
    if not tree and not base.is_dir():
        return 0
    written, _, _, _ = folder.reconcile(base, {path.relative_to(base).as_posix(): text for path, text in tree.items()})
    return written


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


def status_facts(captures: Path = CAPTURES, exports: Path = EXPORTS, org: str | None = None,
                 pages: tuple[list, dict[str, str]] | None = None, store: Path | None = None, captured: Path = INPUT,
                 staged: Path = tier.STAGE_INPUT, output: Path = OUTPUT, image: str | None = None, inputs: Path = RERUN_INPUTS) -> Status:
    """The library's status over the records given; `pages` is what publish.here
    reads - the versions owed and the dressing - read from the room where none is given; `store`
    is the Doc store, the room's where none is given; `output` is where the rebuild remakes its
    revisions; `image` is the sandbox image standing here, the rerun owed only where one is."""
    import publish
    import revision
    owing = revision.owed(captures, exports, store)
    page_owing, dressed = pages if pages is not None else publish.here()
    revisions = names = held_names = handing_conversations = 0
    lacking_by_conversation: dict[str, str] = {}
    refused_by_conversation: dict[str, str] = {}
    unexplained_by_conversation: dict[str, str] = {}
    acts: list[facts.Would] = []
    waits = False
    for uuid, (title, handings) in sorted(conversations(captures, exports).items(), key=lambda kv: kv[0]):
        read = reading(uuid, title, handings, captures, captured, staged, rebuilt=rebuilt_root(output, 'chat') / folder_name(uuid, dressed), exports=exports)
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
                                      names=', '.join(upload.name for upload in read.uploads_unrouted()))] if read.uploads_unrouted() else []) + (
                        [facts.phrase('{n} upload(s) not held, a preview of each standing under its name - {names}', n=len(read.uploads_previewed()),
                                      names=', '.join(upload.name for upload in read.uploads_previewed()))] if read.uploads_previewed() else [])
        if uncapturable:
            refused_by_conversation[read.key] = functools.reduce(lambda one, other: facts.phrase('{one}; {other}', one=one, other=other), uncapturable)
        waits = waits or unaddressed(read, org)
        act = capture_act(read, org)
        if act is not None:
            acts.append(act)
        if read.unexplained():
            unexplained_by_conversation[read.key] = facts.phrase('{n} held, which no record explains', n=len(read.unexplained()))
    recorded = {read_uuid for read_uuid in conversations(captures, exports)}
    unrecorded = sorted({d.name for root in (captured, staged) for species in (UPLOADED, PRESENTED, REFUSED)
                         for d in (species_dir(root, species, '').iterdir() if species_dir(root, species, '').is_dir() else []) if d.is_dir() and d.name not in recorded})
    for uuid in unrecorded:
        unheld = shelf(uuid, captured, staged).files
        if unheld:
            unexplained_by_conversation[uuid] = facts.phrase('{n} held - no record holds its conversation', n=len(unheld))
    if waits:
        acts.append(fetch_act())
    docs = revision.standing(owing, dressed, output)
    collating = revision.collate_act(owing, dressed, output)
    copying = copies_owed(dressed, captured, output)
    if collating is not None or copying:
        acts.append(facts.Would(spell.line('pipeline', 'collate'), {**(collating.acts_on if collating is not None else {}), **copying}))
    published, page_acts = publish.standing(page_owing, dressed, output, captured, staged)
    acts += page_acts
    tree = publish.rebuilds(page_owing, dressed, output, captured)
    owed = rerun_owed(dressed, image, captures, exports, captured, output, inputs) if image else {}
    for folder in misnamed(dressed, rebuilt_root(output, 'chat')).values():
        owed.setdefault(folder, {})[facts.phrase('under another name')] = 1
    tree.update(file_histories(dressed, image, captures, exports, captured, output, inputs)[0])
    rebuilding = rebuild_act(tree, output, owed=owed)
    if rebuilding is not None:
        acts.append(rebuilding)
    said = facts.phrase('{held} of {names} files held by name - {revisions} revisions handed over in {conversations} conversations',
                        held=held_names, names=names, revisions=revisions, conversations=handing_conversations)
    return Status(said, lacking_by_conversation or facts.phrase('none'), refused_by_conversation or None, unexplained_by_conversation or facts.phrase('none'),
                  docs or None, published or None, facts.Acts(tuple(acts)) if acts else None)


@dataclass
class Conversation:
    """One held conversation asked after: its folder of the rerun's revisions, said once; each revision it
    lacks, by the file's uuid, with the names read for it there; the files it holds that no record
    explains; and the capture that fetches what it lacks, or the fetch that addresses it."""
    conversation: str
    folder: str
    histories: str
    lacking: dict[str, Revision] | str
    uncapturable: dict[str, Revision] | None = None
    identified: dict[str, str] | None = None
    unexplained: list[str] | None = None
    act: facts.Would | facts.Acts | None = None


@dataclass
class Unresolved:
    """A prefix that names no one held conversation."""
    conversation: facts.Finding


def conversation_facts(prefix: str, captures: Path = CAPTURES, exports: Path = EXPORTS, org: str | None = None,
                       captured: Path = INPUT, staged: Path = tier.STAGE_INPUT,
                       output: Path = OUTPUT, dressed: dict[str, str] | None = None, image: str | None = None,
                       inputs: Path = RERUN_INPUTS) -> Conversation | Unresolved:
    """One conversation's revisions, and where the histories of its files stand; `dressed` names the rebuild's folders, the room's where none is given."""
    import history
    held_conversations = conversations(captures, exports)
    named = [uuid for uuid in held_conversations if uuid.startswith(prefix)]
    if len(named) != 1:
        return Unresolved(facts.Finding(facts.phrase('{id} names {n} held conversation(s) - a prefix names exactly one', id=prefix, n=len(named))))
    title, handings = held_conversations[named[0]]
    dressed = dressed if dressed is not None else dressing(MARKDOWN)
    folder = rebuilt_root(output, 'chat') / folder_name(named[0], dressed)
    read = reading(named[0], title, handings, captures, captured, staged, rebuilt=folder, exports=exports)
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
    return Conversation(read.key, held.shown(read.folder), held.shown(history.root(output) / folder.name), revisions or facts.phrase('none'), refused or None, known or None,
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
