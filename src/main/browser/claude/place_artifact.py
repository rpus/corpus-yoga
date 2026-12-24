"""
place_artifact.py - place each held version of each claude.ai artifact a held conversation made
in the folder of the conversation that made it, under the store's address under data/input, under
data/output (data/output/<the store's address under data/input>):
  --unit version: each Doc version, directly in claude/chat/exported-doc/<chat folder>/, each file
                  named for its own revision (issues/1283, issues/1289);
  --unit live:    each page version, under claude/code/published-page/<session folder>/<page uuid>/<live>/
                  (issues/1265);
  --unit <a file store's unit>: each file the store holds at <conversation uuid>/<path>, under the
                  store's address, at <conversation folder>/<path> (issues/1348).
The conversation's folder is named by library.dir_for as its folder under downloaded/ is, and made
where it does not stand. Placing makes the root hold exactly the held versions' copies: a file whose
bytes stand is untouched, and a file no held version gives is removed. A version's records stay in
the store.

The chat that minted a Doc is the held chat one of whose tool results reads, as its leading JSON
object, `"created": {"minted": "<doc uuid>"}` - the Claude Docs connector's answer to the call
that made it. A Doc's copy holds each tab at <name>-v<n>.md, the name its exportMetadata.json holds
for it and n its revision, and each drawing's files at <caption>-v<n><ext>, n its publish - so that
a tab two versions hold at one revision stands once.

The session that published a page is the held Claude Code session one of whose Artifact tool
results reads `Published <file> at <address>`, the address either
https://claude.ai/code/artifact/<page uuid> or https://claude.ai/artifact/<slug>, the slug the one
the page's openResponse.json names in its viewerPath. A page's copy holds each file its
openResponse.json lists, at the path listed.

A version no held conversation made, or more than one, is placed nowhere, and said; so is one
giving other bytes for a file another version gives.

Usage:
  src/run_python_script.sh src/main/browser/claude/place_artifact.py --unit version|live|<a file store's unit> [--input <store>]
"""
import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import account
import facts
import folder
import library
import tier
from publish import publishers, sessions_root
import revision
from revision import minters


def store_of(unit: str) -> Path:
    """The store whose unit is called so, as the browser pipeline declares it."""
    return tier.DATA / 'input' / account.declared_store(unit)


def library_of(unit: str) -> Path:
    """Where that store's versions are placed: its address under data/input, under data/output."""
    return tier.DATA / 'output' / account.declared_store(unit)


def doc_addresses(version: Path) -> set[str]:
    return {version.parent.name}


def page_addresses(version: Path) -> set[str]:
    """A page version's addresses: its uuid, and the slug of its viewerPath."""
    viewer = json.loads((version / 'openResponse.json').read_text()).get('viewerPath')
    slug = viewer.rsplit('/', 1)[-1] if isinstance(viewer, str) and viewer.startswith('/artifact/') else ''
    return {version.parent.name} | ({slug} if slug else set())


def doc_contents(version: Path) -> dict[str, Path]:
    """What a Doc version's library copy holds, by its name in the chat's folder: each tab's Markdown
    under the tab's name and revision, each drawing's files under its caption and publish - its id
    where it has no caption, a slash of the caption written as a hyphen. A tab name that is not one
    file's name, or a name two of its files share, cannot stand, and raises."""
    record = json.loads((version / 'exportMetadata.json').read_text())
    out: dict[str, Path] = {}
    for tab, said in record['tabs'].items():
        name = said['name']
        own = library.revision_name(name, said['rev'])
        if '/' in name or name in ('', '.', '..') or own in out:
            raise ValueError(facts.phrase('tab {tab} is named {name!r}, which cannot stand as one file of its own', tab=tab, name=name))
        out[own] = version / f'{tab}.md'
        for embed in said.get('embeds') or []:
            for kept in (embed.get('code'), embed.get('image')):
                if kept:
                    own = f"{(embed.get('caption') or embed['widget']).replace('/', '-')}-v{embed['pub']}{Path(kept).suffix}"
                    if out.get(own, version / kept) != version / kept:
                        raise ValueError(facts.phrase('two of its drawings are captioned {name!r} at one publish', name=own))
                    out[own] = version / kept
    return out


