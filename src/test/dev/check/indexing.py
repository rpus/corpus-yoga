"""indexing.py - the dev gate's checks of the paid indexing capture, over a stand-in for its send."""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from gate import (
    REPO_ROOT,
    SRC,
    check,
)


@check(tier='code', says=('indexing.reply_without_text_is_named', 'indexing.reply_text_read_wherever_it_stands'), on=['src/main/indexing', 'src/main/tier.sh', 'src/main/report.sh'])
def check_reply_without_text(run) -> None:
    """A reply whose blocks hold no text ends the capture by name - the table and the block
    types it got - and is kept beside the run's record, never handed on as `null` to the
    rekey (issues/1121). capture.sh is loaded, its paid send replaced by a canned reply;
    every send is refused besides, so nothing outward can run."""
    reply = {'content': [{'type': 'thinking', 'thinking': 'weighing the categories'}], 'stop_reason': 'end_turn'}
    with tempfile.TemporaryDirectory() as tmp:
        canned = Path(tmp) / 'reply.json'
        canned.write_text(json.dumps(reply))
        logs = Path(tmp) / 'logs'
        script = ('canned="$2"; source "$1"; send() { cat "$canned"; }; LOGS_DIR="$3"; '
                  "set +e; capture_table '[\"chat\"]' 'chat: x' 'task' 'data' chat-categories '{\"type\": \"object\"}'; echo \"rc=$?\"")   # capture.sh sets -e
        env = {k: v for k, v in os.environ.items() if k not in ('ANTHROPIC_API_KEY', 'CORPUS_YOGA_ACT', 'CORPUS_YOGA_STAMP')}
        env.update(CORPUS_YOGA_NO_SEND='1', ANTHROPIC_API_KEY='stand-in')
        done = subprocess.run(['bash', '-c', script, '_', str(SRC / 'main' / 'indexing' / 'capture.sh'), str(canned), str(logs)],
                              capture_output=True, text=True, cwd=REPO_ROOT, env=env, timeout=120)
        kept = sorted(p for p in logs.rglob('*.reply.json') if '.chat-categories.' in p.name)
        held = bool(kept) and json.loads(kept[0].read_text()) == reply
    named = 'the chat-categories reply holds no text block - its blocks are thinking' in done.stderr
    refused = 'rc=1' in done.stdout and 'null' not in done.stdout
    ok = named and refused and held
    run('indexing: a reply that holds no text ends the capture by name, and the reply is kept', ok,
        None if ok else f'stdout {done.stdout.strip()[-160:]!r}; stderr {done.stderr.strip()[-240:]!r}; reply kept: {held}',
        check='indexing.reply_without_text_is_named')

    # A reply whose text stands after another block is read from its text block (issues/1121).
    reply = {'content': [{'type': 'thinking', 'thinking': 'weighing the categories'},
                         {'type': 'text', 'text': '{"rows": [{"chat": 1}]}'}], 'stop_reason': 'end_turn'}
    with tempfile.TemporaryDirectory() as tmp:
        canned = Path(tmp) / 'reply.json'
        canned.write_text(json.dumps(reply))
        done = subprocess.run(['bash', '-c', script, '_', str(SRC / 'main' / 'indexing' / 'capture.sh'), str(canned), str(Path(tmp) / 'logs')],
                              capture_output=True, text=True, cwd=REPO_ROOT, env=env, timeout=120)
    read = done.stdout.strip() == '{"columns": ["chat"], "rows": [[1]]}\nrc=0'
    run('indexing: a reply\'s text is read from its text block, wherever it stands', read,
        None if read else f'stdout {done.stdout.strip()[-160:]!r}; stderr {done.stderr.strip()[-160:]!r}',
        check='indexing.reply_text_read_wherever_it_stands')


@check(tier='code', says=('indexing.request_carries_the_table_shape', 'indexing.refused_reading_says_why'),
       on=['src/main/indexing', 'rsc/schema/indexing', 'src/main/report.sh', 'src/main/cli/indexing'])
