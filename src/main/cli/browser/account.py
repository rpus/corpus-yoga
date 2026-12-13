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
from dataclasses import dataclass, replace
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
class Held:
    """What is held of one artifact, in words, and whether it brings the artifact level with the
    listing - said as its words."""
    words: str
    level: bool

    def said(self) -> str:
        return self.words


@dataclass
class Artifact:
    """One artifact of the listing: its title; the address that opens it - the one way to reach an
    invisible Doc, which the artifacts page does not show; its standing, as read at the folder its
    capture is held in; and, where a capture brings it level, that capture."""
    title: str
    address: str
    standing: Held
    act: facts.Would | None = None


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
    doc: dict[str, Artifact] | str | None
    invisible_doc: dict[str, Artifact] | str | None


@dataclass
class Code:
    """What Claude Code published, each by its id."""
    published: dict[str, Artifact] | str | None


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


@dataclass
class Uncaptured:
    """The artifacts of the listing nothing held brings level, in the listing's own hierarchy and
    as it says each - a group with none left out; the spot bare corpus-yoga status grafts."""
    chat: Chat | None = None
    code: Code | None = None
    unsorted: dict[str, Unsorted] | None = None


PLACES = {'doc': Path('claude') / 'chat' / 'doc', 'published': Path('claude') / 'code' / 'published'}


def held_roots() -> tuple[Path, Path]:
    """Where a captured artifact is held, beneath each its place: the stage, then the store."""
    return tier.STAGE_INPUT, tier.DATA / 'input'


def shown(path: Path) -> str:
    """A folder as the reader types it: from the repository's root where it lies beneath it."""
    try:
        return f'{path.relative_to(tier.REPO)}/'
    except ValueError:
        return f'{path}/'


def standing(item: dict, place: Path, roots: tuple[Path, Path]) -> Held:
    """What is held of one artifact, read at its folder in the stage and the store - the latest
    version by its updated_at, where it is and when, with the listing's update where that differs -
    and whether that brings it level with the listing."""
    stage, store = roots
    listed = item.get('updated_at') or ''
    versions = [(json.loads(opened.read_text()).get('updated_at') or '', where, opened.parent)
                for where, root in (('stored', store), ('staged', stage))
                for opened in sorted((root / place / item['id']).glob('*/open.json'))]
    if not versions:
        return Held(facts.phrase('nothing stored at {path} nor staged', path=shown(store / place / item['id'])), False)
    held, where, version = max(versions, key=lambda found: found[0])
    said = facts.phrase('{where} at {path}, updated {held}', where=where, path=shown(version), held=held)
    if held == listed:
        return Held(said, True)
    return Held(facts.phrase('{held} - the listing says {listed}', held=said, listed=listed), False)


def artifacts(record: Path, held_in: tuple[Path, Path] | None = None) -> Artifacts | Unfetched:
    """The claude account's artifacts as the artifacts page last answered, each with its standing
    read at the folder its capture is held in; read, never sent."""
    if not record.is_file():
        return Unfetched(facts.phrase('unfetched - no fetch has recorded what the account holds'),
                         facts.Would(spell.line('browser', 'fetch', provider='claude'), {'claude account': 1}))
    held = json.loads(record.read_text())
    listed = held['answer']['artifacts']
    roots = held_in if held_in is not None else held_roots()
    doc: dict[str, Artifact] = {}
    invisible_doc: dict[str, Artifact] = {}
    code: dict[str, Artifact] = {}
    unsorted: dict[str, Unsorted] = {}
    for item in listed:
        source, type_ = item.get('source'), item.get('type_title')
        title, address = facts.plain_words(item.get('title', '')), item.get('open_url', '').split('?')[0]
        if (source, type_) == ('chat', 'Docs'):
            (invisible_doc if item.get('empty') is True else doc)[item['id']] = Artifact(title, address, standing(item, PLACES['doc'], roots))
        elif (source, type_) == ('code', None):
            held_here = standing(item, PLACES['published'], roots)
            code[item['id']] = Artifact(title, address, held_here, None if held_here.level else
                                        facts.Would(spell.line('browser', 'capture', provider='claude', artifact=item['id']), {item['id']: 1}))
        else:
            unsorted[item['id']] = Unsorted(title, address, source, type_)
    return Artifacts(held['fetched'], len(listed), Chat(doc or 'none', invisible_doc or 'none'), Code(code or 'none'), unsorted or None)


def uncaptured(reading: Artifacts | Unfetched) -> Uncaptured | None:
    """The reading's artifacts nothing held brings level, in its hierarchy, with every artifact no
    group sorts, since no folder holds one; None where every one is level or nothing was fetched."""
    if not isinstance(reading, Artifacts):
        return None
    def kept(group, keep):
        # without its act: the capture is offered once, from the listing
        return {uuid: replace(artifact, act=None) for uuid, artifact in group.items() if keep(artifact)} or None if isinstance(group, dict) else None
    unlevel = lambda artifact: not artifact.standing.level
    doc, invisible_doc = kept(reading.chat.doc, unlevel), kept(reading.chat.invisible_doc, unlevel)
    published = kept(reading.code.published, unlevel)
    found = Uncaptured(Chat(doc, invisible_doc) if doc or invisible_doc else None,
                       Code(published) if published else None, reading.unsorted)
    return found if found.chat or found.code or found.unsorted else None