def page_contents(version: Path) -> dict[str, Path]:
    """What a page version's library copy holds: each file its openResponse.json lists, at the
    path listed. A path that leaves the copy, names the answer itself, or is not held, raises."""
    record = json.loads((version / 'openResponse.json').read_text())
    out: dict[str, Path] = {}
    for listed in record.get('files') or []:
        said = listed.get('path') if isinstance(listed, dict) else None
        path = said if isinstance(said, str) else ''
        parts = PurePosixPath(path).parts
        if not parts or parts[0] == '/' or '..' in parts or path == 'openResponse.json' or path in out:
            raise ValueError(facts.phrase("file {path!r} cannot stand within the page's copy", path=path))
        if not (version / path).is_file():
            raise ValueError(facts.phrase('file {path} is listed but not held', path=path))
        out[path] = version / path
    return out


@dataclass(frozen=True)
class Kind:
    """What differs between the artifacts placed: which conversations made one, the addresses
    a version answers to, what its copy holds, and how a version made by none or by many is said."""
    makers: Callable[[], dict[str, set[str]]]
    addresses: Callable[[Path], set[str]]
    contents: Callable[[Path], dict[str, Path]]
    within: Callable[[Path], Path]      # where in its maker's folder a version's copy stands
    unmade: Callable[[list[str]], str]


KINDS = {
    'version': Kind(lambda: minters(library.CAPTURES, library.EXPORTS), doc_addresses, doc_contents, lambda version: Path(),
                    lambda chats: facts.phrase('no held chat mints it - placed nowhere') if not chats else
                    facts.phrase('{count} held chats mint it ({chats}) - placed nowhere', count=len(chats), chats=', '.join(chats))),
    'live': Kind(lambda: publishers(sessions_root()), page_addresses, page_contents, lambda version: Path(version.parent.name, version.name),
                 lambda sessions: facts.phrase('no held session published it - placed nowhere') if not sessions else
                 facts.phrase('{count} held sessions published it ({sessions}) - placed nowhere', count=len(sessions), sessions=', '.join(sessions))),
}


@dataclass
class Placed:
    placed: dict[str, str] | None = None
    unplaced: dict[str, str] | None = None
    removed: dict[str, str] | None = None


def place(store: Path, kind: Kind, making: dict[str, set[str]], dressing: dict[str, str], root: Path,
          derived: dict[str, bytes] | None = None) -> Placed:
    """Make root hold exactly each version the store holds, copied into its maker's folder, and each
    file `derived` gives, by its path under root - a file whose bytes stand untouched, one absent or
    differing written, one neither gives removed with the folders it leaves empty - and say each
    version's outcome, each derived folder's, and each file removed."""
    placed: dict[str, str] = {}
    unplaced: dict[str, str] = {}
    files: dict[str, bytes] = dict(derived or {})
    by_folder: dict[Path, list[bool]] = {}
    given: dict[Path, dict[Path, bool]] = {}     # by folder, each held copy and whether it is to write
    for name, body in sorted(files.items()):
        copy = root / name
        by_folder.setdefault(copy.parent, []).append(not (copy.is_file() and copy.read_bytes() == body))
    for target, writes in by_folder.items():
        at = target.relative_to(tier.REPO) if target.is_relative_to(tier.REPO) else target
        placed[str(at)] = (facts.phrase('rebuilt - {written} of {count} files written', written=sum(writes), count=len(writes)) if any(writes)
                           else facts.phrase('rebuilt already - {count} files', count=len(writes)))
    for version in sorted(store.glob('*/*/')) if store.is_dir() else []:
        artifact = version.parent.name
        label = f'{artifact} / {version.name}'
        try:
            makers = sorted(set().union(*(making.get(address, set()) for address in kind.addresses(version))))
            if len(makers) != 1:
                unplaced[label] = kind.unmade(makers)
                continue
            held = kind.contents(version)
        except ValueError as refused:
            unplaced[label] = str(refused)
            continue
        target = library.dir_for(makers[0], dressing, root) / kind.within(version)
        copies = {target / name: source.read_bytes() for name, source in held.items()}
        rival = sorted(copy.name for copy, body in copies.items() if files.get(copy.relative_to(root).as_posix(), body) != body)
        if rival:
            unplaced[label] = facts.phrase('another version gives other bytes for {name} - placed nowhere', name=rival[0])
            continue
        for copy, body in copies.items():
            files[copy.relative_to(root).as_posix()] = body
            given.setdefault(target, {})[copy] = not (copy.is_file() and copy.read_bytes() == body)
    for target, writes_of in given.items():
        at = target.relative_to(tier.REPO) if target.is_relative_to(tier.REPO) else target
        written = sum(writes_of.values())
        placed[str(at)] = (facts.phrase('placed - {written} of {count} files written', written=written, count=len(writes_of)) if written
                           else facts.phrase('placed already - {count} files', count=len(writes_of)))
    removed: dict[str, str] = {}
    if files or root.is_dir():
        _, _, _, gone = folder.reconcile(root, files)
        shown = root.relative_to(tier.REPO) if root.is_relative_to(tier.REPO) else root
        removed = {f'{shown}/{name}': facts.phrase('removed - no held version gives it') for name in gone}
    return Placed(dict(sorted(placed.items())) or None, unplaced or None, removed or None)


