"""
account.py - each provider's account as last fetched (corpus-yoga browser fetch records it at
fetch/<provider>/chat/listing.json) against the captures in the stage and the store: each chat
nothing held brings level, with what each folder its capture is held in holds, and the capture that
brings them level; and the claude account's artifacts as last fetched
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
import shutil
from dataclasses import dataclass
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
    the listing gives them; the address that opens it; and its standing at each folder its capture is
    held in."""
    title: str | None
    address: str
    updated: str | None
    standing: held.Standing


@dataclass
class Account:
    """One provider's account as last fetched, against the captures, with the one capture that brings
    every chat of it level (issues/1269)."""
    fetched: str
    chats_listed: int
    new_since_capture: int
    grown_since_capture: int
    captured_but_no_longer_listed: int
    ends_compared: int | None = None
    lacking_files_handed_over: int | None = None
    chats: dict[str, Listed] | str = facts.named('chats', default='none')   # by chat
    act: facts.Would | None = None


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
    """A chat nothing held brings level, with the address that opens it."""
    from capture import PROVIDERS
    return Listed(title, PROVIDERS[provider]['chat_url'].format(id=cid), updated, standing)


def sweep(provider: str, folders: dict[Path, int]) -> facts.Would | None:
    """The bare sweep of a provider, over each stage folder it is to write, with how many it writes
    there; None where there is nothing: what a status lists as uncaptured is what the sweep takes
    (issues/1269)."""
    return facts.Would(spell.line('browser', 'capture', provider=provider), {held.shown(folder): n for folder, n in folders.items()}) if folders else None


def record_level(cid: str, updated: str, held_in: tuple[Path, Path] | None = None) -> bool:
    """Whether the stage or the store holds a claude chat's record at the listing's update: of such a
    chat the sweep fetches the files it lacks, alone."""
    return claude_standing(cid, updated, held_in or held_roots())[2]


def record_of(cid: str, held_in: tuple[Path, Path] | None = None) -> Path | None:
    """The folder holding the latest record captured of a claude chat, the stage's or the store's."""
    held_records = [folder for root in held_in or held_roots() for folder in [root.joinpath(*CAPTURES['claude'], cid)] if (folder / f'{cid}.json').is_file()]
    return max(held_records, key=lambda folder: json.loads((folder / f'{cid}.json').read_text()).get('updated_at') or '', default=None)


def claude_standing(cid: str, updated: str, roots: tuple[Path, Path], files: dict[Path, int] | None = None) -> tuple[held.Standing, bool, bool]:
    """What each folder a claude capture is held in holds of one chat - the update its captured
    record carries - and each store directory lacking a file a capture fetches, with how many.
    Level where the latest held is the listing's and the library lacks none of its files; with
    whether any folder holds a capture, and whether the latest held is the listing's."""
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
    from library import UPLOADED
    for folder, lacking in (files or {}).items():
        found[held.shown(folder)] = (facts.phrase('{n} upload(s) not held', n=lacking) if folder.parent.name == UPLOADED
                                     else facts.phrase('{n} revision(s) handed over not held', n=lacking))
    current = bool(held_at) and max(held_at) >= updated
    return held.Standing(found, current and files is None), bool(held_at), current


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


def account(provider: str, record: Path, held_in: tuple[Path, Path] | None = None,
            files: dict[str, dict[Path, int]] | None = None) -> Account | Unfetched:
    """The provider's account as last fetched, against its captures in the stage and the store,
    and, for claude, against the files each chat handed over that the library lacks (`files`,
    as library.lacking_of reads them); read, never sent."""
    if not record.is_file():
        return Unfetched(facts.phrase('unfetched - no fetch has recorded what the account holds'),
                         facts.Would(spell.line('browser', 'fetch', provider=provider), {f'{provider} account': 1}))
    return against(provider, json.loads(record.read_text()), held_in, files)


def against(provider: str, kept: dict, held_in: tuple[Path, Path] | None = None, files: dict[str, dict[Path, int]] | None = None) -> Account:
    """What a fetch read of a provider's account, against its captures: the one reading the status says
    and the sweep captures by."""
    roots = held_in or held_roots()
    chats = captured(provider, roots)
    unlevel: dict[str, Listed] = {}
    new = grown = 0
    ends = lacking = None
    writes: dict[Path, int] = {}
    if provider == 'claude':
        from library import lacking_of, species_dir
        if files is None:
            files = lacking_of()
        updated = kept['updated']
        titles = kept.get('title') or {}
        ids = sorted(updated)
        lacking = 0
        for cid in ids:
            standing, held_any, current = claude_standing(cid, updated[cid], roots, files.get(cid))
            if not standing.level:
                title = facts.plain_words(titles[cid]) if titles.get(cid) else None
                unlevel[cid] = listed(provider, cid, standing, title, updated[cid])
                if not held_any:
                    new += 1
                elif not current:
                    grown += 1
                else:
                    lacking += 1
                    writes.update({species_dir(roots[0], folder.parent.name, cid): n for folder, n in files[cid].items()})
                    continue
                writes[roots[0].joinpath(*CAPTURES[provider], cid)] = 1
    else:
        ids = kept['listed']
        ends = 0
        for cid in ids:
            standing, held_any, compared = gemini_standing(cid, kept['ends'].get(cid), roots)
            ends += compared
            if not standing.level:
                unlevel[cid] = listed(provider, cid, standing)
                new, grown = (new, grown + 1) if held_any else (new + 1, grown)
                writes[roots[0].joinpath(*CAPTURES[provider], cid)] = 1
    return Account(kept.get('fetched', ''), len(ids), new, grown, len(set(chats) - set(ids)), ends, lacking, unlevel or 'none',
                   sweep(provider, writes))


