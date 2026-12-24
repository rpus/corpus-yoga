"""site.py - the dev gate's checks of the site and the server: the page against the corpus and rpus.co, and the daemon."""
import os
import sys
from pathlib import Path

from gate import (
    planted_environment,
    REPO_ROOT,
    SRC,
    check,
)
import send
import tier


@check(tier='code', on=['src/main/page_declaration.py', 'src/main/markdown_projection.py', 'src/main/compare_pages.py'], says=(
    'site.lag_is_read_from_declarations',
    'site.page_comparison_lists_measure_changes',
    'site.page_comparison_survives_a_new_column',
    'site.turn_instant_is_read_from_the_heading',
))
def check_site_lag(run) -> None:
    """The corpus page declares what it was rendered from per conversation - human turns,
    assistant turns, bytes - and the site status reads those declarations against the corpus
    now: a conversation that grew is a lag, one that shrank in any metric is a
    regression said as a warning, one in the corpus and not on the page is absent, one on the
    page and not in the corpus is gone. Held over the one derivation in process, with planted
    declarations: the room's page and corpus are the usr gate's."""
    import importlib
    try:
        declared = importlib.import_module('page_declaration')
    except ModuleNotFoundError:
        run('site: the page lags where its declarations differ from the corpus', False,
            'src/main/page_declaration.py is absent: nothing declares what the page was rendered from', check='site.lag_is_read_from_declarations')
        return
    md = ('---\nuuid: aaaa\nhuman: 2\nassistant: 1\n---\n\n# t\n\n## Human (1) <a id="h1"></a>\n\nhello\n\n---\n\n'
          '## Claude (1) <a id="a1"></a>\n\nhi there\n\n---\n\n## Human (2) <a id="h2"></a>\n\nmore\n\n---\n')   # as a projection writes it (issues/1001)
    counts = declared.declared_of(md)
    ok = counts == {'human': 2, 'assistant': 1, 'bytes': len(md.encode())}
    run('site: a conversation declares its human turns, assistant turns and bytes', ok,
        None if ok else f'the declaration read {counts}', check='site.lag_is_read_from_declarations')
    page = {'grown': {'human': 2, 'assistant': 2, 'bytes': 100}, 'shrunk': {'human': 3, 'assistant': 3, 'bytes': 300},
            'same': {'human': 1, 'assistant': 1, 'bytes': 10}, 'gone': {'human': 1, 'assistant': 1, 'bytes': 10}}
    corpus = {'grown': {'human': 3, 'assistant': 3, 'bytes': 160}, 'shrunk': {'human': 3, 'assistant': 2, 'bytes': 280},
              'same': {'human': 1, 'assistant': 1, 'bytes': 10}, 'new': {'human': 1, 'assistant': 0, 'bytes': 5}}
    lag = declared.lag(page, corpus)
    got = (sorted(lag.lagging), sorted(lag.regressed), sorted(lag.absent_from_page), sorted(lag.gone_from_corpus))
    expected = (['grown'], ['shrunk'], ['new'], ['gone'])
    run('site: the page lags where its declarations differ from the corpus', got == expected,
        None if got == expected else f'the lag read {got}, where (lagging, regressed, absent, gone) are {expected}',
        check='site.lag_is_read_from_declarations')
    # A turn's instant is read from its heading first - the instant a projection wrote beside the
    # anchor - and from a v7 uuid only where the heading carries none (issues/1007): a code
    # session's v4 uuids carry no instant, and its spans, bars and hover were absent for it.
    instants = getattr(declared, 'turn_instants', None)
    md = ('## Human (1) <a id="5d4f5604-b345-41d2-a166-05facdd3931d" data-at="2026-08-05T07:21:53Z"></a>\n\nx\n\n---\n\n'
          '## Claude (1) <a id="01990000-0000-7000-8000-000000000000"></a>\n\ny\n\n---\n\n'
          '## Human (2) <a id="human-2"></a>\n\nz\n\n---\n')
    got = [i.isoformat() for i in instants(md)] if instants else None
    expected = ['2026-08-05T07:21:53+00:00', '2025-08-31T12:00:24.064000+00:00']
    ok = got == expected
    run('site: a turn\'s instant is read from its heading, then from a v7 uuid', ok,
        None if ok else f'the instants read {got}, where the heading\'s and the v7 uuid\'s are {expected}',
        check='site.turn_instant_is_read_from_the_heading')
    # The landing's page comparison says a column one page lacks, once, as the table's change -
    # never a crash the status reads as nothing to land, and never a change of every row.
    compare_pages = importlib.import_module('compare_pages')
    old_table = {'columns': ['chat', 'uuid', 'name', 'turns'], 'rows': [[1, 'aaaa', 'a', 2]]}
    new_table = {'columns': ['chat', 'uuid', 'name', 'turns', 'human'], 'rows': [[1, 'aaaa', 'a', 2, 1]]}
    try:
        said = compare_pages.compare_table('data-chats', old_table, new_table, {}, {})
        why = None if said == [('data-chats', 'columns added', 'human')] else f'the comparison said {said!r}'
    except Exception as error:   # noqa: BLE001 - the failure IS the finding
        why = f'the comparison raised {type(error).__name__}: {error}'
    run('site: the page comparison says a column one page lacks once, as the table\'s change', why is None, why,
        check='site.page_comparison_survives_a_new_column')
    # A row whose content measures changed is listed with them, and rows changed elsewhere alone
    # are counted (issues/1028): a change of turns can be held to expectation, a uniform change
    # of bytes is a format's - and every count has its denominator. The live case: reading-room,
    # 2026-11-08, 127 chats changed in bytes alone listed among any whose turns had changed.
    columns = ['chat', 'uuid', 'name', 'provider', 'channel', 'turns', 'human', 'assistant', 'bytes']
    old_chats = {'columns': columns, 'rows': [[1, 'aaaaaaaa', 'a', 'claude', 'chat', 2, 1, 1, 10], [2, 'bbbbbbbb', 'b', 'claude', 'chat', 2, 1, 1, 20],
                                              [3, 'cccccccc', 'c', 'claude', 'chat', 2, 1, 1, 30]]}
    new_chats = {'columns': columns, 'rows': [[1, 'aaaaaaaa', 'a', 'claude', 'chat', 4, 2, 2, 12], [2, 'bbbbbbbb', 'b', 'claude', 'chat', 2, 1, 1, 25],
                                              [3, 'cccccccc', 'c', 'claude', 'chat', 2, 1, 1, 35], [4, 'dddddddd', 'd', 'gemini', 'chat', 2, 1, 1, 40]]}
    try:
        facts_said = compare_pages.compare_table('data-chats', old_chats, new_chats, {}, {})
    except Exception as error:   # noqa: BLE001 - the failure IS the finding
        facts_said = f'raised {type(error).__name__}: {error}'
    want = [('data-chats', 'added', 'gemini/chat (1 of 1)', 'dddddddd "d"'),
            ('data-chats', 'turns changed', 'claude/chat (1 of 3)', 'aaaaaaaa "a"', 'human', '2 (+1)'),
            ('data-chats', 'turns changed', 'claude/chat (1 of 3)', 'aaaaaaaa "a"', 'assistant', '2 (+1)'),
            ('data-chats', 'changed in bytes alone', 'claude/chat', '2 of 3')]
    run('site: the page comparison says what is added, removed and changed by group, each count of its group\'s whole - the turns changed listed, the rest counted',
        facts_said == want, None if facts_said == want else f'the comparison said {facts_said!r}', check='site.page_comparison_lists_measure_changes')