def check_reply_shape(run) -> None:
    """The capture sends the API the shape of the table it asks for (issues/1161): taken from the
    table's schema family, with nothing the API's structured outputs refuse, so the rows come
    back typed; the categories table asks for the conversation's number and a palette category.
    A reading that still fails its family ends on one verdict naming the column."""
    shaper = SRC / 'main' / 'indexing' / 'reply_shape.py'
    launcher = SRC / 'run_python_script.sh'
    refused_keywords = {'minimum', 'maximum', 'minLength', 'maxLength', 'minItems', 'maxItems', 'additionalItems', 'pattern', 'multipleOf'}

    def shape(*words: str) -> object:
        done = subprocess.run([str(launcher), str(shaper), 'schema', *words], capture_output=True, text=True, cwd=REPO_ROOT, timeout=60)
        return json.loads(done.stdout) if done.returncode == 0 and done.stdout.strip() else f'exit {done.returncode}: {done.stderr.strip()[-160:]}'

    def keywords(node) -> set:
        if isinstance(node, dict):
            return set(node) | set().union(*(keywords(v) for v in node.values()))
        if isinstance(node, list):
            return set().union(*(keywords(v) for v in node)) if node else set()
        return set()

    def columns_of(said) -> dict:
        try:
            return said['properties']['rows']['items']['properties']
        except (TypeError, KeyError):
            return {}
    concepts = shape('semanticConcepts', '["word", "count", "provider"]') if shaper.is_file() else 'no reply_shape.py'
    categories = shape('chatCategories', '["chat", "category"]', 'chat={"type": "integer"}',
                       'category={"type": "string", "enum": ["one", "two"]}') if shaper.is_file() else 'no reply_shape.py'
    concept_columns, category_columns = columns_of(concepts), columns_of(categories)
    shaped = (concept_columns.get('count', {}).get('type') == 'integer'
              and concept_columns.get('provider', {}).get('enum') == ['claude', 'gemini', 'both']
              and concept_columns.get('word', {}).get('type') == 'string'
              and not keywords(concepts) & refused_keywords
              and category_columns.get('chat', {}).get('type') == 'integer'
              and category_columns.get('category', {}).get('enum') == ['one', 'two'])
    env = {k: v for k, v in os.environ.items() if k not in ('ANTHROPIC_API_KEY', 'CORPUS_YOGA_ACT', 'CORPUS_YOGA_STAMP')}
    env.update(CORPUS_YOGA_NO_SEND='1')
    capture_sh = str(SRC / 'main' / 'indexing' / 'capture.sh')
    body: object = ''
    if isinstance(concepts, dict):
        done = subprocess.run(['bash', '-c', 'source "$1"; table_request \'["word"]\' "word: x" task data "$2"', '_', capture_sh, json.dumps(concepts)],
                              capture_output=True, text=True, cwd=REPO_ROOT, env=env, timeout=60)
        try:
            body = json.loads(done.stdout)
        except ValueError:
            body = done.stdout.strip()[-200:] + done.stderr.strip()[-200:]
    sent = (isinstance(body, dict) and body.get('output_config', {}).get('format') == {'type': 'json_schema', 'schema': concepts}
            and 'valid JSON' not in json.dumps(body))
    ok = shaped and sent
    run('indexing: the capture sends the shape of the table it asks for, from the table\'s family', ok,
        None if ok else f'the concepts shape {str(concepts)[:300]}; the categories shape {str(categories)[:200]}; the request {str(body)[:300]}',
        check='indexing.request_carries_the_table_shape')

    with tempfile.TemporaryDirectory() as tmp:
        staged = Path(tmp) / 'inferred-semantic-concepts.json'
        staged.write_text(json.dumps({'columns': ['word', 'count', 'provider'], 'rows': [['category theory', '100', 'both']]}))
        done = subprocess.run(['bash', '-c', 'source "$1"; validate_capture "$2" semanticConcepts', '_', capture_sh, str(staged)],
                              capture_output=True, text=True, cwd=REPO_ROOT, env=env, timeout=60)
    verdict = next((line.strip() for line in done.stdout.splitlines() if 'indexing capture: NOT DONE' in line), '')
    says = verdict.startswith('indexing capture: NOT DONE - the reading fails semanticConcepts v2 at rows/0/count') and 'not staged' in verdict
    run('indexing: a reading that fails its family ends on a verdict naming the column', says,
        None if says else f'the capture ended {verdict or done.stdout.strip()[-200:]!r}', check='indexing.refused_reading_says_why')


