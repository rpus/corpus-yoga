"""
publish.py - each page a held Claude Code session published on claude.ai, read from the session's
record, and what the store holds of it (issues/1265, issues/1286).

A publish is an Artifact tool call whose result reads `Published <file> at <address>`, the
address either https://claude.ai/code/artifact/<page uuid> or https://claude.ai/artifact/<slug>.
A session held twice - in two rooms, or in two project folders - is one record, its tool calls
counted once. The n-th publish of a file in a session is held in the session's folder under
claude/code/downloaded/ as a chat's n-th handing of a file is held in the chat's under
claude/chat/downloaded/: <stem>-v<n><ext>, and the version rebuilt from the record at
rebuilt/<stem>-v<n><ext>; claude.ai's answer to a request for a version it no longer serves is kept
as a chat's refused revision is, at <stem>-v<n><ext>.txt in the session's folder of the refusal
store, data/input/claude/code/download-refusal (issues/1300).

A publish is rebuilt as the content of the session's last Write of the published file before it,
and only where no other tool call between that Write and the publish names the file - a Bash
command, an Edit, a script: the record holds what such a call asked, never what it wrote. A Read,
and another publish of the file, change nothing.

What the store holds: a page the store holds is published once for each entry of its history,
oldest first, so its n-th publish is its n-th version; a version the store lacks is one claude.ai
no longer serves, the content host serving only the live one. A page neither the store nor the
account's listing holds is one claude.ai no longer holds. A page the listing holds and the store
does not is the capture's to take, and owes nothing here.
"""
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import facts
import held
import library
import spell
import tier

_PUBLISHED = re.compile(r'Published (.*) at https://claude\.ai/(?:code/)?artifact/([A-Za-z0-9-]+)')
_UNCHANGING = ('Artifact', 'Read')
_ARTIFACT = b'"Artifact"'


def sessions_root() -> Path:
    """claude's Claude Code session store, as the agent pipeline declares it."""
    declared = json.loads((tier.REPO / 'src' / 'main' / 'agent' / 'pipeline.json').read_text())['input']
    return tier.REPO / declared.replace('<provider>', 'claude')


def store_root() -> Path:
    """claude's store of page versions, as the browser pipeline declares it."""
    import account
    return tier.DATA / 'input' / account.declared_store('live')


def library_root() -> Path:
    """Where the versions claude.ai no longer serves are held: claude's code downloaded/, which
    the browser verbs alone write, as they alone write the chat's - the collate's placed copies
    stand apart, under published-page/."""
    return library.CODE_LIBRARY


@dataclass(frozen=True)
class Publish:
    """One publish: the session that made it, the file published, its order among that session's
    publishes of the file, the page's address, when, and the file's text where the record
    rebuilds it."""
    session: str
    path: str
    n: int
    address: str
    at: str
    rebuilt: str | None

    @property
    def own(self) -> str:
        """The name this publish is held under in its session's library folder."""
        return library.revision_name(PurePosixPath(self.path).name, self.n)


def _said(block: dict) -> str:
    content = block.get('content')
    if isinstance(content, str):
        return content
    return ''.join(item.get('text', '') for item in content or [] if isinstance(item, dict))


def _naming(texts: list[bytes], wanted: tuple[bytes, ...]) -> list[bytes]:
    """The lines of a session's records that name any of wanted, each once, in the records' order."""
    found: dict[tuple[int, int], bytes] = {}
    for which, text in enumerate(texts):
        for word in wanted:
            at = text.find(word)
            while at != -1:
                start = text.rfind(b'\n', 0, at) + 1
                end = text.find(b'\n', at)
                end = len(text) if end == -1 else end
                found.setdefault((which, start), text[start:end])
                at = text.find(word, end)
    return [line for _key, line in sorted(found.items())]