@dataclass
class Artifact:
    """One artifact of the listing: its title; the address that opens it - the one way to reach an
    invisible Doc, which the artifacts page does not show; the listing's update; its standing at
    each folder its capture is held in; and, where a capture would bring it level but cannot run
    here, why."""
    title: str
    address: str
    updated: str | None
    standing: held.Standing
    capture: str | None = None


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
    """The pages Claude Code published, each by its id."""
    page: dict[str, Artifact] | str | None


@dataclass
class Artifacts:
    """The claude account's artifacts as last fetched, sorted first by the source the listing
    declares, then by what each is, as the folders the captures write read (issues/1262); an
    artifact of no such source and type unsorted, with both; and the one capture that brings each
    level that a capture can (issues/1269)."""
    fetched: str
    artifacts_listed: int
    chat: Chat
    code: Code
    unsorted: dict[str, Unsorted] | None = None
    act: facts.Would | None = None


@dataclass
class Unheld:
    """The artifacts of the listing nothing held brings level that a capture brings level, in the
    listing's own hierarchy and as it says each."""
    chat: Chat | None = None
    code: Code | None = None


@dataclass
class Uncaptured:
    """Every chat and artifact of the listings nothing held brings level that a capture brings
    level, as bare corpus-yoga browser says each - the spot
    bare corpus-yoga status grafts. An artifact no group sorts, which no capture takes, is bare
    corpus-yoga browser's alone."""
    claude_chats: dict[str, Listed] | None = None
    gemini_chats: dict[str, Listed] | None = None
    claude_artifacts: Unheld | None = None


def declared_store(unit: str) -> Path:
    """The input, under the input tree, of claude's store in the browser pipeline's declaration
    (src/main/browser/pipeline.json) whose unit is called so - the one home of its address."""
    stores = json.loads((REPO / 'src' / 'main' / 'browser' / 'pipeline.json').read_text())['provider']['claude']
    return Path(next(s['input'] for s in stores if s['unit'] == unit)).relative_to('data/input')


def file_units() -> list[str]:
    """The units of claude's stores in the browser pipeline's declaration whose glob selects files,
    each held as <store>/<conversation uuid>/<file> - one per kind of file a conversation exchanged."""
    stores = json.loads((REPO / 'src' / 'main' / 'browser' / 'pipeline.json').read_text())['provider']['claude']
    return [s['unit'] for s in stores if s.get('input_glob') == '*/*']


PLACES = {'doc': declared_store('version'), 'page': declared_store('live')}


def standing(item: dict, kind: str, roots: tuple[Path, Path]) -> held.Standing:
    """What each folder an artifact's capture is held in holds of it, and whether what is held
    brings it level: of what Claude Code published, the latest version there by its updated_at,
    level where the latest held is the listing's update; of a Doc, whose edits the listing's update
    does not follow, the latest version there by its tabs' revisions with the session that
    captured it - a record of a capture, never a claim that the Doc is as captured - level where
    any is held."""
    found: dict[str, str] = {}
    held_at: list[str] = []
    for root in roots:
        folder = root / PLACES[kind] / item['id']
        if kind == 'doc':
            versions = [(sum(kept['rev'] for kept in recorded['tabs'].values()), recorded.get('session') or '?', path.parent)
                        for path in sorted(folder.glob('*/exportMetadata.json')) for recorded in [json.loads(path.read_text())]]
            if versions:
                _, session, version = max(versions, key=lambda found_version: found_version[0])
                found[held.shown(folder)] = facts.phrase('{version}, captured by session {session}', version=version.name, session=session)
                held_at.append(version.name)
            else:
                found[held.shown(folder)] = held.nothing()
            continue
        updates = [(json.loads(opened.read_text()).get('updated_at') or '', opened.parent) for opened in sorted(folder.glob('*/openResponse.json'))]
        if not updates:
            found[held.shown(folder)] = held.nothing()
            continue
        at, version = max(updates, key=lambda found_version: found_version[0])
        found[held.shown(folder)] = facts.phrase('{version}, updated {held}', version=version.name, held=at)
        held_at.append(at)
    if kind == 'doc':
        return held.Standing(found, bool(held_at))
    return held.Standing(found, bool(held_at) and max(held_at) == (item.get('updated_at') or ''))