@check(tier='code', says=('indexing.index_waits_in_order', 'indexing.no_run_builds_the_index_or_the_page',
                          'server.book_index_is_written_from_the_index', 'site.concepts_are_the_index'),
       on=['src/main/indexing', 'src/main/cli/server/book_index.py', 'src/main/present_corpus.py', 'src/main/cli/pipeline', 'src/main/cli/site'])
def check_index_order(run) -> None:
    """The server's book index and the site's corpus page are built only from the index of the
    capture in use (issues/1125, issues/1189): the index waits on its build alone, and again once
    the corpus moves; the server's index.md and the page's concept table are both written from it;
    and no pipeline run builds any of them. Held over a planted capture and corpus, never the room's."""
    import importlib
    indexing = importlib.import_module('indexing')
    waits_on = getattr(indexing, 'waits_on', None)
    if waits_on is None:
        run('indexing: the index waits on its build', False,
            'src/main/indexing/indexing.py has no waits_on: nothing says what the index and the page wait on',
            check='indexing.index_waits_in_order')
    else:
        kept = {name: getattr(indexing, name) for name in ('INFERRED_FILE', 'INDEXED_FILE')}
        said = []
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                conversations = root / 'markdown' / 'claude' / 'chat' / 'conversations'
                conversations.mkdir(parents=True)
                page = conversations / '01-physics.md'
                page.write_text('## Human (1) <a id="h1"></a>\n\non quasiparticles\n\n---\n\n## Claude (1) <a id="a1"></a>\n\nquasiparticles indeed\n\n---\n')
                inferred = root / 'inferred-semantic-concepts.json'
                inferred.write_text(json.dumps({'columns': ['word', 'count', 'provider'], 'rows': [['quasiparticles', 9, 'claude']]}))
                setattr(indexing, 'INFERRED_FILE', inferred)
                setattr(indexing, 'INDEXED_FILE', root / 'indexed-semantic-concepts.json')
                markdown = root / 'markdown'
                said.append(waits_on(markdown))
                built = indexing.indexed(markdown)
                indexing.INDEXED_FILE.write_text(json.dumps(built))
                said.append(waits_on(markdown))
                page.write_text(page.read_text() + '\n## Human (2) <a id="h2"></a>\n\nmore quasiparticles\n\n---\n')
                said.append(waits_on(markdown))
        finally:
            for name, value in kept.items():
                setattr(indexing, name, value)
        want = ['waits on corpus-yoga indexing build', None, 'waits on corpus-yoga indexing build']
        run('indexing: the index waits on its build - and again once the corpus moves',
            said == want, None if said == want else f'waited on {said!r}', check='indexing.index_waits_in_order')

        physics, matter = (f'{provider}/chat/conversations/01-{name}.md' for provider, name in (('claude', 'physics'), ('gemini', 'matter')))
        index = {'columns': ['headword', 'aliases', 'locators'], 'conversations': 2, 'built_from': 'sha256:x',
                 'rows': [['quasiparticles', [], [[physics, 'H', 1, 'h1'], [matter, 'G', 2, 'g2']]],
                          ['zymurgy', ['brewing'], []]]}
        book_index = importlib.import_module('book_index')
        text = book_index.index_markdown(index)
        expected = ('## Q\n\n### quasiparticles\n'
                    f'- [01-physics]({physics}#h1) — [H1]({physics}#h1)\n'
                    f'- [01-matter]({matter}#g2) — [G2]({matter}#g2)\n\n'
                    '---\n\n1 headword(s); 2 turn locators across 2 conversations.\n')
        ok = text.endswith(expected) and 'zymurgy' not in text
        run('server: the book index is written from the index, a headword with no locator left out', ok,
            None if ok else f'wrote {text[-400:]!r}', check='server.book_index_is_written_from_the_index')
        present = importlib.import_module('present_corpus')
        table = present.concept_table(index)
        want_table = {'columns': ['word', 'provider', 'channel', 'count'], 'rows': [['quasiparticles', 'claude', 'chat', 1], ['quasiparticles', 'gemini', 'chat', 1]]}
        run('site: the page\'s concepts are the index - each located headword by its turns, in each provider\'s channel',
            table == want_table, None if table == want_table else f'the table was {table!r}', check='site.concepts_are_the_index')

    plan = ''.join(subprocess.run([str(SRC / 'main' / 'cli' / 'pipeline' / 'pipeline.sh'), verb, '--plan'],
                                  capture_output=True, text=True, cwd=REPO_ROOT, timeout=120).stdout
                   for verb in ('run', 'collate'))
    built = [line.strip() for line in plan.splitlines()
             if re.search(r'\b(indexing|server|site)\b\S*\s+.*\b(build|render|assemble)\b', line)]
    run('pipeline: no run or collate builds the index, the book index or the corpus page', not built,
        None if not built else f'the plan builds them: {built!r}', check='indexing.no_run_builds_the_index_or_the_page')