@check(tier='code', on=['src/main/cli/site', 'src/main/enact.sh', 'src/main/send.sh', 'src/main/report.sh'], says=(
    'site.clone_position_is_said',
    'site.landing_reads_the_fetched_origin',
    'site.publish_levels_the_clone',
    'site.reads_the_served_branch',
))
def check_site_reads_rpus_co(run) -> None:
    """The site reads rpus.co as it stands: what publish would land is the publish
    tree against the clone's fetched origin, never the clone's files as they last stood; the
    clone's position to that origin is said - behind, diverged - and publish brings it level by
    a fast-forward, refusing where it cannot. Held over planted clones of a local bare
    repository, since the room's clone is the usr gate's."""
    import subprocess
    import tempfile
    library = SRC / 'main' / 'cli' / 'site' / 'landing.sh'
    if not library.is_file():
        run('site: what publish would land is read against the clone\'s fetched origin', False,
            'src/main/cli/site/landing.sh does not exist: the landing compares with the clone\'s files as they last stood',
            check='site.landing_reads_the_fetched_origin')
        return
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        # the remote is a local directory, so nothing leaves the machine; the clone's sends are
        # publish's, run against a planted origin
        environment = planted_environment(**{tier.DECLARATION: send.dispatched('src/main/cli/site/sync.json')})
        environment.pop('CORPUS_YOGA_NO_SEND', None)
        def git(*words, cwd=root):
            subprocess.run(['git', *words], cwd=cwd, env=environment, check=True, capture_output=True)
        def commit(clone, text):
            (clone / 'page.html').write_text(text)
            git('add', '-A', cwd=clone)
            git('commit', '-q', '-m', text, cwd=clone)
        git('init', '-q', '--bare', '-b', 'main', 'origin.git')
        git('clone', '-q', 'origin.git', 'publisher')
        publisher = root / 'publisher'
        commit(publisher, 'one')
        git('push', '-q', 'origin', 'HEAD:main', cwd=publisher)
        for name in ('behind', 'diverged', 'elsewhere'):
            git('clone', '-q', 'origin.git', name)
        commit(root / 'diverged', 'local')
        git('switch', '-q', '-c', 'feature', cwd=root / 'elsewhere')     # a clone standing on a branch rpus.co does not serve (issues/1026)
        commit(root / 'elsewhere', 'feature')
        git('push', '-q', '-u', 'origin', 'feature', cwd=root / 'elsewhere')
        commit(publisher, 'two')
        git('push', '-q', 'origin', 'HEAD:main', cwd=publisher)
        for name in ('behind', 'diverged', 'elsewhere'):
            git('fetch', '-q', cwd=root / name)
        tree = root / 'tree'
        tree.mkdir()
        (tree / 'page.html').write_text('two')
        def said(function, *arguments):
            script = (f'REPO_DIR={str(REPO_ROOT)!r}; source "$REPO_DIR/src/main/tier.sh"; source "$REPO_DIR/src/main/report.sh"; source "$REPO_DIR/src/main/send.sh"; '
                      f'source "$REPO_DIR/src/main/enact.sh"; source "$REPO_DIR/src/main/cli/site/landing.sh"; {function} "$@"')
            done = subprocess.run(['bash', '-c', script, 'landing', *map(str, arguments)], env=environment, capture_output=True, text=True)
            return done.returncode, [line.split('\t') for line in done.stdout.splitlines() if line]
        _, landed = said('landing', root / 'behind', tree)
        run("site: what publish would land is read against the clone's fetched origin", landed == [],
            None if landed == [] else f'a clone one commit behind lands {landed}, where rpus.co already holds the tree',
            check='site.landing_reads_the_fetched_origin')
        _, behind = said('clone_position', root / 'behind')
        _, diverged = said('clone_position', root / 'diverged')
        told = (len(behind) == 1 and behind[0][:1] == ['clone'] and behind[0][1].startswith('behind')
                and len(diverged) == 1 and diverged[0][1].startswith('diverged'))
        run("site: the clone's position to its fetched origin is said", told,
            None if told else f'said {behind} of a clone behind and {diverged} of a diverged one', check='site.clone_position_is_said')
        levelled, _ = said('level_clone', root / 'behind')
        head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=root / 'behind', env=environment, capture_output=True, text=True).stdout
        tip = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=publisher, env=environment, capture_output=True, text=True).stdout
        refused, _ = said('level_clone', root / 'diverged')
        level = levelled == 0 and head == tip and refused != 0
        run('site: publish brings a clone level by a fast-forward, and refuses where it cannot', level,
            None if level else f'levelling exited {levelled} (head {"at" if head == tip else "not at"} the origin) and {refused} on a diverged clone',
            check='site.publish_levels_the_clone')
        # rpus.co is the branch it serves, the remote's default, whatever the clone has checked out
        # (issues/1026): a clone on another branch lands what rpus.co lacks, says the branch it
        # stands on, and is refused the publish by name
        _, elsewhere_lands = said('landing', root / 'elsewhere', tree)
        _, elsewhere_stands = said('clone_position', root / 'elsewhere')
        _, off = said('off_served', root / 'elsewhere')
        _, on = said('off_served', root / 'behind')
        served = (elsewhere_lands == [] and len(elsewhere_stands) == 1 and 'feature' in elsewhere_stands[0][1]
                  and off == [['feature']] and on == [])
        run('site: rpus.co is read as the branch it serves, whatever branch the clone has checked out', served,
            None if served else f'a clone on feature lands {elsewhere_lands}, stands {elsewhere_stands}, is off the served branch as {off}; one on it as {on}',
            check='site.reads_the_served_branch')


