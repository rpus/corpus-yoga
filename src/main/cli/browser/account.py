"""
account.py - each provider's account as last fetched (corpus-yoga browser fetch records it at
fetch/<provider>/chat/listing.json) against the captures in the stage and the store: each chat
nothing held brings level, with what each folder its capture is held in holds and the capture that
brings it level; and the claude account's artifacts as last fetched
(fetch/claude/artifact/listing.json), sorted by source, then by what each is. Read by bare
`corpus-yoga browser`; reads, never sends.

  claude - the account's list gives each chat's title and updated_at, compared against each
  captured JSON's: level where the latest held is the listing's.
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
import held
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
class Listed:
    """A chat of the listing nothing held brings level: its title and the listing's update, where
    the listing gives them; the address that opens it; its standing at each folder its capture is
    held in; and the capture that brings it level."""
    title: str | None
    address: str
    updated: str | None
    standing: held.Standing
    act: facts.Would | None


@dataclass
class Account:
    """One provider's account as last fetched, against the captures."""
    fetched: str
    chats_listed: int
    new_since_capture: int
    grown_since_capture: int
    captured_but_no_longer_listed: int
    ends_compared: int | None = None
    chats: dict[str, Listed] | str = facts.named('chats', default='none')   # by chat


@dataclass
class Unfetched:
    """An account no fetch has recorded, with the fetch that records it."""
    standing: str
    act: facts.Would


def alnum(s: str) -> str:
    return re.sub(r'[^a-z0-9]', '', s.lower())


CAPTURES = {'claude': ('claude', 'chat', 'API-capture'), 'gemini': ('gemini', 'chat', 'DOM-capture')}


def held_roots() -> tuple[Path, Path]:
    """Where a capture is held, beneath each its place: the stage, then the store."""
    return tier.STAGE_INPUT, tier.DATA / 'input'


def captured(provider: str, held_in: tuple[Path, Path] | None = None) -> dict[str, list[Path]]:
    """Each captured chat of the provider, by its id: the folders holding it, the stage's before
    the store's."""
    out: dict[str, list[Path]] = {}
    for root in held_in or held_roots():
        where = root.joinpath(*CAPTURES[provider])
        for folder in sorted(where.iterdir()) if where.is_dir() else []:
            if folder.is_dir():
                out.setdefault(folder.name, []).append(folder)
    return out


def listed(provider: str, cid: str, standing: held.Standing, title: str | None = None, updated: str | None = None) -> Listed:
    """A chat nothing held brings level, with the address that opens it and the command that
    captures it - never a bare id in a list that has left its provider behind."""
    from capture import PROVIDERS
    return Listed(title, PROVIDERS[provider]['chat_url'].format(id=cid), updated, standing,
                  facts.Would(spell.line('browser', 'capture', provider=provider, id=cid), {cid: 1}))


def claude_standing(cid: str, updated: str, roots: tuple[Path, Path]) -> tuple[held.Standing, bool]:
    """What each folder a claude capture is held in holds of one chat - the update its captured
    record carries - and whether any holds one; level where the latest held is the listing's."""
    found: dict[str, str] = {}
    held_at: list[str] = []
    for root in roots:
        folder = root.joinpath(*CAPTURES['claude'], cid)
        record = folder / f'{cid}.json'
        if not record.is_file():
            found[held.shown(folder)] = held.nothing()
            continue
        was = json.loads(record.read_text()).get('updated_at') or ''
        found[held.shown(folder)] = (facts.phrase('updated {held}', held=was) if was
                                     else facts.phrase('{file} records no update', file=record.name))
        held_at.append(was)
    return held.Standing(found, bool(held_at) and max(held_at) >= updated), bool(held_at)


def gemini_standing(cid: str, end: str | None, roots: tuple[Path, Path]) -> tuple[held.Standing, bool, bool]:
    """What each folder a gemini capture is held in holds of one chat - its markdown, and whether
    its last turns end the chat as it last rendered - whether any holds one, and whether any was
    compared. A chat holds what it held, so a changed end is a grown chat; level where a folder
    holds one whose end was not compared, or matches."""
    found: dict[str, str] = {}
    held_any = compared = level = False
    for root in roots:
        folder = root.joinpath(*CAPTURES['gemini'], cid)
        mds = sorted(folder.glob('*.md')) if folder.is_dir() else []
        if not mds:
            found[held.shown(folder)] = held.nothing()
            continue
        held_any = True
        seq = turn_seq(mds[0].read_text())
        # Two probes, either match = current. The HUMAN probe is the robust one (typed
        # text renders literally); the agent probe can false-mismatch when a response
        # ends in rendered maths/markup, whose glyphs alnum-normalize away.
        probes = [alnum([b for r, b in seq if r == role][-1])[-120:] for role in ('H', 'A') if any(r == role for r, _ in seq)]
        probes = [p for p in probes if p]
        if end is None or not probes:
            found[held.shown(folder)] = facts.phrase('"{name}" - its end not compared', name=mds[0].stem)
            level = True
        elif any(p in end for p in probes):
            compared = level = True
            found[held.shown(folder)] = facts.phrase('"{name}" - its last turns end the rendered chat', name=mds[0].stem)
        else:
            compared = True
            found[held.shown(folder)] = facts.phrase('"{name}" - rendered tail no longer matches the captured last turns', name=mds[0].stem)
    return held.Standing(found, level), held_any, compared