@check(tier='code', on=['src/main/indexing', 'src/main/cli/indexing'], says=('indexing.the_latest_capture_held_is_in_use',))
def check_latest_capture_in_use(run) -> None:
    """The capture in use is the latest paid capture held under data/input/indexing (issues/1356):
    placing it copies its tables over the pair build and the site read and says what it changed
    against them, an earlier capture held standing beside it, and over a pair that no longer parses
    it places them all the same (issues/1330); the noun declares a promote and no
    verb that chooses among captures. Held over planted files, the module's paths pointed at them,
    never the room's."""
    import importlib
    import json
    import tempfile
    indexing = importlib.import_module('indexing')
    names = ('INFERRED_FILE', 'CATEGORIES_FILE')
    kept = {name: getattr(indexing, name, None) for name in names}
    said: dict[str, object] = {}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'output'
            out.mkdir()
            concepts, categories = out / 'inferred-semantic-concepts.json', out / 'inferred-chat-categories.json'
            def table(rows: list) -> str:
                return json.dumps({'columns': ['a', 'b'], 'rows': rows}) + '\n'
            concepts.write_text(table([['old concept', 1]]))
            categories.write_text(table([['c1', 'practical']]))
            held = Path(tmp) / 'input'
            for stamp, rows in (('2026-11-26T000000Z', ([['old concept', 1]], [['c1', 'practical']])),
                                ('2026-12-22T000000Z', ([['new concept', 2]], [['c1', 'creative'], ['c2', 'practical']]))):
                capture = held / 'indexing' / 'API-capture' / stamp
                capture.mkdir(parents=True)
                (capture / concepts.name).write_text(table(rows[0]))
                (capture / categories.name).write_text(table(rows[1]))
            for name, value in zip(names, (concepts, categories)):
                setattr(indexing, name, value)
            try:
                said['changed'] = indexing.place(held)
                said['in use'] = (json.loads(concepts.read_text())['rows'], json.loads(categories.read_text())['rows'])
                said['held'] = [d.name for d in indexing.held_captures(held)]
                for damaged in (concepts, categories):
                    damaged.write_text(damaged.read_text() + 'no table')
                indexing.place(held)
                said['damaged'] = [json.loads(f.read_text())['rows'] for f in (concepts, categories)]
            except Exception as error:   # noqa: BLE001 - the failure IS the finding
                said['raised'] = f'{type(error).__name__}: {error}'
    finally:
        for name, value in kept.items():
            if value is not None:
                setattr(indexing, name, value)
    verbs = SRC / 'main' / 'cli' / 'indexing'
    said['declared'] = {'adopt': (verbs / 'adopt.json').is_file(), 'promote': (verbs / 'promote.json').is_file()}
    want = {'changed': {'concepts added': 1, 'concepts dropped': 1, 'categories moved': 1, 'conversations newly categorised': 1},
            'in use': ([['new concept', 2]], [['c1', 'creative'], ['c2', 'practical']]),
            'damaged': [[['new concept', 2]], [['c1', 'creative'], ['c2', 'practical']]],
            'held': ['2026-11-26T000000Z', '2026-12-22T000000Z'], 'declared': {'adopt': False, 'promote': True}}
    run('indexing: the latest capture held is placed as the one in use, saying what it changed, and nothing chooses among captures',
        said == want, None if said == want else f'it held {said}, where {want}', check='indexing.the_latest_capture_held_is_in_use')


