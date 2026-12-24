"""
touch.py - each claude.ai artifact joined to the held conversations whose tool calls touched it, by
the artifact's id (issues/1250): a Doc by the Claude Docs connector's calls, a page by the Artifact
tool's calls and by the publishes the Claude Code sessions record.

A call names a Doc by its container or its ref, whole or by one of its tabs, and the Doc it makes in
its answer; it names a page by the page's address. What a call did is read from the call alone. A
file handed over after a Doc's export, in the same message, is said beside it: that the file is
that export's is a reading, which the record neither says nor denies.
"""
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

import account
import facts
import library
import publish
import revision

ADDRESS = re.compile(r'https://claude\.ai/(?:code/)?artifact/([A-Za-z0-9-]+)')
DID = {'export': 'exported', 'read': 'read', 'query': 'read'}   # the connector's calls that change no Doc; every other changes it


@dataclass(frozen=True)
class Held:
    """One artifact the stores hold: its uuid, its name, and every id a call may name it by - its
    uuid, a Doc's tabs, a page's address."""
    uuid: str
    name: str
    ids: frozenset[str]


def held(docs: Path, pages: Path) -> list[Held]:
    """Every artifact the two stores hold a version of, by its latest version's name."""
    out: list[Held] = []
    for folder in sorted(docs.iterdir()) if docs.is_dir() else []:
        tabs: set[str] = set()
        name = ''
        for record in sorted(folder.glob('*/exportMetadata.json')):
            tabs |= set(json.loads(record.read_text()).get('tabs') or {})
            read = record.with_name('readResponse.json')
            name = (json.loads(read.read_text()).get('name') or name) if read.is_file() else name
        if tabs:
            out.append(Held(folder.name, name, frozenset({folder.name} | tabs)))
    for folder in sorted(pages.iterdir()) if pages.is_dir() else []:
        versions = sorted(folder.glob('*/openResponse.json'))
        if versions:
            ids = {address for opened in versions for address in publish.page_addresses(opened.parent)}
            title = json.loads(versions[-1].read_text()).get('title')
            out.append(Held(folder.name, title if isinstance(title, str) else '', frozenset(ids)))
    return out


def named_by(given: dict) -> Iterator[str]:
    """Each id a connector call names a Doc or a tab by."""
    container, ref = given.get('container'), given.get('ref')
    if isinstance(container, dict) and container.get('kind') == 'project' and isinstance(container.get('id'), str):
        yield container['id']
    if isinstance(ref, dict) and ref.get('object') in ('project', 'file') and isinstance(ref.get('id'), str):
        yield ref['id']


def touches(conversation: dict) -> Iterator[tuple[str, str, str | None]]:
    """Each touch one chat's record holds, in the order made: the id its call names, what it did,
    and a file handed over after a Doc's export in the same message."""
    asked: dict[str, tuple[str, dict]] = {}
    for message in conversation.get('chat_messages') or []:
        exported: list[str] = []
        for block in message.get('content') or []:
            name = block.get('name') or ''
            if block.get('type') == 'tool_use' and ('Claude_Docs' in name or name == 'Artifact'):
                asked[block.get('id') or ''] = (name.rsplit('__', 1)[-1], block.get('input') or {})
            if block.get('type') != 'tool_result':
                continue
            for handing in library.handings_of({'uuid': '', 'chat_messages': [{'content': [block]}]}, True) if exported else []:
                for touched in exported:
                    yield touched, DID['export'], handing.name
            if block.get('tool_use_id') not in asked:
                continue
            tool, given = asked[block['tool_use_id']]
            if tool == 'Artifact':
                did = 'opened' if given.get('action') == 'open' else 'published' if ADDRESS.search(str(block.get('content'))) else 'named'
                for slug in dict.fromkeys(ADDRESS.findall(json.dumps(given) + str(block.get('content')))):
                    yield slug, did, None
                continue
            created = revision.answer_of(block).get('created')
            if isinstance(created, dict) and isinstance(created.get('minted'), str):
                yield created['minted'], 'made', None
            said = given.get('object') or (given.get('payload') or {}).get('object') if tool == 'create' and isinstance(given.get('payload') or {}, dict) else None
            for own in dict.fromkeys(named_by(given)):
                yield own, 'commented on' if said == 'utterance' else DID.get(tool, 'changed'), None
                if tool == 'export':
                    exported.append(own)