def offered(item: dict, kind: str, roots: tuple[Path, Path], title: str, address: str, agent: str | None) -> Artifact:
    """The artifact with its standing and, where nothing held brings it level and its capture cannot
    run here - a Doc's, where no `claude` CLI is on PATH to export it - why not."""
    held_here = standing(item, kind, roots)
    if held_here.level:
        return Artifact(title, address, item.get('updated_at'), held_here)
    if kind == 'doc' and agent is None:
        return Artifact(title, address, item.get('updated_at'), held_here,
                        capture=facts.phrase("cannot run - no claude CLI is on PATH; the README's prerequisites name it"))
    return Artifact(title, address, item.get('updated_at'), held_here)


def to_capture(group: dict[str, Artifact] | str | None) -> list[str]:
    """The ids of a group's artifacts nothing held brings level whose capture can run here."""
    return [uuid for uuid, artifact in group.items() if not artifact.standing.level and artifact.capture is None] if isinstance(group, dict) else []


def artifacts(record: Path, held_in: tuple[Path, Path] | None = None, agent: str | None = shutil.which('claude')) -> Artifacts | Unfetched:
    """The claude account's artifacts as the artifacts page last answered, each with its standing
    read at the folder its capture is held in; read, never sent. agent is the `claude` CLI a
    Doc's capture runs, None where none is on PATH."""
    if not record.is_file():
        return Unfetched(facts.phrase('unfetched - no fetch has recorded what the account holds'),
                         facts.Would(spell.line('browser', 'fetch', provider='claude'), {'claude account': 1}))
    return artifacts_against(json.loads(record.read_text()), held_in, agent)


def artifacts_against(kept: dict, held_in: tuple[Path, Path] | None = None, agent: str | None = shutil.which('claude')) -> Artifacts:
    """What a fetch read of the account's artifacts, against their captures: the one reading the
    status says and the sweep captures by."""
    listed = kept['answer']['artifacts']
    roots = held_in if held_in is not None else held_roots()
    doc: dict[str, Artifact] = {}
    invisible_doc: dict[str, Artifact] = {}
    code: dict[str, Artifact] = {}
    unsorted: dict[str, Unsorted] = {}
    for item in listed:
        source, type_ = item.get('source'), item.get('type_title')
        title, address = facts.plain_words(item.get('title', '')), item.get('open_url', '').split('?')[0]
        if (source, type_) == ('chat', 'Docs'):
            (invisible_doc if item.get('empty') is True else doc)[item['id']] = offered(item, 'doc', roots, title, address, agent)
        elif (source, type_) == ('code', None):
            code[item['id']] = offered(item, 'page', roots, title, address, agent)
        else:
            unsorted[item['id']] = Unsorted(title, address, source, type_)
    folders = {roots[0] / PLACES[kind] / uuid: 1 for kind, group in (('doc', doc), ('doc', invisible_doc), ('page', code)) for uuid in to_capture(group)}
    return Artifacts(kept.get('fetched', ''), len(listed), Chat(doc or 'none', invisible_doc or 'none'), Code(code or 'none'), unsorted or None,
                     sweep('claude', folders))


def unlevel(group: dict[str, Artifact] | str | None) -> dict[str, Artifact] | None:
    """The group's artifacts nothing held brings level; None where none is."""
    if not isinstance(group, dict):
        return None
    return {uuid: artifact for uuid, artifact in group.items() if not artifact.standing.level} or None


def unheld(reading: Artifacts | Unfetched) -> Unheld | None:
    """The reading's Docs and pages nothing held brings level; None where every
    one is level or nothing was fetched."""
    if not isinstance(reading, Artifacts):
        return None
    doc, invisible_doc, page = unlevel(reading.chat.doc), unlevel(reading.chat.invisible_doc), unlevel(reading.code.page)
    found = Unheld(Chat(doc, invisible_doc) if doc or invisible_doc else None, Code(page) if page else None)
    return found if found.chat or found.code else None


def uncaptured(artifacts: Artifacts | Unfetched, accounts: dict[str, Account | Unfetched]) -> Uncaptured | None:
    """Every chat of each account and every artifact nothing held brings level; None where nothing is unlevel."""
    chats = {provider: reading.chats if isinstance(reading, Account) and isinstance(reading.chats, dict) else None
             for provider, reading in accounts.items()}
    found = Uncaptured(chats.get('claude'), chats.get('gemini'), unheld(artifacts))
    return found if found.claude_chats or found.gemini_chats or found.claude_artifacts else None