@check(tier='code', on=['src/main/indexing', 'src/main/markdown_projection.py'], says=('indexing.counts_what_a_capture_reads',))
def check_counts_what_a_capture_reads(run) -> None:
    """The corpus the indexing status counts is the chats a capture is given to read (issues/1352): over
    a planted corpus of two chats with content and one with none, which is in no list a
    capture reads, it counts two, so that a capture can cover every chat it counts."""
    import importlib
    import tier
    from markdown_projection import corpus_index
    indexing = importlib.import_module('indexing')
    data = tier.DATA
    try:
        with tempfile.TemporaryDirectory() as tmp:
            conversations = Path(tmp) / 'output' / 'markdown' / 'claude' / 'chat' / 'conversations'
            conversations.mkdir(parents=True)
            for letter, name in (('a', '1-physics'), ('b', '2-matter'), ('c', '0003-conversation-cccccccc')):
                content = 'content: none\n' if letter == 'c' else ''
                (conversations / f'{name}.md').write_text(f'---\nuuid: {letter * 8}-0000-4000-8000-000000000000\n{content}---\n\n# {name}\n')
            setattr(tier, 'DATA', Path(tmp))
            counted, read = indexing.conversation_count(), len(corpus_index(str(Path(tmp) / 'output' / 'markdown')))
    finally:
        setattr(tier, 'DATA', data)
    run('indexing: the corpus is counted by the chats a capture reads', (counted, read) == (2, 2),
        None if (counted, read) == (2, 2) else f'{counted} counted and {read} read, of two numbered chats and an empty one', check='indexing.counts_what_a_capture_reads')