def account(provider: str, record: Path, held_in: tuple[Path, Path] | None = None) -> Account | Unfetched:
    """The provider's account as last fetched, against its captures in the stage and the store;
    read, never sent."""
    if not record.is_file():
        return Unfetched(facts.phrase('unfetched - no fetch has recorded what the account holds'),
                         facts.Would(spell.line('browser', 'fetch', provider=provider), {f'{provider} account': 1}))
    kept = json.loads(record.read_text())
    roots = held_in or held_roots()
    chats = captured(provider, roots)
    unlevel: dict[str, Listed] = {}
    new = grown = 0
    ends = None
    if provider == 'claude':
        updated = kept['updated']
        titles = kept.get('title') or {}
        ids = sorted(updated)
        for cid in ids:
            standing, held_any = claude_standing(cid, updated[cid], roots)
            if not standing.level:
                title = facts.plain_words(titles[cid]) if titles.get(cid) else None
                unlevel[cid] = listed(provider, cid, standing, title, updated[cid])
                new, grown = (new, grown + 1) if held_any else (new + 1, grown)
    else:
        ids = kept['listed']
        ends = 0
        for cid in ids:
            standing, held_any, compared = gemini_standing(cid, kept['ends'].get(cid), roots)
            ends += compared
            if not standing.level:
                unlevel[cid] = listed(provider, cid, standing)
                new, grown = (new, grown + 1) if held_any else (new + 1, grown)
    return Account(kept['fetched'], len(ids), new, grown, len(set(chats) - set(ids)), ends, unlevel or 'none')


@dataclass
class Artifact:
    """One artifact of the listing: its title; the address that opens it - the one way to reach an
    invisible Doc, which the artifacts page does not show; the listing's update; its standing at
    each folder its capture is held in; and, where a capture brings it level, that capture."""
    title: str
    address: str
    updated: str | None
    standing: held.Standing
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
class Unheld:
    """The artifacts of the listing nothing held brings level, in the listing's own hierarchy and
    as it says each - a group with none left out."""
    chat: Chat | None = None
    code: Code | None = None
    unsorted: dict[str, Unsorted] | None = None


@dataclass
class Uncaptured:
    """Every chat and artifact of the listings nothing held brings level, as bare corpus-yoga
    browser says each, without the capture it offers there - the spot bare corpus-yoga status
    grafts."""
    claude_chats: dict[str, Listed] | None = None
    gemini_chats: dict[str, Listed] | None = None
    claude_artifacts: Unheld | None = None


PLACES = {'doc': Path('claude') / 'chat' / 'doc', 'published': Path('claude') / 'code' / 'published'}


def standing(item: dict, place: Path, roots: tuple[Path, Path]) -> held.Standing:
    """What each folder an artifact's capture is held in holds of it - the latest version there by
    its updated_at - and whether the latest held is the listing's update."""
    found: dict[str, str] = {}
    held_at: list[str] = []
    for root in roots:
        folder = root / place / item['id']
        versions = [(json.loads(opened.read_text()).get('updated_at') or '', opened.parent) for opened in sorted(folder.glob('*/open.json'))]
        if not versions:
            found[held.shown(folder)] = held.nothing()
            continue
        at, version = max(versions, key=lambda found_version: found_version[0])
        found[held.shown(folder)] = facts.phrase('{version}, updated {held}', version=version.name, held=at)
        held_at.append(at)
    return held.Standing(found, bool(held_at) and max(held_at) == (item.get('updated_at') or ''))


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
        title, address, updated = facts.plain_words(item.get('title', '')), item.get('open_url', '').split('?')[0], item.get('updated_at')
        if (source, type_) == ('chat', 'Docs'):
            (invisible_doc if item.get('empty') is True else doc)[item['id']] = Artifact(title, address, updated, standing(item, PLACES['doc'], roots))
        elif (source, type_) == ('code', None):
            held_here = standing(item, PLACES['published'], roots)
            code[item['id']] = Artifact(title, address, updated, held_here, None if held_here.level else
                                        facts.Would(spell.line('browser', 'capture', provider='claude', artifact=item['id']), {item['id']: 1}))
        else:
            unsorted[item['id']] = Unsorted(title, address, source, type_)
    return Artifacts(held['fetched'], len(listed), Chat(doc or 'none', invisible_doc or 'none'), Code(code or 'none'), unsorted or None)


def unheld(reading: Artifacts | Unfetched) -> Unheld | None:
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
    found = Unheld(Chat(doc, invisible_doc) if doc or invisible_doc else None,
                   Code(published) if published else None, reading.unsorted)
    return found if found.chat or found.code or found.unsorted else None


def uncaptured(artifacts: Artifacts | Unfetched, accounts: dict[str, Account | Unfetched]) -> Uncaptured | None:
    """Every chat of each account and every artifact nothing held brings level, each without its
    act, since the capture is offered once, from the listing; None where nothing is unlevel."""
    chats = {provider: {cid: replace(chat, act=None) for cid, chat in reading.chats.items()} or None
             if isinstance(reading, Account) and isinstance(reading.chats, dict) else None
             for provider, reading in accounts.items()}
    found = Uncaptured(chats.get('claude'), chats.get('gemini'), unheld(artifacts))
    return found if found.claude_chats or found.gemini_chats or found.claude_artifacts else None
