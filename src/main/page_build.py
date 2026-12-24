"""
page_build.py - what the corpus page was built from, stated on the page (issues/1240): the store's
state, the commit of the code that built it, and the room and instant of the build. The build
writes it, a reader of rpus.co sees it, bare corpus-yoga site and corpus-yoga site sync read it back.

The store's state is a digest of what the page folds: each conversation's turns by role and bytes
(src/main/page_declaration.py), and the index and categories. The code is current while the files
the page is made by are, in this checkout, what they are at the commit the page names - a commit
that changed none of them makes no build stale.

Run: each reason the built page is not this store's and this checkout's, one line each; exit 1
where there is one.
"""
import hashlib
import html
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import facts
import page_declaration
import provider
import tier

CODE = ('src/main', 'rsc/site')   # the files the page is made by
STATED = re.compile(r'\n  <meta name="corpus-yoga-build" content="([^"]*)">')
SHOWN = re.compile(r'<footer id="corpus-yoga-build"[^>]*>.*?</footer>\n', re.S)
PARTS = re.compile(r'store (?P<store>\S+); commit (?P<commit>\S+); room (?P<room>\S+); built (?P<at>\S+)$')
UNCOMMITTED = '+uncommitted'


@dataclass(frozen=True)
class Build:
    store: str
    commit: str    # as git names it, UNCOMMITTED after it where the code held changes no commit does
    room: str
    at: str


def _git(*words: str) -> subprocess.CompletedProcess:
    return subprocess.run(['git', '-C', str(tier.REPO), *words], capture_output=True, text=True)


def store_state(declarations: dict[str, dict[str, int]], indexing: str) -> str:
    """The digest of what the page folds from the store."""
    return hashlib.sha256(json.dumps([declarations, indexing], sort_keys=True).encode()).hexdigest()[:12]


def building(store: str) -> Build:
    """What a page built now, in this checkout, is built from."""
    commit = _git('rev-parse', '--short=12', 'HEAD').stdout.strip() or 'none'
    changed = _git('status', '--porcelain', '--', *CODE).stdout.strip()
    return Build(store, commit + (UNCOMMITTED if changed else ''), provider.machine(), datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))


def state(page: str, build: Build) -> str:
    """The page with what it was built from stated: in its head, for this module, and at its foot,
    for whoever reads it."""
    said = f'store {build.store}; commit {build.commit}; room {build.room}; built {build.at}'
    shown = f'Built from store {build.store} by commit {build.commit}, in {build.room}, at {build.at}.'
    page = page.replace('</title>', f'</title>\n  <meta name="corpus-yoga-build" content="{html.escape(said)}">', 1)
    before, close, after = page.rpartition('</body>')
    return f'{before}<footer id="corpus-yoga-build" style="padding: 1rem; text-align: center; font-size: 0.8rem; opacity: 0.7">{html.escape(shown)}</footer>\n{close}{after}'


def stated(page: str) -> Build | None:
    """What the page says it was built from; None where it says nothing."""
    found = STATED.search(page)
    parts = PARTS.match(html.unescape(found.group(1))) if found else None
    return Build(**parts.groupdict()) if parts else None


def unstated(page: str) -> str:
    """The page without what it was built from: two builds of one page differ in nothing else."""
    return SHOWN.sub('', STATED.sub('', page, count=1), count=1)


def code_moved(build: Build) -> str | None:
    """Why the code that built the page is not this checkout's; None where it is."""
    commit = build.commit.removesuffix(UNCOMMITTED)
    if commit != build.commit:
        return facts.phrase('its build ran code no commit holds, over commit {commit}', commit=commit)
    if _git('cat-file', '-e', f'{commit}^{{commit}}').returncode != 0:
        return facts.phrase('its build ran commit {commit}, which this checkout does not hold', commit=commit)
    if _git('diff', '--quiet', commit, '--', *CODE).returncode != 0 or _git('ls-files', '--others', '--exclude-standard', '--', *CODE).stdout.strip():
        return facts.phrase('its build ran commit {commit}, and this checkout holds other code', commit=commit)
    return None


def stale(page_file: Path, md_root: Path, indexing: str) -> list[str]:
    """Each reason the built page is not what this store and this checkout would build."""
    if not page_file.is_file():
        return [facts.phrase('data/output/site/ holds no index.html')]
    build = stated(page_file.read_text())
    if build is None:
        return [facts.phrase('the page does not say what it was built from')]
    declarations = page_declaration.corpus_declarations(md_root) if md_root.is_dir() else {}
    if not declarations:
        return [facts.phrase('this room holds no projected corpus to compare the page with')]
    now = store_state(declarations, indexing)
    moved = facts.phrase('it was built from store {then}, and the store is now {now}', then=build.store, now=now) if now != build.store else None
    return [why for why in (moved, code_moved(build)) if why is not None]


def main() -> int:
    from indexing import INDEXED_FILE
    from present_corpus import built_from
    output = tier.DATA / 'output'
    reasons = stale(output / 'site' / 'index.html', output / 'markdown', built_from(INDEXED_FILE, output / 'indexing' / 'inferred-chat-categories.json'))
    pages = {path.name: path for path in sorted((tier.REPO / 'rsc' / 'site').glob('*.html')) if path.name != 'index.template.html'}
    reasons += [facts.phrase('{file} differs from rsc/site/{file}', file=name) for name, path in pages.items()
                if not (output / 'site' / name).is_file() or (output / 'site' / name).read_bytes() != path.read_bytes()]
    for why in reasons:
        print(f'  {why}')
    return 1 if reasons else 0


if __name__ == '__main__':
    sys.exit(main())