@check(tier='code', on=['src/main/indexing', 'src/main/cli/indexing'], says=('indexing.index_is_the_capture_in_use',))
def check_index_is_the_capture(run) -> None:
    """The book index is built from the capture in use, with no candidates to judge (issues/1189):
    its headwords are the capture's concepts that some conversation turn phrases, each with the
    phrasings that anchor it, and a concept no turn phrases is left out; and the indexing noun has
    no verb that lists, accepts or rejects a candidate. Held over a planted capture and corpus,
    the module's paths pointed at them, never the room's."""
    import importlib
    import facts
    import spell
    indexing = importlib.import_module('indexing')
    kept = {name: getattr(indexing, name) for name in ('INFERRED_FILE', 'INDEXED_FILE')}
    said: dict[str, object] = {}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            conversations = root / 'markdown' / 'claude' / 'chat' / 'conversations'
            conversations.mkdir(parents=True)
            (conversations / '01-physics.md').write_text('## Human (1) <a id="h1"></a>\n\non quasiparticles\n\n---\n\n## Claude (1) <a id="a1"></a>\n\nquasiparticles indeed\n\n---\n')
            inferred = root / 'inferred-semantic-concepts.json'
            inferred.write_text(json.dumps({'columns': ['word', 'count', 'provider'],
                                            'rows': [['quasiparticles', 9, 'claude'], ['repository code review', 2, 'claude']]}))
            setattr(indexing, 'INFERRED_FILE', inferred)
            setattr(indexing, 'INDEXED_FILE', root / 'indexed-semantic-concepts.json')
            try:
                built = indexing.indexed(root / 'markdown')
                said['headwords'] = [row[0] for row in built['rows']]
                said['located'] = [len(row[2]) for row in built['rows']]
            except Exception as error:   # noqa: BLE001 - the failure IS the finding
                said['built'] = f'raised {type(error).__name__}: {error}'
    finally:
        for name, value in kept.items():
            setattr(indexing, name, value)
    # the status searches no turn (issues/1189): what the build left out is read from the index it
    # wrote, so bare corpus-yoga status, which reads this noun, pays nothing for the corpus's size
    kept = {name: getattr(indexing, name) for name in ('INFERRED_FILE', 'INDEXED_FILE', 'anchored_split')}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            conversations = root / 'markdown' / 'claude' / 'chat' / 'conversations'
            conversations.mkdir(parents=True)
            (conversations / '01-physics.md').write_text('## Human (1) <a id="h1"></a>\n\non quasiparticles\n\n---\n')
            inferred = root / 'inferred-semantic-concepts.json'
            inferred.write_text(json.dumps({'columns': ['word', 'count', 'provider'],
                                            'rows': [['quasiparticles', 9, 'claude'], ['repository code review', 2, 'claude']]}))
            setattr(indexing, 'INFERRED_FILE', inferred)
            setattr(indexing, 'INDEXED_FILE', root / 'indexed-semantic-concepts.json')
            try:
                indexing.INDEXED_FILE.write_text(json.dumps(indexing.indexed(root / 'markdown')))
                def searched(*_):
                    raise AssertionError('the status searched the turns')
                setattr(indexing, 'anchored_split', searched)
                held = facts.plain(indexing.status(root / 'markdown'))
                said['status'] = held.get('unanchorable') if isinstance(held, dict) else held
            except Exception as error:   # noqa: BLE001 - the failure IS the finding
                said['status'] = f'raised {type(error).__name__}: {error}'
    finally:
        for name, value in kept.items():
            setattr(indexing, name, value)
    said['judging verbs'] = sorted(set(spell.verbs('indexing')) & {'accept', 'reject', 'list-candidates'})
    want = {'headwords': ['quasiparticles'], 'located': [2], 'judging verbs': [],
            'status': {'captured concepts no conversation turn phrases, left out of the index': ['repository code review']}}
    run('indexing: the book index is the capture in use - its concepts a turn phrases, with no candidate listed, accepted or rejected - and its status reads what the build left out, searching no turn',
        said == want, None if said == want else f'it held {said}, where {want}', check='indexing.index_is_the_capture_in_use')


@check(tier='code', on=['src/main/corpus.py', 'src/main/indexing', 'src/main/cli/store'], says=('indexing.an_earlier_capture_is_superseded',))
def check_earlier_capture_superseded(run) -> None:
    """Captures name one datum (issues/1356): of the captures held, each earlier one is a
    duplicate superseded by the latest, by its name's order and whatever either holds, which
    corpus-yoga store clean offers to remove; a lone capture is no duplicate. Held over planted
    captures in a room of their own."""
    import corpus
    said: dict[str, object] = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store = root / 'indexing' / 'API-capture'
        for stamp, rows in (('2026-11-26T000000Z', [['a', 1]]), ('2026-12-22T000000Z', [['b', 2]]), ('2026-12-23T000000Z', [['a', 1]])):
            (store / stamp).mkdir(parents=True)
            (store / stamp / 'inferred-semantic-concepts.json').write_text(json.dumps({'columns': ['word', 'count'], 'rows': rows}) + '\n')
        try:
            said['three'] = sorted((d.unit.address.name, d.how, d.holder.address.name) for d in corpus.held_twice(root))
            for stamp in ('2026-11-26T000000Z', '2026-12-22T000000Z'):
                for f in (store / stamp).iterdir():
                    f.unlink()
                (store / stamp).rmdir()
            said['one'] = corpus.held_twice(root)
            said['named'] = getattr(corpus, 'HOW', {}).get('superseded')
        except Exception as error:   # noqa: BLE001 - the failure IS the finding
            said['raised'] = f'{type(error).__name__}: {error}'
    want = {'three': [('2026-11-26T000000Z', 'superseded', '2026-12-23T000000Z'), ('2026-12-22T000000Z', 'superseded', '2026-12-23T000000Z')],
            'one': [], 'named': 'superseded by'}
    run('indexing: each earlier capture held is superseded by the latest, whatever either holds, and a lone capture is none',
        said == want, None if said == want else f'it held {said}, where {want}', check='indexing.an_earlier_capture_is_superseded')