@check(tier='code', on=['src/main/cli/server/status.py', 'src/main/facts.py'], says=(
    'server.now_names_the_stop_or_the_start',
))
def check_server_standing(run) -> None:
    """The server's standing is a function of two facts of the room: the stop while the daemon
    runs; the start while the daemon is down and the book index is current - as site sync is
    offered only once no site build is due (issues/1125); none otherwise, the index's line saying
    what it waits on - read from the status's own function, since the gate's room never runs the
    daemon and a rendered-output check would sample one state."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('server_status', SRC / 'main' / 'cli' / 'server' / 'status.py')
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules['server_status'] = module
    spec.loader.exec_module(module)
    daemon_act = getattr(module, 'daemon_act', None)
    facts = sys.modules.get('facts') or __import__('facts')
    spell = sys.modules.get('spell') or __import__('spell')
    index = {'current': module.BookIndex(facts.phrase('current - written from the index')),
             'due': module.BookIndex(facts.phrase('stale - the index moved since it was written'),
                                     facts.Would(spell.line('server', 'build'), {'data/output/markdown/index.md': 1})),
             'waiting': module.BookIndex(facts.phrase('waits on corpus-yoga indexing build')),
             'no corpus': None}
    cases = [(True, 'current'), (True, 'due'), (False, 'current'), (False, 'due'), (False, 'waiting'), (False, 'no corpus')]
    said = {case: (facts.now_of({'daemon': daemon_act(case[0], index[case[1]])}) or 'none - nothing to do') for case in cases} if daemon_act else {}
    stop = {'MAY': {'corpus-yoga server stop': {'would stop': {'serve_markdown daemon': 1}}}}
    want = {(True, 'current'): stop, (True, 'due'): stop,
            (False, 'current'): {'MAY': {'corpus-yoga server start --daemon': {'would serve': {'data/output/markdown': 1}}}},
            (False, 'due'): 'none - nothing to do', (False, 'waiting'): 'none - nothing to do', (False, 'no corpus'): 'none - nothing to do'}
    run("server: its now: names the stop while the daemon runs, the start only while it is down and the book index is current, none otherwise",
        said == want, None if said == want else ('status.py declares no daemon_act(running, index)' if not daemon_act else f'said {said!r}'),
        check='server.now_names_the_stop_or_the_start')


@check(tier='code', on=['src/main/redaction.py', 'src/main/present_corpus.py', 'src/main/word_freq_literal.py', 'src/main/cli/site'], says=(
    'site.build_writes_each_value_as_its_kind',
    'site.words_count_no_path',
    'site.sync_refuses_a_value',
))
def check_site_names_no_one(run) -> None:
    """The site names no one (issues/1358): the build writes each value that names the person -
    here a planted home - as a placeholder naming its kind, the word counts count no path-like
    token, and what sync would push is refused where it holds a value, each file named by kind
    and position, never by value. Held over a planted home, corpus and clone, never the room's."""
    import json
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        home = root / 'home' / 'zzplanted'
        home.mkdir(parents=True)
        conversations = root / 'markdown' / 'claude' / 'chat' / 'conversations'
        conversations.mkdir(parents=True)
        (conversations / '01-notes.md').write_text(
            f'---\nsource: browser-capture\nuuid: 00000000-0000-4000-8000-000000000001\nhuman: 1\nassistant: 1\n---\n\n'
            f'# notes kept in {home}\n\n'
            f'## Human (1) <a id="h1"></a>\n\nsee {home}/dev/zzsegment/notes.txt and zzword\n\n---\n\n'
            '## Claude (1) <a id="a1"></a>\n\nzzword indeed\n\n---\n')
        environment = planted_environment(HOME=str(home), CORPUS_YOGA_VENV=str(Path(sys.executable).parent.parent))
        built = subprocess.run([sys.executable, str(SRC / 'main' / 'present_corpus.py'), '--markdown', str(root / 'markdown'),
                                '--indexing', str(root / 'indexing'), '--out', str(root / 'out'), '--page-out', str(root / 'site')],
                               env=environment, capture_output=True, text=True, timeout=300)
        page = root / 'site' / 'index.html'
        text = page.read_text() if page.is_file() else ''
        placed = bool(text) and str(home).lower() not in text.lower() and '[home]' in text
        run('site: the build writes each value that names the person as a placeholder naming its kind', placed,
            None if placed else (f'the build wrote no page: {built.stderr[-300:]!r}' if not text
                                 else 'the page holds the planted home' if str(home).lower() in text.lower()
                                 else 'the page holds no [home] placeholder'),
            check='site.build_writes_each_value_as_its_kind')
        table = root / 'out' / 'data-literal-words.json'
        words = json.loads(table.read_text()) if table.is_file() else {}
        human = {row[0] for row in words.get('human', {}).get('rows', [])}
        counted = 'zzword' in human and 'zzsegment' not in human
        run('site: the word counts count no path-like token', counted,
            None if counted else f'the human words were {sorted(human)!r}', check='site.words_count_no_path')

        tree, clone = root / 'site', root / 'clone'
        clone.mkdir()
        (clone / 'old.html').write_text(f'<p>kept</p>\n<p>{home}</p>\n')
        (clone / 'index.html').write_text(f'{home}\n')
        script = (f'REPO_DIR={str(REPO_ROOT)!r}; source "$REPO_DIR/src/main/tier.sh"; source "$REPO_DIR/src/main/report.sh"; source "$REPO_DIR/src/main/send.sh"; '
                  'source "$REPO_DIR/src/main/enact.sh"; source "$REPO_DIR/src/main/cli/site/landing.sh"; held_identity "$@"')
        done = subprocess.run(['bash', '-c', script, 'held', str(clone), str(tree)], env=environment, capture_output=True, text=True, timeout=120)
        rows = [line.split('\t') for line in done.stdout.splitlines() if line]
        refused = (done.returncode != 0 and len(rows) == 1 and rows[0][:2] == ['old.html', 'home']
                   and 'zzplanted' not in done.stdout + done.stderr)
        run('site: what sync would push is refused where it holds a value, named by file, kind and position', refused,
            None if refused else f'held_identity exited {done.returncode} with {rows!r}{" - the value printed" if "zzplanted" in done.stdout + done.stderr else ""}: {done.stderr[-200:]!r}',
            check='site.sync_refuses_a_value')