def joined(artifacts: list[Held], records: dict[str, dict], publishing: dict[str, set[str]], dressing: dict[str, str]) -> tuple[
        dict[str, dict[str, library.Touch] | str], dict[str, dict[str, library.Touch]]]:
    """Each held artifact with the held conversations that touched it, and each artifact a call names
    that no store holds with the conversations whose calls name it. `publishing` is each page
    address's publishing sessions."""
    own = {named: artifact for artifact in artifacts for named in artifact.ids}
    held_by: dict[str, dict[str, library.Touch]] = {f'{artifact.uuid[:8]} {artifact.name}'.rstrip(): {} for artifact in artifacts}
    unheld: dict[str, dict[str, library.Touch]] = {}

    def touch(named: str, conversation: str, did: str, handed: str | None) -> None:
        artifact = own.get(named)
        by = held_by[f'{artifact.uuid[:8]} {artifact.name}'.rstrip()] if artifact is not None else unheld.setdefault(named, {})
        said = by.setdefault(conversation, library.Touch())
        if did not in said.did:
            said.did.append(did)
        if handed is not None and handed not in (said.delivered or []):
            said.delivered = [*(said.delivered or []), handed]
    for uuid, record in sorted(records.items()):
        key = f"{uuid[:8]} {record.get('name') or ''}".rstrip()
        for named, did, handed in touches(record):
            touch(named, key, did, handed)
    for address, sessions in sorted(publishing.items()):
        for session in sorted(sessions):
            touch(address, library.folder_name(session, dressing), 'published', None)
    return {key: by or facts.phrase('no held conversation touched it') for key, by in held_by.items()}, unheld


def lacking(touched: dict[str, dict[str, library.Touch]], own: list[Held], listing: account.Artifacts | account.Unfetched) -> dict[str, library.Unheld]:
    """Each artifact the account lists or a call names that no store holds, with the conversations
    whose calls name it and what could get it: the capture that takes its kind, or that no act
    can (issues/1253). `listing` is the account's artifacts as last fetched."""
    ids = {named for artifact in own for named in artifact.ids}
    rest = dict(touched)
    out: dict[str, library.Unheld] = {}
    if isinstance(listing, account.Artifacts):
        groups = ((listing.chat.doc, facts.phrase('a Doc, exported by the Claude Docs connector')),
                  (listing.chat.invisible_doc, facts.phrase('a Doc, exported by the Claude Docs connector')),
                  (listing.code.page, facts.phrase('a page, fetched from its content host')))
        for group, how in groups:
            for uuid, artifact in group.items() if isinstance(group, dict) else []:
                named = {uuid, artifact.address.rsplit('/', 1)[-1]}
                by = {conversation: touch for own_id in sorted(named & set(rest)) for conversation, touch in rest.pop(own_id).items()}
                if not named & ids and not artifact.standing.level:
                    out[f'{uuid[:8]} {artifact.title}'.rstrip()] = library.Unheld(artifact.capture or how, by or None, artifact.act)
        for uuid, odd in (listing.unsorted or {}).items():
            by = {conversation: touch for own_id in sorted({uuid, odd.address.rsplit('/', 1)[-1]} & set(rest)) for conversation, touch in rest.pop(own_id).items()}
            out[f'{uuid[:8]} {odd.title}'.rstrip()] = library.Unheld(facts.phrase('no act - {type} of source {source}, which no capture takes', type=odd.type, source=odd.source), by or None)
    unlisted = (library.Unheld(facts.phrase('no act - the account lists it no longer')) if isinstance(listing, account.Artifacts)
                else library.Unheld(facts.phrase('unknown until {command} records what the account holds', command=listing.act.line)))
    return out | {named: replace(unlisted, touched_by=by) for named, by in rest.items()}
