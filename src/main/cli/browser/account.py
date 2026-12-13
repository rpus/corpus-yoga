"""
account.py - each provider's account as last fetched (corpus-yoga browser fetch records it at
fetch/<provider>/chat/listing.json) against the captures: which chats are new or have grown since
their capture, each with the capture that brings it level; and the claude account's artifacts as
last fetched (fetch/claude/artifact/listing.json), sorted by source, then by what each is. Read by
bare `corpus-yoga browser`; reads, never sends.

  claude - the account's list gives each chat's updated_at, compared against each captured
  JSON's: new (never captured) and grown (updated since capture).
  gemini - the list gives the chats; the end of each captured chat's last exchange, as it
  rendered, is compared against the capture's last turns, alphanumeric-normalized so
  markdown-vs-rendered differences wash out. A chat holds what it held, so a changed end is a
  grown chat (rendering edge cases err toward recapture, e.g. a response ending in maths).
"""
import json
import re
from dataclasses import dataclass
from pathlib import Path
import tier  # the tiers, one home (issues/702)
import facts
import spell
from markdown_projection import turn_seq  # the format authority owns the parsers

REPO = tier.REPO

def record(provider: str) -> Path:
    """The provider's chat listing as last fetched, at the address of its chats in the store."""
    return tier.FETCH / provider / 'chat' / 'listing.json'


def artifact_record() -> Path:
    """The claude account's artifact listing as last fetched, at the address of its artifacts in the store."""
    return tier.FETCH / 'claude' / 'artifact' / 'listing.json'


@dataclass
class Moved:
    """A chat new or grown since its capture, with the address that opens it and the capture
    that acts on it."""
    standing: str
    address: str
    act: facts.Would


@dataclass
class Account:
    """One provider's account as last fetched, against the captures."""
    fetched: str
    chats_listed: int
    new_since_capture: int
    grown_since_capture: int
    captured_but_no_longer_listed: int
    ends_compared: int | None = None
    chats: dict[str, Moved] | str = facts.named('chats', default='none')   # by chat


@dataclass
class Unfetched:
    """An account no fetch has recorded, with the fetch that records it."""
    standing: str
    act: facts.Would


def alnum(s: str) -> str:
    return re.sub(r'[^a-z0-9]', '', s.lower())


CAPTURES = {'claude': ('claude', 'chat', 'API-capture'), 'gemini': ('gemini', 'chat', 'DOM-capture')}


def captured(provider: str, root: Path | None = None) -> dict[str, Path]:
    """Each captured chat of the provider, by its id, under the input root."""
    where = (root or tier.DATA / 'input').joinpath(*CAPTURES[provider])
    return {d.name: d for d in sorted(where.iterdir()) if d.is_dir()} if where.is_dir() else {}


def moved(provider: str, findings: list[tuple[str, str, str]]) -> dict[str, Moved] | str:
    """Each chat new or grown since its capture, with the command that acts on it - never a
    bare id in a list that has left its provider behind."""
    from capture import PROVIDERS
    return {cid: Moved(facts.phrase('{kind} - {detail}', kind=kind, detail=detail), PROVIDERS[provider]['chat_url'].format(id=cid),
                       facts.Would(spell.line('browser', 'capture', provider=provider, id=cid), {cid: 1}))
            for kind, cid, detail in findings} or 'none'


def account(provider: str, record: Path, root: Path | None = None) -> Account | Unfetched:
    """The provider's account as last fetched, against its captures; read, never sent."""
    if not record.is_file():
        return Unfetched(facts.phrase('unfetched - no fetch has recorded what the account holds'),
                         facts.Would(spell.line('browser', 'fetch', provider=provider), {f'{provider} account': 1}))
    held = json.loads(record.read_text())
    chats = captured(provider, root)
    found = []
    ends = None
    if provider == 'claude':
        updated = held['updated']
        listed = sorted(updated)
        for cid in listed:
            json_file = chats[cid] / f'{cid}.json' if cid in chats else None
            was = json.loads(json_file.read_text()).get('updated_at', '') if json_file and json_file.is_file() else None
            if cid not in chats:
                found.append(('new', cid, facts.phrase('never captured')))
            elif was is not None and updated[cid] > was:
                found.append(('grown', cid, facts.phrase('captured {captured} < updated {updated}', captured=was, updated=updated[cid])))
    else:
        listed = held['listed']
        found = [('new', cid, facts.phrase('never captured')) for cid in listed if cid not in chats]
        ends = 0
        for cid, end in sorted(held['ends'].items()):
            mds = sorted(chats[cid].glob('*.md')) if cid in chats else []
            if not mds:
                continue
            seq = turn_seq(mds[0].read_text())
            # Two probes, either match = current. The HUMAN probe is the robust one (typed
            # text renders literally); the agent probe can false-mismatch when a response
            # ends in rendered maths/markup, whose glyphs alnum-normalize away.
            probes = [alnum([b for r, b in seq if r == role][-1])[-120:] for role in ('H', 'A') if any(r == role for r, _ in seq)]
            probes = [p for p in probes if p]
            if not probes:
                continue
            ends += 1
            if not any(p in end for p in probes):
                found.append(('grown', cid, facts.phrase('"{name}" - rendered tail no longer matches the captured last turns', name=mds[0].stem)))
    return Account(held['fetched'], len(listed), sum(1 for k, _, _ in found if k == 'new'), sum(1 for k, _, _ in found if k == 'grown'),
                   len(set(chats) - set(listed)), ends, moved(provider, found))


