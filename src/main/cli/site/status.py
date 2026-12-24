"""
status.py - bare `corpus-yoga site`: the publish tree against its sources, the corpus page and
the deploy mount, read as rows on stdin from site.sh, which holds what a page is (issues/759):
`pages absent <standing>` where the publish tree is absent, `page <file> <standing>`, `index <title>` or `index ABSENT`,
`deploy <words>`, `fetch <words>` where rpus.co could not be read as it stands, `clone <words>
[<command> <what it does>]` where the clone stands to its origin (issues/1020), `land <file> <what
changes>` for each file corpus-yoga site sync would land on rpus.co (issues/881) - the corpus
page one row per line of its comparison, `<part>: <words>`, said as facts beneath the file -
tab-separated. Reads; writes nothing but the clone's record of rpus.co, which site.sh fetches.
"""
import sys
from dataclasses import dataclass
from pathlib import Path
import re
import facts
import spell
import tier
import indexing
import page_build
import page_declaration as declared  # what the page declares, read back against the corpus (issues/1000)
from present_corpus import built_from

REPO = tier.REPO


@dataclass
class CorpusPage:
    title: str = facts.named('the corpus page')
    built: str | None = None           # what the page says it was built from (issues/1240)
    indexing: str | None = None        # the page's index and categories against those held


@dataclass
class Build:
    """The tree against what site build would write - offered only once the index stands."""
    standing: str
    act: facts.Would | None = None


@dataclass
class Site:
    publish_tree: str
    sources: str
    pages: dict | str   # each stale page by its file, that all are current, or absent
    index: CorpusPage | facts.Finding | str = facts.named('index.html')
    lags: dict[str, dict[str, str] | str] | dict[str, str | facts.Would | facts.Unsettled] | str | facts.Unsettled = facts.Unsettled(facts.phrase('unread - no page and no corpus to compare'), 'site')   # the page's declarations against the corpus (issues/1000)
    deploy: str = ''
    fetch: facts.Unsettled | None = None      # where rpus.co could not be read as it stands, and so is read as last fetched (issues/1020)
    clone: str | facts.Finding | None = None   # where the clone stands to the branch rpus.co serves; a finding where publish refuses it
    build: Build | None = None
    publish: dict | str = facts.phrase('nothing to land - rpus.co holds the tree as assembled')   # what would land, under the act that lands it (issues/881, issues/1028)


@dataclass
class Status:
    site: Site
    now: dict | str = facts.phrase('none - nothing to do')   # every act the body names, gathered (issues/1028)


def read_lag(site: Site) -> bool:
    """The page's declarations against the corpus now (issues/1000), said under lags: - each
    conversation whose metrics moved, a regression as a warning, the absent and the gone -
    and whether any lag stands. The page and the corpus are read from the tiers in force."""
    page_file = tier.DATA / 'output' / 'site' / 'index.html'
    md_root = tier.DATA / 'output' / 'markdown'
    if not page_file.is_file() or not md_root.is_dir():
        return False
    page = declared.page_declarations(page_file.read_text())
    if page is None:
        site.lags = facts.Unsettled(facts.phrase('unread - the page declares no counts'), 'site')
        return True
    try:
        corpus = declared.corpus_declarations(md_root)
    except KeyError:
        # a render before the turn counts' home (issues/1001): the run re-renders the corpus, the counts with it
        site.lags = {'unread': facts.Unsettled(facts.phrase('the corpus predates its turn counts by role'), 'site'),
                     'act': facts.Would(spell.line('pipeline', 'run'), {'data/output/markdown': 1})}
        return False
    found = declared.lag(page, corpus)
    if not found:
        site.lags = facts.phrase('none - current with the corpus ({n} conversation(s))', n=len(corpus))
        return False
    said: dict[str, dict[str, str] | str] = {}
    for cid, moved in found.regressed.items():
        said[cid] = {metric: facts.phrase('WARN - regressed from {old} to {new}', old=old, new=new) for metric, (old, new) in moved.items()}
    for cid, moved in found.lagging.items():
        said[cid] = {metric: facts.phrase('{old} to {new}', old=old, new=new) for metric, (old, new) in moved.items()}
    for cid in found.absent_from_page:
        said[cid] = facts.phrase('absent from the page')
    for cid in found.gone_from_corpus:
        said[cid] = facts.phrase('gone from the corpus')
    site.lags = said
    return True