def _uses(lines: list[bytes]) -> tuple[list[tuple[str, dict]], dict[str, str]]:
    """The tool calls among lines, each once, in the order made, with when; and each call's
    result text."""
    calls: dict[str, tuple[str, int, dict]] = {}
    results: dict[str, str] = {}
    for order, line in enumerate(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        message = entry.get('message') if isinstance(entry, dict) else None
        content = message.get('content') if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'tool_use' and isinstance(block.get('id'), str) and block['id'] not in calls:
                calls[block['id']] = (str(entry.get('timestamp') or ''), order, block)
            elif block.get('type') == 'tool_result' and isinstance(block.get('tool_use_id'), str):
                results.setdefault(block['tool_use_id'], _said(block))
    ordered = sorted(calls.values(), key=lambda call: (call[0], call[1]))
    return [(at, block) for at, _order, block in ordered], results


def _rebuilt(path: str, before: list[dict]) -> str | None:
    """The text a file held when published: its last Write before, where no call since names it."""
    for block in reversed(before):
        said = block.get('input')
        given: dict = said if isinstance(said, dict) else {}
        if block.get('name') == 'Write' and given.get('file_path') == path:
            content = given.get('content')
            return content if isinstance(content, str) else None
        if block.get('name') not in _UNCHANGING and path in json.dumps(given, ensure_ascii=False):
            return None
    return None


def publishes(sessions: Path) -> list[Publish]:
    """Every publish the held sessions record (<machine>/<project>/<session uuid>.jsonl), by
    session and in the order made."""
    by_session: dict[str, list[Path]] = {}
    for record in sorted(sessions.glob('*/*/*.jsonl')) if sessions.is_dir() else []:
        by_session.setdefault(record.stem, []).append(record)
    out: list[Publish] = []
    for session, records in sorted(by_session.items()):
        texts = [record.read_bytes() for record in records]
        if not any(_ARTIFACT in text for text in texts):
            continue
        uses, results = _uses(_naming(texts, (b'"Artifact"', b'Published ')))
        found = [(at, block, _PUBLISHED.match(results.get(block['id'], ''))) for at, block in uses if block.get('name') == 'Artifact']
        published = [(at, block, match) for at, block, match in found if match]
        touching, _ = _uses(_naming(texts, tuple(sorted({match.group(1).encode() for _at, _block, match in published}))))
        counted: dict[str, int] = {}
        for at, block, match in published:
            path = match.group(1)
            counted[path] = counted.get(path, 0) + 1
            before = [use for _at, use in touching[:next((i for i, (_a, use) in enumerate(touching) if use.get('id') == block['id']), len(touching))]]
            out.append(Publish(session, path, counted[path], match.group(2), at, _rebuilt(path, before)))
    return out


def publishers(sessions: Path) -> dict[str, set[str]]:
    """Each address's publishing sessions, by the page uuid or slug the address names."""
    out: dict[str, set[str]] = {}
    for made in publishes(sessions):
        out.setdefault(made.address, set()).add(made.session)
    return out


@dataclass(frozen=True)
class Owed:
    """A publish claude.ai no longer serves: its page, and the version - None where the page
    itself is gone, so its open request is what is asked."""
    publish: Publish
    page: str
    version: str | None


def _history(page: Path) -> list[str]:
    """A held page's versions, oldest first, as its longest-held answer lists them."""
    longest: list[str] = []
    for answer in sorted(page.glob('*/openResponse.json')):
        history = json.loads(answer.read_text()).get('history')
        if isinstance(history, list) and len(history) > len(longest):
            longest = [str(entry) for entry in history]
    return list(reversed(longest))


def owed(made: list[Publish], store: Path, listed: dict[str, str]) -> list[Owed]:
    """Each publish whose version neither the store holds nor claude.ai serves: every publish of a
    page neither the store nor the listing holds, and each publish of a held page whose version
    the store lacks. listed is the listing's pages, each uuid with its slug."""
    page_of = {slug: uuid for uuid, slug in listed.items()}
    for answer in sorted(store.glob('*/*/openResponse.json')) if store.is_dir() else []:
        viewer = json.loads(answer.read_text()).get('viewerPath')
        if isinstance(viewer, str) and viewer.startswith('/artifact/'):
            page_of[viewer.rsplit('/', 1)[-1]] = answer.parent.parent.name
    by_page: dict[str, list[Publish]] = {}
    for publish in made:
        by_page.setdefault(page_of.get(publish.address, publish.address), []).append(publish)
    out: list[Owed] = []
    for page, publishes_of in sorted(by_page.items()):
        ordered = sorted(publishes_of, key=lambda publish: publish.at)
        if (store / page).is_dir():
            versions = _history(store / page)
            if len(versions) == len(ordered):
                out += [Owed(publish, page, version) for publish, version in zip(ordered, versions) if not (store / page / version).is_dir()]
        elif page not in listed:
            out += [Owed(publish, page, None) for publish in ordered]
    return out


def listed_pages(record: Path) -> dict[str, str]:
    """The pages of the account's artifact listing, each uuid with the slug of its address."""
    if not record.is_file():
        return {}
    items = json.loads(record.read_text()).get('answer', {}).get('artifacts') or []
    return {item['id']: str(item.get('open_url') or '').rsplit('/', 1)[-1] for item in items
            if isinstance(item, dict) and item.get('kind') == 'page' and item.get('source') == 'code' and item.get('id')}


def folder(session: str, dressing: dict[str, str], root: Path) -> Path:
    """A session's library folder under root."""
    return library.dir_for(session, dressing.get(session, ''), root)


def shown(session: str, dressing: dict[str, str], root: Path) -> Path:
    """A session's library folder under root as a status reads it - where it stands, else where
    it would be made - renaming nothing."""
    return library.find(session, root) or root / f"{dressing.get(session, '')}-{session[:8]}"


def refused_at(owe: Owed, root: Path) -> Path:
    """Where an input tree - data/input, or the stage's - keeps the answer claude.ai gave a capture
    that asked after an owed version."""
    return library.species_dir(root, library.REFUSED, owe.publish.session, 'code') / library.refusal_file(owe.publish.own)


def refusal(owe: Owed, captured: Path, staged: Path) -> Path | None:
    """Where the answer claude.ai gave a capture that asked after an owed version stands: in the
    store, where the promote took it, or in the stage, where the capture wrote it; None where
    neither holds it."""
    return next((place for place in (refused_at(owe, captured), refused_at(owe, staged)) if place.is_file()), None)


def label(owe: Owed) -> str:
    return f'{owe.page} / {owe.version}' if owe.version else owe.page


Asker = Callable[[str], tuple[int, str, str]]
VersionAsker = Callable[[str, str], tuple[int, str, str]]


@dataclass
class Asked:
    """What a capture asked of claude.ai: each refusal recorded, at the record's path; each
    version claude.ai served after all; and each it could not ask, with why."""
    recorded: dict[str, str] | None = None
    served: dict[str, str] | None = None
    unasked: dict[str, str] | None = None


def ask(owing: list[Owed], ask_page: Asker, ask_version: VersionAsker, dressing: dict[str, str], root: Path, at: str,
        captured: Path = library.INPUT, staged: Path = tier.STAGE_INPUT) -> Asked:
    """Ask claude.ai for each owed version whose refusal no record holds, and record each refusal
    in the stage's refusal store, in the publishing session's folder, at <stem>-v<n><ext>.txt, as a
    chat's capture records a refused file, for corpus-yoga browser promote to take into the store."""
    recorded: dict[str, str] = {}
    served: dict[str, str] = {}
    unasked: dict[str, str] = {}
    by_page: dict[str, list[Owed]] = {}
    for owe in owing:
        if refusal(owe, captured, staged) is None:
            by_page.setdefault(owe.page, []).append(owe)

    def record(owe: Owed, status: int, message: str, address: str) -> None:
        if status == 0:
            unasked[label(owe)] = facts.phrase('not asked - {why}', why=message)
            return
        if status == 200:
            served[label(owe)] = facts.phrase('claude.ai serves it - the capture takes it once corpus-yoga browser fetch lists it')
            return
        target = refused_at(owe, staged)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(library.refusal_text(address, status, message, at))
        recorded[held.shown(target, folder=False)] = facts.phrase('claude.ai answered {status} {message}', status=status, message=message or facts.phrase('nothing'))
    for page, owes in sorted(by_page.items()):
        status, message, address = ask_page(page)
        for owe in owes:
            if owe.version is None or status != 200:
                record(owe, status, message, address)
            else:
                record(owe, *ask_version(page, owe.version))
    return Asked(recorded or None, served or None, unasked or None)


def rebuild(owing: list[Owed], dressing: dict[str, str], root: Path, captured: Path = library.INPUT,
            staged: Path = tier.STAGE_INPUT) -> list[Path]:
    """Each owed version whose refusal a capture recorded and whose session's record rebuilds it,
    written at rebuilt/<stem>-v<n><ext> in the session's library folder, never over a file standing
    there; the paths written."""
    made: list[Path] = []
    for owe in owing:
        if owe.publish.rebuilt is None or refusal(owe, captured, staged) is None:
            continue
        target = library.dir_for(owe.publish.session, dressing.get(owe.publish.session, ''), root) / library.rebuilt_name(owe.publish.own)
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(owe.publish.rebuilt)
        made.append(target)
    return made


def standing(owing: list[Owed], dressing: dict[str, str], root: Path, captured: Path = library.INPUT,
             staged: Path = tier.STAGE_INPUT) -> tuple[dict[str, str], list[facts.Would]]:
    """Each publishing session's versions claude.ai no longer serves, in one line - how many are
    asked after, and how many rebuilt - with the capture that asks after each page's unasked ones,
    over the path in the stage's refusal store it records each refusal at; and the rebuild that
    writes what the records rebuild, over the paths it writes."""
    lines: dict[str, str] = {}
    asks: dict[str, dict[str, int]] = {}
    rebuilds: dict[str, int] = {}
    by_session: dict[str, list[Owed]] = {}
    for owe in owing:
        by_session.setdefault(owe.publish.session, []).append(owe)
    for session, owes in sorted(by_session.items()):
        directory = shown(session, dressing, root)
        asked = rebuilt = 0
        for owe in owes:
            rebuilding = directory / library.rebuilt_name(owe.publish.own)
            if refusal(owe, captured, staged) is not None:
                asked += 1
                if rebuilding.is_file():
                    rebuilt += 1
                elif owe.publish.rebuilt is not None:
                    rebuilds[held.shown(rebuilding, folder=False)] = 1
            else:
                asks.setdefault(owe.page, {})[held.shown(refused_at(owe, staged), folder=False)] = 1
        lines[directory.name] = facts.phrase('{asked} of {owed} published version(s) claude.ai no longer serves asked after - {rebuilt} rebuilt',
                                             asked=asked, owed=len(owes), rebuilt=rebuilt)
    lines = dict(sorted(lines.items()))
    acts = [facts.Would(spell.line('browser', 'capture', provider='claude', artifact=page), names) for page, names in sorted(asks.items())]
    if rebuilds:
        acts.append(facts.Would(spell.line('browser', 'rebuild'), rebuilds))
    return lines, acts


def here() -> tuple[list[Owed], dict[str, str], Path]:
    """The room's owed versions, read from its sessions, its store and the account's listing as
    last fetched; the corpus's dressing; and the library root they stand under."""
    import account
    owing = owed(publishes(sessions_root()), store_root(), listed_pages(account.artifact_record()))
    return owing, library.dressing(tier.DATA / 'output' / 'markdown'), library_root()