def place_files(store: Path, dressing: dict[str, str], root: Path) -> Placed:
    """Make root hold exactly a copy of each file the file store holds, in its conversation's folder
    (issues/1348) - a file whose bytes stand untouched, one absent or differing written, one no held
    file gives removed with the folders it leaves empty - and say each folder's outcome and each
    file removed."""
    files: dict[str, bytes] = {}
    by_folder: dict[Path, list[bool]] = {}
    for name, source in library.store_copies(store, dressing, root).items():
        body = source.read_bytes()
        files[name] = body
        copy = root / name
        by_folder.setdefault(root / PurePosixPath(name).parts[0], []).append(not (copy.is_file() and copy.read_bytes() == body))
    placed: dict[str, str] = {}
    for target, writes in sorted(by_folder.items()):
        at = target.relative_to(tier.REPO) if target.is_relative_to(tier.REPO) else target
        placed[str(at)] = (facts.phrase('placed - {written} of {count} files written', written=sum(writes), count=len(writes)) if any(writes)
                           else facts.phrase('placed already - {count} files', count=len(writes)))
    removed: dict[str, str] = {}
    if files or root.is_dir():
        _, _, _, gone = folder.reconcile(root, files)
        shown = root.relative_to(tier.REPO) if root.is_relative_to(tier.REPO) else root
        removed = {f'{shown}/{name}': facts.phrase('removed - no held file gives it') for name in gone}
    return Placed(placed or None, None, removed or None)


def place_docs(store: Path, captures: Path, exports: Path, dressing: dict[str, str], root: Path) -> Placed:
    """Place each held Doc version, and beside each chat's Docs, under rebuilt/, each earlier
    revision of its tabs the minting chat's record replays (issues/1343)."""
    owing = revision.owed(captures, exports, store)
    return place(store, KINDS['version'], minters(captures, exports), dressing, root, revision.placed(owing, dressing, root))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--unit', required=True, choices=sorted(KINDS) + account.file_units())
    parser.add_argument('--input')
    arguments = parser.parse_args()
    store = Path(arguments.input) if arguments.input else store_of(arguments.unit)
    dressing = library.dressing(tier.DATA / 'output' / 'markdown')
    if arguments.unit not in KINDS:
        said = place_files(store, dressing, library_of(arguments.unit))
    elif arguments.unit == 'version':
        said = place_docs(store, library.CAPTURES, library.EXPORTS, dressing, library_of(arguments.unit))
    else:
        kind = KINDS[arguments.unit]
        said = place(store, kind, kind.makers(), dressing, library_of(arguments.unit))
    facts.say(said)
    return 0


if __name__ == '__main__':
    sys.exit(main())