def indexing_moved() -> bool:
    """Whether the page's index or categories differ from those held: the page records
    what they were by content, in its corpus-yoga-built-from meta."""
    page_file = tier.DATA / 'output' / 'site' / 'index.html'
    if not page_file.is_file():
        return False
    found = re.search(r'<meta name="corpus-yoga-built-from" content="([^"]*)">', page_file.read_text())
    held = built_from(indexing.INDEXED_FILE, tier.DATA / 'output' / 'indexing' / 'inferred-chat-categories.json')
    return found is None or found.group(1) != held


def main() -> int:
    rows = [row.split('\t') for row in sys.stdin.read().splitlines() if row.strip()]
    stale = {row[1]: row[2] for row in rows if row[0] == 'page'}
    absent = any(row[0] == 'pages' and row[1] == 'absent' for row in rows)
    standing = next((row[2] for row in rows if row[0] == 'pages'), facts.phrase('current with rsc/site/'))
    title = next((row[1] for row in rows if row[0] == 'index'), 'ABSENT')
    index: CorpusPage | facts.Finding | str = CorpusPage(title)
    unprojected = any(row[0] == 'corpus' and row[1] == 'unprojected' for row in rows)
    if title == 'ABSENT' and unprojected:
        index = facts.phrase('unbuilt - no projected corpus to build it from')
    elif title == 'ABSENT':
        index = facts.phrase('absent - the corpus page is unbuilt')
    land: dict = {}
    for row in rows:
        if row[0] != 'land' or len(row) < 3:
            continue
        at = land                 # the file, then the keys the comparison's fact stands under, then its value (issues/1028)
        for key in row[1:-2]:
            if not isinstance(at.get(key), dict):
                at[key] = {}
            at = at[key]
        at[row[-2]] = row[-1]
    site = Site('data/output/site/ (rpus.co)', 'rsc/site/', stale or standing, index,
                deploy=next((row[1] for row in rows if row[0] == 'deploy'), ''))
    site.fetch = next((facts.Unsettled(row[1], 'site') for row in rows if row[0] == 'fetch'), None)
    position = next((row for row in rows if row[0] == 'clone'), None)
    refused = position is not None and len(position) >= 4      # a clone publish refuses: no served branch, another branch, diverged
    if position is not None:
        site.clone = facts.Finding(position[1]) if refused else position[1]
    lagging = read_lag(site)
    moved = indexing_moved()
    if isinstance(site.index, CorpusPage) and moved:
        site.index.indexing = facts.phrase('stale - the index or the categories moved since the page was built')
    page_file = tier.DATA / 'output' / 'site' / 'index.html'
    build = page_build.stated(page_file.read_text()) if page_file.is_file() else None
    elsewhere = page_build.code_moved(build) if build is not None else facts.phrase('the page does not say what it was built from')
    if isinstance(site.index, CorpusPage):
        site.index.built = (facts.phrase('store {store}, commit {commit}, in {room} at {at}', store=build.store, commit=build.commit, room=build.room, at=build.at)
                            + (f' - {elsewhere}' if elsewhere else '')) if build is not None else elsewhere
    due = {name: 1 for name, stands in (('data/output/site/', absent or bool(stale)),
                                         ('index.html', title == 'ABSENT' and not unprojected or lagging or moved or title != 'ABSENT' and not unprojected and elsewhere is not None)) if stands}
    if due:
        waits = indexing.waits_on(indexing.MARKDOWN_DIR) if not unprojected else None
        site.build = (Build(waits) if waits is not None else
                      Build(facts.phrase('due - the tree differs from what site build would write'), facts.Would(spell.line('site', 'build'), due)))
    if land and not absent and not refused and not due:
        # what would land, each file with what changes in it, under the act that lands it (issues/881,
        # issues/998); a clone the publish refuses has its finding instead
        site.publish = {'act': facts.Would(spell.line('site', 'sync'), land)}
    elif land:
        site.publish = land
    elif site.deploy != facts.phrase("the mount ext/mnt/site is present, rpus.co's clone"):
        site.publish = facts.phrase('nothing can land - no clone of rpus.co is mounted')
    out = Status(site)
    out.now = facts.now_of(out) or facts.phrase('none - nothing to do')
    facts.say(out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