@dataclass
class Artifact:
    """One artifact of the listing: its title, and the address that opens it - the one way to
    reach an invisible Doc, which the artifacts page does not show."""
    title: str
    address: str


@dataclass
class Unsorted:
    """An artifact of no source and type the reader sorts, with both as the listing declares them."""
    title: str
    address: str
    source: str | None
    type: str | None


@dataclass
class Chat:
    """The artifacts made in chats: the Docs, and the invisible Docs - those the account marks
    empty, which the artifacts page leaves out of its own answer - each by its id."""
    doc: dict[str, Artifact] | str
    invisible_doc: dict[str, Artifact] | str


@dataclass
class Published:
    """One artifact Claude Code published: its title, its address, its standing against the
    versions held in the stage and the store, and the capture that brings it level."""
    title: str
    address: str
    standing: str
    act: facts.Would | None = None


@dataclass
class Code:
    """What Claude Code published, each by its id."""
    published: dict[str, Published] | str


@dataclass
class Artifacts:
    """The claude account's artifacts as last fetched, sorted first by the source the listing
    declares, then by what each is, as the folders the captures write read (issues/1262); an
    artifact of no such source and type unsorted, with both."""
    fetched: str
    artifacts_listed: int
    chat: Chat
    code: Code
    unsorted: dict[str, Unsorted] | None = None


def published_roots() -> tuple[Path, ...]:
    """Where a captured version of what Claude Code published is held: the stage, then the store."""
    return tuple(root / 'claude' / 'code' / 'published' for root in (tier.STAGE_INPUT, tier.DATA / 'input'))


def held_update(uuid: str, roots: tuple[Path, ...]) -> str | None:
    """The latest updated_at among an artifact's held versions, or None where none is held."""
    held = [json.loads(opened.read_text()).get('updated_at') or '' for root in roots for opened in sorted((root / uuid).glob('*/open.json'))]
    return max(held) if held else None


def published(item: dict, title: str, address: str, roots: tuple[Path, ...]) -> Published:
    """One published artifact against its held versions, with the capture where it is not level."""
    listed, held = item.get('updated_at') or '', held_update(item['id'], roots)
    if held == listed:
        return Published(title, address, facts.phrase('{kind} - {detail}', kind='captured', detail=facts.phrase('updated {listed}', listed=listed)))
    standing = (facts.phrase('{kind} - {detail}', kind='new', detail=facts.phrase('never captured')) if held is None
                else facts.phrase('{kind} - {detail}', kind='changed', detail=facts.phrase("updated {listed} since the capture's {held}", listed=listed, held=held)))
    return Published(title, address, standing, facts.Would(spell.line('browser', 'capture', provider='claude', artifact=item['id']), {item['id']: 1}))


def artifacts(record: Path, held_in: tuple[Path, ...] | None = None) -> Artifacts | Unfetched:
    """The claude account's artifacts as the artifacts page last answered, what Claude Code
    published each against its held versions; read, never sent."""
    if not record.is_file():
        return Unfetched(facts.phrase('unfetched - no fetch has recorded what the account holds'),
                         facts.Would(spell.line('browser', 'fetch', provider='claude'), {'claude account': 1}))
    held = json.loads(record.read_text())
    listed = held['answer']['artifacts']
    roots = held_in if held_in is not None else published_roots()
    doc: dict[str, Artifact] = {}
    invisible_doc: dict[str, Artifact] = {}
    code: dict[str, Published] = {}
    unsorted: dict[str, Unsorted] = {}
    for item in listed:
        source, type_ = item.get('source'), item.get('type_title')
        title, address = facts.plain_words(item.get('title', '')), item.get('open_url', '').split('?')[0]
        if (source, type_) == ('chat', 'Docs'):
            (invisible_doc if item.get('empty') is True else doc)[item['id']] = Artifact(title, address)
        elif (source, type_) == ('code', None):
            code[item['id']] = published(item, title, address, roots)
        else:
            unsorted[item['id']] = Unsorted(title, address, source, type_)
    return Artifacts(held['fetched'], len(listed), Chat(doc or 'none', invisible_doc or 'none'), Code(code or 'none'), unsorted or None)


def uncaptured(reading: Artifacts | Unfetched) -> dict[str, str] | None:
    """Each published artifact no held version brings level, by its uuid's first 8 characters and
    its title, with its standing; None where every one is level or nothing was fetched."""
    published = reading.code.published if isinstance(reading, Artifacts) and isinstance(reading.code.published, dict) else {}
    listed = {f'{uuid[:8]} {artifact.title}'.rstrip(): artifact.standing for uuid, artifact in published.items() if artifact.act is not None}
    return listed or None
