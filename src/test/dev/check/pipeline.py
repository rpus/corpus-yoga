"""pipeline.py - the dev gate's checks of the pipelines: declarations, judges, caches, captures and the corpus format."""
import io
import subprocess
from pathlib import Path

from gate import (
    planted_clone,
    planted_environment,
    PIPELINES,
    REPO_ROOT,
    SRC,
    _cache_io_resolves,
    check,
)
from markdown_projection import turn_seq
import accumulate as _accumulate
import cache_io
import cli
import send
import tier


@check(tier='code', on=['src/main/corpus.py', 'src/main/browser', 'src/main/export', 'src/main/agent'], says=(
    'pipeline.every_provider_is_judged',
))
def check_providers_judged(run) -> None:
    """Every provider a pipeline captures for is judged by a family of that pipeline: a unit of the provider has at least one judge, so the rehearsal stands
    before its promotion."""
    import corpus
    unjudged = []
    for store in corpus.stores():
        if store.provider is not None and not store.globs[0].families:     # the provider's own unit, as the declaration selects it
            unjudged.append(f'{store.pipeline}/{store.provider}')
    run('pipeline: every provider a pipeline captures for is judged by a family of the pipeline', not unjudged,
        None if not unjudged else f'no family judges {", ".join(unjudged)} - their units promote on their relation alone',
        check='pipeline.every_provider_is_judged')


@check(tier='code', says=(
    'pipeline.families_are_total',
    'pipeline.validate_step_judges_the_declared_families',
    'stage.declared_families_judge',
))
def check_declared_families_judge(run) -> None:
    """A unit is judged by the families its pipeline's declaration names for its kind, whatever
    its measure: claude's session, a prefix unit, by its two families; gemini's ordering
    file, a mirror unit, by none."""
    import tempfile
    import corpus
    judged: dict[str, list[str]] = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        code = next(s for s in corpus.stores() if s.pipeline == 'agent' and s.provider == 'claude')
        (root / code.input / 'room' / 'project').mkdir(parents=True)
        (root / code.input / 'room' / 'project' / 'session.jsonl').write_text('{}\n')
        for unit in corpus.select(root, code):
            judged[unit.kind] = corpus.judges_of(unit)
        chat = next(s for s in corpus.stores() if s.pipeline == 'browser' and s.provider == 'gemini')
        (root / chat.input).mkdir(parents=True)
        (root / chat.input / 'ordering.txt').write_text('a\n')
        for unit in corpus.select(root, chat):
            judged[unit.kind] = corpus.judges_of(unit)
    want = {'session': ['claude/session', 'sessionConversation'], 'ordering': []}
    run("stage: a unit is judged by the families its declaration names for its kind, whatever its measure", judged == want,
        None if judged == want else f'the judges read {judged}, where they are {want}', check='stage.declared_families_judge')
    # the declaration is total over the pipeline's families, and the validate step validates
    # against exactly the declared families of each kind - read from its enumerate face, the
    # one that lists what it would validate (issues/1018): the declaration is one home only
    # while every reader of the pairing agrees with it.
    import subprocess
    partial = {}
    for name, declared in sorted(corpus.pipelines().items()):
        named = {f for store in corpus.stores() if store.pipeline == name for g in store.globs for f in g.families}
        if named != set(declared['schemas']):
            partial[name] = sorted(set(declared['schemas']) ^ named)
    run('pipeline: every family a pipeline declares judges some kind of its unit, and no other family does', not partial,
        None if not partial else f'declared and judging differ by {partial}', check='pipeline.families_are_total')
    validate = SRC / 'main' / 'agent' / 'validate.sh'
    schema_root = 'rsc/schema/agent/'
    enumerated: dict[str, list[str]] = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        (root / 'session').mkdir()
        for kind, provider, flag, target in (('session', 'claude', '--session', root / 'session'), ('session', 'gemini', '--session', root / 'session')):
            said = subprocess.run([str(validate), '--enumerate', '--provider', provider, flag, str(target)], capture_output=True, text=True, cwd=REPO_ROOT).stdout
            families = []
            for line in said.splitlines():
                schema = line.split('\t')[1]
                families.append(schema.split(schema_root, 1)[1].rsplit('/', 1)[0])
            enumerated[f'{provider}/{kind}'] = families
    declared_families = {f'{store.provider}/{g.kind}': list(g.families) for store in corpus.stores() if store.pipeline == 'agent' for g in store.globs}
    same = enumerated == declared_families
    run('pipeline: the agent validate step validates each kind of unit against exactly its declared families', same,
        None if same else f'the step enumerates {enumerated}, where the declaration names {declared_families}', check='pipeline.validate_step_judges_the_declared_families')


@check(tier='code', on=['src', 'rsc/cache_io.csv'], says=(
    'cache_io.paths_resolve',
    'cache_io.pipeline_tags_match',
    'cache_io.read_implies_writer',
    'cache_io.registry_parses',
    'cache_io.stands_at_its_writers_verb',
    'cache_io.pipeline_cache_is_the_registrys',
    'cache_io.every_written_cache_is_registered',
))
def check_cache_io(run) -> None:
    """The declared cache/ IO registry (rsc/cache_io.csv) must not lie: it parses, it
    covers every pipeline's gen root (so rebuild knows the pipelines),
    and — the catastrophe guard — no subtree is READ with no WRITER. A cache/ path
    the machinery consumes but nothing produces breaks the 'cache/ is reproducible
    from data/input/' contract: a fresh clone, or `corpus-yoga cache clean`, would strand the
    reader. Written-but-not-read is fine (a terminal output — a page a browser
    reads); only the read side lacking a writer is fatal. Committed registry
    only, so deterministic on any clone: code tier."""
    try:
        rows = cache_io.rows()
    except Exception as e:
        run('cache_io: registry parses: rsc/cache_io.csv', False, str(e), check='cache_io.registry_parses')
        return
    run('cache_io: registry parses: rsc/cache_io.csv', True, check='cache_io.registry_parses')

    # each pipeline's stores have their caches registered (the check below), so a pipeline
    # missing its row fails loudly at first use; this catches the reverse — a
    # pipeline TAG in cache_io naming no real pipeline (or a mismatch either way).
    tagged = cache_io.pipelines()
    run('cache_io: pipeline tags match PIPELINES', tagged == set(PIPELINES),
        f'cache_io tags {sorted(tagged)} != PIPELINES {sorted(PIPELINES)}'
        if tagged != set(PIPELINES) else None, check='cache_io.pipeline_tags_match')

    commands = {c['command'] for c in cli.commands()}
    import importlib
    layout = importlib.import_module('layout.layout')
    named = layout.commands()
    for r in rows:
        # read-but-not-written: the catastrophe (see docstring).
        read_no_writer = bool(r['read_by']) and not r['written_by']
        run(f'cache_io: {r["cache_path"]}: read implies a writer', not read_no_writer,
            'READ but not WRITTEN — a cache/ dependency nothing produces; name its '
            'producer in written_by, or the cache/ contract breaks' if read_no_writer else None, check='cache_io.read_implies_writer')
        # Every producer/reader RESOLVES — a rename that strands one (how
        # cache/browser/markdown happened) fails here, not silently.
        unresolved = [e for e in r['written_by'] + r['read_by']
                      if not _cache_io_resolves(e, commands)]
        run(f'cache_io: {r["cache_path"]}: producers/readers resolve', not unresolved,
            f'unresolved: {", ".join(unresolved)}' if unresolved else None, check='cache_io.paths_resolve')
        # Each level of the cache holds names of one kind, taken from the command tree (issues/1333):
        # cache/<command>/<verb>/ is what that verb writes, so a command, a verb and a pipeline
        # sharing a name never share an address.
        segments = r['cache_path'].split('/')
        writers = {tuple(e.split()[1:3]) for e in r['written_by'] if e.startswith('corpus-yoga ')}
        typed = len(segments) >= 3 and segments[2] in named.get(segments[1], set()) and writers == {tuple(segments[1:3])}
        run(f'cache_io: {r["cache_path"]}: stands at cache/<command>/<verb>/ of the verb that writes it', typed,
            None if typed else f'written by {", ".join(" ".join(w) for w in sorted(writers)) or "no command"}, standing at {"/".join(segments[1:3])}',
            check='cache_io.stands_at_its_writers_verb')

    # Every store's cache is a row of the registry, tagged with its pipeline, and every tagged row a
    # store's cache (issues/1181, issues/1192): the cache each unit's output stands under, at its
    # store's own input address, is the cache clean keeps and the rebuild knows.
    import corpus
    import tier
    stored = sorted((store.pipeline, corpus.store_cache_of(store.input).relative_to(tier.DATA_ROOT).as_posix())
                    for store in corpus.stores() if any(g.families for g in store.globs))   # a store no family judges has no run output
    registered = sorted((r['pipeline'], r['cache_path']) for r in rows if r['pipeline'])
    run("cache_io: each store's cache is a registry row tagged with its pipeline, and each tagged row a store's cache", stored == registered,
        None if stored == registered else f'the stores cache at {stored}, where the registry says {registered}', check='cache_io.pipeline_cache_is_the_registrys')

    # Every cache path a command declares it writes is a row of the registry, or stands above or
    # beneath one, so that no cache a verb writes goes undescribed.
    paths = [r['cache_path'] for r in rows]
    unregistered = sorted({f'corpus-yoga {act} w:{path}' for act, effect, path in layout.effects()
                           if effect == 'w' and path.startswith('cache/')
                           and not any(path == p or path.startswith(p + '/') or p.startswith(path + '/') for p in paths)})
    run('cache_io: every cache path a declaration writes is a row of rsc/cache_io.csv, or above or beneath one', not unregistered,
        '; '.join(unregistered) or None, check='cache_io.every_written_cache_is_registered')


@check(tier='code', says=('accumulate.trajectory_contract',), on=['src'])
def check_accumulate_contract(run) -> None:
    """The shared accumulate operation (src/main/export/accumulate.py) obeys
    the contract rsc/CALCULUS.md states: deposit iff
    the content differs from the NEAREST EARLIER deposit, so the store records a
    trajectory, not a set. The design turns on cases a byte-set would get wrong —
    above all that a genuine A→B→A return deposits while a re-stamp of an unchanged
    reading does not. CALCULUS.md holds the sentence; this holds
    it to account. Deterministic, tempdir-only, committed code — code tier: the
    guarantee is guarded in the repo, not only in prose."""
    import tempfile
    import shutil
    d = Path(tempfile.mkdtemp())
    try:
        def acc(stamp, content):
            return _accumulate.accumulate(d, stamp, content, suffix='.md')
        # A→B→A: every leg is a trajectory event, so all three deposit — the
        # return is exactly what a folder-wide content set would erase.
        cases = [
            ('A deposits',              acc('2026-01-01T000000Z', 'A') == 'deposited'),
            ('B deposits',              acc('2026-01-02T000000Z', 'B') == 'deposited'),
            ('A→B→A return deposits',   acc('2026-01-03T000000Z', 'A') == 'deposited'),
            # a re-stamp of an unchanged reading (A again, nothing between) is not
            # an event — suppressed; this is the re-stamp bug's fix.
            ('re-stamp suppressed',     acc('2026-01-04T000000Z', 'A') == 'unchanged'),
            # re-run of an existing stamp with identical content is idempotent.
            ('idempotent re-run',       acc('2026-01-03T000000Z', 'A') == 'unchanged'),
            # same stamp, different content: conflict, and nothing is written.
            ('same-stamp mismatch → conflict',
                                        acc('2026-01-03T000000Z', 'Z') == 'conflict'),
            ('conflict leaves deposit immutable',
                (d / '2026-01-03T000000Z.md').read_text() == 'A'),
        ]
        # a deposit beside, in the store a staged one is promoted into, enters the comparison as one here does.
        def staged(stamp, content):
            try:
                return _accumulate.accumulate(d / 'staged', stamp, content, suffix='.md', beside=(d,))
            except TypeError as unknown:
                return f'no store is read beside the one written ({unknown})'
        cases += [('a reading the store beside holds is not staged', staged('2026-01-06T000000Z', 'A') == 'unchanged'),
                  ('a new reading is staged, the store beside untouched',
                   staged('2026-01-07T000000Z', 'C') == 'deposited' and not (d / '2026-01-07T000000Z.md').exists()),
                  ('a stamp the store beside holds with other content is a conflict', staged('2026-01-03T000000Z', 'Z') == 'conflict')]
        failed = [name for name, ok in cases if not ok]
        run('accumulate: the CALCULUS trajectory contract (issues/22)',
            not failed, 'cases failed: ' + '; '.join(failed) if failed else None, law='L1 L6', check='accumulate.trajectory_contract')
    finally:
        shutil.rmtree(d, ignore_errors=True)


@check(tier='code', on=['src/main'], says=('pipeline.run_reads_one_unit',))
def check_run_reads_one_unit(run) -> None:
    """A unit's outputs from corpus-yoga pipeline run are the same whatever corpus it is run in:
    in a scratch copy of the checkout, the browser pipeline runs over one planted claude capture,
    then again with an earlier one beside it, and every file the first run wrote the second writes
    at the same path, with the same bytes - each validation record excepted, which carries its
    run's time."""
    import json
    import os
    import shutil
    import subprocess
    import sys
    import tempfile

    def conversation(uuid: str, at: str, name: str) -> dict:
        turn = {'content': [], 'created_at': at, 'updated_at': at, 'attachments': [], 'files': []}
        return {'uuid': uuid, 'name': name, 'summary': '', 'created_at': at, 'updated_at': at, 'model': 'claude-x',
                'current_leaf_message_uuid': uuid[:8] + '-m2', 'chat_messages': [
                    {**turn, 'uuid': uuid[:8] + '-m1', 'parent_message_uuid': '00000000-0000-4000-8000-000000000000',
                     'sender': 'human', 'text': 'hi'},
                    {**turn, 'uuid': uuid[:8] + '-m2', 'parent_message_uuid': uuid[:8] + '-m1',
                     'sender': 'assistant', 'text': 'hello'}]}

    def written(room: Path) -> dict[str, bytes]:
        found = {}
        for root in ('data', 'cache'):
            for path in sorted((room / root).rglob('*')):
                relative = path.relative_to(room).as_posix()
                if path.is_file() and not relative.startswith('data/input/'):
                    found[relative] = b'' if '/validation/' in relative else path.read_bytes()
        return found

    later = ('aaaaaaaa-0000-4000-8000-000000000000', '2026-02-01T00:00:00.000000Z', 'later chat')
    earlier = ('bbbbbbbb-0000-4000-8000-000000000000', '2026-01-01T00:00:00.000000Z', 'earlier chat')
    runs: list[tuple[dict[str, bytes], list[str]]] = []
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        environment = _room_environment(room)
        for units in ([later], [later, earlier]):
            for root in ('data', 'cache'):
                shutil.rmtree(room / root, ignore_errors=True)
            for uuid, at, name in units:
                unit = room / 'data' / 'input' / 'claude' / 'chat' / 'API-capture' / uuid
                unit.mkdir(parents=True)
                (unit / 'apiConversation.json').write_text(json.dumps(conversation(uuid, at, name)))
            ran = subprocess.run([str(room / 'src' / 'main' / 'browser' / 'run.sh')], cwd=room, env=environment,
                                 capture_output=True, text=True, timeout=300)
            runs.append((written(room), (ran.stdout + ran.stderr).strip().splitlines()))
    (alone, words), (beside, _) = runs
    moved = sorted(path for path in alone if path not in beside)
    changed = sorted(path for path in alone if path in beside and alone[path] != beside[path])
    holds = bool(alone) and not moved and not changed
    run('pipeline: a unit\'s outputs from the run are the same whatever corpus it is run in', holds,
        None if holds else
        f'the run over one capture wrote nothing - its last words are {words[-1] if words else "(none)"}' if not alone else
        '; '.join([f'{path} is not written where an earlier capture stands beside it' for path in moved]
                  + [f'{path} holds other bytes where an earlier capture stands beside it' for path in changed]),
        check='pipeline.run_reads_one_unit')


@check(tier='code', on=['src/main/cli/pipeline', 'src/declared_parser.py', 'src/main/cli/cli.py'], says=('pipeline.rehearsal_is_the_run_aimed_at_the_stage',))
def check_rehearsal_is_the_run(run) -> None:
    """The rehearsal is the pipeline run aimed at the stage (issues/1165): `corpus-yoga pipeline run
    --stage-rehearsal`, the flag exclusive of a pipeline and so of an item, which only a pipeline
    precedes - its form says so, the declared parser takes the flag alone and a pipeline with its item,
    and refuses the flag beside a pipeline - and `pipeline rehearse` is no verb. Held over the
    declarations and the parser built from them; no pipeline runs."""
    import contextlib
    import io as _io
    import spell
    from declared_parser import command_parser
    form = next((line.split('form: ', 1)[1] for line in subprocess.run(
        [str(REPO_ROOT / 'corpus-yoga'), 'pipeline', '-h'], capture_output=True, text=True, cwd=REPO_ROOT, timeout=60).stdout.splitlines()
        if line.strip().startswith('form: corpus-yoga pipeline run')), None)
    def parses(*argv: str) -> bool:
        with contextlib.redirect_stderr(_io.StringIO()):
            try:
                command_parser('pipeline').parse_args(list(argv))
            except SystemExit:
                return False
        return True
    said = {'form': form, 'flag alone': parses('run', '--stage-rehearsal'), 'a pipeline and its item': parses('run', 'browser', 'x'),
            'the flag beside a pipeline': parses('run', '--stage-rehearsal', 'browser'), 'rehearse a verb': 'rehearse' in spell.verbs('pipeline')}
    want = {'form': 'corpus-yoga pipeline run [<pipeline> | --stage-rehearsal] [<item>] [--plan]', 'flag alone': True,
            'a pipeline and its item': True, 'the flag beside a pipeline': False, 'rehearse a verb': False}
    run('pipeline: the rehearsal is corpus-yoga pipeline run --stage-rehearsal, exclusive of a pipeline and its item, and rehearse is no verb',
        said == want, None if said == want else f'it holds {said}, where {want}', check='pipeline.rehearsal_is_the_run_aimed_at_the_stage')


@check(tier='code', on=['src/main/cli/pipeline', 'src/main/steps.sh', 'src/main/browser', 'src/main/export', 'src/main/agent'], says=('pipeline.plan_says_map_or_reduce',))
def check_plan_says_map_or_reduce(run) -> None:
    """Each plan says of every step whether it maps one unit or reduces over all of them (issues/1191):
    every step of `corpus-yoga pipeline run --plan` maps, every step of `collate --plan` reduces, and the
    run's one other line is the dev gate it opens on, over src/ and rsc/. Read from the plans as
    printed, which are the step lists that execute."""
    import re
    def steps(verb: str) -> list[str]:
        plan = subprocess.run([str(SRC / 'main' / 'cli' / 'pipeline' / 'pipeline.sh'), verb, '--plan'],
                              capture_output=True, text=True, cwd=REPO_ROOT, timeout=120).stdout
        return [line.strip() for line in plan.splitlines() if re.search(r'\S {2,}\S', line) and not line.strip().startswith(('tooling:', 'tail:'))]
    unmarked = ([f'run: {line[:60]}' for line in steps('run') if '(map - one unit' not in line and not line.startswith('corpus-yoga test run ')]
                + [f'collate: {line[:60]}' for line in steps('collate') if '(reduce - all units' not in line])
    run('pipeline: every step of the run maps one unit and every step of the collate reduces over all, as each plan says', not unmarked,
        '; '.join(unmarked[:6]) + (f'; ... {len(unmarked)} in all' if len(unmarked) > 6 else '') if unmarked else None,
        check='pipeline.plan_says_map_or_reduce')


@check(tier='code', on=['src/main/cli/pipeline', 'src/main/indexing', 'src/main/export', 'src/main/browser'], says=('pipeline.collate_places_what_a_later_step_reads_first',))
def check_collate_order(run) -> None:
    """The collate places the indexing capture in use before the export's page reads it, so that one
    collate repairs a pair that was damaged (issues/1330), and the conversations before the summaries
    kept beside them: read from its plan, which takes the pipelines in the order the collate does."""
    plan = subprocess.run([str(SRC / 'main' / 'cli' / 'pipeline' / 'pipeline.sh'), 'collate', '--plan'],
                          capture_output=True, text=True, cwd=REPO_ROOT, timeout=120).stdout
    steps = [line.strip() for line in plan.splitlines() if '(reduce - all units' in line]
    at = {step: next((i for i, line in enumerate(steps) if line.startswith(step + ' ')), -1) for step in ('place', 'present', 'project_markdown', 'corpus-yoga summaries render')}
    late = [f'{first} is not before {then}' for first, then in (('place', 'present'), ('project_markdown', 'corpus-yoga summaries render'))
            if not 0 <= at[first] < at[then]]
    run('pipeline: the collate places the capture in use before the page that reads it, and the conversations before their summaries', not late,
        '; '.join(late) or None, check='pipeline.collate_places_what_a_later_step_reads_first')


@check(tier='code', on=['src/main/tier.py', 'src/main/tier.sh', 'src/main/corpus.py'], says=('pipeline.unit_cache_at_its_input_address',))
def check_unit_cache_address(run) -> None:
    """Each unit's run output stands at the unit's own input address under cache/pipeline/run (issues/1192):
    for a unit of every store, in python and the shell alike, its cache is its path under the input tree,
    a session's .jsonl dropped, re-rooted at cache/pipeline/run - so that a unit's input and what the run
    derived from it are one relative path under two roots."""
    import corpus
    import tier
    said, want = {}, {}
    for store in corpus.stores():
        unit = store.input / ('m/p/s.jsonl' if store.pipeline == 'agent' and store.provider == 'claude' else 'u')
        path = tier.DATA / 'input' / unit
        cache_of = getattr(tier, 'cache_of', None)
        python_side = cache_of(path).relative_to(tier.DATA_ROOT).as_posix() if cache_of else '?'
        shell_side = subprocess.run(['bash', '-c', 'source "$1"; cache_of "$2"', '_', str(SRC / 'main' / 'tier.sh'), str(path)],
                                    capture_output=True, text=True).stdout.strip()
        shell_side = Path(shell_side).relative_to(tier.DATA_ROOT).as_posix() if shell_side.startswith('/') else '?'
        key = f'{store.pipeline}/{store.provider}'
        said[key] = sorted({python_side, shell_side})
        want[key] = [('cache/pipeline/run' / unit.with_suffix('') if unit.suffix == '.jsonl' else Path('cache/pipeline/run') / unit).as_posix()]
    run("pipeline: each unit's run output stands at its own input address under cache/pipeline/run, in python and the shell alike",
        said == want, None if said == want else f'it resolves as {said}, where {want}', check='pipeline.unit_cache_at_its_input_address')


def _room_environment(room: Path) -> dict:
    """The environment a pipeline runs in as the room's own, outside the gate: the room its root."""
    import os
    import sys
    environment = {name: value for name, value in os.environ.items()
                   if name not in ('CORPUS_YOGA_DEV_GATE', 'CORPUS_YOGA_REHEARSAL', 'CORPUS_YOGA_GATE_CHECK')}
    environment['CORPUS_YOGA_VENV'] = sys.prefix
    environment['CORPUS_YOGA_ROOT'] = str(room)
    return environment


def _scratch_room(scratch: Path) -> Path:
    """A scratch copy of the checkout's code, holding no corpus, for a pipeline to run in."""
    import shutil
    room = scratch.resolve() / 'room'
    shutil.copytree(SRC, room / 'src', ignore=shutil.ignore_patterns('__pycache__'))
    (room / 'rsc').symlink_to(REPO_ROOT / 'rsc')
    shutil.copy(REPO_ROOT / 'pyrightconfig.json', room / 'pyrightconfig.json')
    return room


def _number_chats(room: Path) -> None:
    """The exports of a scratch room number their chats: the records staged, then stored (issues/1432)."""
    for script in (('export', 'deposit.py'), ('corpus.py', 'promote', 'export')):
        at = 2 if script[0] == 'export' else 1
        subprocess.run([str(room / 'src' / 'run_python_script.sh'), str(room.joinpath('src', 'main', *script[:at])), *script[at:]],
                       cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=120)


@check(tier='code', on=['src/main/copy_data.py', 'src/main/beyond.py', 'rsc/layout.csv', 'rsc/machine/tool.csv', 'src/main/tier.py', 'src/main/facts.py', 'src/main/cli', 'corpus-yoga'],
       says=('test.linked_data_is_never_written', 'test.a_worktree_reaches_nothing_outside'))
def check_worktree_reach(run) -> None:
    """What stands in a worktree changes nothing outside it (issues/1439). A worktree whose data is a link, or a tree with no repository, is refused each act that names data, before it writes. And a worktree
    neither runs nor offers an act that changes what it holds none of its own of - a live store's mount, the
    home folder, git's hooks and branches, the shared venv, a running server, Safari - which a clone offers."""
    import os
    import shutil
    import tempfile

    def standing(folder: Path) -> dict[str, str]:
        return {f.relative_to(folder).as_posix(): f.read_text() for f in sorted(folder.rglob('*')) if f.is_file()}

    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        shutil.copy(REPO_ROOT / 'corpus-yoga', room / 'corpus-yoga')
        shared = room.parent / 'shared'
        for file in (shared / 'output' / 'page.md', shared / 'input' / 'unit.json'):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(file.name)
        before = standing(shared)

        def ran(*words: str) -> subprocess.CompletedProcess:
            return subprocess.run(words, cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=120)

        (room / 'data').symlink_to(shared)
        (room / '.git').write_text('gitdir: elsewhere')
        written = []
        for tree in ('a worktree', 'a tree with no repository'):
            if tree != 'a worktree':
                (room / '.git').unlink()
            said = ran(str(room / 'corpus-yoga'), 'pipeline', 'collate')
            if (said.returncode == 0 or 'pipeline collate: NOT DONE' not in said.stdout or 'corpus-yoga test prepare' not in said.stdout or (room / 'logs').exists()
                    or standing(shared) != before):
                written.append(f'in {tree} the collate exited {said.returncode}, saying {(said.stdout + said.stderr)[-300:]!r}')
            shutil.rmtree(room / 'logs', ignore_errors=True)
        (room / '.git').write_text('gitdir: elsewhere')

        home, standins, called = (room.parent / name for name in ('home', 'standins', 'called'))
        home.mkdir()
        standins.mkdir()
        for program in ('brew', 'gh', 'open', 'osascript', 'pip', 'pkill'):   # so that an act wrongly run says so, and disturbs nothing
            (standins / program).write_text(f'#!/bin/sh\necho {program} >> "{called}"\n')
            (standins / program).chmod(0o755)

        def asked(*words: str) -> str:
            return subprocess.run([str(room / 'corpus-yoga'), *words], cwd=room,
                                  env={**_room_environment(room), 'HOME': str(home), 'CORPUS_YOGA_NO_SEND': '1', 'PATH': f'{standins}{os.pathsep}{os.environ["PATH"]}'},
                                  capture_output=True, text=True, timeout=120).stdout
        acts = (('completions', 'install'), ('agent', 'mount'), ('test', 'install-hook'), ('status', 'satisfy'), ('server', 'stop'), ('export', 'capture'),
                ('browser', 'capture'), ('browser', 'fetch', '--provider', 'claude'), ('forge', 'clean'), ('forge', 'merge', '1'), ('forge', 'rebase', '1'))
        reached = [f'{" ".join(act)} is run' for act in acts if f'{" ".join(act[:2])}: NOT DONE - what it changes stands outside this folder' not in asked(*act)]
        reached += [f'{path.name} is written' for path in (home / '.zshrc', room / 'ext') if os.path.lexists(path)]
        reached += [f'{program} is called' for program in (sorted(set(called.read_text().split())) if called.is_file() else ())]
        offer = 'corpus-yoga completions install'
        if offer in asked('completions'):
            reached.append(f'{offer} is offered')
        (room / '.git').unlink()
        (room / '.git').mkdir()
        if offer not in asked('completions'):
            reached.append(f'{offer} is not offered in a clone')
    run('test: a worktree neither runs nor offers an act whose own declaration says it writes outside the checkout', not reached, '; '.join(reached) or None,
        check='test.a_worktree_reaches_nothing_outside')
    run('test: a worktree, or a tree with no repository, whose data is a link is refused an act on data before it writes', not written,
        '; '.join(written) or None, check='test.linked_data_is_never_written')


@check(tier='code', on=['src/main/copy_data.py', 'src/main/worktree.sh', 'src/main/tier.py', 'src/main/send.sh', 'src/main/cli/test'],
       says=('test.prepared_tree_is_ready', 'test.prepare_refused_keeps_nothing', 'test.copied_data_leads_nowhere_else', 'test.prepare_says_what_is_owed'))
def check_prepared_tree(run) -> None:
    """`corpus-yoga test prepare` makes a worktree ready for any test (issues/1443). In a planted clone whose
    forge holds a branch, a pull request and a branch whose parsers cannot be made, each of a pull request,
    a branch and a commit gives a worktree at its commit, detached, its parsers made and no data in it; with
    --data, folders of its own, a change to which leaves the shared folder the clone's data links to as it was.
    Where the forge holds no such thing, the folder stands already or is within the clone, the parsers fail
    a link in the data leads outside or a file in it cannot be read, it is refused and keeps no folder and no record of a worktree.
    With --data it calls the copy ready for any test only where the copy's own pipeline status owes nothing:
    a run or a collate owed, a collate that waits, and a status that fails are each named in its last
    line, since the launcher prints this checkout's own status just above that line."""
    import shutil
    import sys
    import tempfile

    def standing(folder: Path) -> dict[str, str]:
        return {f.relative_to(folder).as_posix(): f.read_text() for f in sorted(folder.rglob('*')) if f.is_file()}

    with tempfile.TemporaryDirectory() as scratch:
        clone = planted_clone(Path(scratch))
        root = clone.parent
        environment = {name: value for name, value in planted_environment().items() if not name.startswith('CORPUS_YOGA_') and name != 'PYTHONPATH'}

        def git(at: Path, *words: str) -> str:
            return subprocess.run(['git', '-C', str(at), *words], check=True, capture_output=True, text=True, env=environment).stdout.strip()
        source, forge, shared = root / 'source', root / 'forge.git', root / 'shared'
        source.mkdir()
        git(source, 'init', '-q', '-b', 'side')
        git(root, 'init', '-q', '--bare', str(forge))
        commits = {}
        for ref, body in (('refs/heads/side', '[ "$1" = pipeline ] && echo "now: none - nothing to do" && exit; mkdir -p src/gen; echo "$*" > src/gen/made'), ('refs/pull/7/head', 'mkdir -p src/gen; echo "$*" > src/gen/made; :'), ('refs/heads/broken', 'exit 1')):
            (source / 'corpus-yoga').write_text(f'#!/bin/sh\n{body}\n')
            (source / 'corpus-yoga').chmod(0o755)
            git(source, 'add', '-A')
            git(source, 'commit', '-q', '-m', ref)
            git(source, 'push', '-q', str(forge), f'HEAD:{ref}')
            commits[ref] = git(source, 'rev-parse', 'HEAD')
        git(clone, 'remote', 'add', 'origin', str(forge))
        for file in (shared / 'output' / 'page.md', shared / 'input' / 'unit.json', clone / 'cache' / 'pipeline' / 'run' / 'facts.json'):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(file.name)
        (clone / 'data').symlink_to(shared)
        before = standing(shared)

        def prepared(tree: str, folder: Path, *flags: str) -> subprocess.CompletedProcess:
            handed = {'CORPUS_YOGA_ROOT': str(clone), 'CORPUS_YOGA_VENV': sys.prefix, tier.DECLARATION: send.dispatched('src/main/cli/test/prepare.json')}
            return subprocess.run([str(clone / 'src/main/cli/test/test.sh'), 'prepare', tree, '--in', str(folder), *flags], cwd=clone,
                                  env={**environment, **handed}, capture_output=True, text=True, timeout=120)
        unready, wrong, kept = [], [], []
        for tree, ref in (('7', 'refs/pull/7/head'), ('side', 'refs/heads/side'), (commits['refs/heads/side'], 'refs/heads/side')):
            folder = root / f'tree-{tree[:8]}'
            said = prepared(tree, folder)
            made = folder / 'src' / 'gen' / 'made'
            if (said.returncode or 'test prepare: DONE' not in said.stdout or git(folder, 'rev-parse', 'HEAD') != commits[ref] or git(folder, 'branch', '--show-current')
                    or not made.is_file() or made.read_text() != 'grammar generate\n' or (folder / 'data').exists()):
                unready.append(f'{tree} exited {said.returncode}, saying {(said.stdout + said.stderr)[-300:]!r}')
        copy = root / 'copy'
        said = prepared('side', copy, '--data')
        if said.returncode or not (copy / 'data').is_dir() or (copy / 'data').is_symlink() or standing(copy / 'data') != before or not (copy / 'cache/pipeline/run/facts.json').is_file():
            wrong.append(f'with --data it exited {said.returncode}, saying {(said.stdout + said.stderr)[-300:]!r}')
        else:
            (copy / 'data' / 'output' / 'page.md').write_text('changed')
            (copy / 'data' / 'output' / 'stray.md').write_text('stray')
            (copy / 'data' / 'input' / 'unit.json').unlink()
            if standing(shared) != before:
                wrong.append('a change to the copy reached the folder it was copied from')
        unsaid = []
        ready = 'any test may run there'
        if ready not in said.stdout:
            unsaid.append(f'nothing owed: it said {said.stdout[-300:]!r}')
        for case, body, names in (('a run owed', "printf 'now:\\n  MAY:\\n    corpus-yoga pipeline run browser:\\n'", 'corpus-yoga pipeline run browser'),
                                  ('a collate owed', "printf 'now:\\n  MAY:\\n    corpus-yoga pipeline collate:\\n'", 'corpus-yoga pipeline collate'),
                                  ('a collate that waits', "printf 'collate: waits - a number\\nnow: none - nothing to do\\n'", 'waits - a number'),
                                  ('a status that names nothing it knows', "echo 'now: something else'", 'could not be read'), ('a status that fails', 'exit 1', 'could not be read')):
            (source / 'corpus-yoga').write_text(f'#!/bin/sh\n[ "$1" = pipeline ] || exit 0\n{body}\n')
            git(source, 'commit', '-q', '-a', '-m', case)
            git(source, 'push', '-q', str(forge), 'HEAD:refs/heads/owed')
            folder = root / case.replace(' ', '-')
            told = prepared('owed', folder, '--data')
            if told.returncode or not (folder / 'data').is_dir() or ready in told.stdout or 'not ready for every test' not in told.stdout.splitlines()[-1] or names not in told.stdout.splitlines()[-1]:
                unsaid.append(f'{case}: it exited {told.returncode}, saying {told.stdout[-300:]!r}')
        trees = git(clone, 'worktree', 'list')
        (root / 'taken').mkdir()
        (root / 'taken' / 'theirs').write_text('theirs')
        unread = shared / 'input' / 'unread.json'
        unread.write_text('unread')

        def unreadable() -> None:
            (shared / 'out').unlink()
            unread.chmod(0)
        (shared / 'out').symlink_to(clone / 'src')
        for case, tree, folder, flags in (('a pull request the forge lacks', '8', root / 'none', ()), ('a branch the forge lacks', 'gone', root / 'none', ()), ('parsers that fail', 'broken', root / 'none', ()),
                                          ('a link that leads outside', 'side', root / 'none', ('--data',)), ('a folder that stands', 'side', root / 'taken', ()), ('a folder in the clone', 'side', clone / 'within', ()), ('a file that cannot be read', 'side', root / 'none', ('--data',))):
            if case == 'a file that cannot be read':
                unreadable()
            said = prepared(tree, folder, *flags)
            if said.returncode == 0 or 'Traceback' in said.stderr or 'test prepare: NOT DONE - ' not in said.stdout or (root / 'none').exists() or (clone / 'within').exists() or git(clone, 'worktree', 'list') != trees:
                kept.append(f'{case}: it exited {said.returncode}, saying {(said.stdout + said.stderr)[-300:]!r}')
        if standing(root / 'taken') != {'theirs': 'theirs'}:
            kept.append('the folder that stood was changed')
    run('test: a prepared worktree stands at the pull request, branch or commit asked for, with its parsers and no data', not unready, '; '.join(unready) or None,
        check='test.prepared_tree_is_ready')
    run('test: a worktree that cannot be prepared is refused, and nothing of it is kept', not kept, '; '.join(kept) or None, check='test.prepare_refused_keeps_nothing')
    run("test: a copy of a checkout's data holds folders of its own, and a change to it reaches nothing outside", not wrong, '; '.join(wrong) or None,
        check='test.copied_data_leads_nowhere_else')
    run('test: a prepared worktree is called ready for any test only where its pipeline is owed nothing', not unsaid, '; '.join(unsaid) or None,
        check='test.prepare_says_what_is_owed')


@check(tier='code', on=['src/main/export', 'src/main/corpus.py', 'src/main/markdown_projection.py'], says=(
    'number.issued_once_and_never_changed', 'number.contradiction_is_refused', 'number.contradiction_is_named'))
def check_chat_numbers(run) -> None:
    """An export issues each chat its one number (issues/1432). Over planted exports: the first numbers its
    chats with content by creation, then the empty one; the second, which lacks one of them, renames
    another and brings two that are older, gives those two 1001 and 1002 by creation and leaves the first
    record's bytes alone; staged again, neither issues any. A record giving a held number to another
    chat, as a room that numbered over an older store would stage, is refused at promotion; and
    numbers that contradict each other are named."""
    import importlib
    import json
    import tempfile
    import corpus
    import tier
    chat_number = importlib.import_module('chat_number')
    kept = {(module, name): getattr(module, name) for module, name in ((tier, 'DATA'), (tier, 'STAGE_INPUT'), (corpus, 'HELD'), (corpus, 'STAGED'))}

    def chat(letter: str, day: int, name: str = 'a chat', said: str = 'hi') -> dict:
        at = f'2026-02-{day:02d}T00:00:00.000000Z'
        return {'uuid': f'{letter * 8}-0000-4000-8000-000000000000', 'name': name, 'created_at': at, 'chat_messages': [{'text': said, 'content': []}] if said else []}

    with tempfile.TemporaryDirectory() as scratch:
        data, stage = Path(scratch) / 'data', Path(scratch) / 'stage'
        for (module, name), value in zip(kept, (data, stage, data / 'input', stage)):
            setattr(module, name, value)
        try:
            exports = []
            for day, chats in ((10, [chat('b', 5), chat('a', 4), chat('e', 1, '', '')]), (20, [chat('a', 4, 'renamed'), chat('b', 5), chat('c', 3), chat('d', 2, '', '')])):
                export = data / 'input' / 'claude' / 'chat' / 'bulk-export' / f'data-2026-02-{day}-00-00-00-batch-0000'
                export.mkdir(parents=True)
                (export / 'conversations.json').write_text(json.dumps(chats))
                exports.append(export)

            def stored(those: list[Path]) -> dict[str, str]:
                chat_number.stage(those)
                for unit in corpus.units(stage):
                    if corpus.relation(unit)[0] in (corpus.Relation.ABSENT, corpus.Relation.IDENTICAL):
                        corpus._copy(unit)
                return {f.name: f.read_text() for f in sorted(chat_number.store().glob('*.json'))}

            first, second, again = stored(exports[:1]), stored(exports), stored(exports)
            numbers = {uuid[0]: number for uuid, number in chat_number.numbers().items()}
            epochs = [json.loads(text)['epoch'] for text in second.values()]
            rival = stage / chat_number.ADDRESS / '2026-02-15T000000Z.json'
            rival.write_text(json.dumps({'export': 'another', 'epoch': False, 'issued': [{'number': 1001, 'uuid': 'f' * 36, 'title': 'another'}]}))
            related = {unit.path.name: corpus.relation(unit)[0].name for unit in corpus.units(stage)}
            sound = chat_number.held_faults()
        finally:
            for (module, name), value in kept.items():
                setattr(module, name, value)
    want = {'a': 1, 'b': 2, 'e': 3, 'd': 1001, 'c': 1002}
    why = (f'the numbers are {numbers}, where {want}' if numbers != want else f'the records are marked {epochs}' if epochs != [True, False] else
           'the second export rewrote the first record' if any(second.get(name) != text for name, text in first.items()) else
           f'staged again, the records are {sorted(again)}' if again != second else f'they are said to contradict each other: {sound}' if sound else None)
    run('number: each exported chat has one number, issued by the first export that holds it and never changed', why is None, why, check='number.issued_once_and_never_changed')
    want = {'2026-02-10T000000Z.json': 'IDENTICAL', '2026-02-15T000000Z.json': 'DIVERGED', '2026-02-20T000000Z.json': 'IDENTICAL'}
    run('number: a record giving a held number to another chat is refused', related == want, None if related == want else f'the records relate {related}, where {want}',
        check='number.contradiction_is_refused')
    issued = chat_number.Issued
    said = chat_number.faults([(True, issued(1, 'a', '')), (True, issued(2, 'b', '')), (False, issued(2, 'c', '')), (False, issued(1001, 'a', '')), (False, issued(1000, 'd', ''))])
    want = ['0002 is given 2 times', 'chat a has 2 numbers', '0002 is in neither range', '1000 is in neither range']
    run('number: a number given twice, a chat numbered twice and a number outside its range are named', said == want, None if said == want else f'it says {said}, where {want}',
        check='number.contradiction_is_named')


@check(tier='code', on=['src/main/browser', 'src/main/export', 'src/main/corpus.py', 'src/main/cli/export', 'src/main/cli/pipeline', 'src/main/project_markdown.py', 'src/main/chat_record.py'],
       says=('number.status_leads_to_the_names', 'number.lost_chat_is_reported'))
def check_status_leads_to_the_names(run) -> None:
    """A reader who does only what the status offers is led to the numbered names (issues/1432). In a scratch
    copy of the checkout, one chat captured and exported, one exported with no message, one captured alone:
    the export's status offers the deposit and the collate waits, and one run all the same writes no
    conversation; the numbers stored, the collate is offered; collated, the names stand and
    nothing is offered. A later export, holding the third and not the second, moves no other name. With the
    first export gone, the chat it alone held is reported by its number."""
    import json
    import re
    import shutil
    import tempfile

    def chat(letter: str, day: int, name: str, said: bool = True) -> dict:
        at = f'2026-02-0{day}T00:00:00.000000Z'
        uuid = f'{letter * 8}-0000-4000-8000-000000000000'
        turn = {'uuid': f'{letter * 8}-0000-4000-8000-000000000001', 'parent_message_uuid': '00000000-0000-4000-8000-000000000000', 'content': [], 'created_at': at,
                'updated_at': at, 'attachments': [], 'files': [], 'text': 'hi', 'sender': 'human'}
        return {'uuid': uuid, 'name': name, 'summary': '', 'created_at': at, 'updated_at': at, 'account': {'uuid': uuid}, 'chat_messages': [turn] if said else []}

    rows = ''.join(f'pipeline\t{name}\n' for name in ('agent', 'browser', 'export'))
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        held, placed = room / 'data' / 'input' / 'claude' / 'chat', room / 'data' / 'output' / 'markdown' / 'claude' / 'chat' / 'conversations'
        for each in (chat('a', 2, 'first'), chat('c', 1, 'third')):
            captured = {**each, 'model': 'claude-x', 'current_leaf_message_uuid': each['chat_messages'][0]['uuid']}
            del captured['account']
            unit = held / 'API-capture' / each['uuid']
            unit.mkdir(parents=True)
            (unit / f'{each["uuid"]}.json').write_text(json.dumps(captured))

        def export(day: int, *chats: dict) -> Path:
            directory = held / 'bulk-export' / f'data-2026-02-{day:02d}-00-00-00-batch-0000'
            directory.mkdir(parents=True)
            (directory / 'conversations.json').write_text(json.dumps(chats))
            return directory

        def python(*script: str) -> str:
            return subprocess.run([str(room / 'src' / 'run_python_script.sh'), str(room.joinpath('src', 'main', 'cli', *script))], input=rows,
                                  cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300).stdout

        def offered() -> list[str]:
            said = python('export', 'status.py') + python('pipeline', 'status.py')
            return [verb for verb in ('export deposit', 'pipeline collate') if f'corpus-yoga {verb}:' in said]

        def ran(*modes: str) -> None:
            for mode in modes:
                for pipeline in ('export', 'browser') if mode == 'run' else ('browser', 'export'):
                    where = ['--input', str(held / 'bulk-export')] if pipeline == 'export' else []
                    subprocess.run([str(room / 'src' / 'main' / pipeline / 'run.sh'), *where, *(['--collate'] if mode == 'collate' else [])],
                                   cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)

        def names() -> list[str]:
            return sorted(path.stem for path in placed.glob('*.md'))

        first = export(3, chat('a', 2, 'first'), chat('b', 1, '', False))
        ran('run', 'collate')
        before = (offered(), names())
        _number_chats(room)
        numbered = offered()
        ran('collate')
        after = (offered(), names())
        page = (placed / '0002-conversation-bbbbbbbb.md').read_text() if after[1] and (placed / '0002-conversation-bbbbbbbb.md').is_file() else ''
        export(4, chat('a', 2, 'first'), chat('c', 1, 'third'))
        ran('run')
        _number_chats(room)
        ran('collate')
        later = names()
        shutil.rmtree(first)
        lost = re.findall(r'^ +\W?(\d{4})[^\n]*:\n +FAIL', python('export', 'status.py'), flags=re.M)
    got = {'before': before, 'numbered': numbered, 'after': after, 'later': later, 'page': '# (no title)' in page and 'No message of this chat has content in the bulk export.' in page}
    want = {'before': (['export deposit'], []), 'numbered': ['pipeline collate'], 'after': ([], ['0001-first-aaaaaaaa', '0002-conversation-bbbbbbbb', 'unnumbered-third-cccccccc']),
            'later': ['0001-first-aaaaaaaa', '0002-conversation-bbbbbbbb', '1001-third-cccccccc'], 'page': True}
    run('number: the status leads through the deposit and the collate to one name for each chat, and a later export moves none', got == want,
        None if got == want else f'it went {got}, where {want}', check='number.status_leads_to_the_names')
    run('number: a numbered chat that nothing held contains is reported by its number', lost == ['0002'], None if lost == ['0002'] else f'reported {lost}, where 0002',
        check='number.lost_chat_is_reported')


FETCHED = """import json, sys
import capture
entry, chats = json.loads(sys.argv[2])
capture.front_session = lambda: (None, None)
capture.send.cleared = lambda route: None
capture.fetch = lambda entry, target: ((target / 'conversations.json').write_text(json.dumps(chats)) and ['conversations.json'], 'planted')
sys.exit(capture.main(['--manifest', sys.argv[1]]))
"""   # an export capture whose one download is planted: no browser is driven and nothing is sent


@check(tier='code', on=['src/main/export', 'src/main/corpus.py', 'src/main/cli/export', 'src/main/chat_record.py'],
       says=('number.capture_numbers_each_export_in_order', 'number.status_names_the_epoch', 'number.staged_export_contains_its_chats', 'number.refused_record_is_issued_again'))
def check_numbers_across_exports(run) -> None:
    """Numbers stay sound whichever export is met first and whichever room numbers first (issues/1432). In
    scratch copies of the checkout: a capture made before any deposit numbers the held export's chats
    first, as the epoch, and a chat whose export is still staged is not said to be lost; where an older
    export arrives after the epoch, the status still names the epoch's own; and a staged record
    whose number, or whose chat, the store issued otherwise is refused at promotion with the remedy the status
    offers, which issues the chat a free number, stores it and leaves nothing offered."""
    import json
    import re
    import tempfile

    def chat(letter: str, day: int) -> dict:
        return {'uuid': f'{letter * 8}-0000-4000-8000-000000000000', 'name': letter, 'created_at': f'2026-02-{day:02d}T00:00:00.000000Z', 'chat_messages': [{'text': 'hi', 'content': []}]}

    with tempfile.TemporaryDirectory() as scratch:
        def planted(name: str) -> tuple[Path, Path]:
            (Path(scratch) / name).mkdir()
            room = _scratch_room(Path(scratch) / name)
            return room, room / 'data' / 'input' / 'claude' / 'chat'

        def export(chats: Path, day: int, *held: dict) -> None:
            directory = chats / 'bulk-export' / f'data-2026-02-{day:02d}-00-00-00-batch-0000'
            directory.mkdir(parents=True)
            (directory / 'conversations.json').write_text(json.dumps(held))

        def python(room: Path, script: tuple[str, ...], *arguments: str) -> str:
            ran = subprocess.run([str(room / 'src' / 'run_python_script.sh'), str(room.joinpath('src', 'main', *script)), *arguments], cwd=room, env=_room_environment(room),
                                 capture_output=True, text=True, timeout=120)
            return ran.stdout + ran.stderr

        def numbers(chats: Path) -> dict[str, list[int]]:
            found: dict[str, list[int]] = {}
            for record in sorted((chats / 'chat-number').glob('*.json')):
                for each in json.loads(record.read_text())['issued']:
                    found.setdefault(each['uuid'][0], []).append(each['number'])
            return dict(sorted(found.items()))

        def record(chats: Path, name: str, epoch: bool, *issued: tuple[int, str]) -> None:
            (chats / 'chat-number').mkdir(parents=True, exist_ok=True)
            (chats / 'chat-number' / f'{name}.json').write_text(json.dumps({'export': 'planted', 'epoch': epoch, 'issued': [
                {'number': number, 'uuid': chat(letter, 1)['uuid'], 'title': letter} for number, letter in issued]}))

        room, chats = planted('captured')
        export(chats, 10, chat('a', 1), chat('b', 2), chat('e', 3))
        manifest = Path(scratch) / 'manifest-2026-02-20-00-00-00-batch-0000.json'
        manifest.write_text(json.dumps({'version': 1, 'data_files': [{'category': 'conversations', 'filename': 'conversations.zip', 'export_url': 'planted'}]}))
        (room / 'src' / 'main' / 'cli' / 'export' / 'fetched.py').write_text(FETCHED)
        said = python(room, ('cli', 'export', 'fetched.py'), str(manifest), json.dumps([None, [chat('a', 1), chat('b', 2), chat('n', 4)]]))
        python(room, ('corpus.py',), 'promote', 'export')
        captured, want = numbers(chats), {'a': [1], 'b': [2], 'e': [3], 'n': [1001]}
        run('number: a capture made before any deposit numbers the chats of each export in the order of their snapshots', captured == want,
            None if captured == want else f'the numbers are {captured}, where {want}; the capture said {said[-300:]}', check='number.capture_numbers_each_export_in_order')

        room, chats = planted('staged')
        export(chats, 10, chat('a', 1))
        export(room / 'stage' / 'data' / 'input' / 'claude' / 'chat', 20, chat('a', 1), chat('n', 4))
        python(room, ('export', 'deposit.py'))
        for each in (room / 'stage' / 'data' / 'input' / 'claude' / 'chat' / 'chat-number').glob('*.json'):
            (chats / 'chat-number').mkdir(parents=True, exist_ok=True)
            (chats / 'chat-number' / each.name).write_text(each.read_text())
        said = python(room, ('cli', 'export', 'status.py'))
        why = f'the numbers are {numbers(chats)}' if numbers(chats) != {'a': [1], 'n': [1001]} else f'the status says {said[-300:]}' if 'no capture or export held' in said else None
        run('number: a numbered chat whose export is still staged is not said to be lost', why is None, why, check='number.staged_export_contains_its_chats')

        room, chats = planted('older')
        export(chats, 20, chat('a', 1), chat('b', 2))
        _number_chats(room)
        export(chats, 10, chat('a', 1), chat('e', 3))
        _number_chats(room)
        epoch = re.findall(r'epoch: *(\S+)', python(room, ('cli', 'export', 'status.py')))
        run('number: the status names the export that gave the first numbers, not the oldest', epoch == ['2026-02-20T000000Z'],
            None if epoch == ['2026-02-20T000000Z'] else f'it names {epoch}, where 2026-02-20T000000Z', check='number.status_names_the_epoch')

        faults = []
        for name, theirs, letters, want in (('number', (1001, 'x'), 'an', {'a': [1], 'n': [1003], 'x': [1001], 'y': [1002]}), ('chat', (1002, 'n'), 'an', {'a': [1], 'n': [1002], 'y': [1003]}),
                                            ('both', (1001, 'n'), 'an', {'a': [1], 'n': [1001]})):
            room, chats = planted(name)
            record(chats, '2026-02-10T000000Z', True, (1, 'a'))
            export(chats, 20, *[chat(letter, day) for day, letter in enumerate(letters, 1)])
            if name != 'both':
                export(chats, 21, chat('n', 2), chat('y', 3))
            python(room, ('export', 'deposit.py'))
            record(chats, '2026-02-15T000000Z', False, theirs)
            refused = python(room, ('corpus.py',), 'promote', 'export')
            offered = python(room, ('cli', 'export', 'status.py'))
            python(room, ('export', 'deposit.py'))
            python(room, ('corpus.py',), 'promote', 'export')
            left = python(room, ('cli', 'export', 'status.py'))
            if 'corpus-yoga export deposit' not in refused or 'stage clean' in refused:
                faults.append(f'{name}: the refusal says {refused[-300:]}')
            if 'corpus-yoga export deposit:' not in offered:
                faults.append(f'{name}: the status offers no deposit')
            if numbers(chats) != want:
                faults.append(f'{name}: the numbers are {numbers(chats)}, where {want}')
            if 'corpus-yoga export deposit:' in left:
                faults.append(f'{name}: the deposit is still offered')
        run('number: a refused record is issued again by the act the refusal and the status name', not faults, '; '.join(faults) or None, check='number.refused_record_is_issued_again')


@check(tier='code', on=['src/main/browser', 'src/main/markdown_projection.py', 'src/main/project_markdown.py'], says=('pipeline.browser_run_renders_each_capture',))
def check_browser_run_renders(run) -> None:
    """The browser pipeline's run renders each capture's markdown, a map (issues/1195): in a scratch copy
    of the checkout, the run over one planted claude capture writes its rendered conversation at the
    capture's own cache address; and a composed file - the run's rendering, the collate's frontmatter
    and summaries link - is byte for byte the file a whole rendering writes, so the collate's output is
    unchanged by the split; and the collate, run after it, deposits that file."""
    import json
    import tempfile
    import markdown_projection as projection
    uuid, at = 'aaaaaaaa-0000-4000-8000-000000000000', '2026-02-01T00:00:00.000000Z'
    turn = {'content': [], 'created_at': at, 'updated_at': at, 'attachments': [], 'files': []}
    capture = {'uuid': uuid, 'name': 'a chat', 'summary': 'a greeting', 'created_at': at, 'updated_at': at, 'model': 'claude-x',
               'current_leaf_message_uuid': 'aaaaaaaa-m2', 'chat_messages': [
                   {**turn, 'uuid': 'aaaaaaaa-m1', 'parent_message_uuid': '00000000-0000-4000-8000-000000000000', 'sender': 'human', 'text': 'hi'},
                   {**turn, 'uuid': 'aaaaaaaa-m2', 'parent_message_uuid': 'aaaaaaaa-m1', 'sender': 'assistant', 'text': 'hello'}]}
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        environment = _room_environment(room)
        unit = room / 'data' / 'input' / 'claude' / 'chat' / 'API-capture' / uuid
        unit.mkdir(parents=True)
        (unit / 'apiConversation.json').write_text(json.dumps(capture))
        run_script = str(room / 'src' / 'main' / 'browser' / 'run.sh')
        subprocess.run([run_script], cwd=room, env=environment, capture_output=True, text=True, timeout=300)
        rendered = room / 'cache' / 'pipeline' / 'run' / 'claude' / 'chat' / 'API-capture' / uuid / 'conversation.md'
        held = rendered.read_text() if rendered.is_file() else None
        subprocess.run([run_script, '--collate'], cwd=room, env=environment, capture_output=True, text=True, timeout=300)
        name = 'unnumbered-a_chat-aaaaaaaa'
        deposited = room / 'data' / 'output' / 'markdown' / 'claude' / 'chat' / 'conversations' / f'{name}.md'
        collated = deposited.read_text() if deposited.is_file() else None
    lean = projection.project(capture)
    render_body, compose = getattr(projection, 'render_body', None), getattr(projection, 'compose', None)
    frontmatter = {'source': 'browser-capture', 'uuid': uuid, 'human': 1, 'assistant': 1, 'last_activity': '2026-02-01T00:00:00Z',
                   'cross_checked_against': 'none', 'currency': 'unchecked'}
    link = f'../summaries/{name}/index.md'
    same = (render_body is not None and compose is not None
            and compose(render_body(lean), frontmatter, link) == projection.render(lean, frontmatter=frontmatter, summaries_link=link))
    why = ('the run wrote no conversation.md at the capture\'s cache address' if held is None else
           'the run\'s rendering is not the conversation\'s body' if render_body is not None and held != render_body(lean) else
           'a composed file differs from a whole rendering' if not same else
           'the collate deposited no file, or not the whole rendering' if collated != projection.render(lean, frontmatter=frontmatter, summaries_link=link) else None)
    run("pipeline: the browser run renders each capture's markdown at its own cache address, and the collate composes it unchanged",
        why is None, why, check='pipeline.browser_run_renders_each_capture')


@check(tier='code', on=['src/main/cli/pipeline', 'src/main/validation_audit.py'], says=('pipeline.status_offers_collate_where_one_is_owed',))
def check_status_offers_collate(run) -> None:
    """The pipeline's status offers `corpus-yoga pipeline collate` (issues/1188) where one is owed - no unit
    owed a run, and some unit's run output not what the last collate read - so that the offer moves over a
    chain: in a scratch copy of the checkout, a planted capture's run brings the offer; its collate clears it;
    the capture renamed, the run alone is offered; its run brings the collate back."""
    import json
    import tempfile
    uuid, at = 'ffffffff-0000-4000-8000-000000000000', '2026-02-01T00:00:00.000000Z'
    turn = {'content': [], 'created_at': at, 'updated_at': at, 'attachments': [], 'files': []}
    capture = {'uuid': uuid, 'name': 'an offered chat', 'summary': '', 'created_at': at, 'updated_at': at, 'model': 'claude-x',
               'current_leaf_message_uuid': 'ffffffff-0000-4000-8000-000000000002', 'chat_messages': [
                   {**turn, 'uuid': 'ffffffff-0000-4000-8000-000000000001', 'parent_message_uuid': '00000000-0000-4000-8000-000000000000', 'sender': 'human', 'text': 'hi'},
                   {**turn, 'uuid': 'ffffffff-0000-4000-8000-000000000002', 'parent_message_uuid': 'ffffffff-0000-4000-8000-000000000001', 'sender': 'assistant', 'text': 'hello'}]}
    rows = ''.join(f'pipeline\t{name}\n' for name in ('agent', 'browser', 'export'))
    collate, run_browser = 'corpus-yoga pipeline collate', 'corpus-yoga pipeline run browser'
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        unit = room / 'data' / 'input' / 'claude' / 'chat' / 'API-capture' / uuid
        unit.mkdir(parents=True)
        (unit / 'apiConversation.json').write_text(json.dumps(capture))
        subprocess.run([str(room / 'src' / 'main' / 'browser' / 'run.sh')], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        status = [str(room / 'src' / 'run_python_script.sh'), str(room / 'src' / 'main' / 'cli' / 'pipeline' / 'status.py')]
        browser = str(room / 'src' / 'main' / 'browser' / 'run.sh')

        def offers() -> str:
            return subprocess.run(status, input=rows, cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300).stdout

        current = offers()
        subprocess.run([browser, '--collate'], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        collated = offers()
        (unit / 'apiConversation.json').write_text(json.dumps({**capture, 'name': 'an offered chat, renamed'}))
        owed = offers()
        subprocess.run([browser], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        rerun = offers()
    why = ('after the run, the status offers no collate' if collate not in current else
           'after the collate, the status offers the collate again' if collate in collated else
           'with a run owed, the status offers no run' if run_browser not in owed else
           'with a run owed, the status offers the collate, which would refuse' if collate in owed else
           'after the run that moved the rendering, the status offers no collate' if collate not in rerun else None)
    run('pipeline: the status offers the collate where one is owed - after a run moves a rendering, not after a collate - and the run alone where one is',
        why is None, why, check='pipeline.status_offers_collate_where_one_is_owed')


@check(tier='code', on=['src/main/cli/pipeline', 'src/main/validation_audit.py', 'src/main/browser'], says=(
    'pipeline.status_offers_run_for_any_file_changed', 'pipeline.an_unfinished_run_is_still_owed'))
def check_status_offers_run_for_any_file(run) -> None:
    """The pipeline's status offers `corpus-yoga pipeline run` whenever a file a unit holds is added,
    changed or removed (issues/1321), whichever of its files it is: in a scratch copy of the checkout
    holding a gemini scrape and a Doc version, each such act brings the offer and the run after it
    clears it, the removed file's rendering gone. A run a step stops, as at a scrape
    that is not text, recorded nothing, so the unit it was owed for is owed it still."""
    import tempfile
    rows = ''.join(f'pipeline\t{name}\n' for name in ('agent', 'browser', 'export'))
    offer = 'corpus-yoga pipeline run browser'
    turns = '# {title}\n\n## Human (1)\n\nA question.\n\n## Gemini (1)\n\nAn answer.\n'
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        scrape = room / 'data' / 'input' / 'gemini' / 'chat' / 'DOM-capture' / '064e8c3628376bb3'
        scrape.mkdir(parents=True)
        (scrape / 'a question.md').write_text(turns.format(title='a question'))
        version = room / 'data' / 'input' / 'claude' / 'chat' / 'exported-doc' / DOC_UUID / 'rev-3'
        _plant_doc_version(version, {'aaaaaaaa-0001': ([], {})})
        tab = next(f for f in sorted(version.rglob('*')) if f.is_file() and f.name not in ('readResponse.json', 'exportMetadata.json'))
        status = [str(room / 'src' / 'run_python_script.sh'), str(room / 'src' / 'main' / 'cli' / 'pipeline' / 'status.py')]
        other, renderings = scrape / 'another.md', room / 'cache' / 'pipeline' / 'run' / 'gemini' / 'chat' / 'DOM-capture' / scrape.name / 'rendered'

        def offered() -> bool:
            return offer in subprocess.run(status, input=rows, cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300).stdout

        def browser_run() -> int:
            return subprocess.run([str(room / 'src' / 'main' / 'browser' / 'run.sh')], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300).returncode

        wrong = []
        browser_run()
        if offered():
            wrong.append('after the run, the status offers it again')
        for what, act in (('a scrape is added', lambda: other.write_text(turns.format(title='another'))),
                          ('a scrape is changed', lambda: (scrape / 'a question.md').write_text(turns.format(title='a question, renamed'))),
                          ('a scrape is removed', other.unlink),
                          ("a Doc version's tab is changed", lambda: tab.write_bytes(tab.read_bytes() + b'\n'))):
            act()
            if not offered():
                wrong.append(f'after {what}, the status offers no run')
            browser_run()
            if offered():
                wrong.append(f'after {what} and the run, the status offers it again')
        if (renderings / other.name).exists():
            wrong.append("the removed scrape's rendering stands")
        other.write_bytes(b'\xff\xfe not text')
        failed = browser_run()
        unfinished = failed != 0 and offered()
    run('pipeline: the status offers the run whenever a file a unit holds is added, changed or removed, and not after the run',
        not wrong, '; '.join(wrong) or None, check='pipeline.status_offers_run_for_any_file_changed')
    run('pipeline: a run that stopped before its last step is owed still', unfinished,
        None if unfinished else f'the run over a scrape that is not text exited {failed}, and the status offers no run after it',
        check='pipeline.an_unfinished_run_is_still_owed')


@check(tier='code', on=['src/main/cli/pipeline', 'src/main/validation_audit.py', 'src/main/browser'], says=('pipeline.an_undone_edit_a_run_rendered_is_owed',))
def check_undone_edit_is_owed(run) -> None:
    """A rendering of an edit since undone is never read as current (issues/1321). In scratch copies of the
    checkout, each holding a gemini scrape that a run has rendered, the scrape is edited, the edit is
    rendered and the scrape is put back: where it was edited before a run that stops once it has rendered,
    and during a run that so stops or that finishes. Each time the edit is what stands rendered, the status
    offers the run and the collate's check refuses; and a whole run then clears both."""
    import tempfile
    rows = ''.join(f'pipeline\t{name}\n' for name in ('agent', 'browser', 'export'))
    first, last = '  reading\n  # validate:', '--dom-capture "$dom_root"\n  built\n'
    wrong = []
    with tempfile.TemporaryDirectory() as scratch:
        for case, during, stops in (('edited before a run that stops', False, True), ('edited during a run that stops', True, True), ('edited during a run that finishes', True, False)):
            (Path(scratch) / case).mkdir()
            room = _scratch_room(Path(scratch) / case)
            scrape = room / 'data' / 'input' / 'gemini' / 'chat' / 'DOM-capture' / '064e8c3628376bb3' / 'a question.md'
            scrape.parent.mkdir(parents=True)
            rendering = room / 'cache' / 'pipeline' / 'run' / 'gemini' / 'chat' / 'DOM-capture' / scrape.parent.name / 'rendered' / scrape.name
            standing = '# a question\n\n## Human (1)\n\nA question.\n\n## Gemini (1)\n\nAn answer.\n'
            edited = Path(scratch) / 'edited.md'
            edited.write_text(standing.replace('An answer.', 'Another answer.'))
            scrape.write_text(standing)
            runner = room / 'src' / 'main' / 'browser' / 'run.sh'
            whole = runner.read_text()

            def ran(*command: str) -> subprocess.CompletedProcess:
                return subprocess.run(command, input=rows, cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)

            def owed() -> tuple[bool, bool]:
                python = str(room / 'src' / 'run_python_script.sh')
                return ('corpus-yoga pipeline run browser' in ran(python, str(room / 'src' / 'main' / 'cli' / 'pipeline' / 'status.py')).stdout,
                        ran(python, str(room / 'src' / 'main' / 'validation_audit.py'), '--owed', 'browser').returncode != 0)

            ran(str(runner))
            if owed() != (False, False):
                wrong.append(f'{case}: after the first run, one is owed')
            planted = whole
            if during:
                planted = planted.replace(first, first.replace('reading\n', f'reading\n  cp "{edited}" "{scrape}"\n'))
            else:
                scrape.write_text(edited.read_text())
            if stops:
                planted = planted.replace(last, last.replace('  built\n', '  exit 130\n  built\n'))
            runner.write_text(planted)
            ran(str(runner))
            runner.write_text(whole)
            scrape.write_text(standing)
            if 'Another answer.' not in rendering.read_text():
                wrong.append(f'{case}: the edit was not rendered')
            if (found := owed()) != (True, True):
                wrong.append(f'{case}: once undone, the status {"offers" if found[0] else "does not offer"} the run and the collate\'s check {"refuses" if found[1] else "passes"}')
            ran(str(runner))
            if owed() != (False, False) or 'Another answer.' in rendering.read_text():
                wrong.append(f'{case}: a whole run does not clear it')
    run('pipeline: a rendering of an edit since undone is owed a run', not wrong, '; '.join(wrong) or None, check='pipeline.an_undone_edit_a_run_rendered_is_owed')


@check(tier='code', on=['src/main/cli/pipeline', 'src/main/validation_audit.py', 'src/main/browser', 'src/main/export', 'src/main/agent', 'src/main/indexing'],
       says=('pipeline.status_offers_collate_for_each_misplaced_file', 'pipeline.each_collated_folder_is_declared'))
def check_status_offers_collate_for_misplaced_files(run) -> None:
    """The pipeline's status offers the collate, counted under the folder it would write, whenever a file
    the last collate left is absent or holds other bytes, or one it would remove stands (issues/1330): in a
    scratch copy of the checkout holding a gemini scrape and a claude capture, run and collated, each such act
    brings the offer and the collate after it clears it. And every address under data/output that
    corpus-yoga pipeline collate declares it writes is one a pipeline's declaration places, a file
    store's copy or a deposit's rendering, each of which is read against what the collate would write."""
    import json
    import shutil
    import tempfile
    rows = ''.join(f'pipeline\t{name}\n' for name in ('agent', 'browser', 'export'))
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        scrape = room / 'data' / 'input' / 'gemini' / 'chat' / 'DOM-capture' / '064e8c3628376bb3'
        scrape.mkdir(parents=True)
        (scrape / 'a question.md').write_text('# a question\n\n## Human (1)\n\nA question.\n\n## Gemini (1)\n\nAn answer.\n')
        uuid, at = 'ffffffff-0000-4000-8000-000000000000', '2026-02-01T00:00:00.000000Z'
        capture = room / 'data' / 'input' / 'claude' / 'chat' / 'API-capture' / uuid
        capture.mkdir(parents=True)
        turn = {'content': [], 'created_at': at, 'updated_at': at, 'attachments': [], 'files': []}
        (capture / 'apiConversation.json').write_text(json.dumps({
            'uuid': uuid, 'name': 'a chat', 'summary': '', 'created_at': at, 'updated_at': at, 'model': 'claude-x',
            'current_leaf_message_uuid': 'ffffffff-0000-4000-8000-000000000001', 'chat_messages': [
                {**turn, 'uuid': 'ffffffff-0000-4000-8000-000000000001', 'parent_message_uuid': '00000000-0000-4000-8000-000000000000', 'sender': 'human', 'text': 'hi'}]}))
        status = [str(room / 'src' / 'run_python_script.sh'), str(room / 'src' / 'main' / 'cli' / 'pipeline' / 'status.py')]
        browser = str(room / 'src' / 'main' / 'browser' / 'run.sh')
        conversations = room / 'data' / 'output' / 'markdown' / 'gemini' / 'chat' / 'conversations'
        chats = room / 'data' / 'output' / 'markdown' / 'claude' / 'chat' / 'conversations'

        def offered(folder: Path) -> int:
            said = subprocess.run(status, input=rows, cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300).stdout
            _, _, collate = said.rpartition('corpus-yoga pipeline collate:')
            at = f'{folder.relative_to(room).as_posix()}: '
            return next((int(line.strip().removeprefix(at)) for line in collate.splitlines() if line.strip().startswith(at)), 0)

        def collated() -> None:
            subprocess.run([browser, '--collate'], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)

        subprocess.run([browser], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        collated()
        placed = next(iter(conversations.glob('*.md')), conversations / 'none placed')
        wrong = [f'after the collate, the status offers {folder.name} again' for folder in (conversations, chats) if offered(folder)]
        for what, folder, act in (('the conversations folder is removed', conversations, lambda: shutil.rmtree(conversations)),
                                  ('a conversation holds other bytes', conversations, lambda: placed.write_text('other')),
                                  ('a file no collate left stands', conversations, lambda: (conversations / 'stray.md').write_text('stray')),
                                  ('the other provider\'s folder is removed', chats, lambda: shutil.rmtree(chats))):
            act()
            if not offered(folder):
                wrong.append(f'after {what}, the status offers no collate over it')
            collated()
            if offered(folder):
                wrong.append(f'after {what} and the collate, the status offers it again')
    run('pipeline: the status offers the collate over each folder holding a file that is not as the last collate left it, and not after the collate',
        not wrong, '; '.join(wrong) or None, check='pipeline.status_offers_collate_for_each_misplaced_file')
    declared = {p.parent.name: json.loads(p.read_text()) for p in sorted((SRC / 'main').glob('*/pipeline.json'))}
    placing = {address for facts in declared.values() for address in [*facts.get('places', ())]}
    renderings = {'data/output/markdown/claude/chat/memories', 'data/output/markdown/claude/chat/summaries'}
    copies = {row['input'].replace('data/input', 'data/output', 1) for row in declared['browser']['provider']['claude'] if row.get('input_glob') == '*/*'}
    written = {path for path in json.loads((SRC / 'main' / 'cli' / 'pipeline' / 'collate.json').read_text())['w'] if path.startswith('data/output/')}
    beneath = lambda one, others: any(one == other or one.startswith(f'{other}/') or other.startswith(f'{one}/') for other in others)   # noqa: E731
    unread = sorted({path for path in written if not beneath(path, placing | copies | renderings)} | {path for path in placing if not beneath(path, written)})
    run("pipeline: each address of data/output the collate writes is one a pipeline's declaration names, and each it names is one the collate writes",
        not unread, None if not unread else f'named by one alone: {", ".join(unread)}', check='pipeline.each_collated_folder_is_declared')


@check(tier='code', on=['src/main/cli/pipeline', 'src/main/validation_audit.py', 'src/main/browser'], says=('pipeline.status_offers_collate_for_a_judged_doc',))
def check_status_offers_collate_for_doc(run) -> None:
    """A Doc version the run has judged owes the collate that places it in the library (issues/1283),
    though the run renders nothing for it: in a scratch copy of the checkout holding one Doc version
    alone, its run brings the collate's offer, and its collate clears it."""
    import tempfile
    rows = ''.join(f'pipeline\t{name}\n' for name in ('agent', 'browser', 'export'))
    collate = 'corpus-yoga pipeline collate'
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        _plant_doc_version(room / 'data' / 'input' / 'claude' / 'chat' / 'exported-doc' / DOC_UUID / 'rev-3', {'aaaaaaaa-0001': ([], {})})
        status = [str(room / 'src' / 'run_python_script.sh'), str(room / 'src' / 'main' / 'cli' / 'pipeline' / 'status.py')]
        browser = str(room / 'src' / 'main' / 'browser' / 'run.sh')

        def offers() -> str:
            return subprocess.run(status, input=rows, cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300).stdout

        subprocess.run([browser], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        judged = offers()
        subprocess.run([browser, '--collate'], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        collated = offers()
    why = ('after the run judged the Doc version, the status offers no collate' if collate not in judged else
           'after the collate, the status offers the collate again' if collate in collated else None)
    run('pipeline: the status offers the collate after a run judges a Doc version, and not after its collate',
        why is None, why, check='pipeline.status_offers_collate_for_a_judged_doc')


@check(tier='code', on=['src/main/cli/pipeline', 'src/main/validation_audit.py', 'src/main/browser'], says=('pipeline.collate_keeps_no_record_of_an_emptied_store',))
def check_collate_keeps_no_record_of_an_emptied_store(run) -> None:
    """A store emptied since its last collate keeps no record from the next one (issues/1305): in a
    scratch copy of the checkout, a Doc version run and collated, then removed and collated again,
    leaves no collated.json at its store's cache root, and the status offers no collate."""
    import shutil
    import tempfile
    rows = ''.join(f'pipeline\t{name}\n' for name in ('agent', 'browser', 'export'))
    collate = 'corpus-yoga pipeline collate'
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        store = room / 'data' / 'input' / 'claude' / 'chat' / 'exported-doc'
        _plant_doc_version(store / DOC_UUID / 'rev-3', {'aaaaaaaa-0001': ([], {})})
        status = [str(room / 'src' / 'run_python_script.sh'), str(room / 'src' / 'main' / 'cli' / 'pipeline' / 'status.py')]
        browser = str(room / 'src' / 'main' / 'browser' / 'run.sh')
        record = room / 'cache' / 'pipeline' / 'run' / 'claude' / 'chat' / 'exported-doc' / 'collated.json'
        subprocess.run([browser], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        subprocess.run([browser, '--collate'], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        recorded = record.is_file()
        shutil.rmtree(store)
        subprocess.run([browser, '--collate'], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        kept = record.read_text() if record.is_file() else None
        offered = subprocess.run(status, input=rows, cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300).stdout
    why = ('the first collate recorded nothing for the Doc version' if not recorded else
           f'after its store was emptied, the collate kept {record.relative_to(room)} as {kept.strip()}' if kept is not None else
           'after the collate of the emptied store, the status offers the collate again' if collate in offered else None)
    run('pipeline: a store emptied since its last collate keeps no record from the next one',
        why is None, why, check='pipeline.collate_keeps_no_record_of_an_emptied_store')


@check(tier='code', on=['src/main/cli/pipeline', 'src/main/validation_audit.py', 'src/main/corpus.py'], says=('pipeline.collate_declares_each_record_it_writes',))
def check_collate_declares_each_record_it_writes(run) -> None:
    """Each store's collate record lies under a `w` prefix of the collate's declaration (issues/1305),
    so that what the collate writes is what it declares."""
    import json
    import frontier
    import tier
    import validation_audit
    declared = json.loads((SRC / 'main' / 'cli' / 'pipeline' / 'collate.json').read_text())['w']
    undeclared = sorted(record for name, facts in frontier.pipelines() for source in validation_audit.sources(name, facts)
                        for record in [(source.cache_root / validation_audit.COLLATED).relative_to(tier.DATA_ROOT).as_posix()]
                        if not any(record == prefix or record.startswith(prefix.rstrip('/') + '/') for prefix in declared))
    run('pipeline: each store\'s collate record lies under a w prefix of the collate\'s declaration', not undeclared,
        None if not undeclared else f'{len(undeclared)} undeclared, e.g. {", ".join(undeclared[:3])}',
        check='pipeline.collate_declares_each_record_it_writes')


@check(tier='code', on=['src/main/browser', 'src/main/validation_audit.py', 'src/main/project_markdown.py'], says=('pipeline.collate_refuses_a_rendering_older_than_its_input',))
def check_collate_refuses_stale(run) -> None:
    """The collate places only what the run made of the inputs as they stand (issues/1183): in a scratch copy
    of the checkout, a capture run and collated, then recaptured with a new reply and collated again
    without a run, is refused by the collate, which names it and the run it is owed, rather than placing
    the rendering of the capture it replaced."""
    import json
    import tempfile
    uuid, at = 'eeeeeeee-0000-4000-8000-000000000000', '2026-02-01T00:00:00.000000Z'
    turn = {'content': [], 'created_at': at, 'updated_at': at, 'attachments': [], 'files': []}
    capture = {'uuid': uuid, 'name': 'a grown chat', 'summary': '', 'created_at': at, 'updated_at': at, 'model': 'claude-x',
               'current_leaf_message_uuid': 'eeeeeeee-0000-4000-8000-000000000002', 'chat_messages': [
                   {**turn, 'uuid': 'eeeeeeee-0000-4000-8000-000000000001', 'parent_message_uuid': '00000000-0000-4000-8000-000000000000', 'sender': 'human', 'text': 'hi'},
                   {**turn, 'uuid': 'eeeeeeee-0000-4000-8000-000000000002', 'parent_message_uuid': 'eeeeeeee-0000-4000-8000-000000000001', 'sender': 'assistant', 'text': 'hello'}]}
    grown = {**capture, 'current_leaf_message_uuid': 'eeeeeeee-0000-4000-8000-000000000003', 'chat_messages': capture['chat_messages'] + [
        {**turn, 'uuid': 'eeeeeeee-0000-4000-8000-000000000003', 'parent_message_uuid': 'eeeeeeee-0000-4000-8000-000000000002', 'sender': 'human', 'text': 'and again'}]}
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        unit = room / 'data' / 'input' / 'claude' / 'chat' / 'API-capture' / uuid
        unit.mkdir(parents=True)
        (unit / 'apiConversation.json').write_text(json.dumps(capture))
        run_script = str(room / 'src' / 'main' / 'browser' / 'run.sh')
        for mode in ([], ['--collate']):
            subprocess.run([run_script, *mode], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        (unit / 'apiConversation.json').write_text(json.dumps(grown))
        again = subprocess.run([run_script, '--collate'], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
    said = again.stdout + again.stderr
    why = ('the collate placed the rendering of the capture it replaced, and exited 0' if again.returncode == 0 else
           'the collate refused without naming the capture' if uuid not in said else
           'the collate refused without naming the run it is owed' if 'corpus-yoga pipeline run' not in said else None)
    run('pipeline: the collate refuses a capture changed since the run rendered it, naming it and the run it is owed',
        why is None, why, check='pipeline.collate_refuses_a_rendering_older_than_its_input')


@check(tier='code', on=['src/main/export', 'src/main/markdown_projection.py', 'src/main/project_markdown.py'], says=('pipeline.export_run_renders_each_batch',))
def check_export_run_renders(run) -> None:
    """The export pipeline's run renders each batch's conversations, a map (issues/1196): in a scratch
    copy of the checkout, the run over one planted batch writes each conversation's rendering at the
    batch's own cache address, under its atomised name; and the collate, run after it, deposits the whole
    rendering - the run's body dressed with the frontmatter - in the batch's markdown. The batch is
    one no collate has read, as a new export is, so the run needs nothing the collate writes."""
    import json
    import tempfile
    import markdown_projection as projection
    uuid, at, batch = 'cccccccc-0000-4000-8000-000000000000', '2026-02-01T00:00:00.000000Z', 'data-2026-02-03-00-00-00-batch-0000'
    turn = {'content': [], 'created_at': at, 'updated_at': at, 'attachments': [], 'files': []}
    conversation = {'uuid': uuid, 'name': 'an export chat', 'summary': '', 'created_at': at, 'updated_at': at, 'account': {'uuid': uuid},
                    'chat_messages': [
                        {**turn, 'uuid': 'cccccccc-0000-4000-8000-000000000001', 'parent_message_uuid': '00000000-0000-4000-8000-000000000000', 'sender': 'human', 'text': 'hi'},
                        {**turn, 'uuid': 'cccccccc-0000-4000-8000-000000000002', 'parent_message_uuid': 'cccccccc-0000-4000-8000-000000000001', 'sender': 'assistant', 'text': 'hello'}]}
    name = '1-an_export_chat'
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        exports = room / 'data' / 'input' / 'claude' / 'chat' / 'bulk-export'
        (exports / batch).mkdir(parents=True)
        (exports / batch / 'conversations.json').write_text(json.dumps([conversation]))
        run_script = str(room / 'src' / 'main' / 'export' / 'run.sh')
        ran = subprocess.run([run_script, '--input', str(exports)], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        cache = room / 'cache' / 'pipeline' / 'run' / 'claude' / 'chat' / 'bulk-export' / batch
        rendered = cache / 'rendered' / f'{name}.md'
        held = rendered.read_text() if rendered.is_file() else None
        subprocess.run([run_script, '--input', str(exports), '--collate'], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        said = (ran.stdout + ran.stderr).replace(str(room), '<room>').strip().splitlines()
        deposited = cache / 'markdown' / f'{name}.md'
        collated = deposited.read_text() if deposited.is_file() else None
    lean = projection.project(conversation)
    roles = [message['role'] for message in lean['messages']]
    frontmatter = {'source': 'bulk-export', 'uuid': uuid, 'human': roles.count('human'), 'assistant': roles.count('assistant'),
                   'last_activity': '2026-02-01T00:00:00Z',
                   'cross_checked_against': 'none', 'currency': 'unchecked'}

    why = (f'the run over a batch never collated exited {ran.returncode}: {said[-1] if said else "silently"}' if ran.returncode else
           'the run wrote no rendering at the batch\'s cache address' if held is None else
           'the run\'s rendering is not the conversation\'s body' if held != projection.render_body(lean) else
           'the collate deposited no file, or not the whole rendering' if collated != projection.render(lean, frontmatter=frontmatter) else None)
    run("pipeline: the export run renders each batch's conversations at the batch's own cache address, and the collate composes them unchanged",
        why is None, why, check='pipeline.export_run_renders_each_batch')


@check(tier='code', on=['src/main/export', 'src/main/cli/memories', 'src/main/cli/summaries', 'src/main/corpus.py', 'src/main/pipeline.schema.json', 'rsc/migration'],
       says=('deposit.offered_over_its_exports', 'deposit.staged_as_an_input', 'deposit.output_is_remade_from_input', 'deposit.migrated_into_its_store'))
def check_deposits_are_inputs(run) -> None:
    """What an export alone records reaches data/input as every input does, and data/output is remade
    from it (issues/1350). In a scratch copy of the checkout holding one export with a memory state and a
    summary: bare corpus-yoga memories offers the deposit, counting the export by its path as the other
    offers do; the deposits write to the stage and nothing under data/output; once they stand in the
    store and the export is gone, data/output deleted and rendered again holds the same files, the
    state and the reading among them; a reading data/output holds and the store does not is left and
    refused. And rsc/migration/1350.sh, over a room whose deposits stand under data/output, puts each
    in its store, a second run finding nothing to do."""
    import json
    import re
    import shutil
    import tempfile
    uuid, stamp, batch = 'cccccccc-0000-4000-8000-000000000000', '2026-02-03T000000Z', 'data-2026-02-03-00-00-00-batch-0000'
    state, reading = json.dumps({'account_uuid': 'a', 'conversations_memory': 'what was remembered'}), 'The summary, as it was read.'
    memory, summary = Path('claude', 'chat', 'memory-state', f'{stamp}.json'), Path('claude', 'chat', 'summary-reading', uuid, f'{stamp}.md')
    projected = f'---\nuuid: {uuid}\n---\n\n# a chat\n'

    def files(root: Path) -> dict[str, str]:
        return {f.relative_to(root).as_posix(): f.read_text() for f in sorted(root.rglob('*')) if f.is_file()} if root.is_dir() else {}

    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        store, output, staged = room / 'data' / 'input', room / 'data' / 'output', room / 'stage' / 'data' / 'input'
        export = store / 'claude' / 'chat' / 'bulk-export' / batch
        export.mkdir(parents=True)
        (export / 'memories.json').write_text(state)
        (export / 'conversations.json').write_text(json.dumps([{'uuid': uuid, 'name': 'a chat', 'summary': reading, 'created_at': '2026-02-01T00:00:00Z', 'chat_messages': []}]))
        chat = output / 'markdown' / 'claude' / 'chat'

        def project() -> None:
            (chat / 'conversations').mkdir(parents=True)
            (chat / 'conversations' / '1-a_chat.md').write_text(projected)

        def script_of(name: str) -> Path:
            return room / 'src' / 'main' / 'export' / f'{name}.py'

        def act(name: str, *verb: str) -> int:
            return subprocess.run([str(room / 'src' / 'run_python_script.sh'), str(script_of(name)), *verb],
                                  cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=120).returncode

        def rendering() -> list[int]:
            return [act('memories', 'render'), act('summaries', 'render')]

        offer = re.compile(r'corpus-yoga export deposit.*data/input/claude/chat/bulk-export/data-\*/: 1\b', re.S)
        said = subprocess.run([str(room / 'src' / 'run_python_script.sh'), str(script_of('memories'))],
                              cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=120).stdout
        run('deposit: bare corpus-yoga memories offers the deposit an export is owed, counting the export by its path', offer.search(said) is not None,
            None if offer.search(said) else f'it says {" ".join(said.split())!r}', check='deposit.offered_over_its_exports')

        project()
        before = files(output)
        # a tree without the export's own deposit has each noun's
        deposited = [act('deposit')] if script_of('deposit').is_file() else [act('memories', 'deposit'), act('summaries', 'deposit')]
        wrote = sorted(set(files(output)) - set(before))
        got = {name: text for name, text in files(staged).items() if '/chat-number/' not in name}   # the chats' numbers, number.*'s to hold
        why = (f'the deposits wrote {wrote} under data/output' if wrote else f'the deposits exited {deposited}' if any(deposited) else
               f'the stage holds {sorted(got)}' if got != {memory.as_posix(): state, summary.as_posix(): reading} else None)
        run('deposit: a memory state and a summary reading are staged as inputs, and nothing under data/output is written', why is None, why,
            check='deposit.staged_as_an_input')

        shutil.rmtree(export)
        for address, text in ((memory, state), (summary, reading)):
            (store / address).parent.mkdir(parents=True, exist_ok=True)
            (store / address).write_text(text)
        shutil.rmtree(output)
        project()
        first, made = rendering(), files(output)
        shutil.rmtree(output)
        project()
        second, again = rendering(), files(output)
        unheld = chat / 'summaries' / '1-a_chat' / '2026-01-01T000000Z.md'
        kept = None
        if unheld.parent.is_dir():
            unheld.write_text('a reading no store holds')
            kept = rendering()[1], unheld.is_file()
        why = (f'the renderings exited {first} and {second}' if any(first + second) else f'remade, it holds {sorted(again)} where it held {sorted(made)}' if made != again else
               'the state or the reading is not rendered' if not any('what was remembered' in text for text in again.values()) or reading not in again.values() else
               f'of a reading no store holds, the exit and whether it stands were {kept}' if kept != (1, True) else None)
        run('deposit: data/output, deleted, is rendered the same from the store, and a reading the store does not hold is never removed', why is None, why,
            check='deposit.output_is_remade_from_input')

        script = room / 'rsc' / 'migration' / '1350.sh'
        former = {output / 'memories' / f'{stamp}.json': state, chat / 'summaries' / '1-a_chat' / f'{stamp}.md': reading,
                  chat / 'summaries' / '1-a_chat' / 'index.md': f'---\nuuid: {uuid}\n---\n'}
        for tree in (output, store):
            shutil.rmtree(tree)
        for file, text in former.items():
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)
        said = [subprocess.run(['bash', str(script), *apply], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=60)
                for apply in ([], ['--apply'], [])]
        moved = files(store)
        why = (f'{script.name} exited {[s.returncode for s in said]}: {said[1].stderr.strip()[-160:].replace(str(room), "<room>")}' if any(s.returncode for s in said) else
               f'the store holds {sorted(moved)}' if moved != {memory.as_posix(): state, summary.as_posix(): reading} else
               'bare, it stated no move' if not said[0].stdout.strip() else 'run again, it had more to do' if said[2].stdout.strip() else None)
        run('deposit: rsc/migration/1350.sh puts each deposit a room holds under data/output into its store', why is None, why,
            check='deposit.migrated_into_its_store')


@check(tier='code', on=['src/main/export', 'src/main/cli/summaries', 'src/main/corpus.py', 'src/main/export/pipeline.json', 'rsc/migration'],
       says=('deposit.render_waits_for_the_migration', 'deposit.migration_names_what_stops_it', 'deposit.words_name_its_kind'))
def check_deposits_keep_their_conversation(run) -> None:
    """A reading an earlier collate deposited under data/output is known for its conversation's by the
    index beside it alone, so a rendering made before rsc/migration/1350.sh writes nothing, and the
    migration after it stores each reading under its own conversation (issues/1350): planted for a chat
    whose folder's name has changed, one with no captured summary, and one whose former name another
    captured chat has. A folder of readings without an index stops the migration, which names the
    reading. And a staged deposit's judgement names the kind of deposit it is."""
    import json
    import shutil
    import tempfile
    import corpus
    ours, other, stamp = 'cccccccc-0000-4000-8000-000000000000', 'dddddddd-0000-4000-8000-000000000000', '2026-02-03T000000Z'
    reading = 'The summary, as it was read.'

    def files(root: Path) -> dict[str, str]:
        return {f.relative_to(root).as_posix(): f.read_text() for f in sorted(root.rglob('*')) if f.is_file()} if root.is_dir() else {}

    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        store, output = room / 'data' / 'input' / 'claude' / 'chat', room / 'data' / 'output' / 'markdown' / 'claude' / 'chat'

        def ran(*command: str) -> subprocess.CompletedProcess:
            return subprocess.run(command, cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=120)

        def plant(names: dict[str, str], captured: dict[str, str], index: bool = True) -> None:
            for tree in (store, output):
                shutil.rmtree(tree, ignore_errors=True)
            wanted = {output / 'summaries' / '5-chat' / f'{stamp}.md': reading}
            if index:
                wanted[output / 'summaries' / '5-chat' / 'index.md'] = f'---\nuuid: {ours}\n---\n'
            for uuid, name in names.items():
                wanted[output / 'conversations' / f'{name}.md'] = f'---\nuuid: {uuid}\n---\n\n# chat\n'
            for uuid, summary in captured.items():
                wanted[store / 'API-capture' / uuid / f'{uuid}.json'] = json.dumps({'uuid': uuid, 'name': 'chat', 'summary': summary, 'chat_messages': []})
            for file, text in wanted.items():
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(text)

        migrate = ('bash', str(room / 'rsc' / 'migration' / '1350.sh'), '--apply')
        faults = []
        for state, names, captured in (('its folder has another name now', {ours: '6-chat'}, {ours: 'a later summary'}),
                                       ('no capture has a summary', {ours: '5-chat'}, {}),
                                       ('another captured chat has its former name', {ours: '6-chat', other: '5-chat'}, {ours: 'a later summary', other: 'of another'})):
            plant(names, captured)
            before = files(output)
            rendered = ran(str(room / 'src' / 'run_python_script.sh'), str(room / 'src' / 'main' / 'export' / 'summaries.py'), 'render').returncode
            after = files(output)
            migrated, stored = ran(*migrate).returncode, files(store / 'summary-reading')
            if (rendered, migrated) != (1, 0) or after != before or stored != {f'{ours}/{stamp}.md': reading}:
                faults.append(f'where {state}, the rendering exited {rendered} having changed {sorted(k for k in {*before, *after} if before.get(k) != after.get(k))}, '
                              f'and the migration exited {migrated} with {sorted(stored)} in the store')
        run('deposit: a summary reading keeps its conversation where a rendering comes before the migration', not faults, '; '.join(faults) or None,
            check='deposit.render_waits_for_the_migration')

        plant({ours: '5-chat'}, {}, index=False)
        stopped = ran(*migrate)
        named = stopped.returncode == 1 and f'5-chat/{stamp}.md' in stopped.stderr and files(output / 'summaries') == {f'5-chat/{stamp}.md': reading}
        run('deposit: a reading whose folder has no index stops the migration, which names it', named,
            None if named else f'it exited {stopped.returncode} saying {stopped.stderr.strip().replace(str(room), "<room>")!r}', check='deposit.migration_names_what_stops_it')

        staged = Path(scratch) / 'staged'
        for deposit in (Path('claude', 'chat', 'memory-state', f'{stamp}.json'), Path('claude', 'chat', 'summary-reading', ours, f'{stamp}.md')):
            (staged / deposit).parent.mkdir(parents=True, exist_ok=True)
            (staged / deposit).write_text('{}')
        words = {unit.kind: corpus.verdict(unit)[1] for kept in corpus.stores() if not kept.judged for unit in corpus.select(staged, kept)}
        apt = set(words) == {'memory-state', 'summary-reading'} and all(kind in said and 'None' not in said for kind, said in words.items())
        run('deposit: a staged deposit is said by its kind, where no family judges it', apt, None if apt else f'they are said {words}', check='deposit.words_name_its_kind')


@check(tier='code', on=['src/main/export', 'src/main/cli/export', 'src/main/cli/memories', 'rsc/migration'],
       says=('deposit.waits_for_the_migration', 'deposit.migration_stores_no_twin'))
def check_deposits_wait_for_the_migration(run) -> None:
    """No order of the deposit, the promotion and rsc/migration/1350.sh stores a state or a reading twice
    (issues/1350): over an export whose state and reading data/output holds under an earlier stamp, bare
    corpus-yoga memories offers no deposit, the deposit stages nothing and the capture stages its export
    alone, each naming the migration; after it the deposit finds both held. A state and a reading that
    data/output is given again under a later stamp, by a checkout from before the move, are not stored
    again, while one that differs from the deposit before it is."""
    import json
    import shutil
    import tempfile
    uuid, early, late, last = 'cccccccc-0000-4000-8000-000000000000', '2026-01-03T000000Z', '2026-02-03T000000Z', '2026-03-03T000000Z'
    state, reading = json.dumps({'account_uuid': 'a', 'conversations_memory': 'what was remembered'}), 'The summary, as it was read.'

    def files(root: Path) -> dict[str, str]:
        return {f.relative_to(root).as_posix(): f.read_text() for f in sorted(root.rglob('*')) if f.is_file()} if root.is_dir() else {}

    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        store, staged, output = (room.joinpath(*tree, 'claude', 'chat') for tree in (('data', 'input'), ('stage', 'data', 'input'), ('data', 'output', 'markdown')))
        former, folder = room / 'data' / 'output' / 'memories', output / 'summaries' / '1-a_chat'

        def ran(*command: str) -> subprocess.CompletedProcess:
            return subprocess.run(command, cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=120)

        def python(script: tuple[str, ...], *given: str) -> subprocess.CompletedProcess:
            return ran(str(room / 'src' / 'run_python_script.sh'), str(room.joinpath('src', 'main', *script)), *given)

        def deposits(tree: Path) -> dict[str, str]:
            return {name: text for name, text in files(tree).items() if not name.startswith(('bulk-export/', 'chat-number/'))}

        def plant(stamp: str, its_state: str, its_reading: str) -> None:
            for file, text in ((former / f'{stamp}.json', its_state), (folder / f'{stamp}.md', its_reading), (folder / 'index.md', f'---\nuuid: {uuid}\n---\n')):
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(text)

        def held(**by_stamp: tuple[str, str]) -> dict[str, str]:
            return {name: text for stamp, (its_state, its_reading) in by_stamp.items()
                    for name, text in ((f'memory-state/{stamp[1:]}.json', its_state), (f'summary-reading/{uuid}/{stamp[1:]}.md', its_reading))}

        export = store / 'bulk-export' / 'data-2026-02-03-00-00-00-batch-0000'
        export.mkdir(parents=True)
        (export / 'memories.json').write_text(state)
        (export / 'conversations.json').write_text(json.dumps([{'uuid': uuid, 'name': 'a chat', 'summary': reading, 'created_at': '2026-02-01T00:00:00Z', 'chat_messages': []}]))
        plant(early, state, reading)
        manifest = Path(scratch) / 'manifest-2026-02-04-00-00-00-batch-0000.json'
        manifest.write_text(json.dumps({'version': 1, 'created_at': '2026-02-04T00:00:00Z', 'data_files': []}))

        deposit = ('export', 'deposit.py')
        migrate = ('bash', str(room / 'rsc' / 'migration' / '1350.sh'), '--apply')
        bare, captured, deposited = python(('export', 'memories.py')), python(('cli', 'export', 'capture.py'), '--manifest', str(manifest)), python(deposit)
        waiting = deposits(staged)
        for name, text in waiting.items():      # as the promotion would
            (store / name).parent.mkdir(parents=True, exist_ok=True)
            (store / name).write_text(text)
        shutil.rmtree(staged / 'memory-state', ignore_errors=True)
        shutil.rmtree(staged / 'summary-reading', ignore_errors=True)
        migrated, stored = ran(*migrate).returncode, deposits(store)
        again = python(deposit).returncode, deposits(staged)
        apply = 'corpus-yoga migration apply'
        faults = [fault for fault, stands in (
            ('bare corpus-yoga memories offers the deposit', 'corpus-yoga export deposit' in bare.stdout),
            (f'the capture exited {captured.returncode}, its export staged: {bool(files(staged / "bulk-export"))}, the migration named: {apply in captured.stdout}',
             (captured.returncode, bool(files(staged / 'bulk-export')), apply in captured.stdout) != (0, True, True)),
            (f'the deposit exited {deposited.returncode}, the migration named: {apply in deposited.stdout}, with {sorted(waiting)} staged',
             (deposited.returncode, apply in deposited.stdout, waiting) != (1, True, {})),
            (f'the migration exited {migrated} with {sorted(stored)} in the store', (migrated, stored) != (0, held(**{f's{early}': (state, reading)}))),
            (f'after it the deposit exited {again[0]} with {sorted(again[1])} staged', again != (0, {}))) if stands]
        run('deposit: a deposit waits for the migration, so that none is stored twice', not faults, '; '.join(faults) or None,
            check='deposit.waits_for_the_migration')

        for tree in (store, output, former):
            shutil.rmtree(tree, ignore_errors=True)
        plant(early, state, reading)
        first = ran(*migrate).returncode
        plant(late, state, reading)
        plant(last, state.replace('what', 'all that'), 'A later summary.')
        second, stored = ran(*migrate).returncode, deposits(store)
        want = held(**{f's{early}': (state, reading), f's{last}': (state.replace('what', 'all that'), 'A later summary.')})
        remain = sorted({*files(former), *(name for name in files(folder) if name != 'index.md')})
        why = None if (first, second, stored, remain) == (0, 0, want, []) else f'it exited {first}, then {second}, with {sorted(stored)} in the store and {remain} still under data/output'
        run('deposit: rsc/migration/1350.sh stores no deposit its nearest earlier one already is', why is None, why, check='deposit.migration_stores_no_twin')


@check(tier='code', on=['src/main/export', 'src/main/cli/pipeline', 'src/main/cli/migration', 'rsc/migration'], says=('deposit.status_leads_through_the_migration',))
def check_status_leads_through_the_migration(run) -> None:
    """A reader who does only what the status offers is led through rsc/migration/1350.sh and out of it
    (issues/1350): while data/output holds deposits the store lacks, the migration alone is offered, and a
    collate's renderings, run all the same, change nothing; once it is applied, the collate alone, which
    writes back beside its conversation each reading the migration moved; once that has rendered, neither."""
    import json
    import tempfile
    uuid, stamp = 'cccccccc-0000-4000-8000-000000000000', '2026-01-03T000000Z'
    rows = ''.join(f'pipeline\t{name}\n' for name in ('agent', 'browser', 'export'))
    verbs = {'migration': 'corpus-yoga migration apply:', 'collate': 'corpus-yoga pipeline collate:'}

    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        output = room / 'data' / 'output'
        chat = output / 'markdown' / 'claude' / 'chat'
        for file, text in ((output / 'memories' / f'{stamp}.json', json.dumps({'account_uuid': 'a', 'conversations_memory': 'what was remembered'})),
                           (chat / 'memories' / f'{stamp}.md', f'# Claude memory — {stamp}\n\nwhat was remembered\n'),
                           (chat / 'summaries' / '1-a_chat' / f'{stamp}.md', 'The summary, as it was read.'),
                           (chat / 'summaries' / '1-a_chat' / 'index.md', f'---\nuuid: {uuid}\n---\n'),
                           (chat / 'conversations' / '1-a_chat.md', f'---\nuuid: {uuid}\n---\n\n# a chat\n')):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)

        def python(*script: str, given: tuple[str, ...] = ()) -> subprocess.CompletedProcess:
            return subprocess.run([str(room / 'src' / 'run_python_script.sh'), str(room.joinpath('src', 'main', *script)), *given], input=rows,
                                  cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=120)

        def offered() -> list[str]:
            said = python('cli', 'migration', 'migration.py').stdout + python('cli', 'pipeline', 'status.py').stdout
            return [name for name, words in verbs.items() if words in said]

        def standing() -> dict[str, str]:
            return {f.relative_to(output).as_posix(): f.read_text() for f in sorted(output.rglob('*')) if f.is_file()}

        def render() -> list[int]:
            return [python('export', f'{noun}.py', given=('render',)).returncode for noun in ('memories', 'summaries')]

        python('validation_audit.py', given=('--collated', 'browser'))   # the conversation planted, as the collate that placed it recorded it
        first, before = offered(), standing()
        early, after = render(), standing()
        applied = python('cli', 'migration', 'migration.py', given=('apply',)).returncode
        second, late, third, last = offered(), render(), offered(), standing()
    faults = [fault for fault, stands in (
        (f'before the migration the status offers {first}', first != ['migration']),
        (f'the renderings before it exited {early}, having changed {sorted(k for k in {*before, *after} if before.get(k) != after.get(k))}', (early, before) != ([1, 1], after)),
        (f'the migration exited {applied}', applied != 0),
        (f'after it the status offers {second}', second != ['collate']),
        (f'the renderings after it exited {late}, and the status offers {third}', (late, third) != ([0, 0], [])),
        (f'it all done, data/output has no {sorted(set(before) - set(last))}', set(before) - set(last) != {f'memories/{stamp}.json'})) if stands]
    run('deposit: the status leads through the migration, then the collate, and offers neither again', not faults, '; '.join(faults) or None,
        check='deposit.status_leads_through_the_migration')


@check(tier='code', on=['src/main/browser', 'src/main/export', 'src/main/markdown_projection.py', 'src/main/project_markdown.py', 'src/main/chat_record.py'],
       says=('pipeline.each_held_chat_has_a_conversation',))
def check_each_held_chat_has_a_conversation(run) -> None:
    """The collate places one conversation for each chat data/input holds, from its API capture or
    else the newest bulk export holding it, the frontmatter saying which (issues/1352): in a scratch
    copy of the checkout, one chat captured and exported, one in both of two exports under two names,
    one in the earlier export alone - three conversations placed, each from the record so chosen."""
    import json
    import re
    import tempfile
    at = '2026-02-01T00:00:00.000000Z'

    def chat(letter: str, name: str) -> dict:
        turn = {'content': [], 'created_at': at, 'updated_at': at, 'attachments': [], 'files': []}
        uuid, said = f'{letter * 8}-0000-4000-8000-000000000000', f'{letter * 8}-0000-4000-8000-000000000001'
        return {'uuid': uuid, 'name': name, 'summary': '', 'created_at': at, 'updated_at': at, 'account': {'uuid': uuid},
                'chat_messages': [{**turn, 'uuid': said, 'parent_message_uuid': '00000000-0000-4000-8000-000000000000', 'sender': 'human', 'text': 'hi'}]}

    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        held = room / 'data' / 'input' / 'claude' / 'chat'
        captured = {**chat('a', 'captured'), 'model': 'claude-x', 'current_leaf_message_uuid': 'aaaaaaaa-0000-4000-8000-000000000001'}
        del captured['account']
        unit = held / 'API-capture' / captured['uuid']
        unit.mkdir(parents=True)
        (unit / f'{captured["uuid"]}.json').write_text(json.dumps(captured))
        for batch, chats in (('data-2026-02-03-00-00-00-batch-0000', [chat('a', 'exported'), chat('b', 'an earlier name'), chat('c', 'left out later')]),
                             ('data-2026-03-03-00-00-00-batch-0000', [chat('a', 'exported'), chat('b', 'a later name')])):
            (held / 'bulk-export' / batch).mkdir(parents=True)
            (held / 'bulk-export' / batch / 'conversations.json').write_text(json.dumps(chats))
        _number_chats(room)
        said = []
        for pipeline, mode in (('export', ()), ('browser', ()), ('browser', ('--collate',))):
            where = ['--input', str(held / 'bulk-export')] if pipeline == 'export' else []
            ran = subprocess.run([str(room / 'src' / 'main' / pipeline / 'run.sh'), *where, *mode], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
            said = (ran.stdout + ran.stderr).replace(str(room), '<room>').strip().splitlines()
        placed = {}
        for path in sorted((room / 'data' / 'output' / 'markdown' / 'claude' / 'chat' / 'conversations').glob('*.md')):
            head = dict(re.findall(r'^(source|uuid): (.+)$', path.read_text(), flags=re.M))
            placed[head['uuid'][0]] = (path.stem.split('-')[1], head['source'])
    want = {'a': ('captured', 'browser-capture'), 'b': ('a_later_name', 'bulk-export'), 'c': ('left_out_later', 'bulk-export')}
    run('pipeline: the collate places a conversation for each held chat, from its capture or else the newest export holding it', placed == want,
        None if placed == want else f'the conversations placed are {placed}, where {want}; the collate ended {said[-1] if said else "silently"}',
        check='pipeline.each_held_chat_has_a_conversation')


@check(tier='code', on=['src/main/browser', 'src/main/export', 'src/main/markdown_projection.py', 'src/main/project_markdown.py', 'src/main/chat_record.py'],
       says=('pipeline.each_summary_stays_with_its_chat', 'pipeline.page_links_the_summaries_it_has'))
def check_each_summary_stays_with_its_chat(run) -> None:
    """A chat's summaries stay in its own folder, under the name it had, when chats join: in a scratch
    copy of the checkout, two captured chats of one title, a reading of the first in the store, stand collated,
    then an export brings an earlier third of that title, whose number is the next one (issues/1432).
    A chat's page links to its summaries where it has some, and the third has none."""
    import json
    import re
    import tempfile

    def chat(letter: str, day: int) -> dict:
        at = f'2026-02-0{day}T00:00:00.000000Z'
        uuid, said = f'{letter * 8}-0000-4000-8000-000000000000', f'{letter * 8}-0000-4000-8000-000000000001'
        turn = {'content': [], 'created_at': at, 'updated_at': at, 'attachments': [], 'files': [], 'text': 'hi', 'sender': 'human'}
        return {'uuid': uuid, 'name': 'one title', 'summary': f'the summary of {letter}' if letter != 'a' else '', 'created_at': at, 'updated_at': at, 'account': {'uuid': uuid},
                'chat_messages': [{**turn, 'uuid': said, 'parent_message_uuid': '00000000-0000-4000-8000-000000000000'}]}

    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        held = room / 'data' / 'input' / 'claude' / 'chat'
        for letter, day in (('b', 2), ('c', 3)):
            captured = {**chat(letter, day), 'model': 'claude-x', 'current_leaf_message_uuid': f'{letter * 8}-0000-4000-8000-000000000001'}
            del captured['account']
            unit = held / 'API-capture' / captured['uuid']
            unit.mkdir(parents=True)
            (unit / f'{captured["uuid"]}.json').write_text(json.dumps(captured))
        reading = held / 'summary-reading' / 'bbbbbbbb-0000-4000-8000-000000000000'
        reading.mkdir(parents=True)
        (reading / '2026-02-01-00-00-00.md').write_text('an earlier summary of b')
        ended = []
        for batch, chats in (('data-2026-02-04-00-00-00-batch-0000', [chat('b', 2), chat('c', 3)]),
                             ('data-2026-02-05-00-00-00-batch-0000', [chat('a', 1), chat('b', 2), chat('c', 3)])):
            (held / 'bulk-export' / batch).mkdir(parents=True)
            (held / 'bulk-export' / batch / 'conversations.json').write_text(json.dumps(chats))
            _number_chats(room)
            for pipeline, mode in (('export', ()), ('browser', ()), ('browser', ('--collate',)), ('export', ('--collate',))):
                where = ['--input', str(held / 'bulk-export')] if pipeline == 'export' else []
                ran = subprocess.run([str(room / 'src' / 'main' / pipeline / 'run.sh'), *where, *mode], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
                ended += re.findall(r'^\s*(\w*Error: .*)$', (ran.stdout + ran.stderr).replace(str(room), '<room>'), flags=re.M)
        found = {}
        linked = {page.stem: '(../summaries/' in page.read_text() for page in sorted((room / 'data' / 'output' / 'markdown' / 'claude' / 'chat' / 'conversations').glob('*.md'))}
        for folder in sorted((room / 'data' / 'output' / 'markdown' / 'claude' / 'chat' / 'summaries').glob('*/')):
            names = re.search(r'^uuid: (.)', (folder / 'index.md').read_text(), flags=re.M)
            found[folder.name] = (names.group(1) if names else None, sorted(f.read_text().strip()[-1] for f in folder.glob('*.md') if f.name != 'index.md'))
    want = {'0001-one_title-bbbbbbbb': ('b', ['b', 'b']), '0002-one_title-cccccccc': ('c', ['c'])}
    kept = {name: held_here for name, held_here in found.items() if name in want} == want and all(set(whose) == {chat} for chat, whose in found.values())
    run('pipeline: each summary stays in its own chat\'s folder, under the name it had, when an export brings an earlier chat of that title', kept,
        None if kept else f'the folders, each with the chat its index names and the chats whose summaries it holds, are {found}, where {want} and no folder mixes two; errors {ended}',
        check='pipeline.each_summary_stays_with_its_chat')
    apt = {'0001-one_title-bbbbbbbb': True, '0002-one_title-cccccccc': True, '1001-one_title-aaaaaaaa': False}
    run('pipeline: a conversation links to its summaries where it has some', linked == apt,
        None if linked == apt else f'the conversations that link to a summaries folder are {linked}, where {apt}; the folders are {sorted(found)}',
        check='pipeline.page_links_the_summaries_it_has')


@check(tier='code', on=['src/main/browser', 'src/main/export', 'src/main/cli/pipeline', 'src/main/project_markdown.py', 'src/main/chat_record.py'],
       says=('pipeline.status_offers_collate_for_an_unplaced_chat',))
def check_status_offers_collate_for_an_unplaced_chat(run) -> None:
    """A held chat with no conversation under data/output is a collate's to place, and the status offers it
    though no input has changed since the last (issues/1352): in a scratch copy of the checkout, one chat
    captured and exported and one exported alone, all collated, nothing is offered; the second's
    conversation gone, as a collate that placed captures alone left it, the collate is offered for the
    one chat; collated again, it stands and nothing is offered."""
    import json
    import re
    import tempfile
    at = '2026-02-01T00:00:00.000000Z'

    def chat(letter: str) -> dict:
        uuid = f'{letter * 8}-0000-4000-8000-000000000000'
        turn = {'content': [], 'created_at': at, 'updated_at': at, 'attachments': [], 'files': [], 'text': 'hi', 'sender': 'human'}
        return {'uuid': uuid, 'name': f'chat {letter}', 'summary': '', 'created_at': at, 'updated_at': at, 'account': {'uuid': uuid},
                'chat_messages': [{**turn, 'uuid': f'{letter * 8}-0000-4000-8000-000000000001', 'parent_message_uuid': '00000000-0000-4000-8000-000000000000'}]}

    rows = ''.join(f'pipeline\t{name}\n' for name in ('agent', 'browser', 'export'))
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        held, placed = room / 'data' / 'input' / 'claude' / 'chat', room / 'data' / 'output' / 'markdown' / 'claude' / 'chat' / 'conversations'
        captured = {**chat('a'), 'model': 'claude-x', 'current_leaf_message_uuid': 'aaaaaaaa-0000-4000-8000-000000000001'}
        del captured['account']
        unit, export = held / 'API-capture' / captured['uuid'], held / 'bulk-export' / 'data-2026-02-03-00-00-00-batch-0000'
        for directory, name, record in ((unit, f'{captured["uuid"]}.json', captured), (export, 'conversations.json', [chat('a'), chat('b')])):
            directory.mkdir(parents=True)
            (directory / name).write_text(json.dumps(record))

        def ran(pipeline: str, *mode: str) -> None:
            where = ['--input', str(held / 'bulk-export')] if pipeline == 'export' else []
            subprocess.run([str(room / 'src' / 'main' / pipeline / 'run.sh'), *where, *mode], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)

        def offer() -> str | None:
            said = subprocess.run([str(room / 'src' / 'run_python_script.sh'), str(room / 'src' / 'main' / 'cli' / 'pipeline' / 'status.py')], input=rows,
                                  cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300).stdout
            found = re.search(r'corpus-yoga pipeline collate:\n\s+would collate:\n((?:\s+data/.*\n?)+)', said)
            return ' '.join(found.group(1).split()) if found else None

        def collate() -> None:
            for pipeline in ('browser', 'export'):
                ran(pipeline, '--collate')

        _number_chats(room)
        for pipeline in ('export', 'browser'):
            ran(pipeline)
        collate()
        whole = offer()
        for file in placed.glob('*chat_b-bbbbbbbb.md'):
            file.unlink()
        lacking = offer()
        collate()
        again, stands = offer(), len(list(placed.glob('*chat_b-bbbbbbbb.md')))
    got, want = (whole, lacking, again, stands), (None, 'data/output/markdown/claude/chat/conversations: 1', None, 1)
    run('pipeline: the status offers the collate for a held chat that has no conversation', got == want,
        None if got == want else f'collated, without the conversation, and collated again, it offers {got[:3]}, where {want[:3]}; the conversation stands {stands} time(s)',
        check='pipeline.status_offers_collate_for_an_unplaced_chat')


@check(tier='code', on=['src/main/agent', 'src/main/markdown_projection.py'], says=('pipeline.agent_run_renders_each_session',))
def check_agent_run_renders(run) -> None:
    """The agent pipeline's run renders each session's markdown, a map (issues/1197): in a scratch copy of
    the checkout, the run over one planted claude session writes its rendering at the session's own cache
    address; and the collate, run after it, deposits that rendering under the session's ordinal name."""
    import json
    import tempfile
    session, at = 'dddddddd-0000-4000-8000-000000000000', '2026-02-01T00:00:00.000Z'
    records = [{'type': 'user', 'uuid': 'dddddddd-0000-4000-8000-000000000001', 'timestamp': at, 'message': {'role': 'user', 'content': 'hi'}},
               {'type': 'assistant', 'uuid': 'dddddddd-0000-4000-8000-000000000002', 'timestamp': at, 'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': 'hello'}]}},
               {'type': 'ai-title', 'aiTitle': 'a code chat', 'sessionId': session}]
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        project = room / 'data' / 'input' / 'claude' / 'code' / 'machine-transport' / 'a-machine' / 'a-project'
        project.mkdir(parents=True)
        (project / f'{session}.jsonl').write_text(''.join(json.dumps(record) + '\n' for record in records))
        run_script = str(room / 'src' / 'main' / 'agent' / 'run.sh')
        stores = str(room / 'data' / 'input' / '<provider>' / 'code' / 'machine-transport')
        ran = subprocess.run([run_script, '--input', stores], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        said = (ran.stdout + ran.stderr).replace(str(room), '<room>').strip().splitlines()
        rendered = room / 'cache' / 'pipeline' / 'run' / 'claude' / 'code' / 'machine-transport' / 'a-machine' / 'a-project' / session / 'conversation.md'
        held = rendered.read_text() if rendered.is_file() else None
        subprocess.run([run_script, '--input', stores, '--collate'], cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=300)
        deposited = room / 'data' / 'output' / 'markdown' / 'claude' / 'code' / 'conversations' / '1-a_code_chat.md'
        collated = deposited.read_text() if deposited.is_file() else None
    why = (f'the run exited {ran.returncode}: {said[-1] if said else "silently"}' if ran.returncode else
           'the run wrote no conversation.md at the session\'s cache address' if held is None else
           'the collate deposited no file, or not the run\'s rendering' if collated != held else None)
    run("pipeline: the agent run renders each session's markdown at its own cache address, and the collate deposits it unchanged",
        why is None, why, check='pipeline.agent_run_renders_each_session')


@check(tier='code', says=('capture.prefix_resolves_to_one',), on=['src/main/cli/browser/capture.py'])
def check_capture_prefix(run) -> None:
    """A browser capture by id files its unit under the conversation's full uuid: a
    typed prefix of eight characters or more resolves to exactly one id of the listing, or
    to none, before any navigation - never typed into a URL the site cannot resolve, never
    used as a directory's name. Held over the resolver alone, in process: Safari is the
    reader's, not the gate's."""
    import importlib
    capture = importlib.import_module('capture')
    resolve = getattr(capture, 'resolve_id', None)
    if resolve is None:
        run('capture: a typed prefix resolves to the one full id it names', False,
            'src/main/cli/browser/capture.py resolves no prefix: the id typed is the id used', check='capture.prefix_resolves_to_one')
        return
    listing = ['d11565d6-640e-465a-9aca-b77a96404d49', 'd1156000-0000-4000-8000-000000000000', '0e537a54-5db8-4164-9a49-06155980b978']
    got = [resolve('d11565d6', listing), resolve('d1156', listing), resolve('ffffffff', listing),
           resolve('d11565d6-640e-465a-9aca-b77a96404d49', listing)]
    expected = ['d11565d6-640e-465a-9aca-b77a96404d49', None, None, 'd11565d6-640e-465a-9aca-b77a96404d49']
    run('capture: a typed prefix resolves to the one full id it names', got == expected,
        None if got == expected else f'the resolver read {got}, where one match, several, none and the full id itself read {expected}',
        check='capture.prefix_resolves_to_one')


@check(tier='code', says=('browser.artifact_listing_is_sorted',), on=['src/main/cli/browser/account.py', 'src/main/cli/browser/status.py'])
def check_artifact_listing(run) -> None:
    """Bare `corpus-yoga browser` says the claude account's artifacts as last fetched
    (issues/1258): the listing `corpus-yoga browser fetch --provider claude` keeps at
    fetch/claude/artifact/listing.json - the artifacts page's own answer, kept as it arrived -
    sorted first by the source the listing declares, then by what the artifact is, as the folders
    the captures write read (issues/1262): under chat the Docs and the invisible Docs - those the
    account marks empty, which the artifacts page leaves out of its own answer and so never
    shows - under code each page Claude Code published; an artifact of no such source and type is
    said unsorted with both, never put in a group by default. Each is said by its id with its
    title, a title's colon written as the printer writes borrowed words, and the address that
    opens it - the listing's open_url, without its query, the one way to reach an invisible Doc;
    where no fetch has kept one, the fetch that keeps it. Held over the reader
    alone, in process, over a planted listing: Safari is the reader's, not the gate's."""
    import importlib
    import json
    import tempfile
    from pathlib import Path
    import facts
    account = importlib.import_module('account')
    read = getattr(account, 'artifacts', None)
    if read is None:
        run('browser: the artifact listing is said by source, then by what each artifact is', False,
            'src/main/cli/browser/account.py reads no artifact listing: bare corpus-yoga browser says nothing of the account\'s artifacts',
            check='browser.artifact_listing_is_sorted')
        return
    page, doc, blank, invisible, odd = ('cd7245ba-0000-4000-8000-000000000000', '51d42229-0000-4000-8000-000000000000',
                                        '14a99fe6-0000-4000-8000-000000000000', '44ee076b-0000-4000-8000-000000000000',
                                        '0dd0dd00-0000-4000-8000-000000000000')
    answer = {'artifacts': [
        {'kind': 'page', 'id': page, 'title': 'Corpus Site Dataflow', 'source': 'code', 'open_url': 'https://claude.ai/artifact/PAGE?org=ORG'},
        {'kind': 'page', 'id': doc, 'title': 'Orpheus: a Noh', 'source': 'chat', 'type_title': 'Docs', 'open_url': 'https://claude.ai/artifact/DOC?org=ORG'},
        {'kind': 'page', 'id': blank, 'title': 'Untitled', 'source': 'chat', 'title_unnamed': 'blank', 'type_title': 'Docs', 'open_url': 'https://claude.ai/artifact/BLANK?org=ORG'},
        {'kind': 'page', 'id': invisible, 'title': 'Untitled', 'source': 'chat', 'title_unnamed': 'blank', 'type_title': 'Docs', 'empty': True, 'open_url': 'https://claude.ai/artifact/INVISIBLE?org=ORG'},
        {'kind': 'page', 'id': odd, 'title': 'Deck', 'source': 'chat', 'type_title': 'Slides', 'open_url': 'https://claude.ai/artifact/ODD?org=ORG'},
    ], 'folders_enabled': True}
    with tempfile.TemporaryDirectory() as scratch:
        record = Path(scratch) / 'listing.json'
        roots = (Path(scratch) / 'stage', Path(scratch) / 'store')
        unfetched = facts.plain(read(record, held_in=roots))
        acts = facts.now_of(read(record, held_in=roots))
        record.write_text(json.dumps({'fetched': '2026-12-13T120000Z', 'answer': answer}))
        said = facts.plain(read(record, held_in=roots))
    nothing = lambda place, uuid: {f'{root}/claude/{place}/{uuid}/': 'nothing' for root in roots}
    expected = {'fetched': '2026-12-13T120000Z', 'artifacts listed': 5,
                'chat': {'doc': {doc: {'title': 'Orpheus - a Noh', 'address': 'https://claude.ai/artifact/DOC', 'standing': nothing('chat/exported-doc', doc)},
                                 blank: {'title': 'Untitled', 'address': 'https://claude.ai/artifact/BLANK', 'standing': nothing('chat/exported-doc', blank)}},
                         'invisible doc': {invisible: {'title': 'Untitled', 'address': 'https://claude.ai/artifact/INVISIBLE', 'standing': nothing('chat/exported-doc', invisible)}}},
                'code': {'page': {page: {'title': 'Corpus Site Dataflow', 'address': 'https://claude.ai/artifact/PAGE', 'standing': nothing('code/published-page', page)}}},
                'unsorted': {odd: {'title': 'Deck', 'address': 'https://claude.ai/artifact/ODD', 'source': 'chat', 'type': 'Slides'}}}
    sorted_ = said == expected
    run('browser: the artifact listing is said by source, then by what each artifact is', sorted_,
        None if sorted_ else f'the planted listing read {said!r}, where {expected!r}', check='browser.artifact_listing_is_sorted')
    offered = 'corpus-yoga browser fetch --provider claude' in json.dumps(acts)
    run('browser: an unfetched artifact listing names the fetch that keeps it', offered,
        None if offered else f'with no listing kept it read {unfetched!r} and named {acts!r}', check='browser.artifact_listing_is_sorted')


@check(tier='code', says=('browser.fetch_keeps_no_credential', 'migration.kept_listing_loses_its_credentials'),
       on=['src/main/cli/browser', 'rsc/migration'])
def check_listing_keeps_no_credential(run) -> None:
    """The artifact listing `corpus-yoga browser fetch --provider claude` keeps holds no credential
    (issues/1279): each URL stands without its query, where a thumbnail's __frame_t travels, and no
    field named for a token is kept, at any depth; everything else stands as claude.ai answered. A
    listing an earlier fetch kept whole is rewritten so by rsc/migration/1279.sh, which states how
    many it removes, bare and applied, and says nothing once none is left. Held over the fetch
    itself, in process, the account's answers planted in place of Safari's."""
    import contextlib
    import importlib
    import io
    import json
    import os
    import shutil
    import subprocess
    import sys
    import tempfile
    from pathlib import Path
    fetch, account = importlib.import_module('fetch'), importlib.import_module('account')
    thumbnail = 'https://thumbs.frame.claudeusercontent.com/d/_thumb.img'
    answer = {'answer': {'artifacts': [
        {'id': 'cd7245ba', 'title': 'A page: is it?', 'thumbnail_url': f'{thumbnail}?__frame_t=SECRET', 'thumbnail_dark_url': None,
         'open_url': 'https://claude.ai/artifact/cd7245ba?org=ORG', 'inner': [{'assetToken': 'SECRET', 'kind': 'page'}]}], 'folders_enabled': True}}
    want = {'answer': {'artifacts': [
        {'id': 'cd7245ba', 'title': 'A page: is it?', 'thumbnail_url': thumbnail, 'thumbnail_dark_url': None,
         'open_url': 'https://claude.ai/artifact/cd7245ba', 'inner': [{'kind': 'page'}]}], 'folders_enabled': True}}
    with tempfile.TemporaryDirectory() as scratch:
        room = Path(scratch).resolve()
        kept = room / 'fetch' / 'claude' / 'artifact' / 'listing.json'
        planted = {(fetch, 'REPO'): room, (fetch, 'safari_open_work_tab'): lambda: '1', (fetch, 'safari_close_work_tab'): lambda _tab: None,
                   (fetch, 'claude'): lambda: {'org': 'ORG', 'updated': {}, 'title': {}}, (fetch, 'claude_artifacts'): lambda: answer,
                   (account, 'record'): lambda provider: room / 'fetch' / provider / 'chat' / 'listing.json', (account, 'artifact_record'): lambda: kept}
        stood, argv = {spot: getattr(*spot) for spot in planted}, sys.argv
        try:
            for (module, name), value in planted.items():
                setattr(module, name, value)
            sys.argv = ['fetch.py', '--provider', 'claude']
            with contextlib.redirect_stdout(io.StringIO()):
                fetch.main()
        finally:
            sys.argv = argv
            for (module, name), value in stood.items():
                setattr(module, name, value)
        written = json.loads(kept.read_text()) if kept.is_file() else {}
        written.pop('fetched', None)
        run('browser: the artifact listing a fetch keeps holds no URL query and no field named for a token', written == want,
            None if written == want else f'the listing keeps {json.dumps(written)[:400]}', check='browser.fetch_keeps_no_credential')

        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(json.dumps({'fetched': '2026-12-14T105733Z', **answer}, indent=1) + '\n')
        shutil.copytree(REPO_ROOT / 'src', room / 'src', ignore=shutil.ignore_patterns('__pycache__', 'gen'))
        shutil.copy(REPO_ROOT / 'pyrightconfig.json', room / 'pyrightconfig.json')
        (room / 'rsc' / 'migration').mkdir(parents=True)
        for part in ('step.sh', '1279.sh'):
            if (REPO_ROOT / 'rsc' / 'migration' / part).is_file():
                shutil.copy2(REPO_ROOT / 'rsc' / 'migration' / part, room / 'rsc' / 'migration' / part)
        script = room / 'rsc' / 'migration' / '1279.sh'
        environment = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'CORPUS_YOGA_IMPORT_ROOTS')} | {'CORPUS_YOGA_ROOT': str(room), 'CORPUS_YOGA_VENV': sys.prefix}
        def ran(*flags: str) -> subprocess.CompletedProcess:
            if not script.is_file():
                return subprocess.CompletedProcess([str(script)], 127, '', 'rsc/migration/1279.sh is absent')
            return subprocess.run([str(script), *flags], capture_output=True, text=True, env=environment, timeout=60)
        bare = ran()
        untouched = 'SECRET' in kept.read_text()
        applied, again = ran('--apply'), ran()
        left = json.loads(kept.read_text())
        step = 'redact 3 credential(s) from fetch/claude/artifact/listing.json\n'
        migrated = (bare.returncode, bare.stdout, applied.returncode, applied.stdout, again.returncode, again.stdout) == (0, step, 0, step, 0, '') and untouched and left == {'fetched': '2026-12-14T105733Z', **want}
    run('migration: rsc/migration/1279.sh rewrites a kept artifact listing without its credentials, the count stated', migrated,
        None if migrated else f'bare said {bare.stdout!r} {bare.stderr[-200:]!r}; applied said {applied.stdout!r} {applied.stderr[-200:]!r}; again said {again.stdout!r}; the listing holds {json.dumps(left)[:200]}',
        check='migration.kept_listing_loses_its_credentials')


@check(tier='code', says=('browser.uncaptured_chat_gives_its_address', 'browser.chat_standing_names_each_folder'),
       on=['src/main/cli/browser/account.py', 'src/main/cli/browser/capture.py', 'src/main/cli/browser/fetch.py', 'src/main/held.py',
           'src/main/cli/library/library.py'])
def check_uncaptured_chat(run) -> None:
    """Bare `corpus-yoga browser` gives each chat of the listing nothing held brings level with
    its title, the address that opens it - the provider's chat address, as the capture declares it
    (issues/1258) - the listing's update, and a standing mapping each folder read, the stage's and
    the store's capture folder for it, by its path, to what was found there: nothing, or the update
    the capture held there records (issues/1267) - and, where the store lacks a revision the chat
    handed over, the folder the store keeps the chat's fetched files in, with how many, which keeps
    the chat from level (issues/1270, issues/1300); and names under now: the capture of each. The
    fetch records the account's organization and each chat's title beside its update. Held over the
    reader alone, in process, over planted listings and planted captures."""
    import importlib
    import json
    import tempfile
    from pathlib import Path
    import facts
    account = importlib.import_module('account')
    fetch = importlib.import_module('fetch')
    fresh, grown, level, kept = ('a1a1a1a1-0000-4000-8000-000000000000', 'b2b2b2b2-0000-4000-8000-000000000000',
                                 'c3c3c3c3-0000-4000-8000-000000000000', 'd4d4d4d4-0000-4000-8000-000000000000')
    answer = json.dumps({'org': 'ORG', 'chats': [[fresh, '2026-12-13T10:00:00Z', 'Fresh'], [grown, '2026-12-13T11:00:00Z', 'Grown: a sequel'],
                                                  [level, '2026-09-06T17:17:04Z', 'Level']]})
    try:
        recorded = fetch.listing(answer)
    except AttributeError:
        recorded = None
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        stage, store = root / 'stage', root / 'store'
        for where, uuid, updated in ((stage, grown, '2026-12-01T00:00:00Z'), (store, level, '2026-09-06T17:17:04Z'),
                                     (stage, kept, '2026-01-01T00:00:00Z')):
            folder = where / 'claude' / 'chat' / 'API-capture' / uuid
            folder.mkdir(parents=True)
            handed = [{'created_at': 't1', 'content': [{'type': 'tool_result', 'name': 'present_files', 'content': [
                {'type': 'local_resource', 'file_path': '/mnt/user-data/outputs/a.pdf', 'uuid': 'u9'}]}]}] if uuid == level else []
            (folder / f'{uuid}.json').write_text(json.dumps({'uuid': uuid, 'name': uuid[:4], 'updated_at': updated, 'chat_messages': handed}))
        claude, gemini = root / 'claude.json', root / 'gemini.json'
        claude.write_text(json.dumps({'fetched': '2026-12-13T120000Z', **(recorded or {'updated': {fresh: '2026-12-13T10:00:00Z',
                                      grown: '2026-12-13T11:00:00Z', level: '2026-09-06T17:17:04Z'}})}))
        gemini.write_text(json.dumps({'fetched': '2026-12-13T120000Z', 'listed': [fresh], 'ends': {}}))
        try:
            library = importlib.import_module('library')
            files = library.lacking_of(store / 'claude' / 'chat' / 'API-capture', root / 'exports', root / 'captured')
            readings = {'claude': account.account('claude', claude, held_in=(stage, store), files=files),
                        'gemini': account.account('gemini', gemini, held_in=(stage, store))}
        except (TypeError, AttributeError) as e:
            run('browser: each chat nothing held brings level is said with each folder read and what it holds', False,
                f'src/main/cli/browser/account.py reads no stage beside the store, or no file the library lacks ({e})', check='browser.chat_standing_names_each_folder')
            return
        said = {provider: facts.plain(reading) for provider, reading in readings.items()}
        acts = json.dumps(facts.now_of(readings['claude']))
    folder = lambda root, provider, kind, uuid: f'{root}/{provider}/chat/{kind}/{uuid}/'   # noqa: E731
    nothing = lambda provider, kind, uuid: {folder(root, provider, kind, uuid): 'nothing' for root in (stage, store)}   # noqa: E731
    expected = {'claude': {
        fresh: {'title': 'Fresh', 'address': f'https://claude.ai/chat/{fresh}', 'updated': '2026-12-13T10:00:00Z',
                'standing': nothing('claude', 'API-capture', fresh)},
        grown: {'title': 'Grown - a sequel', 'address': f'https://claude.ai/chat/{grown}', 'updated': '2026-12-13T11:00:00Z',
                'standing': {folder(stage, 'claude', 'API-capture', grown): 'updated 2026-12-01T00:00:00Z',
                             folder(store, 'claude', 'API-capture', grown): 'nothing'}},
        level: {'title': 'Level', 'address': f'https://claude.ai/chat/{level}', 'updated': '2026-09-06T17:17:04Z',
                'standing': {folder(stage, 'claude', 'API-capture', level): 'nothing',
                             folder(store, 'claude', 'API-capture', level): 'updated 2026-09-06T17:17:04Z',
                             f'{root}/captured/claude/chat/presented-file/{level}/': '1 revision(s) handed over not held'}}},
        'gemini': {fresh: {'address': f'https://gemini.google.com/app/{fresh}', 'standing': nothing('gemini', 'DOM-capture', fresh)}}}
    chats = {provider: reading.get('chats') if isinstance(reading, dict) else None for provider, reading in said.items()}
    addressed = {provider: {uuid: (chat or {}).get('address') for uuid, chat in (held or {}).items()} if isinstance(held, dict) else held
                 for provider, held in chats.items()}
    want_addressed = {provider: {uuid: chat['address'] for uuid, chat in held.items()} for provider, held in expected.items()}
    run('browser: a chat new since its capture is said with the address that opens it', addressed == want_addressed,
        None if addressed == want_addressed else f'the reader said {chats!r}, where {expected!r}', check='browser.uncaptured_chat_gives_its_address')
    offered = {uuid[:8]: f'--id {uuid}' in acts for uuid in (fresh, grown, level)}
    # each capture names the folder it writes, never the id its command already names
    writes = {uuid[:8]: (f'"{stage}/claude/chat/API-capture/{uuid}/": 1' in acts, f'"{uuid}": 1' in acts) for uuid in (fresh, grown, level)}
    claude_said = said['claude'] if isinstance(said['claude'], dict) else {}
    counts = ('chats listed', 'new since capture', 'grown since capture', 'captured but no longer listed', 'lacking files handed over')
    counted = {key: claude_said.get(key) for key in counts}
    whole = (chats == expected and offered == {fresh[:8]: True, grown[:8]: True, level[:8]: True}
             and writes == {uuid[:8]: (True, False) for uuid in (fresh, grown, level)}
             and counted == dict(zip(counts, (3, 1, 1, 1, 1)))
             and (recorded or {}).get('org') == 'ORG')
    run('browser: each chat nothing held brings level is said with each folder read and what it holds', whole,
        None if whole else f'the chats read {chats!r}, where {expected!r}; the captures offered {offered}, each naming the stage folder it writes and not its id: {writes}; the counts {counted}; the fetch recorded {recorded!r}',
        check='browser.chat_standing_names_each_folder')


@check(tier='code', says=('browser.page_standing_offers_capture',), on=['src/main/cli/browser/account.py', 'src/main/cli/browser/capture.json'])
def check_page_standing(run) -> None:
    """Bare `corpus-yoga browser` says, beside each page Claude Code published, its standing
    against the versions held in the stage and the store (issues/1264),
    a mapping from each folder read, the stage's and the store's, by its path, to what was found
    there - nothing, or the latest version held there with its updated_at (issues/1267) - beside the
    listing's own update, and
    names under now: the capture of each new or changed one by its artifact, so that
    `corpus-yoga status` offers it. Held over the reader alone, in process, over a planted
    listing and planted held versions."""
    import importlib
    import json
    import tempfile
    from pathlib import Path
    import facts
    account = importlib.import_module('account')
    fresh, moved, level = ('a1a1a1a1-0000-4000-8000-000000000000', 'b2b2b2b2-0000-4000-8000-000000000000',
                           'c3c3c3c3-0000-4000-8000-000000000000')
    answer = {'artifacts': [
        {'id': fresh, 'title': 'Fresh', 'source': 'code', 'updated_at': '2026-12-13T10:00:00Z', 'open_url': 'https://claude.ai/artifact/FRESH'},
        {'id': moved, 'title': 'Moved', 'source': 'code', 'updated_at': '2026-12-13T11:00:00Z', 'open_url': 'https://claude.ai/artifact/MOVED'},
        {'id': level, 'title': 'Level', 'source': 'code', 'updated_at': '2026-09-06T17:17:04Z', 'open_url': 'https://claude.ai/artifact/LEVEL'},
    ]}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        record = root / 'listing.json'
        record.write_text(json.dumps({'fetched': '2026-12-13T120000Z', 'answer': answer}))
        stage, store = root / 'stage', root / 'store'
        for where, uuid, live, updated in ((store, moved, '1-aaaa', '2026-12-01T00:00:00Z'), (stage, level, '2-bbbb', '2026-09-06T17:17:04Z')):
            version = where / 'claude' / 'code' / 'published-page' / uuid / live
            version.mkdir(parents=True)
            (version / 'openResponse.json').write_text(json.dumps({'live': live, 'updated_at': updated}))
        try:
            reading = account.artifacts(record, held_in=(stage, store))
        except TypeError as e:
            run('browser: each page is said with its standing, and its capture offered', False,
                f'src/main/cli/browser/account.py reads no held version of a page ({e})', check='browser.page_standing_offers_capture')
            return
        said = facts.plain(reading)
        acts = json.dumps(facts.now_of(reading))
    published = said.get('code', {}).get('page', {}) if isinstance(said, dict) else {}
    standings = {uuid[:8]: (published.get(uuid) or {}).get('standing') for uuid in (fresh, moved, level)}
    folder = lambda root, uuid: f'{root}/claude/code/published-page/{uuid}/'   # noqa: E731
    expected = {fresh[:8]: {folder(stage, fresh): 'nothing', folder(store, fresh): 'nothing'},
                moved[:8]: {folder(stage, moved): 'nothing', folder(store, moved): '1-aaaa, updated 2026-12-01T00:00:00Z'},
                level[:8]: {folder(stage, level): '2-bbbb, updated 2026-09-06T17:17:04Z', folder(store, level): 'nothing'}}
    updated = {uuid[:8]: (published.get(uuid) or {}).get('updated') for uuid in (fresh, moved, level)}
    listed = {fresh[:8]: '2026-12-13T10:00:00Z', moved[:8]: '2026-12-13T11:00:00Z', level[:8]: '2026-09-06T17:17:04Z'}
    offered = {uuid[:8]: f'--artifact {uuid}' in acts for uuid in (fresh, moved, level)}
    writes = {uuid[:8]: (f'"{folder(stage, uuid)}": 1' in acts, f'"{uuid}": 1' in acts) for uuid in (fresh, moved)}
    held = (standings == expected and updated == listed and offered == {fresh[:8]: True, moved[:8]: True, level[:8]: False}
            and writes == {fresh[:8]: (True, False), moved[:8]: (True, False)})
    run('browser: each page is said with its standing, and its capture offered', held,
        None if held else f'the standings read {standings}, where {expected}; the listing\'s updates {updated}, where {listed}; the captures offered {offered}, each naming the stage folder it writes and not its id: {writes}',
        check='browser.page_standing_offers_capture')


@check(tier='code', says=('browser.uncaptured_listed',), on=['src/main/cli/browser/account.py', 'src/main/cli/status/status.sh'])
def check_uncaptured_listed(run) -> None:
    """Bare `corpus-yoga status` lists, under corpus-yoga browser, every chat and every artifact of
    the listings nothing held brings level that a capture brings level - each chat no capture held
    brings level, each page not stored or staged at the listing's update - in the
    listing's own hierarchy, each with its title, address and standing as bare corpus-yoga browser
    says them: the spot status.sh grafts (issues/1264, issues/1267) - each Doc no revision held at
    the listing's update included (issues/1276). An artifact no group sorts, which no capture
    takes, is said by bare corpus-yoga browser alone, and the library's
    lacking files by the chat that handed them over, so status.sh grafts no library lacking
    (issues/1270). A level chat or artifact is not listed, nor a group left empty. Held over the
    reader alone, in process, over planted listings and planted held versions."""
    import importlib
    import json
    import tempfile
    from pathlib import Path
    import facts
    import tier
    account = importlib.import_module('account')
    fresh, moved, level, doc, odd = ('a1a1a1a1-0000-4000-8000-000000000000', 'b2b2b2b2-0000-4000-8000-000000000000',
                                     'c3c3c3c3-0000-4000-8000-000000000000', 'd4d4d4d4-0000-4000-8000-000000000000',
                                     'e5e5e5e5-0000-4000-8000-000000000000')
    answer = {'artifacts': [
        {'id': fresh, 'title': 'Fresh', 'source': 'code', 'updated_at': '2026-12-13T10:00:00Z', 'open_url': 'https://claude.ai/artifact/FRESH'},
        {'id': moved, 'title': 'Moved', 'source': 'code', 'updated_at': '2026-12-13T11:00:00Z', 'open_url': 'https://claude.ai/artifact/MOVED'},
        {'id': level, 'title': 'Level', 'source': 'code', 'updated_at': '2026-09-06T17:17:04Z', 'open_url': 'https://claude.ai/artifact/LEVEL'},
        {'id': doc, 'title': 'A Doc', 'source': 'chat', 'type_title': 'Docs', 'updated_at': '2026-12-01T00:00:00Z', 'open_url': 'https://claude.ai/artifact/DOC'},
        {'id': odd, 'title': 'Deck', 'source': 'chat', 'type_title': 'Slides', 'open_url': 'https://claude.ai/artifact/ODD'},
    ]}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        record = root / 'listing.json'
        record.write_text(json.dumps({'fetched': '2026-12-13T120000Z', 'answer': answer}))
        stage, store = root / 'stage', root / 'store'
        for where, uuid, live, updated in ((store, moved, '1-aaaa', '2026-12-01T00:00:00Z'), (stage, level, '2-bbbb', '2026-09-06T17:17:04Z')):
            version = where / 'claude' / 'code' / 'published-page' / uuid / live
            version.mkdir(parents=True)
            (version / 'openResponse.json').write_text(json.dumps({'live': live, 'updated_at': updated}))
        reading = account.artifacts(record, held_in=(stage, store))
        chats = root / 'chats.json'
        chats.write_text(json.dumps({'fetched': '2026-12-13T120000Z', 'updated': {fresh: '2026-12-13T10:00:00Z'}, 'title': {fresh: 'Fresh'}}))
        try:
            claude = account.account('claude', chats, held_in=(stage, store), files={})
            view = account.uncaptured(reading, {'claude': claude})
        except TypeError:
            claude = view = None   # the reader lists no chat beside the artifacts
        listed = facts.plain(view)
        whole = facts.plain(reading)
        said_claude = facts.plain(claude)
        said_chats = said_claude.get('chats') if isinstance(said_claude, dict) else None
        chat = said_chats.get(fresh) if isinstance(said_chats, dict) else None
        offers_chat = json.dumps(facts.now_of(view)).count(f'--id {fresh}')
        offers = json.dumps(facts.now_of(reading)).count(f'--artifact {fresh}') + json.dumps(facts.now_of(view)).count(f'--artifact {fresh}')
    grafts = (tier.REPO / 'src' / 'main' / 'cli' / 'status' / 'status.sh').read_text()
    grafted = 'graft browser "/uncaptured" standing' in grafts and 'graft library "/lacking"' not in grafts
    published = whole.get('code', {}).get('page', {}) if isinstance(whole, dict) else {}
    docs = whole.get('chat', {}).get('doc', {}) if isinstance(whole, dict) else {}
    expected = {'claude chats': {fresh: chat},
                'claude artifacts': {'chat': {'doc': {doc: docs.get(doc)}},
                                     'code': {'page': {fresh: published.get(fresh), moved: published.get(moved)}}}}
    held = listed == expected and grafted and None not in (published.get(fresh), published.get(moved), docs.get(doc), chat) and offers == 1 and offers_chat == 0
    run('browser: bare status lists every artifact nothing held brings level, in the listing\'s hierarchy, as the listing says it', held,
        None if held else f'the uncaptured spot reads {listed}, where {expected}; status.sh grafts it, and no library lacking: {grafted}; the capture of {fresh[:8]} is offered {offers} time(s), where once; the chat\'s capture {offers_chat} time(s) within the spot, where none',
        check='browser.uncaptured_listed')


@check(tier='code', says=('browser.page_capture_keeps_no_token',), on=['src/main/cli/browser/claude'])
def check_page_capture(run) -> None:
    """A captured version of a page Claude Code published is written at <uuid>/<live>/ as the open
    request's answer, as openResponse.json, with every field named for a token removed at any depth, and
    the files the answer lists beside it - so that no token the answer carried is written to any
    file (issues/1264). Held over the writer alone, in process, over a planted answer."""
    import importlib
    import json
    import tempfile
    from pathlib import Path
    try:
        published = importlib.import_module('claude.page')
    except ImportError:
        published = None
    write = getattr(published, 'write_version', None)
    if write is None:
        run('browser: a captured page version holds its answer and files, and no token', False,
            'src/main/cli/browser/claude/page.py writes no captured version', check='browser.page_capture_keeps_no_token')
        return
    uuid, live = 'cd7245ba-5182-4c7b-b803-fd1806d4a32d', '1788715024-77cd'
    secrets = ('ASSET-SECRET-0123456789', 'SYNC-SECRET-9876543210', 'NESTED-SECRET-5555')
    answer = {'ver': live, 'live': live, 'history': [live], 'title': 'Reason, not the knead', 'updated_at': '2026-09-06T17:17:04Z',
              'files': [{'path': 'index.html', 'contentType': 'text/html'}],
              'assetToken': secrets[0], 'syncToken': secrets[1], 'perm': {'shareToken': secrets[2], 'role': 'owner'}}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        out = write(root, uuid, answer, {'index.html': b'<title>Reason, not the knead</title>'})
        written = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    leaked = sorted(name for name, body in written.items() if any(secret.encode() in body for secret in secrets))
    opened = json.loads(written.get(f'{uuid}/{live}/openResponse.json', b'{}'))
    whole = (not leaked and set(written) == {f'{uuid}/{live}/openResponse.json', f'{uuid}/{live}/index.html'}
             and opened.get('live') == live and opened.get('perm') == {'role': 'owner'} and out == root / uuid / live)
    run('browser: a captured page version holds its answer and files, and no token', whole,
        None if whole else f'it wrote {sorted(written)}, a token in {leaked}, openResponse.json {opened}', check='browser.page_capture_keeps_no_token')


@check(tier='code', says=('browser.page_capture_writes_nothing_held',), on=['src/main/cli/browser/claude'])
def check_page_capture_held(run) -> None:
    """A page's live version that a held version already is - in the store, or staged - is
    neither fetched nor written, as a Doc's held revision is not: claude.ai's answer carries the
    server's clock, so a second copy of one version would differ from the first and stand staged
    as neither held already nor promotable, as Dataflow's and Reason's did in reading-room on
    2026-12-15. Held over the capture in process, over a planted answer and content host."""
    import base64
    import importlib
    import inspect
    import json
    import tempfile
    from pathlib import Path
    published = importlib.import_module('claude.page')
    uuid, live = '3329fd9e-1d5c-4d4e-9a55-0b0c1f1e2d3a', '1789589626-0fb4'
    answer = {'ver': live, 'live': live, 'history': [live], 'title': 'Site dataflow', 'serverNow': 1797365130, 'files': [{'path': 'index.html'}]}
    fetched: list[str] = []

    def evaluate(js_code, name='safari'):
        if js_code.startswith('window.__opened'):
            return json.dumps(answer)
        if js_code.startswith('window.__files'):
            return json.dumps({'index.html': base64.b64encode(b'<title>Site dataflow</title>').decode()})
        if '.frame.claudeusercontent.com/_f/' in js_code:
            fetched.append(uuid)
        return ''

    takes_held = 'held_in' in inspect.signature(published.capture).parameters

    def attempt(uuid, root, held_in):
        try:
            got = published.capture(uuid, root, held_in) if takes_held else published.capture(uuid, root)
            return (getattr(got, 'version', None), getattr(got, 'written', got))
        except Exception as e:   # a capture that raises is said, so the check fails legibly
            return str(e) or type(e).__name__

    kept = published.safari_eval_js
    setattr(published, 'safari_eval_js', evaluate)
    try:
        with tempfile.TemporaryDirectory() as scratch:
            store, stage, fresh = (Path(scratch) / name for name in ('store', 'stage', 'fresh'))
            (store / uuid / live).mkdir(parents=True)
            (store / uuid / live / 'openResponse.json').write_text(json.dumps({**answer, 'serverNow': 1797100304}) + '\n')
            in_store = attempt(uuid, stage, (store,))
            first, again = attempt(uuid, fresh, (store / 'elsewhere',)), attempt(uuid, fresh, (store / 'elsewhere',))
            staged = sorted(p.relative_to(Path(scratch)).as_posix() for root in (stage, fresh) for p in root.rglob('*') if p.is_file())
    finally:
        setattr(published, 'safari_eval_js', kept)
    expected = [(live, None), (live, fresh / uuid / live), (live, None)]
    whole = [in_store, first, again] == expected and fetched == [uuid] and staged == [f'fresh/{uuid}/{live}/index.html', f'fresh/{uuid}/{live}/openResponse.json']
    run('browser: a page\'s live version already held is neither fetched nor written', whole,
        None if whole else f'the captures named and wrote {[in_store, first, again]}, where {expected}; the content host was asked {len(fetched)} time(s), where once; staged {staged}',
        check='browser.page_capture_writes_nothing_held')


PLANTED_DRAWING = "export default () => <svg viewBox='0 0 4 3'><text data-claude-text-id='t'>Stage</text></svg>;"
PLANTED_PICTURE = b'\x89PNG\r\n\x1a\nplanted'
DROPPED = [{'code': 'dropped', 'what': 'embedded content (replaced by a text placeholder)', 'construct': 'widget', 'count': 1}]


def planted_doc_stream(uuid: str, signed_in: str = 'none', revisions: tuple[int, int] = (3, 5), outlined: bool = True) -> list[str]:
    """A `claude -p` session's output stream that reads a Doc of two tabs and exports each as
    Markdown, the tabs at the revisions given - each tab counts its own, as the Noh Doc's two did
    in reading-room on 2026-12-14, at 34 and 7 - beside a tool search and a call the capture does not
    read - the read's answer followed by guidance in prose, as the connector answered on 2026-12-14.
    Signed in by an API key, the session starts with no claude.ai connector, and its model finds
    no tool to call, as session 9fdd1e36 did in reading-room on 2026-12-14.

    The first tab embeds a drawing, which its Markdown export drops for a placeholder and notes
    so, as the Noh Doc's stage plan was on 2026-12-14; the session reads each tab's outline, then
    the drawing's code and its screenshot - a PNG image block, the path Claude Code saved it at,
    then the answer, as session 6008c53f read the stage plan in reading-room on 2026-12-15. Not
    outlined, the session reads no outline and no drawing."""
    import base64
    import json

    def answer(block_id: str, body: dict, guidance: str = '', before: list | None = None) -> str:
        return json.dumps({'type': 'user', 'session_id': 'sess-1', 'message': {'content': [
            {'type': 'tool_result', 'tool_use_id': block_id, 'content': (before or []) + [{'type': 'text', 'text': json.dumps(body) + guidance}]}]}})

    def call(block_id: str, name: str, given: dict) -> str:
        return json.dumps({'type': 'assistant', 'session_id': 'sess-1', 'message': {'content': [
            {'type': 'tool_use', 'id': block_id, 'name': name, 'input': given}]}})

    texts = {'tab-a': '# One\n\nfirst tab\n'.encode(), 'tab-b': '# Two · second\n'.encode()}
    container = {'kind': 'project', 'id': uuid}
    keyed = signed_in == 'ANTHROPIC_API_KEY'
    servers = [{'name': 'claude.ai Wolfram', 'status': 'connected'}] if keyed else [{'name': 'claude.ai Claude Docs', 'status': 'connected'}]
    init = json.dumps({'type': 'system', 'subtype': 'init', 'session_id': 'sess-1', 'apiKeySource': signed_in, 'mcp_servers': servers})
    if keyed:
        return [init, call('t0', 'ToolSearch', {'query': 'Claude Docs'}), answer('t0', {}),
                json.dumps({'type': 'result', 'subtype': 'success', 'session_id': 'sess-1'})]
    lines = [init,
             call('t0', 'ToolSearch', {'query': 'select:...'}), answer('t0', {}),
             call('r0', 'mcp__claude_ai_Claude_Docs__read', {'ref': {'object': 'project', 'id': uuid}}),
             answer('r0', {'verdict': 'allow', 'value': {'name': 'A Doc', 'artifact': {'slug': uuid, 'syncToken': 'READ-SECRET-1'},
                                                          'tabs': {'tab-a': {'name': 'One', 'order': 'a0'}, 'tab-b': {'name': 'Two', 'order': 'a1'}}},
                           'files': [{'id': 'tab-a', 'name': 'One', 'content': {'id': 'body-a', 'kind': 'node', 'engine': 'prose'}},
                                     {'id': 'tab-b', 'name': 'Two', 'content': {'id': 'body-b', 'kind': 'node', 'engine': 'prose'}}]},
                    '\n\nThis doc takes suggestions.\n\nThe person can comment on this doc.')]
    if outlined:
        drawing = {'ref': {'object': 'node', 'id': 'w-1'}, 'container': container, 'engine': 'widget'}
        lines += [call('o0', 'mcp__claude_ai_Claude_Docs__read', {'ref': {'object': 'node', 'id': 'body-a'}, 'container': container,
                                                                  'engine': 'prose', 'payload': {'projection': 'outline'}}),
                  answer('o0', {'verdict': 'allow', 'rev': revisions[0], 'data': {'xml': "<doc node='body-a' outline='true'><paragraph id='.1' h='a1'>One</paragraph>"
                                                                                          "<embed id='.2' h='b2' caption='Stage plan' ref='node/w-1'/></doc>", 'complete': True}}),
                  call('o1', 'mcp__claude_ai_Claude_Docs__read', {'ref': {'object': 'node', 'id': 'body-b'}, 'container': container,
                                                                  'engine': 'prose', 'payload': {'projection': 'outline'}}),
                  answer('o1', {'verdict': 'allow', 'rev': revisions[1], 'data': {'xml': "<doc node='body-b' outline='true'><paragraph id='.1' h='c3'>Two</paragraph></doc>", 'complete': True}}),
                  call('w0', 'mcp__claude_ai_Claude_Docs__read', drawing),
                  answer('w0', {'verdict': 'allow', 'value': {'code': PLANTED_DRAWING, 'pub': 2, 'parent': {'object': 'file', 'id': 'tab-a'}}}),
                  call('w1', 'mcp__claude_ai_Claude_Docs__read', {**drawing, 'payload': {'kind': 'screenshot'}}),
                  answer('w1', {'verdict': 'allow', 'value': {'kind': 'screenshot', 'png': '<image content block 0>', 'mimeType': 'image/png',
                                                              'width': 4, 'height': 3, 'rendered': 'pub 2', 'errors': []}},
                         before=[{'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': base64.b64encode(PLANTED_PICTURE).decode()}},
                                 {'type': 'text', 'text': '[Image: source: /saved/by/the/session.png]'}])]
    for n, (tab, rev) in enumerate(zip(('tab-a', 'tab-b'), revisions)):
        text = texts[tab]
        lines += [call(f'e{n}', 'mcp__claude_ai_Claude_Docs__export', {'container': container, 'file': tab, 'format': 'markdown'}),
                  answer(f'e{n}', {'verdict': 'allow', 'rev': rev, 'data': {'name': tab, 'mime': 'text/markdown', 'format': 'markdown',
                                                                           'bytes': len(text), 'notes': DROPPED if tab == 'tab-a' else [],
                                                                           'bytes_b64': base64.b64encode(text).decode()}})]
    return lines + [json.dumps({'type': 'result', 'subtype': 'success', 'session_id': 'sess-1'})]


@check(tier='code', says=('browser.doc_capture_writes_each_tab', 'browser.doc_session_signs_in_to_claude_ai'),
       on=['src/main/cli/browser/claude', 'src/main/cli/browser/capture.json'])
def check_doc_capture(run) -> None:
    """A claude.ai Doc's capture starts a `claude -p` session allowed the Docs connector's read
    and export alone, and writes, from the session's own output stream, the Doc's version at
    <uuid>/rev-<a>.<b>/ - the revision each tab's export carries, in the tabs' order - as the
    listing's entry, the read answer, what each export said of its tab, and each tab's Markdown
    decoded, no field named for a token kept and no URL's query, where a credential such as the
    thumbnail's __frame_t travels; a capture whose every tab is at the revision of a held version
    writes nothing, and one where any tab moved writes a version of its own (issues/1276). Each
    drawing a tab embeds, which its Markdown export drops for a placeholder, is kept beside it as
    read: its code at widget/<id>.jsx, its picture at img/<id>.png, and its caption, type and files
    in exportMetadata.json, the version named by each drawing's publish as well, rev-<a>.<b>-pub-<p>; a
    tab whose export dropped more drawings than its outline names fails the capture. Held over the capture, in process,
    the session replaced by one that answers a planted stream.

    The session is started without ANTHROPIC_API_KEY, so that it signs in to claude.ai, whose
    login alone carries the Docs connector, in a room that sets the key and one that does not; a
    session that starts without the connector fails the capture saying so and how it signed in,
    never that it read no Doc. Held over the declared send and a planted stream signed in by the key."""
    import importlib
    import json
    import subprocess
    import tempfile
    from pathlib import Path
    try:
        doc = importlib.import_module('claude.doc')
    except ImportError:
        doc = None
    capture = getattr(doc, 'capture', None)
    if capture is None:
        run('browser: a Doc\'s capture writes its revision and each tab from the session\'s stream', False,
            'src/main/cli/browser/claude/doc.py captures no Doc', check='browser.doc_capture_writes_each_tab')
        return
    uuid = '9c6974d8-8e7e-4237-a602-3b5d955c6fd1'
    listed = {'id': uuid, 'title': 'A Doc', 'source': 'chat', 'type_title': 'Docs', 'updated_at': '2026-10-14T22:43:31Z', 'shareToken': 'LIST-SECRET-2',
              'open_url': 'https://claude.ai/artifact/DOC', 'thumbnail_url': 'https://thumbs.example/d/_thumb.img?__frame_t=FRAME-SECRET-3'}
    sent = []

    def session(uuid_asked):
        sent.append(uuid_asked)
        return subprocess.CompletedProcess(['claude', '-p'], 0, '\n'.join(planted_doc_stream(uuid)) + '\n', '')

    def edited_session(uuid_asked):
        return subprocess.CompletedProcess(['claude', '-p'], 0, '\n'.join(planted_doc_stream(uuid, revisions=(4, 5))) + '\n', '')

    def unoutlined_session(uuid_asked):
        return subprocess.CompletedProcess(['claude', '-p'], 0, '\n'.join(planted_doc_stream(uuid, outlined=False)) + '\n', '')

    def keyed_session(uuid_asked):
        return subprocess.CompletedProcess(['claude', '-p'], 0, '\n'.join(planted_doc_stream(uuid, 'ANTHROPIC_API_KEY')) + '\n', '')

    with tempfile.TemporaryDirectory() as scratch:
        root, store = Path(scratch) / 'stage', Path(scratch) / 'store'
        def attempt(where, start):
            try:
                return capture(uuid, listed, where, (store,), start)
            except Exception as e:   # a capture that raises is said, so the check fails legibly
                return str(e) or type(e).__name__
        first, again, edited = attempt(root, session), attempt(root, session), attempt(root, edited_session)
        unoutlined = attempt(Path(scratch) / 'unoutlined', unoutlined_session)
        keyed = attempt(Path(scratch) / 'keyed', keyed_session)
        unoutlined, keyed = (said_capture if isinstance(said_capture, str) else 'nothing raised' for said_capture in (unoutlined, keyed))
        written = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    version, moved = f'{uuid}/rev-3.5-pub-2', f'{uuid}/rev-4.5-pub-2'
    argv = getattr(doc, 'argv', None)
    asked = argv(uuid) if argv is not None else []
    allowed = asked[asked.index('--allowedTools') + 1] if '--allowedTools' in asked else None
    exported = json.loads(written.get(f'{version}/exportMetadata.json', b'{}'))
    leaked = sorted(name for name, body in written.items() if b'SECRET' in body)
    files = ('listingEntry.json', 'readResponse.json', 'exportMetadata.json', 'tab-a.md', 'tab-b.md', 'widget/w-1.jsx', 'img/w-1.png')
    embedded = {'widget': 'w-1', 'caption': 'Stage plan', 'engine': 'widget', 'pub': 2, 'type': 'text/jsx', 'draws': 'image/svg+xml',
                'code': 'widget/w-1.jsx', 'image': 'img/w-1.png', 'size': [4, 3]}
    dropped_said = 'the export of tab tab-a dropped 1 drawing(s) where its outline, as session sess-1 read it, names 0'
    kept_url = json.loads(written.get(f'{version}/listingEntry.json', b'{}')).get('thumbnail_url')
    named = [said_capture if isinstance(said_capture, str) else (getattr(said_capture, 'version', None), said_capture.written)
             for said_capture in (first, again, edited)]
    whole = (set(written) == {f'{folder}/{name}' for folder in (version, moved) for name in files}
             and written[f'{version}/tab-b.md'] == '# Two · second\n'.encode() and not leaked
             and kept_url == 'https://thumbs.example/d/_thumb.img'
             and written[f'{version}/widget/w-1.jsx'] == PLANTED_DRAWING.encode() and written[f'{version}/img/w-1.png'] == PLANTED_PICTURE
             and unoutlined == dropped_said
             and exported == {'session': 'sess-1', 'tabs': {'tab-a': {'name': 'tab-a', 'rev': 3, 'bytes': 17, 'notes': DROPPED, 'embeds': [embedded]},
                                                            'tab-b': {'name': 'tab-b', 'rev': 5, 'bytes': len('# Two · second\n'.encode()), 'notes': [], 'embeds': []}}}
             and getattr(first, 'session', None) == 'sess-1' and named == [('rev-3.5-pub-2', root / version), ('rev-3.5-pub-2', None), ('rev-4.5-pub-2', root / moved)]
             and sent == [uuid, uuid] and allowed == 'mcp__claude_ai_Claude_Docs__read,mcp__claude_ai_Claude_Docs__export')
    run('browser: a Doc\'s capture writes its revision and each tab from the session\'s stream', whole,
        None if whole else f'it wrote {sorted(written)}, a credential in {leaked}, the thumbnail kept as {kept_url!r}, exportMetadata.json {exported}; the captures named and wrote {named}; a session that read no outline failed it with {unoutlined!r}, where {dropped_said!r}; sessions started for {sent}; the session allowed {allowed}',
        check='browser.doc_capture_writes_each_tab')
    import tier
    declared = json.loads((tier.REPO / 'src' / 'main' / 'cli' / 'browser' / 'capture.json').read_text())
    runs = ((declared.get('sends') or {}).get('doc-export') or {}).get('runs')
    said = 'the session sess-1 started without the claude.ai Claude Docs connector - it signed in by ANTHROPIC_API_KEY'
    signed = runs == 'env -u ANTHROPIC_API_KEY claude -p' and keyed == said
    run('browser: a Doc\'s session signs in to claude.ai, and one that started without the Docs connector says so', signed,
        None if signed else f'the send doc-export runs {runs!r}, where \'env -u ANTHROPIC_API_KEY claude -p\'; a session signed in by the key failed the capture with {keyed!r}, where {said!r}',
        check='browser.doc_session_signs_in_to_claude_ai')


@check(tier='code', says=('browser.doc_standing_offers_capture',), on=['src/main/cli/browser/account.py', 'src/main/cli/browser/capture.json'])
def check_doc_standing(run) -> None:
    """Bare `corpus-yoga browser` says, beside each Doc of the listing, its standing against the
    versions held in the stage and the store - nothing, or the latest held, by its tabs'
    revisions, with the session that captured it: a record of a capture, never a claim that the
    Doc is as captured, since the listing's update does not follow a Doc's edits - and names
    under now: the capture of each Doc of which no version is held, by its artifact, writing the
    stage's folder; where no
    `claude` CLI is on PATH it offers none, and says the capture cannot run and why (issues/1276).
    Held over the reader alone, in process, over a planted listing and planted held revisions."""
    import importlib
    import json
    import tempfile
    from pathlib import Path
    import facts
    account = importlib.import_module('account')
    fresh, level = 'd4d4d4d4-0000-4000-8000-000000000000', 'f6f6f6f6-0000-4000-8000-000000000000'
    answer = {'artifacts': [
        {'id': fresh, 'title': 'Fresh Doc', 'source': 'chat', 'type_title': 'Docs', 'updated_at': '2026-12-01T00:00:00Z', 'open_url': 'https://claude.ai/artifact/FRESH'},
        {'id': level, 'title': 'Held Doc', 'source': 'chat', 'type_title': 'Docs', 'updated_at': '2026-12-02T00:00:00Z', 'open_url': 'https://claude.ai/artifact/LEVEL'},
    ]}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        record = root / 'listing.json'
        record.write_text(json.dumps({'fetched': '2026-12-14T120000Z', 'answer': answer}))
        stage, store = root / 'stage', root / 'store'
        for name, rev, captured_by in (('rev-9', 9, 'sess-7'), ('rev-12', 12, 'sess-9')):
            version = store / 'claude' / 'chat' / 'exported-doc' / level / name
            version.mkdir(parents=True)
            (version / 'listingEntry.json').write_text(json.dumps({**answer['artifacts'][1], 'updated_at': '2026-10-14T22:43:31Z'}))
            (version / 'exportMetadata.json').write_text(json.dumps({'session': captured_by, 'tabs': {'t1': {'name': 'One', 'rev': rev, 'bytes': 1, 'notes': []}}}))
        try:
            present = account.artifacts(record, held_in=(stage, store), agent='/opt/homebrew/bin/claude')
            absent = account.artifacts(record, held_in=(stage, store), agent=None)
        except TypeError as e:
            run('browser: each Doc is said with its standing, and its capture offered', False,
                f'src/main/cli/browser/account.py offers no Doc a capture ({e})', check='browser.doc_standing_offers_capture')
            return
        said, without = facts.plain(present), facts.plain(absent)
        acts, acts_without = json.dumps(facts.now_of(present)), json.dumps(facts.now_of(absent))
    docs = said.get('chat', {}).get('doc', {}) if isinstance(said, dict) else {}
    folder = lambda where, uuid: f'{where}/claude/chat/exported-doc/{uuid}/'   # noqa: E731
    standings = {uuid[:8]: (docs.get(uuid) or {}).get('standing') for uuid in (fresh, level)}
    expected = {fresh[:8]: {folder(stage, fresh): 'nothing', folder(store, fresh): 'nothing'},
                level[:8]: {folder(stage, level): 'nothing', folder(store, level): 'rev-12, captured by session sess-9'}}
    offered = {uuid[:8]: f'--artifact {uuid}' in acts for uuid in (fresh, level)}
    writes = f'"{folder(stage, fresh)}": 1' in acts
    skipped = ((without.get('chat', {}).get('doc', {}) if isinstance(without, dict) else {}).get(fresh) or {}).get('capture')
    whole = (standings == expected and offered == {fresh[:8]: True, level[:8]: False} and writes
             and '--artifact' not in acts_without and skipped == 'cannot run - no claude CLI is on PATH; the README\'s prerequisites name it')
    run('browser: each Doc is said with its standing, and its capture offered', whole,
        None if whole else f'the standings read {standings}, where {expected}; the captures offered {offered}, the stage folder named {writes}; '
                           f'without a claude CLI the Doc says {skipped!r}, and now: offers {"a capture" if "--artifact" in acts_without else "none"}',
        check='browser.doc_standing_offers_capture')


DOC_UUID = 'd0d0d0d0-0000-4000-8000-000000000000'


def _plant_doc_version(version: Path, tabs: dict) -> None:
    """A captured Doc version as src/main/cli/browser/claude/doc.py writes it: the read answer, the
    export record, each tab's Markdown, and the drawing files named, where the tab keeps them."""
    import json
    version.mkdir(parents=True)
    (version / 'readResponse.json').write_text(json.dumps({'name': 'A Doc', 'artifact': {'slug': DOC_UUID, 'bound': {'by': 'publish'}},
                                                   'tabs': {tab: {'name': f'Tab {tab}', 'order': f'a{n}'} for n, tab in enumerate(tabs)}}))
    exported = {}
    for tab, (notes, kept) in tabs.items():
        (version / f'{tab}.md').write_text('# a tab\n')
        embeds = []
        for widget, files in kept.items():
            embeds.append({'widget': widget, 'caption': 'a drawing', 'engine': 'widget', 'pub': 2, 'type': 'text/jsx', 'draws': 'image/svg+xml',
                           'code': f'widget/{widget}.jsx', 'image': f'img/{widget}.png', 'size': [10, 10]})
            for folder, suffix in (('widget', '.jsx'), ('img', '.png')):
                if folder in files:
                    (version / folder).mkdir(exist_ok=True)
                    (version / folder / f'{widget}{suffix}').write_text('x')
        exported[tab] = {'name': f'Tab {tab}.md', 'rev': 3, 'bytes': 8, 'notes': notes, 'embeds': embeds}
    (version / 'exportMetadata.json').write_text(json.dumps({'session': 'a0a0a0a0-0000-4000-8000-000000000000', 'tabs': exported}))


@check(tier='code', says=('doc.each_version_is_one_unit', 'doc.promote_reaches_each_version'),
       on=['src/main/browser/pipeline.json', 'src/main/corpus.py', 'src/main/cli/browser/promote.json'])
def check_doc_version_unit(run) -> None:
    """Each captured version of a claude.ai Doc, data/input/claude/chat/exported-doc/<uuid>/<version>/, is one unit
    of a store of claude's in the browser pipeline - the pipeline of what corpus-yoga browser promote
    deposits - held whole and judged by the two families the store names, the read answer's and the
    export's (issues/1277); and corpus-yoga browser promote declares the store it writes it into,
    beside the versions held before it. Held over a planted version."""
    import json
    import tempfile
    import corpus
    store = next((s for s in corpus.stores() if s.input == Path('claude', 'chat', 'exported-doc') and s.pipeline == 'browser'), None)
    selected = None
    if store is not None:
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            _plant_doc_version(root / store.input / DOC_UUID / 'rev-3-pub-2', {'aaaaaaaa-0001': ([], {})})
            selected = [(u.address.relative_to(store.input).as_posix(), u.kind, u.measure, u.families) for u in corpus.select(root, store)]
    expected = [(f'{DOC_UUID}/rev-3-pub-2', 'version', 'whole', ('claude/readResponse', 'claude/exportMetadata'))]
    run('doc: each captured version of a Doc is one unit, held whole and judged by its two families', selected == expected,
        None if selected == expected else ('the browser pipeline declares no store of claude\'s at data/input/claude/chat/exported-doc' if store is None
                                           else f'the store selects {selected}, where {expected}'), check='doc.each_version_is_one_unit')
    declared = json.loads((SRC / 'main' / 'cli' / 'browser' / 'promote.json').read_text())
    reached = 'data/input/claude/chat/exported-doc' in declared.get('w', []) and 'stage/data/input/claude/chat/exported-doc' in declared.get('r', [])
    run('doc: corpus-yoga browser promote reads each staged Doc version and writes it into the store', reached,
        None if reached else f'src/main/cli/browser/promote.json reads {declared.get("r")} and writes {declared.get("w")}, '
                             'neither naming claude/chat/exported-doc', check='doc.promote_reaches_each_version')


@check(tier='code', says=('doc.read_answer_judged', 'doc.export_metadata_judged'),
       on=['src/main/browser/claude', 'rsc/schema/browser/claude'])
def check_doc_files_judged(run) -> None:
    """Each of a Doc version's two judged files is judged by the family of its name, as captured
    (issues/1277): readResponse.json by readResponse - the Doc's name, its artifact's slug and its
    tabs required, every other field admitted - and exportMetadata.json by exportMetadata, where a
    construct kept as text is admitted, a dropped construct only where it is a widget, refused by
    name otherwise, and a kind of note other than these two fails. Held over planted versions,
    through the validator the pipeline runs."""
    import json
    import tempfile
    import latest
    from validate import fault
    families = ('readResponse', 'exportMetadata')
    schema = {family: latest.latest_file(REPO_ROOT / 'rsc' / 'schema' / 'browser' / 'claude' / family) for family in families}
    absent = [f'rsc/schema/browser/claude/{family} holds no version' for family, path in schema.items() if path is None]
    if absent:
        run('doc: readResponse.json is judged by the readResponse family', False, '; '.join(absent), check='doc.read_answer_judged')
        run('doc: exportMetadata.json is judged by the exportMetadata family', False, '; '.join(absent), check='doc.export_metadata_judged')
        return
    widget = 'd21a4df7-1167'
    chips = [{'code': 'kept_as_text', 'what': 'date chip', 'construct': 'date', 'count': 1}]
    dropped = lambda construct: {'code': 'dropped', 'what': 'embedded content (replaced by a text placeholder)', 'construct': construct, 'count': 1}   # noqa: E731
    cases = {
        'kept': ({'aaaaaaaa-0001': (chips + [dropped('widget')], {widget: ('widget', 'img')}), 'aaaaaaaa-0002': ([], {})}, None),
        'a table dropped': ({'aaaaaaaa-0001': ([dropped('table')], {})}, 'table'),
        'a note of another kind': ({'aaaaaaaa-0001': ([{**chips[0], 'code': 'summarized'}], {})}, 'summarized'),
    }
    judged: dict[str, str | None] = {}
    read: dict[str, str | None] = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        for name, (tabs, _) in cases.items():
            version = root / name / DOC_UUID / 'rev-3'
            _plant_doc_version(version, tabs)
            found = fault(str(version / 'exportMetadata.json'), str(schema['exportMetadata']))
            judged[name] = None if found is None else f'{found["where"]}: {found["message"]}'
        answer = json.loads((root / 'kept' / DOC_UUID / 'rev-3' / 'readResponse.json').read_text())
        for name, body in (('whole', answer), ('more fields', {**answer, 'display': {'tabsLocation': 'left'}}),
                           ('no tabs', {k: v for k, v in answer.items() if k != 'tabs'}),
                           ('a tab of another shape', {**answer, 'tabs': {'tab-one': {'name': 'One', 'order': 'a0'}}})):
            (root / 'readResponse.json').write_text(json.dumps(body))
            found = fault(str(root / 'readResponse.json'), str(schema['readResponse']))
            read[name] = None if found is None else found['message']
    read_right = read['whole'] is None and read['more fields'] is None and read['no tabs'] is not None and read['a tab of another shape'] is not None
    run('doc: readResponse.json is judged by the readResponse family', read_right,
        None if read_right else f'the family judged {read}, where the whole answer and one with more fields pass, and one without tabs or with a tab id of another shape fails',
        check='doc.read_answer_judged')
    wrong = {name: said for name, said in judged.items()
             if (cases[name][1] is None) != (said is None) or (cases[name][1] is not None and cases[name][1] not in (said or ''))}
    run('doc: exportMetadata.json is judged by the exportMetadata family - a dropped construct other than a widget, or a note of another kind, refused by name', not wrong,
        None if not wrong else '; '.join(f'{name}: judged {said!r}, where {"valid" if cases[name][1] is None else "refused naming " + repr(cases[name][1])}'
                                         for name, said in wrong.items()), check='doc.export_metadata_judged')


def _place_artifact():
    """The collate's placing step as a module - src/main/browser/claude/place_artifact.py"""
    import importlib.util
    spec = importlib.util.spec_from_file_location('place_artifact', SRC / 'main' / 'browser' / 'claude' / 'place_artifact.py')
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@check(tier='code', says=('doc.placed_in_its_minting_chat', 'doc.unminted_placed_nowhere', 'doc.placing_again_changes_nothing'),
       on=['src/main/browser/claude/place_artifact.py', 'src/main/browser/run.sh', 'src/main/cli/library/library.py'])
def check_doc_placed(run) -> None:
    """The browser pipeline's collate copies each held Doc version into the folder of the
    chat that minted it, making the folder where none stands, each tab under its name and each
    drawing's files beside it, the version's records left in the store; a Doc no held chat mints
    is placed nowhere, and said; and a second collate changes nothing (issues/1283). Held over a
    planted store, a planted minting chat and an empty library, through the step the collate runs."""
    import json
    import os
    import tempfile
    chat, stray = 'c0c0c0c0-0000-4000-8000-000000000000', 'e0e0e0e0-0000-4000-8000-000000000000'
    widget = 'd21a4df7-1167'
    batch = json.dumps({'verdict': 'allow', 'created': {'verdict': 'allow', 'minted': DOC_UUID, 'bound': True}}) + '\n\nThe doc\'s viewer is open.'
    conversation = {'uuid': chat, 'name': 'a chat', 'chat_messages': [{'content': [
        {'type': 'tool_result', 'name': 'mcp__Claude_Docs__batch', 'content': [{'type': 'text', 'text': batch}]}]}]}
    plan = subprocess.run([str(SRC / 'main' / 'browser' / 'run.sh'), '--plan', '--collate'], capture_output=True, text=True,
                          env={**os.environ, 'CORPUS_YOGA_ROOT': str(REPO_ROOT)}).stdout
    stepped = 'place_doc --unit version --input' in plan
    found: dict = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        store, captures, library = root / 'store', root / 'captures', root / 'library'
        _plant_doc_version(store / DOC_UUID / 'rev-3', {'aaaaaaaa-0001': ([], {widget: ('widget', 'img')}), 'aaaaaaaa-0002': ([], {})})
        _plant_doc_version(store / stray / 'rev-1', {'aaaaaaaa-0001': ([], {})})
        (captures / chat).mkdir(parents=True)
        (captures / chat / f'{chat}.json').write_text(json.dumps(conversation))
        try:
            place_artifact = _place_artifact()
            kind = place_artifact.KINDS['version']
            minting = place_artifact.minters(captures, root / 'exports')
            first = place_artifact.place(store, kind, minting, {chat: '007-a_chat'}, library)
            held = sorted(p.relative_to(library).as_posix() for p in library.rglob('*') if p.is_file())
            stamps = {p: p.stat().st_mtime_ns for p in library.rglob('*') if p.is_file()}
            second = place_artifact.place(store, kind, minting, {chat: '007-a_chat'}, library)
            found = {'held': held, 'unplaced': first.unplaced, 'again': second.placed,
                     'untouched': stamps == {p: p.stat().st_mtime_ns for p in library.rglob('*') if p.is_file()}}
        except Exception as error:   # noqa: BLE001 - the failure IS the finding
            found = {'raised': f'{type(error).__name__}: {error}'}
    folder = f'007-a_chat-{chat[:8]}/{DOC_UUID}/rev-3'
    want = sorted([f'{folder}/Tab aaaaaaaa-0001.md', f'{folder}/Tab aaaaaaaa-0002.md', f'{folder}/widget/{widget}.jsx', f'{folder}/img/{widget}.png'])
    placed = stepped and found.get('held') == want
    run("doc: the collate copies each held Doc version into the folder of the chat that minted it, each tab under its name", placed,
        None if placed else ('the browser collate runs no place_doc step' if not stepped else f'found {found}, where the library holds {want}'),
        check='doc.placed_in_its_minting_chat')
    unplaced = found.get('unplaced') or {}
    said = list(unplaced) == [f'{stray} / rev-1'] and 'placed nowhere' in next(iter(unplaced.values()), '')
    run('doc: a Doc no held chat mints is placed nowhere, and said', said,
        None if said else f'found {found}, where {stray} / rev-1 is said placed nowhere', check='doc.unminted_placed_nowhere')
    again = found.get('untouched') is True and all('already' in each for each in (found.get('again') or {'': ''}).values())
    run('doc: a second collate over the same store changes nothing', again,
        None if again else f'found {found}, where the second placing writes no file', check='doc.placing_again_changes_nothing')


@check(tier='code', says=('placed.under_data_output_claude', 'placed.removes_what_no_version_gives'),
       on=['src/main/browser/claude/place_artifact.py', 'src/main/cli/pipeline/collate.json', 'src/main/folder.py'])
def check_placed_under_data_output_claude(run) -> None:
    """The collate places each held Doc version under data/output/claude/chat/exported-doc and each
    held page version under data/output/claude/code/published-page, and declares it writes nothing
    under data/output/artifacts; placing again writes only the files whose bytes differ and removes
    each file no held version gives, with the folders it leaves empty (issues/1323). Over a planted
    store, a planted minting chat, and a stale version standing in the placed folder."""
    import json
    import tempfile
    chat = 'c0c0c0c0-0000-4000-8000-000000000000'
    batch = json.dumps({'verdict': 'allow', 'created': {'verdict': 'allow', 'minted': DOC_UUID, 'bound': True}})
    conversation = {'uuid': chat, 'name': 'a chat', 'chat_messages': [{'content': [
        {'type': 'tool_result', 'name': 'mcp__Claude_Docs__batch', 'content': [{'type': 'text', 'text': batch}]}]}]}
    place_artifact = _place_artifact()
    data = place_artifact.tier.DATA
    roots = {unit: place_artifact.library_of(unit).relative_to(data).as_posix() for unit in ('version', 'live')}
    written = json.loads((SRC / 'main' / 'cli' / 'pipeline' / 'collate.json').read_text())['w']
    found: dict = {'roots': roots, 'artifacts written': sorted(w for w in written if w.startswith('data/output/artifacts'))}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        store, captures, library = root / 'store', root / 'captures', root / 'library'
        _plant_doc_version(store / DOC_UUID / 'rev-3', {'aaaaaaaa-0001': ([], {})})
        (captures / chat).mkdir(parents=True)
        (captures / chat / f'{chat}.json').write_text(json.dumps(conversation))
        kind = place_artifact.KINDS['version']
        minting = place_artifact.minters(captures, root / 'exports')
        place_artifact.place(store, kind, minting, {chat: '007-a_chat'}, library)
        kept = {p: p.stat().st_mtime_ns for p in library.rglob('*') if p.is_file()}
        stale = library / f'007-a_chat-{chat[:8]}' / 'e0e0e0e0-0000-4000-8000-000000000000' / 'rev-1' / 'Tab.md'
        stale.parent.mkdir(parents=True)
        stale.write_text('a version the store no longer holds\n')
        place_artifact.place(store, kind, minting, {chat: '007-a_chat'}, library)
        found['stale removed'] = not stale.exists() and not stale.parent.parent.exists()
        found['kept untouched'] = bool(kept) and kept == {p: p.stat().st_mtime_ns for p in library.rglob('*') if p.is_file()}
    want = {'version': 'output/claude/chat/exported-doc', 'live': 'output/claude/code/published-page'}
    under = found['roots'] == want and found['artifacts written'] == []
    run('placed: the collate places each Doc version and page version under data/output/claude, and writes nothing under data/output/artifacts', under,
        None if under else f"found {found['roots']} and writes {found['artifacts written']}, where the roots are {want} and nothing under data/output/artifacts is written",
        check='placed.under_data_output_claude')
    removes = found['stale removed'] is True and found['kept untouched'] is True
    run('placed: placing again removes each file no held version gives, with its emptied folders, and rewrites no unchanged file', removes,
        None if removes else f'found {found}', check='placed.removes_what_no_version_gives')



@check(tier='code', says=('placed.each_file_store_copied', 'placed.status_offers_collate_then_nothing'),
       on=['src/main/browser/claude/place_artifact.py', 'src/main/browser/run.sh', 'src/main/cli/library/library.py',
           'src/main/cli/browser/account.py', 'src/main/cli/pipeline/collate.json'])
def check_file_store_copied(run) -> None:
    """The collate copies each file of each file store the browser pipeline declares, held at
    <store>/<conversation uuid>/<path>, to data/output under the store's address, at
    <conversation folder>/<path>, and removes a copy no held file gives; the library status offers
    the collate over each folder a copy is owed in, then nothing (issues/1348). Over planted stores
    for two conversations - one the markdown names, one it does not - and a stale copy."""
    import json
    import os
    import tempfile
    import library
    place_artifact = _place_artifact()
    named, unnamed = 'c1c1c1c1-0000-4000-8000-000000000000', 'c2c2c2c2-0000-4000-8000-000000000000'
    dressing = {named: '007-a_chat'}
    declared = json.loads((SRC / 'main' / 'browser' / 'pipeline.json').read_text())['provider']['claude']
    stores = {row['unit']: Path(row['input']).relative_to('data/input') for row in declared if row.get('input_glob') == '*/*'}
    plan = subprocess.run([str(SRC / 'main' / 'browser' / 'run.sh'), '--plan', '--collate'], capture_output=True, text=True,
                          env={**os.environ, 'CORPUS_YOGA_ROOT': str(REPO_ROOT)}).stdout
    written = json.loads((SRC / 'main' / 'cli' / 'pipeline' / 'collate.json').read_text())['w']
    found: dict = {'unstepped': [unit for unit in stores if f'place_{unit.replace("-", "_")} --unit {unit} --input' not in plan],
                   'undeclared': [unit for unit, address in stores.items() if f'data/output/{address.as_posix()}' not in written]}
    with tempfile.TemporaryDirectory() as scratch:
        captured, output = Path(scratch) / 'input', Path(scratch) / 'output' / 'claude'
        presented, uploaded = stores['presentation'], stores['upload']
        (captured / presented / named / 'deep').mkdir(parents=True)
        (captured / presented / named / 'a-v1.txt').write_text('a\n')
        (captured / presented / named / 'deep' / 'b-v2.txt').write_text('b\n')
        (captured / uploaded / unnamed).mkdir(parents=True)
        (captured / uploaded / unnamed / 'c.png').write_bytes(b'c')
        stale = output.parent / presented / f'007-a_chat-{named[:8]}' / 'gone-v1.txt'
        stale.parent.mkdir(parents=True)
        stale.write_text('a copy no held file gives\n')
        try:
            found['before'] = library.copies_owed(dressing, captured, output)
            for address in stores.values():
                place_artifact.place_files(captured / address, dressing, output.parent / address)
            found['copied'] = sorted(path.relative_to(output.parent).as_posix() for path in output.parent.rglob('*') if path.is_file())
            found['after'] = library.copies_owed(dressing, captured, output)
        except Exception as error:   # noqa: BLE001 - the failure IS the finding
            found['raised'] = f'{type(error).__name__}: {error}'
    folder = f'{presented.as_posix()}/007-a_chat-{named[:8]}'
    want = sorted([f'{folder}/a-v1.txt', f'{folder}/deep/b-v2.txt', f'{uploaded.as_posix()}/-{unnamed[:8]}/c.png'])
    copied = found.get('copied') == want and not found['unstepped'] and not found['undeclared']
    run('placed: the collate copies each file of each declared file store into its conversation\'s folder under the store\'s address, and removes a copy no held file gives', copied,
        None if copied else f'found {found}, where the copies are {want}, each file store has its step and each its declared output', check='placed.each_file_store_copied')
    before = found.get('before') or {}
    offered = (sorted(sum(said.values()) for said in before.values()) == [1, 3] and found.get('after') == {}
               and any('no held file gives it' in said for said in before.values()))
    run('placed: the library status offers the collate over each folder a copy is owed in, then nothing', offered,
        None if offered else f"found {found}, where two folders are owed - 2 not standing and 1 no held file gives beside them, 1 not standing - and none after", check='placed.status_offers_collate_then_nothing')



@check(tier='code', says=('output.no_command_reads_or_writes_artifacts', 'site.files_listed_from_each_chat_folder'),
       on=['src/main/cli', 'src/main/export/files_from_output.py', 'src/main/export/present.sh', 'src/main/present_corpus.py'])
def check_no_command_touches_artifacts(run) -> None:
    """No command declares that it reads, writes or consumes data/output/artifacts, nor the stage's
    copy of it; and the site's file list for each chat is one line per name its files under
    data/output/claude/chat share - each folder beneath it alike, modulo revision and extension -
    with the extensions and how many files, joined to the chat's ordinal by the uuid8 its folder
    ends in (issues/1315). Over every command's declaration, and over a planted
    data/output/claude/chat holding one name as a revision, a rerun's why and a refusal, a dotted
    name in a nested folder, an upload, and a folder for a chat the table does not hold."""
    import json
    import sys
    import tempfile
    retired = ('data/output/artifacts', 'stage/data/output/artifacts')
    naming: dict[str, list[str]] = {}
    for declaration in sorted((SRC / 'main' / 'cli').glob('*/*.json')):
        said = json.loads(declaration.read_text())
        if not isinstance(said, dict):
            continue
        hits = [path for key in ('r', 'w', 'consumes') for path in said.get(key) or [] if isinstance(path, str) and path.startswith(retired)]
        if hits:
            naming[declaration.relative_to(REPO_ROOT).as_posix()] = hits
    run('output: no command declares that it reads, writes or consumes data/output/artifacts', not naming,
        None if not naming else f'declared: {naming}', check='output.no_command_reads_or_writes_artifacts')
    script = SRC / 'main' / 'export' / 'files_from_output.py'
    chat, stray = 'c5c5c5c5-0000-4000-8000-000000000000', 'e5e5e5e5-0000-4000-8000-000000000000'
    planted = (('rebuilt', ('a-v1.pdf',)), ('rebuilt', ('a-v2.tex.error.txt',)), ('download-refusal', ('a-v2.tex.txt',)),
               ('presented-file', ('deep', 'c.d-v2.py')), ('uploaded-file', ('notes.txt',)))
    found: dict = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        output = root / 'chat'
        for kind, parts in planted:
            (output / kind / f'007-a_chat-{chat[:8]}').joinpath(*parts).parent.mkdir(parents=True, exist_ok=True)
            (output / kind / f'007-a_chat-{chat[:8]}').joinpath(*parts).write_text(parts[-1])
        (output / 'rebuilt' / f'-{stray[:8]}').mkdir(parents=True)
        (output / 'rebuilt' / f'-{stray[:8]}' / 'z.txt').write_text('z')
        table = root / 'data-chats.json'
        table.write_text(json.dumps({'columns': ['chat', 'uuid'], 'rows': [[7, chat]]}))
        listed = subprocess.run([sys.executable, str(script), str(output), str(table)], capture_output=True, text=True) if script.is_file() else None
        found = {'listed': json.loads(listed.stdout) if listed is not None and listed.returncode == 0 else None,
                 'said': listed.stderr.strip() if listed is not None else f'{script.relative_to(REPO_ROOT)} stands nowhere'}
    want = {'columns': ['chat', 'file'], 'rows': [[7, 'a (.pdf .tex) x3'], [7, 'c.d (.py) x1'], [7, 'notes (.txt) x1']]}
    listed_whole = found['listed'] == want and stray[:8] in found['said']
    run("site: the file list for each chat is one line per name its files under data/output/claude/chat share, modulo revision and extension", listed_whole,
        None if listed_whole else f'found {found}, where {want} and the stray folder said omitted', check='site.files_listed_from_each_chat_folder')


PAGE_UUID, PAGE_LIVE = 'cd7245ba-0000-4000-8000-000000000000', '1788715024-77cd'


def _plant_page_version(version: Path, **fields) -> None:
    """A captured page version as src/main/cli/browser/claude/page.py writes it: the open request's
    answer, its tokens removed, and the one file it lists."""
    import json
    version.mkdir(parents=True)
    answer = {'ver': PAGE_LIVE, 'live': PAGE_LIVE, 'history': [PAGE_LIVE, '1788358289-7a10'], 'files': [{'path': 'index.html', 'contentType': 'text/html'}],
              'title': 'Reason, not the knead', 'created_at': '2026-09-02T14:11:29Z', 'updated_at': '2026-09-06T17:17:04Z',
              'kind': 'authed', 'liveEntry': 'publish', 'serverNow': 1797000000, 'flags': {'tabs': True}, **fields}
    (version / 'openResponse.json').write_text(json.dumps({k: v for k, v in answer.items() if v is not None}))
    (version / 'index.html').write_text('<title>Reason, not the knead</title>')


@check(tier='code', says=('page.each_version_is_one_unit', 'page.promote_reaches_each_version'),
       on=['src/main/browser/pipeline.json', 'src/main/corpus.py', 'src/main/cli/browser/promote.json'])
def check_page_version_unit(run) -> None:
    """Each captured version of a page Claude Code published, data/input/claude/code/published-page/<uuid>/<live>/,
    is one unit of a store of claude's in the browser pipeline, held whole and judged by the openResponse
    family (issues/1265); and corpus-yoga browser promote declares the store it writes it into, beside
    the versions held before it. Held over a planted version."""
    import json
    import tempfile
    import corpus
    store = next((s for s in corpus.stores() if s.input == Path('claude', 'code', 'published-page') and s.pipeline == 'browser'), None)
    selected = None
    if store is not None:
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            _plant_page_version(root / store.input / PAGE_UUID / PAGE_LIVE)
            selected = [(u.address.relative_to(store.input).as_posix(), u.kind, u.measure, u.families) for u in corpus.select(root, store)]
    expected = [(f'{PAGE_UUID}/{PAGE_LIVE}', 'live', 'whole', ('claude/openResponse',))]
    run('page: each captured version of a page is one unit, held whole and judged by openResponse', selected == expected,
        None if selected == expected else ('the browser pipeline declares no store of claude\'s at data/input/claude/code/published-page' if store is None
                                           else f'the store selects {selected}, where {expected}'), check='page.each_version_is_one_unit')
    declared = json.loads((SRC / 'main' / 'cli' / 'browser' / 'promote.json').read_text())
    reached = 'data/input/claude/code/published-page' in declared.get('w', []) and 'stage/data/input/claude/code/published-page' in declared.get('r', [])
    run('page: corpus-yoga browser promote reads each staged page version and writes it into the store', reached,
        None if reached else f'src/main/cli/browser/promote.json reads {declared.get("r")} and writes {declared.get("w")}, '
                             'neither naming claude/code/published-page', check='page.promote_reaches_each_version')


@check(tier='code', says=('page.open_response_judged',), on=['src/main/browser/claude', 'rsc/schema/browser/claude'])
def check_page_open_response_judged(run) -> None:
    """A page version's openResponse.json is judged by the openResponse family (issues/1265): the
    fields the capture relies on required, a field named for a token refused by name at any depth,
    and every other field admitted. Held over planted versions, through the validator the pipeline runs."""
    import tempfile
    import latest
    from validate import fault
    schema = latest.latest_file(REPO_ROOT / 'rsc' / 'schema' / 'browser' / 'claude' / 'openResponse')
    if schema is None:
        run('page: openResponse.json is judged by the openResponse family - a token-named field refused by name at any depth',
            False, 'rsc/schema/browser/claude/openResponse holds no version', check='page.open_response_judged')
        return
    cases = {'whole': ({}, None), 'more fields': ({'display': {'width': 3}}, None), 'no live': ({'live': None}, 'live'),
             'a token': ({'assetToken': 'x'}, 'assetToken'), 'a nested token': ({'flags': {'perm': [{'shareToken': 'y'}]}}, 'shareToken')}
    judged: dict[str, str | None] = {}
    with tempfile.TemporaryDirectory() as scratch:
        for name, (fields, _) in cases.items():
            version = Path(scratch) / name / PAGE_UUID / PAGE_LIVE
            _plant_page_version(version, **fields)
            found = fault(str(version / 'openResponse.json'), str(schema))
            judged[name] = None if found is None else f'{found["where"]}: {found["message"]}'
    wrong = {name: said for name, said in judged.items()
             if (cases[name][1] is None) != (said is None) or (cases[name][1] is not None and cases[name][1] not in (said or ''))}
    run('page: openResponse.json is judged by the openResponse family - a token-named field refused by name at any depth', not wrong,
        None if not wrong else '; '.join(f'{name}: judged {said!r}, where {"valid" if cases[name][1] is None else "refused naming " + repr(cases[name][1])}'
                                         for name, said in wrong.items()), check='page.open_response_judged')


@check(tier='code', says=('library.folder_named_as_its_channel_file',), on=['src/main/cli/library/library.py', 'src/main/markdown_projection.py'])
def check_library_folder_named_as_file(run) -> None:
    """A conversation's library folder is dressed with the name of its markdown file in its own
    channel - a chat's 001-a_chat, a Claude Code session's 01-a_session - never with its place
    among every channel, so that a session's folder reads as its file does and no chat captured
    renumbers it (issues/1265). Held over a planted corpus of one chat and one session."""
    import tempfile
    import library
    chat, session = 'a0a0a0a0-0000-4000-8000-000000000000', 'b0b0b0b0-0000-4000-8000-000000000000'
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        for channel, name, uuid in (('chat', '001-a_chat', chat), ('code', '01-a_session', session)):
            folder = root / 'claude' / channel / 'conversations'
            folder.mkdir(parents=True)
            (folder / f'{name}.md').write_text(f'---\nuuid: {uuid}\n---\n\n# {name}\n')
        dressed = library.dressing(root)
    want = {chat: '001-a_chat', session: '01-a_session'}
    run("library: a conversation's folder is dressed with its markdown file's name in its own channel", dressed == want,
        None if dressed == want else f'dressed {dressed}, where {want}', check='library.folder_named_as_its_channel_file')


@check(tier='code', says=('browser.capture_overwrites_no_file',), on=['src/main/cli/browser/claude/api.py'])
def check_capture_overwrites_no_file(run) -> None:
    """A file the browser capture fetches into the stage never replaces one standing at its
    name: the deposit leaves the held file as it was and the download where it arrived, and
    says so in a note (issues/1270). Held over the deposit alone, in process, the fetch replaced by
    one that hands back a planted download."""
    import contextlib
    import importlib
    import io
    import tempfile
    from pathlib import Path
    api = importlib.import_module('claude.api')
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        library, downloads = root / 'library', root / 'downloads'
        library.mkdir()
        downloads.mkdir()
        (library / 'a-v1.pdf').write_text('held')
        (downloads / 'a-v1.pdf').write_text('fetched')
        fetch = api.safari_fetch_asset
        setattr(api, 'safari_fetch_asset', lambda url, name: downloads / name)
        notes: list[str] = []
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                deposited = api.deposit('/api/organizations/ORG/files/u1/contents', 'a-v1.pdf', library, root / 'download-refusal', notes)
        finally:
            setattr(api, 'safari_fetch_asset', fetch)
        kept = (library / 'a-v1.pdf').read_text()
        left = (downloads / 'a-v1.pdf').is_file()
    whole = deposited is False and kept == 'held' and left and len(notes) == 1
    run('browser: a file the capture fetches never replaces one standing at its name in the stage', whole,
        None if whole else f'the deposit returned {deposited!r}, left the held file reading {kept!r}, the download standing: {left}, with notes {notes!r}',
        check='browser.capture_overwrites_no_file')


@check(tier='code', says=('browser.capture_stages_files', 'validate.unrestricted_family_admits_any_file'),
       on=['src/main/cli/browser/claude/api.py', 'src/main/cli/library/library.py', 'src/main/validate.py', 'rsc/schema/browser/claude'])
def check_capture_stages_files(run) -> None:
    """A chat's files reach the store through the stage, as its record does, each in the store of
    its species (issues/1300): the capture deposits each upload the record names that neither the
    stores nor the stage holds into stage/data/input/claude/chat/uploaded-file/<uuid>, each revision
    Claude presented into presented-file, and claude.ai's answer to a refused one into
    download-refusal; and each family a species store declares restricts
    nothing, so the validator admits any file against it, JSON or not, unread. Held over the
    capture's file step in process, the fetch replaced by one that hands back a planted download or
    a refusal, and over a PNG's bytes against each family's latest version."""
    import contextlib
    import importlib
    import io
    import json
    import tempfile
    api = importlib.import_module('claude.api')
    library = importlib.import_module('library')
    safari = importlib.import_module('safari')
    tier = importlib.import_module('tier')
    validate = importlib.import_module('validate')
    chat = 'c5cccccc-0000-4000-8000-000000000005'
    names = ('new.png', 'held.png', 'staged.png')
    presented = lambda at, path, uuid: {'created_at': at, 'content': [{'type': 'tool_result', 'name': 'present_files', 'content': [   # noqa: E731
        {'type': 'local_resource', 'file_path': path, 'uuid': uuid}]}]}
    record = {'uuid': chat, 'name': 'fifth', 'chat_messages': [
        {'sender': 'human', 'files': [{'file_name': name, 'file_uuid': f'uuid-{name}', 'preview_url': f'/preview/{name}'} for name in names]},
        presented('t1', '/mnt/user-data/outputs/a.pdf', 'u1'), presented('t2', '/mnt/user-data/outputs/b.svg', 'u2')]}
    asked: list[str] = []
    found: dict = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        records, downloads, held, stage = (root / name for name in ('records', 'downloads', 'input', 'stage'))
        for folder in (records, downloads):
            folder.mkdir(parents=True)
        (records / f'{chat}.json').write_text(json.dumps(record))
        for at, name in ((held, 'held.png'), (stage, 'staged.png')):
            (root / at / 'claude' / 'chat' / 'uploaded-file' / chat).mkdir(parents=True)
            (root / at / 'claude' / 'chat' / 'uploaded-file' / chat / name).write_text(name)

        def fetched(url: str, name: str):
            asked.append(name)
            if name == 'b-v1.svg':
                return safari.Refused(404, 'Missing files')
            (downloads / name).write_text(f'fetched {name}')
            return downloads / name
        kept = {name: getattr(library, name, None) for name in ('INPUT',)}
        stage_input, fetch, organization = tier.STAGE_INPUT, api.safari_fetch_asset, library.organization
        setattr(api, 'safari_fetch_asset', fetched)
        setattr(library, 'organization', lambda: 'ORG')
        setattr(tier, 'STAGE_INPUT', stage)
        setattr(library, 'INPUT', held)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                found['counted'] = api.complete_files(chat, records)[:2]
        except Exception as error:   # noqa: BLE001 - the failure IS the finding
            found['raised'] = f'{type(error).__name__}: {error}'
        finally:
            setattr(api, 'safari_fetch_asset', fetch)
            setattr(library, 'organization', organization)
            setattr(tier, 'STAGE_INPUT', stage_input)
            for name, value in kept.items():
                setattr(library, name, value)
        found['asked'] = sorted(asked)
        found['staged'] = sorted(p.relative_to(stage).as_posix() for p in stage.rglob('*') if p.is_file())
    side = 'claude/chat'
    want = {'counted': (2, 1), 'asked': ['a-v1.pdf', 'b-v1.svg', 'new.png'],
            'staged': [f'{side}/download-refusal/{chat}/b-v1.svg.txt', f'{side}/presented-file/{chat}/a-v1.pdf',
                       f'{side}/uploaded-file/{chat}/new.png', f'{side}/uploaded-file/{chat}/staged.png']}
    run('browser: a capture deposits each file neither the stores nor the stage holds into the stage, in the store of its species',
        found == want, None if found == want else f'found {found}, where {want}', check='browser.capture_stages_files')
    schemas = REPO_ROOT / 'rsc' / 'schema' / 'browser' / 'claude'
    declared = json.loads((SRC / 'main' / 'browser' / 'pipeline.json').read_text())
    families = sorted({family for row in declared['provider']['claude'] if row['input_glob'] == '*/*' for family in row['families']})
    admitted: dict[str, object] = {}
    with tempfile.TemporaryDirectory() as scratch:
        picture = Path(scratch) / 'picture.png'
        picture.write_bytes(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\xff\xfe')
        for family in families:
            latest = sorted((schemas / family.split('/', 1)[1]).glob('v*.json'))
            try:
                admitted[family] = validate.fault(str(picture), str(latest[-1])) if latest else 'no version'
            except Exception as error:   # noqa: BLE001 - the failure IS the finding
                admitted[family] = f'{type(error).__name__}: {error}'
    want_families = ['claude/downloadRefusal', 'claude/presentedFile', 'claude/suggestedRevision', 'claude/uploadedFile']
    whole = families == want_families and all(value is None for value in admitted.values())
    run('validate: each family a species store declares admits any file, JSON or not, unread', whole,
        None if whole else f'the species stores declare {families}, where {want_families}; a PNG against each: {admitted}',
        check='validate.unrestricted_family_admits_any_file')


@check(tier='code', says=('promote.id_takes_each_unit_of_its_id',), on=['src/main/corpus.py'])
def check_promote_id_takes_each_unit_of_its_id(run) -> None:
    """corpus-yoga browser promote --provider claude --id <prefix> takes every staged unit whose
    address carries the one id the prefix names - a chat's record and each file captured with it,
    each a unit of its own (issues/1300) - and refuses a prefix that names two ids. Held over
    corpus.extent in process, the stage planted with two chats' records and one file of the
    first."""
    import contextlib
    import io
    import tempfile
    import corpus
    first, second = 'c6aaaaaa-0000-4000-8000-000000000006', 'c6bbbbbb-0000-4000-8000-000000000006'
    found: dict = {}
    with tempfile.TemporaryDirectory() as scratch:
        stage = Path(scratch)
        for chat in (first, second):
            (stage / 'claude' / 'chat' / 'API-capture' / chat).mkdir(parents=True)
            (stage / 'claude' / 'chat' / 'API-capture' / chat / f'{chat}.json').write_text('{}')
        (stage / 'claude' / 'chat' / 'presented-file' / first).mkdir(parents=True)
        (stage / 'claude' / 'chat' / 'presented-file' / first / 'a-v1.pdf').write_text('a')
        staged = corpus.STAGED
        setattr(corpus, 'STAGED', stage)
        try:
            for case, prefix in (('one id', 'c6aa'), ('two ids', 'c6')):
                try:
                    with contextlib.redirect_stderr(io.StringIO()):
                        found[case] = sorted(u.address.as_posix() for u in corpus.extent('browser', 'claude', False, prefix))
                except SystemExit:
                    found[case] = 'refused'
        finally:
            setattr(corpus, 'STAGED', staged)
    want = {'one id': [f'claude/chat/API-capture/{first}', f'claude/chat/presented-file/{first}/a-v1.pdf'], 'two ids': 'refused'}
    run("promote: --id takes every staged unit carrying the one id it names - a chat's record and each file captured with it",
        found == want, None if found == want else f'found {found}, where {want}', check='promote.id_takes_each_unit_of_its_id')


@check(tier='code', says=('browser.capture_ends_counting_files_not_fetched',), on=['src/main/cli/browser/capture.py'])
def check_capture_ends_counting_files_not_fetched(run) -> None:
    """A capture's last line counts the files it did not fetch beside the conversations it
    captured, so a run that fetched none of a conversation's files never ends reading as if
    nothing were wrong (issues/1270). Held over the footer in process, the run's tally planted as
    the SVG diagram conversation's rerun in reading-room on 2026-12-14 left it."""
    import contextlib
    import importlib
    capture = importlib.import_module('capture')
    planted = {'t0': None, 'total': 1, 'done': 1, 'failed': [], 'at': '', 'log': None, 'not_fetched': [('c5cccccc', 20)]}
    kept, term = dict(capture.RUN), capture.TERM
    said = io.StringIO()
    capture.RUN.clear()
    capture.RUN.update(planted)
    setattr(capture, 'TERM', said)
    try:
        with contextlib.redirect_stdout(said):
            capture.footer()
    finally:
        capture.RUN.clear()
        capture.RUN.update(kept)
        setattr(capture, 'TERM', term)
    last = said.getvalue().strip().splitlines()[0] if said.getvalue().strip() else ''
    counted = '20 file(s) not fetched' in last
    run("browser: a capture's last line counts the files it did not fetch", counted,
        None if counted else f'the last line reads {last!r}', check='browser.capture_ends_counting_files_not_fetched')


@check(tier='code', says=('browser.capture_ends_counting_versions_asked',), on=['src/main/cli/browser/capture.py'])
def check_capture_ends_counting_versions_asked(run) -> None:
    """A capture's last line counts the published versions claude.ai no longer serves that it
    asked after, by what claude.ai answered, so a run that only asked never ends reading
    `captured 0 of 0`, as each of the five page captures did in reading-room on 2026-12-15 (issues/1286).
    Held over the footer in process, the run's tally planted as the capture of "Corpus Site
    Dataflow" left it: its live version held, five earlier versions refused."""
    import contextlib
    import importlib
    capture = importlib.import_module('capture')
    planted = {'t0': None, 'total': 1, 'done': 1, 'failed': [], 'at': '', 'log': None, 'not_fetched': [], 'asked': {'recorded': 5}}
    kept, term = dict(capture.RUN), capture.TERM
    said = io.StringIO()
    capture.RUN.clear()
    capture.RUN.update(planted)
    setattr(capture, 'TERM', said)
    try:
        with contextlib.redirect_stdout(said):
            capture.footer()
    finally:
        capture.RUN.clear()
        capture.RUN.update(kept)
        setattr(capture, 'TERM', term)
    last = said.getvalue().strip().splitlines()[0] if said.getvalue().strip() else ''
    counted = '5 published version(s) claude.ai no longer serves asked after - 5 refused, 0 served, 0 not asked' in last
    run("browser: a capture's last line counts the published versions it asked after", counted,
        None if counted else f'the last line reads {last!r}', check='browser.capture_ends_counting_versions_asked')


@check(tier='code', says=('browser.capture_takes_only_its_own_download',), on=['src/main/safari.py'])
def check_capture_takes_only_its_own_download(run) -> None:
    """A file the capture asks for is taken from Downloads only under its own name, or the name
    Safari gives a second download of it - never a fresh arrival that merely begins with its stem,
    as a late x-v1.svg does while x-v1.html is asked for, or x-v10.svg while x-v1.svg is
    (issues/1270). Held over the fetch in process, the page answering ok, Downloads planted."""
    import os
    import tempfile
    import time
    import safari

    def arrived(path: Path, text: str) -> None:
        path.write_text(text)
        later = time.time() + 60
        os.utime(path, (later, later))

    with tempfile.TemporaryDirectory() as scratch:
        downloads = Path(scratch)
        evaluate, folder = safari.safari_eval_js, safari.DOWNLOADS
        setattr(safari, 'safari_eval_js', lambda js_code, name='safari': '{"ok": true, "status": 200}')
        setattr(safari, 'DOWNLOADS', downloads)
        try:
            arrived(downloads / 'x-v1.svg', 'late')
            arrived(downloads / 'x-v10.html', 'other')
            stranger = safari.safari_fetch_asset('/files/u1/contents', 'x-v1.html', timeout=2)
            arrived(downloads / 'x-v1 (1).html', 'own')
            own = safari.safari_fetch_asset('/files/u1/contents', 'x-v1.html', timeout=2)
        finally:
            setattr(safari, 'safari_eval_js', evaluate)
            setattr(safari, 'DOWNLOADS', folder)
    taken = stranger is None and isinstance(own, Path) and own.name == 'x-v1 (1).html'
    run('browser: the capture takes only its own download, never a fresh file sharing its stem', taken,
        None if taken else f'asked for x-v1.html it took {stranger!r} beside x-v1.svg and x-v10.html, then {own!r} beside x-v1 (1).html',
        check='browser.capture_takes_only_its_own_download')


@check(tier='code', says=('browser.capture_says_a_refusal', 'browser.capture_records_a_refusal'), on=['src/main/safari.py', 'src/main/cli/browser/claude/api.py'])
def check_capture_says_a_refusal(run) -> None:
    """A file the page is refused - claude.ai answering 404 Missing files - is said as that answer
    the moment it comes, never waited out as a download that does not arrive (issues/1270). Held
    over the deposit in process, the page replaced by one whose fetch is answered 404 and whose
    Downloads folder stays empty."""
    import contextlib
    import importlib
    import io
    import tempfile
    import time
    from pathlib import Path
    import safari
    api = importlib.import_module('claude.api')
    answer = '{"ok": false, "status": 404, "message": "Missing files"}'
    asks: list[str] = []

    def page(js_code, name='safari'):
        asks.append(js_code)
        return '' if len(asks) == 1 else answer

    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        library, downloads = root / 'library', root / 'downloads'
        library.mkdir()
        downloads.mkdir()
        evaluate, folder = safari.safari_eval_js, safari.DOWNLOADS
        setattr(safari, 'safari_eval_js', page)
        setattr(safari, 'DOWNLOADS', downloads)
        notes: list[str] = []
        began = time.time()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                deposited = api.deposit('/api/organizations/ORG/files/u1/contents', 'a-v1.svg', library, root / 'download-refusal', notes)
        finally:
            setattr(safari, 'safari_eval_js', evaluate)
            setattr(safari, 'DOWNLOADS', folder)
        took = time.time() - began
        record = root / 'download-refusal' / 'a-v1.svg.txt'
        recorded = record.read_text() if record.is_file() else None
    said = len(notes) == 1 and '404' in notes[0] and 'Missing files' in notes[0]
    whole = deposited is False and said and took < 5
    run('browser: a file the page is refused is said as the answer it was given, at once', whole,
        None if whole else f'the deposit returned {deposited!r} after {took:.0f}s, with notes {notes!r}',
        check='browser.capture_says_a_refusal')
    kept = recorded is not None and recorded.startswith('answered: 404 Missing files\n') and '/files/u1/contents' in recorded
    run("browser: a file the page is refused leaves the answer in the conversation's download-refusal folder, as <name>.txt", kept,
        None if kept else f'the download-refusal folder holds {recorded!r} at a-v1.svg.txt', check='browser.capture_records_a_refusal')


@check(tier='code', says=('status.act_offered_once_while_owed',), on=['src/main/corpus.py', 'src/main/live.py', 'src/main/cli/agent'])
def check_act_offered_once_while_owed(run) -> None:
    """Status offers each act once, and only while it is owed: of three drafting sessions, the one no
    tier holds is offered its capture, and the one the stage holds and the one the store holds are
    not; the agent's status and the live stores' reading, which both name it, offer one command
    over one label; and of four staged units judged at another commit, the promotable one is
    offered a rehearsal; the one the store holds already, the one that would lose and the
    incomplete one are not. A session the room cannot read is said as unread, never as absent, and
    one of a provider no capture serves is said as that. Held in process, over planted trees."""
    import importlib
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from unittest import mock
    import corpus
    import facts
    import live
    drafters = importlib.import_module('drafters')
    nowhere, staged, held = ('11111111', '22222222', '33333333')
    found: dict = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        stage, store, mounted = root / 'stage', root / 'store', root / 'mounted'
        for tree, session in ((mounted, nowhere), (stage, staged), (store, held)):
            project = tree / 'claude' / 'code' / 'machine-transport' / 'a-room' / '-Users-planted'
            project.mkdir(parents=True)
            (project / f'{session}-0000-4000-8000-000000000000.jsonl').write_text('{}\n')
        sessions = {('a-room', 'claude', session): [('c0c0c0c0', 'a message')] for session in (nowhere, staged, held)}
        cached = getattr(drafters._held_all, 'cache_clear')
        cached()
        with (mock.patch.object(drafters, 'survey', lambda: (sessions, [], 0, 'c0c0c0c0')), mock.patch.object(corpus, 'STAGED', stage), mock.patch.object(corpus, 'HELD', store),
              mock.patch.object(drafters.transport, 'store', lambda provider: store / provider / 'code' / 'machine-transport'),
              mock.patch.object(drafters, 'bound_machine', lambda: 'a-room'), mock.patch.object(drafters.registry, 'machine', lambda: 'a-room'),
              mock.patch.object(drafters.registry, 'MOUNT_ROOT', mounted), mock.patch.object(drafters.registry, 'providers', lambda rows=[drafters.registry.provider('claude')]: rows),
              mock.patch.object(live, 'REPO', root), mock.patch.object(drafters, 'REPO', root), mock.patch.object(drafters.registry, 'REPO', root), mock.patch.dict(live.TIERS, {'staged': stage, 'held': store})):
            brief = drafters.brief()
            by_drafter = facts.now_of(brief)
            by_live = facts.now_of(live.ahead_facts(*live.ahead())[0])
            try:
                found['no capture serves it'] = drafters._capture('b-room', 'openai')
            except StopIteration:
                found['no capture serves it'] = 'raised StopIteration'
            with mock.patch.object(drafters.registry, 'MOUNT_ROOT', root / 'unmounted'):
                found['not mounted'] = drafters._standing('a-room', 'claude', nowhere)
        cached()
        waiting = brief.providers['claude'].held_nowhere if brief is not None else None
        found['uncaptured'] = [session for session in (nowhere, staged, held) if any(session in name for name in waiting or {})]
        offered = facts.merge(by_drafter, by_live, once=True).get('MAY', {})
        found['captures'] = {line: list(would['would capture'].values()) for line, would in offered.items()}
    rows = [SimpleNamespace(unit=SimpleNamespace(kind=state), state=state, judgement=corpus.Judgement.VALID) for state in ('promotable', 'held already', 'would lose', 'incomplete')]
    with mock.patch.multiple(corpus, kind_of=lambda unit, _under: unit.kind, noun_of=lambda unit: None, recapture_of=lambda unit: None):
        found['rehearsals'] = [kind for act in corpus.acts_on_staged(rows, elsewhere='deadbeef') if act.line.endswith(' --stage-rehearsal') for kind in act.acts_on]   # type: ignore[arg-type]
    want = {'uncaptured': [nowhere], 'captures': {'corpus-yoga agent capture --provider claude': [1]}, 'rehearsals': ['promotable'],
            'not mounted': 'not read - this room mounts no claude live store', 'no capture serves it': 'corpus-yoga agent captures no openai session'}
    run('status: each act is offered once, and only while it is owed', found == want,
        None if found == want else f'found {found}, where {want}', check='status.act_offered_once_while_owed')


@check(tier='code', says=('capture.monotone_record',), on=['src', 'data/output/indexing'])
def check_capture_monotone(run) -> None:
    """L4 where a browser capture BECOMES the record. Gemini has no API, so its DOM
    capture is the only copy, and the page renders just its last few human turns until
    a walk reaches the top — so a walk that ends up shorter than what is already on disk
    failed partway. Held over a temporary tree, never the machine's own captures: the
    property is about the write, and the write must be exercised to test it.

    The growth case is checked beside the refusal, because a guard that also blocks the
    normal path would pass a refusal-only test while breaking every real capture."""
    import contextlib
    import shutil
    import tempfile
    import time
    import safari
    real_downloads = safari.DOWNLOADS

    def turns(n):
        return ''.join(f'## Human ({i})\nq{i}\n\n## Gemini ({i})\na{i}\n\n' for i in range(1, n))

    try:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            dl = base / 'downloads'
            dest = base / 'input' / 'gemini' / 'chat' / 'DOM-capture' / 'abc123'
            logs = base / 'logs'
            for d in (dl, dest, logs):
                d.mkdir(parents=True)
            safari.DOWNLOADS = dl

            long_md = turns(10)
            (dest / 'standing.md').write_text(long_md)
            (dl / 'standing.md').write_text(turns(3))
            after = time.time() - 1
            # the guard reports loudly, as it must in a real capture; here the verdicts
            # below are the report, so its output does not belong in the check log
            with contextlib.redirect_stdout(io.StringIO()):
                moved = safari.collect_md_and_log(after, dest, logs)
            kept = (dest / 'standing.md').read_text()
            run('capture: a shorter walk never replaces a longer record', kept == long_md,
                None if kept == long_md else
                f'the record was replaced by a walk holding {len(turn_seq(kept))} turns',
                law='L4', check='capture.monotone_record')
            run('capture: a refused walk reports no markdown', moved == [],
                None if moved == [] else f'returned {moved} — the caller would file it as a '
                f'successful capture', law='L4', check='capture.monotone_record')
            evidence = next(logs.glob('*.gemini.abc123.short.md'), None)   # <stamp>.<provider>.<id>.short.md beside the record (issues/708)
            run('capture: the refused walk is kept as evidence', evidence is not None,
                None if evidence is not None else 'the short capture was discarded, so the '
                'reason for the refusal cannot be inspected', law='L4', check='capture.monotone_record')

            shutil.rmtree(dl)
            dl.mkdir()
            (dl / 'grown.md').write_text(turns(20))
            after = time.time() - 1
            with contextlib.redirect_stdout(io.StringIO()):
                moved = safari.collect_md_and_log(after, dest, logs)
            grew = moved == ['grown.md'] and not (dest / 'standing.md').exists()
            run('capture: a longer walk still supersedes', grew,
                None if grew else f'moved={moved}, dir={sorted(f.name for f in dest.glob("*.md"))} '
                f'— the guard is blocking the normal path', law='L4', check='capture.monotone_record')
    finally:
        safari.DOWNLOADS = real_downloads


@check(tier='code', on=['src/main/markdown_projection.py', 'src/main/page_declaration.py', 'src/main/browser', 'src/main/export', 'src/main/agent', 'src/main/project_markdown.py', 'src/main/compare_sources.py', 'src/main/frontier.py', 'src/main/present_corpus.py', 'src/main/rekey_chats.py', 'src/main/corpus_shape.sh', 'src/main/compare_pages.py'], says=(
    'markdown.turn_count_in_frontmatter',
    'markdown.turns_parse_in_sequence',
))
def check_turn_count_one_home(run) -> None:
    """A conversation's turn count has one home, the frontmatter the projection writes: the projection counts the turns it renders by role, writes them as
    `human` and `assistant`, and refuses a render whose headings disagree; the page reads the
    counts from there; and a turn heading is one the projection wrote - its number the next
    for its role - so a message quoting a rendered conversation's headings adds no turn."""
    import importlib
    projection = importlib.import_module('markdown_projection')
    declaration = importlib.import_module('page_declaration')
    import importlib.util
    # several pipelines hold a render.py, so the agent's is loaded by its path
    spec = importlib.util.spec_from_file_location('agent_render', SRC / 'main' / 'agent' / 'render.py')
    assert spec is not None and spec.loader is not None
    agent_render = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(agent_render)
    quoted = 'the file reads:\n\n```\n## Human (1)\n\n## Claude (1) <a id="x"></a>\n```\n'
    conv = {'provider': 'claude', 'project': 'p', 'session_id': '0a1b2c3d-0000-4000-8000-000000000000', 'title': 't',
            'last_activity': '2026-11-09T00:00:00Z', 'harness': 'Claude Code',
            'messages': [{'role': 'human', 'content': 'show me a rendered file', 'uuid': 'h1'},
                         {'role': 'assistant', 'content': quoted, 'uuid': 'a1'},
                         {'role': 'human', 'content': 'thanks', 'uuid': 'h2'}]}
    try:
        md = agent_render.render_session(conv)
        parsed = [role for role, _body in projection.turn_seq(md)]
        said = declaration.declared_of(md)
        head = md.split('\n---\n', 1)[0]
    except Exception as error:   # noqa: BLE001 - the failure IS the finding
        parsed, said, head = f'raised {type(error).__name__}: {error}', {}, ''
    ok = parsed == ['H', 'A', 'H']
    run('markdown: a turn heading is one the projection wrote - a quoted heading adds no turn', ok,
        None if ok else f'the turns parsed as {parsed!r}, where the projection rendered H, A, H', check='markdown.turns_parse_in_sequence')
    home = ('human: 2' in head.splitlines() and 'assistant: 1' in head.splitlines() and not any(l.startswith('turns:') for l in head.splitlines())
            and said.get('human') == 2 and said.get('assistant') == 1)
    run('markdown: the projection writes its turn counts by role, and the page reads them from there', home,
        None if home else f'the frontmatter reads {head.splitlines()[1:]!r} and the page declares {said!r}', check='markdown.turn_count_in_frontmatter')


@check(tier='code', says=('markdown.human_heads_what_a_person_wrote', 'markdown.no_turn_is_lost', 'markdown.unsaid_author_is_reported'),
       on=['src/main/agent', 'src/main/markdown_projection.py', 'src/main/page_declaration.py'])
def check_human_turns_are_a_persons(run) -> None:
    """In a Claude Code session "Human" heads what a person wrote and nothing else (issues/1464): a
    background task's notice and the summary of a long session, which their records say are not a
    person's, and the note it puts beside a prompt of what the editor holds, stand under the harness's own name, in their place and whole, and are in neither the
    human count nor the human turns a reader parses. A record with no origin is read by whether it
    was submitted as a prompt, and the conversation counts each turn read so. Held over planted
    records through the projection, the render and the parse."""
    import importlib.util
    import markdown_projection as projection
    import page_declaration as declaration

    def loaded(name: str, path: Path):
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    projecting = loaded('claude_projection', SRC / 'main' / 'agent' / 'claude' / 'project_conversation.py')
    rendering = loaded('agent_render', SRC / 'main' / 'agent' / 'render.py')
    planted = [('typed', {'origin': {'kind': 'human'}, 'permissionMode': 'default'}),
               ('a task ended', {'origin': {'kind': 'task-notification'}, 'permissionMode': 'default'}),
               ('a long session, summarised', {'isCompactSummary': True}),
               ('typed before origins were recorded', {'permissionMode': 'default'}),
               ('a note of the harness, before origins were recorded', {})]
    records = [{'type': 'user', 'uuid': f'0a1b2c3d-0000-4000-8000-00000000000{n}', 'timestamp': f'2026-11-09T00:00:0{n}Z', **marks,
                'message': {'role': 'user', 'content': said}} for n, (said, marks) in enumerate(planted)]
    note, beside = '<ide_opened_file>The user opened a file.</ide_opened_file>', 'typed with a file open'
    records.append({'type': 'user', 'uuid': '0a1b2c3d-0000-4000-8000-000000000008', 'timestamp': '2026-11-09T00:00:08Z',
                    'origin': {'kind': 'human'}, 'permissionMode': 'default',
                    'message': {'role': 'user', 'content': [{'type': 'text', 'text': note}, {'type': 'text', 'text': beside}]}})
    records.append({'type': 'assistant', 'uuid': '0a1b2c3d-0000-4000-8000-000000000009', 'timestamp': '2026-11-09T00:00:09Z',
                    'message': {'role': 'assistant', 'content': 'answered'}})
    try:
        conversation = projecting.project_session(records, '0a1b2c3d-0000-4000-8000-00000000000a', 'p')
        md = rendering.render_session(conversation)
        found = [(turn.role, turn.body.strip().removesuffix('---').strip()) for turn in projection.turns(md)]
        humans = [body for role, body in projection.turn_seq(md) if role == 'H']
        declared, disagrees = declaration.declared_of(md), projection.disagreement(md)
        unsaid = conversation.get('unattributed')
        anchors = [turn.anchor for turn in projection.turns(md)]
    except Exception as error:   # noqa: BLE001 - the failure IS the finding
        found, humans, declared, disagrees, unsaid, anchors = [('raised', f'{type(error).__name__}: {error}')], [], {}, None, None, []
    want = [planted[0][0], planted[3][0], beside]
    whole = humans == want and declared.get('human') == 3 and declared.get('assistant') == 1 and disagrees is None
    run('markdown: Human heads what a person wrote, and nothing else', whole,
        None if whole else f'the human turns are {humans!r}, where a person wrote {want!r}; the page declares {declared!r}; {disagrees or "the counts and the headings agree"}',
        check='markdown.human_heads_what_a_person_wrote')
    heads = ['Human', 'Claude Code', 'Claude Code', 'Human', 'Claude Code', 'Claude Code', 'Human', 'Claude']
    kept = len(set(anchors)) == len(heads) and not any(' ' in (anchor or ' ') for anchor in anchors) and found == list(zip(heads, [said for said, _marks in planted] + [note, beside, 'answered']))
    run('markdown: a turn no person wrote is kept, in its place, under the name of what wrote it', kept,
        None if kept else f'the turns are {found!r}, anchored {anchors!r}, where the headings are {heads!r}, each with an anchor of its own', check='markdown.no_turn_is_lost')
    counted = unsaid == {'human': 1, 'harness': 1}
    run('markdown: a conversation counts the turns whose record does not say who wrote them', counted,
        None if counted else f'it counts {unsaid!r}, where one is read as a person\'s and one as the harness\'s', check='markdown.unsaid_author_is_reported')


# What a browser gives the corpus page, and no more: the elements its script reads, the buttons of
# its selectors, and the clouds it draws into. It presses each pair of provider and channel, and each
# side, and prints the words each cloud then holds.
_PAGE_PRESSED = r"""
var TABLES = __TABLES__;
var made = {};
function element(dataset) {
  var self = {dataset: dataset || {}, style: {}, children: [], textContent: '', pressed: null,
              classList: {add: function () {}, remove: function () {}}, replaceWith: function () {},
              cloneNode: function () { return self; }, appendChild: function (child) { self.children.push(child); },
              addEventListener: function (_kind, act) { self.pressed = act; }};
  Object.defineProperty(self, 'innerHTML', {set: function () { self.children = []; }, get: function () { return ''; }});
  return self;
}
var buttons = {'#provider-toggle': ['claude', 'gemini', 'both'].map(function (v) { return element({provider: v}); }),
               '#channel-toggle': ['chat', 'code', 'both'].map(function (v) { return element({channel: v}); }),
               '#literal-mode': ['human', 'assistant', 'both'].map(function (v) { return element({mode: v}); })};
var document = {
  getElementById: function (id) {
    if (!made[id]) { made[id] = element(); if (TABLES[id]) made[id].textContent = TABLES[id]; }
    return made[id];
  },
  createElement: function () { return element(); },
  querySelector: function () { return null; },
  querySelectorAll: function (wanted) { return buttons[wanted.split(' ')[0]] || []; }
};
__SCRIPT__
function held(id) {
  return document.getElementById(id).children.map(function (child) {
    var count = /^count: (\d+)/.exec(child.title || ''); return count ? child.textContent + ' ' + count[1] : 'says: ' + child.textContent; }).sort();
}
var out = {};
buttons['#provider-toggle'].forEach(function (provider) { buttons['#channel-toggle'].forEach(function (channel) {
  provider.pressed(); channel.pressed();
  var at = provider.dataset.provider + '/' + channel.dataset.channel;
  out[at] = {semantic: held('semantic-cloud')};
  buttons['#literal-mode'].forEach(function (mode) { mode.pressed(); out[at][mode.dataset.mode] = held('literal-cloud'); });
}); });
JSON.stringify(out);
"""


@check(tier='code', says=('page.selectors_filter_the_literal_cloud', 'page.selectors_filter_the_semantic_cloud', 'page.empty_cloud_says_why'),
       on=['src/main/present_corpus.py', 'src/main/word_freq_literal.py', 'rsc/site/index.template.html'])
def check_selectors_filter_clouds(run) -> None:
    """The corpus page's provider and channel selectors choose the conversations both word clouds
    are drawn from, as they do the timeline's (issues/1465): each word and each concept with its
    count within those conversations, whichever side is chosen; and where a cloud has nothing to
    show it says so, and for code sessions that they are not indexed. Held over the page built
    from a planted corpus, its own script run and its own buttons pressed, by the JavaScript that
    macOS carries; a machine without it says that it was not held."""
    import json
    import re
    import shutil
    import tempfile
    held = {'page.selectors_filter_the_literal_cloud': 'the literal cloud shows the words of the conversations the two selectors choose',
            'page.selectors_filter_the_semantic_cloud': 'the semantic cloud shows the concepts of the conversations the two selectors choose',
            'page.empty_cloud_says_why': 'a cloud with nothing to show says why'}
    runner = shutil.which('osascript')
    if runner is None:
        for check_id, property_held in held.items():
            run(f'page: {property_held} - not held here, this machine having no osascript to run the page with', True, None, check=check_id)
        return
    # the conversations, by provider and channel: each turn's heading, and its words
    spoken = {('claude', 'chat'): [('Human', 'apple apple plum'), ('Claude', 'pear apple')],
              ('claude', 'code'): [('Human', 'plum'), ('Claude Code', 'notice'), ('Claude', 'quince quince')],
              ('gemini', 'chat'): [('Human', 'apple cherry'), ('Gemini', 'pear')]}
    concepts = {'orchard': {('claude', 'chat'): 2, ('gemini', 'chat'): 1}, 'blossom': {('gemini', 'chat'): 1}}
    side = {'Human': 'human', 'Claude': 'assistant', 'Gemini': 'assistant', 'Claude Code': 'harness'}
    with tempfile.TemporaryDirectory() as scratch:
        room = _scratch_room(Path(scratch))
        at: dict[tuple[str, str], str] = {}
        for (provider, channel), turns in spoken.items():
            folder = room / 'data' / 'output' / 'markdown' / provider / channel / 'conversations'
            folder.mkdir(parents=True)
            number: dict[str, int] = {}
            body = ''
            for heading, words in turns:
                number[heading] = number.get(heading, 0) + 1
                body += f'## {heading} ({number[heading]}) <a id="{heading[0].lower()}{number[heading]}"></a>\n\n{words}\n\n---\n\n'
            sides = [side[heading] for heading, _words in turns]
            uuid = f'{len(at)}a1b2c3d-0000-4000-8000-000000000000'
            (folder / '1-fruit.md').write_text(f'---\nuuid: {uuid}\nhuman: {sides.count("human")}\nassistant: {sides.count("assistant")}\n'
                                               f'harness: {sides.count("harness")}\nlast_activity: 2026-11-09T00:00:00Z\n---\n\n# fruit\n\n{body}')
            at[provider, channel] = f'{provider}/{channel}/conversations/1-fruit.md'
        indexing = room / 'data' / 'output' / 'indexing'
        indexing.mkdir(parents=True)
        (indexing / 'indexed-semantic-concepts.json').write_text(json.dumps(
            {'columns': ['headword', 'aliases', 'locators'], 'conversations': 2, 'built_from': 'sha256:x',
             'rows': [[word, [], [[at[cell], 'H', n + 1, f'h{n + 1}'] for cell, count in cells.items() for n in range(count)]] for word, cells in concepts.items()]}))
        built = subprocess.run([str(room / 'src' / 'run_python_script.sh'), str(room / 'src' / 'main' / 'present_corpus.py')],
                               cwd=room, env=_room_environment(room), capture_output=True, text=True, timeout=120)
        page = room / 'data' / 'output' / 'site' / 'index.html'
        found: dict = {}
        said = (built.stdout + built.stderr)[-400:]
        if page.is_file():
            html = page.read_text()
            tables = dict(re.findall(r'<script id="(data-[a-z-]+)" type="application/json">(.*?)</script>', html, re.S))
            script = re.findall(r'<script>(.*?)</script>', html, re.S)[-1]
            program = Path(scratch) / 'page.js'
            program.write_text(_PAGE_PRESSED.replace('__TABLES__', json.dumps(tables)).replace('__SCRIPT__', script))
            pressed = subprocess.run([runner, '-l', 'JavaScript', str(program)], capture_output=True, text=True, timeout=60)
            said = (pressed.stdout + pressed.stderr)[-400:]
            found = json.loads(pressed.stdout) if pressed.returncode == 0 and pressed.stdout.startswith('{') else {}

    def chosen(cell: tuple[str, str], view: str) -> bool:
        return all(want in ('both', have) for want, have in zip(view.split('/'), cell))
    literal, semantic, empty = [], [], []
    views = [f'{provider}/{channel}' for provider in ('claude', 'gemini', 'both') for channel in ('chat', 'code', 'both')]
    for view in views:
        for mode in ('human', 'assistant', 'both'):
            words = [word for cell, turns in spoken.items() if chosen(cell, view) for heading, text in turns
                     if side[heading] == mode or mode == 'both' and side[heading] != 'harness' for word in text.split()]
            want = sorted(f'{word} {words.count(word)}' for word in set(words)) or ['says: No words in these conversations.']
            have = found.get(view, {}).get(mode)
            if have != want:
                (literal if words else empty).append(f'{view}, {mode}: {have}, where {want}')
        weights = {word: sum(n for cell, n in cells.items() if chosen(cell, view)) for word, cells in concepts.items()}
        want = sorted(f'{word} {n}' for word, n in weights.items() if n) or ['says: Code sessions are not indexed for concepts.']
        have = found.get(view, {}).get('semantic')
        if have != want:
            (semantic if any(weights.values()) else empty).append(f'{view}: {have}, where {want}')
    for (check_id, property_held), wrong in zip(held.items(), (literal, semantic, empty)):
        run(f'page: {property_held}', bool(found) and not wrong, None if found and not wrong else '; '.join(wrong[:3]) if found else f'the page did not run: {said}', check=check_id)


@check(tier='code', says=('words.no_path_or_address_counts', 'words.no_word_names_the_maintainer', 'words.skipped_are_data'),
       on=['src/main/word_freq_literal.py', 'src/main/maintainer.py', 'rsc/site/skipped_words.csv'])
def check_words_say_something(run) -> None:
    """The literal cloud counts the words that say something about the conversations (issues/1424):
    of a path, a web address or a session's folder name it counts no part, while words joined by a
    slash are words; no part of the maintainer's name, login or email address is counted, with or
    without 's, each read from the machine as the page is built, and a kind it cannot read is said;
    and the words skipped for being everywhere stand in a data file. Held over planted text, and
    over a planted maintainer."""
    import csv
    import importlib
    import word_freq_literal
    try:
        own = importlib.import_module('maintainer').words(names=['Zzfirst Zzlast'], login='zzlogin', emails=['zz.mail@example.org'])
    except ModuleNotFoundError:
        own = None

    def counted(text: str) -> list[str]:
        found = word_freq_literal.words_from(text)
        return word_freq_literal.filtered(found) if own is None else word_freq_literal.filtered(found, own)
    home = '/'.join(['', 'Users', 'zzuser', 'dev', 'github', 'zz', 'repo'])   # built, since the tree holds no home path
    said = {f'open `{home}/src/main/cli.py` and https://example.org/docs/index.html': ['open'],
            'see src/main/cli, rsc/site/ and example.org/docs.': [],
            f'the folder {home.replace("/", "-")} holds sessions': ['folder', 'holds', 'sessions'],
            'and/or/maybe, client-side/server-side': ['maybe', 'client-side', 'server-side'],
            'o\u2019clock stops': ["o'clock", 'stops']}
    wrong = [f'{text!r} counts {counted(text)!r}, where {want!r}' for text, want in said.items() if counted(text) != want]
    run('words: a path, a web address or a session folder counts as no word, and words joined by a slash as words', not wrong, '; '.join(wrong) or None,
        check='words.no_path_or_address_counts')
    text = "Zzfirst Zzlast, zzfirst's zzlogin and zzlogin's zzlogin-laptop wrote to zz.mail@example.org about mathematics"
    have = counted(text)
    absent: object = None
    if own is not None:
        module = importlib.import_module('maintainer')
        absent = module.unread(names=[], login='zzlogin', emails=[])
    named = have == ['wrote', 'mathematics'] and absent == ['name', 'email']
    run('words: no part of the maintainer\'s name, login or email address is counted, and a kind not read is said', named,
        None if named else f'{text!r} counts {have!r}; with no name and no email it says {absent!r}', check='words.no_word_names_the_maintainer')
    file = REPO_ROOT / 'rsc' / 'site' / 'skipped_words.csv'
    rows = list(csv.DictReader(file.open(encoding='utf-8'))) if file.is_file() else []
    faults = [f'{row}' for row in rows if set(row) != {'word', 'kind'} or row['kind'] not in ('english', 'page', 'command', 'folder') or row['word'] != row['word'].strip().lower()]
    faults += [f'{word} stands twice' for word in {row['word'] for row in rows if row['kind'] != 'folder'}
               if sum(row['word'] == word for row in rows if row['kind'] != 'folder') > 1]
    faults += [f'{row["word"]} is counted' for row in rows if row['kind'] != 'folder' and word_freq_literal.filtered([row['word']])]
    data = bool(rows) and not faults
    run('words: what is skipped for being everywhere is a row of rsc/site/skipped_words.csv', data,
        None if data else '; '.join(faults[:5]) or f'{file.relative_to(REPO_ROOT)} holds no row', check='words.skipped_are_data')


@check(tier='code', says=('page.placed_in_its_publishing_session', 'page.unpublished_placed_nowhere', 'page.placing_again_changes_nothing'),
       on=['src/main/browser/claude/place_artifact.py', 'src/main/browser/run.sh', 'src/main/cli/library/library.py'])
def check_page_placed(run) -> None:
    """The browser pipeline's collate copies each held page version into the folder of the
    Claude Code session one of whose Artifact results says it published the page, at either of the
    page's addresses - its uuid under claude.ai/code/artifact/, or the slug its viewerPath names under
    claude.ai/artifact/ - each file the answer lists at its path, the answer left in the store; a page
    no held session published is placed nowhere, and said, a Published line in another tool's result
    not counting; and a second collate changes nothing (issues/1265). Held over a planted store, a
    planted session record and an empty library, through the step the collate runs."""
    import json
    import os
    import tempfile
    session = 'be12fa7c-0000-4000-8000-000000000000'
    slugged, slug, stray = 'a3329fd9-0000-4000-8000-000000000000', '7KSbGR4YkUrfoGGF7XhB9j', 'e0e0e0e0-0000-4000-8000-000000000000'

    def use(id_: str, name: str) -> str:
        return json.dumps({'type': 'assistant', 'message': {'role': 'assistant', 'content': [{'type': 'tool_use', 'id': id_, 'name': name, 'input': {'action': 'publish'}}]}})

    def result(id_: str, content) -> str:
        return json.dumps({'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': id_, 'content': content}]}})
    record = '\n'.join([
        use('toolu_1', 'Artifact'), result('toolu_1', f'Published /tmp/bread.html at https://claude.ai/code/artifact/{PAGE_UUID}\n\nLive subscription: arming'),
        use('toolu_2', 'Artifact'), result('toolu_2', [{'type': 'text', 'text': f'Published /tmp/flow.html at https://claude.ai/artifact/{slug} (Version 2)'}]),
        use('toolu_3', 'Bash'), result('toolu_3', f'Published /tmp/other.html at https://claude.ai/code/artifact/{stray}')]) + '\n'
    plan = subprocess.run([str(SRC / 'main' / 'browser' / 'run.sh'), '--plan', '--collate'], capture_output=True, text=True,
                          env={**os.environ, 'CORPUS_YOGA_ROOT': str(REPO_ROOT)}).stdout
    stepped = 'place_page --unit live --input' in plan
    found: dict = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        store, sessions, library = root / 'store', root / 'sessions', root / 'library'
        _plant_page_version(store / PAGE_UUID / PAGE_LIVE, viewerPath='/artifact/SNReHbUa6PKYga4MVMkfg8')
        _plant_page_version(store / slugged / PAGE_LIVE, viewerPath=f'/artifact/{slug}')
        _plant_page_version(store / stray / PAGE_LIVE)
        (sessions / 'a-room' / 'a-project').mkdir(parents=True)
        (sessions / 'a-room' / 'a-project' / f'{session}.jsonl').write_text(record)
        try:
            place_artifact = _place_artifact()
            kind = place_artifact.KINDS['live']
            publishing = place_artifact.publishers(sessions)
            first = place_artifact.place(store, kind, publishing, {session: '16-a_session'}, library)
            held = sorted(p.relative_to(library).as_posix() for p in library.rglob('*') if p.is_file())
            stamps = {p: p.stat().st_mtime_ns for p in library.rglob('*') if p.is_file()}
            second = place_artifact.place(store, kind, publishing, {session: '16-a_session'}, library)
            found = {'held': held, 'unplaced': first.unplaced, 'again': second.placed,
                     'untouched': stamps == {p: p.stat().st_mtime_ns for p in library.rglob('*') if p.is_file()}}
        except Exception as error:   # noqa: BLE001 - the failure IS the finding
            found = {'raised': f'{type(error).__name__}: {error}'}
    folder = f'16-a_session-{session[:8]}'
    want = sorted([f'{folder}/{PAGE_UUID}/{PAGE_LIVE}/index.html', f'{folder}/{slugged}/{PAGE_LIVE}/index.html'])
    placed = stepped and found.get('held') == want
    run("page: the collate copies each held page version into the folder of the session that published it, at either address", placed,
        None if placed else ('the browser collate runs no place_page step' if not stepped else f'found {found}, where the library holds {want}'),
        check='page.placed_in_its_publishing_session')
    unplaced = found.get('unplaced') or {}
    said = list(unplaced) == [f'{stray} / {PAGE_LIVE}'] and 'placed nowhere' in next(iter(unplaced.values()), '')
    run('page: a page no held session published is placed nowhere, and said', said,
        None if said else f'found {found}, where {stray} / {PAGE_LIVE} is said placed nowhere', check='page.unpublished_placed_nowhere')
    again = found.get('untouched') is True and all('already' in each for each in (found.get('again') or {'': ''}).values())
    run('page: a second collate over the same store changes nothing', again,
        None if again else f'found {found}, where the second placing writes no file', check='page.placing_again_changes_nothing')


def _session_record(calls: list[tuple[str, str, dict, str | list | None]]) -> str:
    """A Claude Code session's record, compact as the harness writes it: each call a tool use at
    its time, followed by its result where one is given."""
    import json
    lines = []
    for at, name, given, result in calls:
        use = f'toolu_{len(lines)}'
        lines.append(json.dumps({'type': 'assistant', 'timestamp': at, 'message': {'role': 'assistant', 'content': [
            {'type': 'tool_use', 'id': use, 'name': name, 'input': given}]}}, separators=(',', ':')))
        if result is not None:
            lines.append(json.dumps({'type': 'user', 'timestamp': at, 'message': {'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': use, 'content': result}]}}, separators=(',', ':')))
    return '\n'.join(lines) + '\n'


GONE_PAGE, HELD_PAGE, LISTED_PAGE = '088fe0a6-0000-4000-8000-000000000000', 'cd7245ba-0000-4000-8000-000000000000', '3329fd9e-0000-4000-8000-000000000000'
PUBLISHING, SECOND = 'a6f25723-0000-4000-8000-000000000000', 'be12fa7c-0000-4000-8000-000000000000'


def _plant_publishing(root: Path) -> None:
    """Two held sessions, the first held twice: the first writes a page and publishes it, has a
    command rewrite it and publishes it again; the second writes a page, reads it, and publishes it
    twice as one page the store holds at its second version, then publishes a page the listing
    holds and the store does not."""
    first = _session_record([
        ('2026-07-07T14:44:55Z', 'Write', {'file_path': '/s/yoga-landing.html', 'content': '<p>first</p>'}, 'File created'),
        ('2026-07-07T14:45:03Z', 'Artifact', {'action': 'publish', 'file_path': '/s/yoga-landing.html'},
         f'Published /s/yoga-landing.html at https://claude.ai/code/artifact/{GONE_PAGE}\n\nLive subscription: arming'),
        ('2026-07-07T14:54:41Z', 'Bash', {'command': "python3 -c \"open('/s/yoga-landing.html','w').write('<p>second</p>')\""}, ''),
        ('2026-07-07T14:56:00Z', 'Artifact', {'action': 'publish', 'file_path': '/s/yoga-landing.html'},
         f'Published /s/yoga-landing.html at https://claude.ai/code/artifact/{GONE_PAGE}')])
    second = _session_record([
        ('2026-09-02T14:10:00Z', 'Write', {'file_path': '/s/bread.html', 'content': '<p>bread</p>'}, 'File created'),
        ('2026-09-02T14:10:30Z', 'Read', {'file_path': '/s/bread.html'}, '<p>bread</p>'),
        ('2026-09-02T14:11:27Z', 'Artifact', {'action': 'publish', 'file_path': '/s/bread.html'},
         [{'type': 'text', 'text': f'Published /s/bread.html at https://claude.ai/code/artifact/{HELD_PAGE}'}]),
        ('2026-09-06T17:17:02Z', 'Artifact', {'action': 'publish', 'file_path': '/s/bread.html'},
         f'Published /s/bread.html at https://claude.ai/artifact/SNReHbUa6PKYga4MVMkfg8'),
        ('2026-09-15T21:25:00Z', 'Write', {'file_path': '/s/flow.html', 'content': '<p>flow</p>'}, 'File created'),
        ('2026-09-15T21:25:10Z', 'Artifact', {'action': 'publish', 'file_path': '/s/flow.html'},
         f'Published /s/flow.html at https://claude.ai/artifact/7KSbGR4YkUrfoGGF7XhB9j (Version 1)')])
    for project in ('a-project', 'its-old-name'):
        (root / 'sessions' / 'a-room' / project).mkdir(parents=True)
        (root / 'sessions' / 'a-room' / project / f'{PUBLISHING}.jsonl').write_text(first)
    (root / 'sessions' / 'a-room' / 'a-project' / f'{SECOND}.jsonl').write_text(second)
    _plant_page_version(root / 'store' / HELD_PAGE / PAGE_LIVE, viewerPath='/artifact/SNReHbUa6PKYga4MVMkfg8')


@check(tier='code', says=('page.publish_rebuilt_from_its_last_write', 'page.owed_is_what_claude_no_longer_serves'),
       on=['src/main/cli/library/publish.py'])
def check_page_publishes_read(run) -> None:
    """Each publish a held session records is read once, however many times the session is held,
    numbered as the n-th publish of its file in the session, and rebuilt as the session's last Write
    of the file before it where no other call between names the file - a Read changing nothing; and
    what claude.ai no longer serves is every publish of a page neither the store nor the listing
    holds, and each publish of a held page whose version the store lacks, matched to its history
    oldest first (issues/1286). Held over planted sessions and a planted store."""
    import tempfile
    found: dict = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        _plant_publishing(root)
        try:
            import publish
            made = publish.publishes(root / 'sessions')
            found['read'] = [(made_one.session[:8], made_one.own, made_one.rebuilt) for made_one in made]
            owing = publish.owed(made, root / 'store', {LISTED_PAGE: '7KSbGR4YkUrfoGGF7XhB9j', HELD_PAGE: 'SNReHbUa6PKYga4MVMkfg8'})
            found['owed'] = [(owe.publish.own, owe.page[:8], owe.version) for owe in owing]
        except Exception as error:   # noqa: BLE001 - the failure IS the finding
            found['raised'] = f'{type(error).__name__}: {error}'
    want_read = [('a6f25723', 'yoga-landing-v1.html', '<p>first</p>'), ('a6f25723', 'yoga-landing-v2.html', None),
                 ('be12fa7c', 'bread-v1.html', '<p>bread</p>'), ('be12fa7c', 'bread-v2.html', '<p>bread</p>'), ('be12fa7c', 'flow-v1.html', '<p>flow</p>')]
    read = found.get('read') == want_read
    run('page: each publish is read once, numbered by its file, and rebuilt from the last Write where nothing else names the file', read,
        None if read else f'found {found}, where {want_read}', check='page.publish_rebuilt_from_its_last_write')
    want_owed = [('yoga-landing-v1.html', '088fe0a6', None), ('yoga-landing-v2.html', '088fe0a6', None), ('bread-v1.html', 'cd7245ba', '1788358289-7a10')]
    owed = found.get('owed') == want_owed
    run('page: what claude.ai no longer serves is each gone page and each earlier version the store lacks', owed,
        None if owed else f'found {found}, where {want_owed}', check='page.owed_is_what_claude_no_longer_serves')


@check(tier='code', says=('page.refusal_recorded_as_a_chat_file', 'page.rebuilt_beside_its_refusal', 'page.status_offers_capture_then_rebuild'),
       on=['src/main/cli/library/publish.py', 'src/main/cli/browser/capture.py', 'src/main/cli/library/rebuild.py'])
def check_page_refusal_rebuilt(run) -> None:
    """A capture asks claude.ai after each version it no longer serves and records each refusal in
    the stage's refusal store, in the publishing session's folder at <stem>-v<n><ext>.txt, as a
    chat's capture records a refused file, for the promote to take into the store (issues/1300), asking
    nothing a record already answers; once promoted, the rebuild writes the version the session's
    record rebuilds at data/output/claude/code/rebuilt/<session>/<stem>-v<n><ext>, and one it does not
    at that path with .error.txt appended (issues/1313); and the library's status offers the capture
    of each page, then the rebuild, then nothing (issues/1286). Held over planted sessions, a planted
    store, claude.ai's answers stubbed."""
    import tempfile
    found: dict = {}
    asked: list = []

    def ask_page(address: str):
        asked.append(address)
        return (200, '', f'open {address}') if address == HELD_PAGE else (404, 'Not found', f'open {address}')

    def ask_version(page: str, version: str):
        asked.append(version)
        return 403, 'Forbidden', f'content {version}'
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        _plant_publishing(root)
        output, captured, staged = root / 'output', root / 'captured', root / 'staged'
        dressing = {PUBLISHING: '04-review_cloned_repository', SECOND: '16-review_pull_request_changes'}
        try:
            import shutil
            import library
            import publish
            owing = publish.owed(publish.publishes(root / 'sessions'), root / 'store', {LISTED_PAGE: '7KSbGR4YkUrfoGGF7XhB9j', HELD_PAGE: 'SNReHbUa6PKYga4MVMkfg8'})
            _lines, before = publish.standing(owing, dressing, output, captured, staged)
            found['offered first'] = sorted(act.line for act in before)
            found['first names'] = sorted(Path(name).relative_to(staged).as_posix() for act in before for name in act.acts_on)
            publish.ask(owing, ask_page, ask_version, '2026-12-15T21:00:00Z', captured, staged)
            publish.ask(owing, ask_page, ask_version, '2026-12-15T21:05:00Z', captured, staged)
            found['asked'] = asked
            found['staged'] = {p.relative_to(staged).as_posix(): p.read_text() for p in staged.rglob('*') if p.is_file()}
            found['rebuilt from the stage'] = publish.rebuilds(owing, dressing, output, captured)
            shutil.copytree(staged, captured, dirs_exist_ok=True)
            _lines, between = publish.standing(owing, dressing, output, captured, staged)
            offer = library.rebuild_act(publish.rebuilds(owing, dressing, output, captured), output)
            found['offered then'] = sorted(act.line for act in between) + ([offer.line] if offer else [])
            library.write_rebuilds(publish.rebuilds(owing, dressing, output, captured), output)
            found['held'] = {p.relative_to(output).as_posix(): p.read_text() for p in output.rglob('*') if p.is_file()}
            library.write_rebuilds(publish.rebuilds(owing, dressing, output, captured), output)
            found['again'] = {p.relative_to(output).as_posix(): p.read_text() for p in output.rglob('*') if p.is_file()}
            lines, after = publish.standing(owing, dressing, output, captured, staged)
            offer = library.rebuild_act(publish.rebuilds(owing, dressing, output, captured), output)
            found['said'], found['offered last'] = lines, [act.line for act in after] + ([offer.line] if offer else [])
        except Exception as error:   # noqa: BLE001 - the failure IS the finding
            found['raised'] = f'{type(error).__name__}: {error}'
    held, staged_files = found.get('held') or {}, found.get('staged') or {}
    yoga = '04-review_cloned_repository-a6f25723'
    refused = 'claude/code/download-refusal'
    notes = {f'{refused}/{PUBLISHING}/yoga-landing-v1.html.txt': '404 Not found', f'{refused}/{PUBLISHING}/yoga-landing-v2.html.txt': '404 Not found',
             f'{refused}/{SECOND}/bread-v1.html.txt': '403 Forbidden'}
    recorded = (found.get('asked') == [GONE_PAGE, HELD_PAGE, '1788358289-7a10']
                and all(name in staged_files and f'answered: {answer}' in staged_files[name] for name, answer in notes.items())
                and not any(name.endswith('.txt') and not name.endswith('.error.txt') for name in held))
    run('page: a capture records each refusal in the stage, in the session\'s folder, as a chat\'s refused file, asking once', recorded,
        None if recorded else f'found {found}, where the notes {notes}', check='page.refusal_recorded_as_a_chat_file')
    publishing, second = f'code/rebuilt/{yoga}', f'code/rebuilt/16-review_pull_request_changes-{SECOND[:8]}'
    want_rebuilt = sorted([f'{publishing}/yoga-landing-v1.html', f'{publishing}/yoga-landing-v2.html.error.txt', f'{second}/bread-v1.html'])
    rebuilt = (sorted(held) == want_rebuilt and found.get('again') == held and found.get('rebuilt from the stage') == {}
               and held.get(f'{publishing}/yoga-landing-v1.html') == '<p>first</p>')
    run('page: once its refusal is promoted, the rebuild writes under data/output/claude/code/rebuilt what the session rebuilds, and why not where it does not', rebuilt,
        None if rebuilt else f'found {found}, where {want_rebuilt}', check='page.rebuilt_beside_its_refusal')
    capture = f'corpus-yoga browser capture --provider claude --artifact'
    names = sorted(notes)
    offered = (found.get('offered first') == sorted([f'{capture} {GONE_PAGE}', f'{capture} {HELD_PAGE}'])
               and found.get('first names') == sorted(names)
               and found.get('offered then') == ['corpus-yoga browser rebuild'] and found.get('offered last') == []
               and (found.get('said') or {}).get(yoga) == '2 of 2 published version(s) claude.ai no longer serves asked after - 1 rebuilt')
    run('page: the library status offers each page\'s capture over the paths it records its refusals at, then the rebuild, then nothing', offered,
        None if offered else f'found {found}', check='page.status_offers_capture_then_rebuild')


MINTING, GAPPED = '50eea711-0000-4000-8000-000000000000', 'eec062a0-0000-4000-8000-000000000000'
DOC, GAPPED_DOC = '9c6974d8-0000-4000-8000-000000000000', '51d42229-0000-4000-8000-000000000000'


def _docs_chat(uuid: str, name: str, calls: list[tuple[str, dict, dict]]) -> dict:
    """A held chat's record holding Claude Docs connector calls, each with the answer it was given."""
    import json
    content: list[dict] = []
    for n, (tool, given, answer) in enumerate(calls):
        content.append({'type': 'tool_use', 'id': f'toolu_{n}', 'name': f'mcp__Claude_Docs__{tool}', 'input': given})
        content.append({'type': 'tool_result', 'tool_use_id': f'toolu_{n}', 'name': f'mcp__Claude_Docs__{tool}',
                        'content': [{'type': 'text', 'text': json.dumps(answer) + '\n\nWhat to do next: open the doc.'}]})
    return {'uuid': uuid, 'name': name, 'chat_messages': [{'created_at': '2026-10-14T10:00:00Z', 'content': content}]}


def _h(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def _created(doc: str, tab: str, markdown: str, blocks: dict, xml: str) -> tuple[str, dict, dict]:
    return ('batch', {'batch': [], 'container': {'kind': 'project', 'create': {'name': 'Title', 'doc': {'blocks': blocks, 'markdown': markdown}}}},
            {'verdict': 'allow', 'acks': [{'verdict': 'allow', 'minted': tab}, {'verdict': 'allow', 'id': f'node-{tab}', 'rev': 1, 'session': 's', 'xml': xml}],
             'created': {'verdict': 'allow', 'minted': doc, 'bound': True}})


def _edited(doc: str, tab: str, ops: list[dict], rev: int, xml: str = '') -> tuple[str, dict, dict]:
    return ('update', {'container': {'id': doc, 'kind': 'project'}, 'engine': 'prose', 'payload': {'ops': ops}, 'ref': {'id': f'node-{tab}', 'object': 'node'}},
            {'verdict': 'allow', 'rev': rev, 'session': 's', 'xml': xml})


def _held_doc(store: Path, doc: str, tab: str, name: str, rev: int, text: str) -> None:
    import json
    version = store / doc / f'rev-{rev}'
    version.mkdir(parents=True)
    (version / 'exportMetadata.json').write_text(json.dumps({'tabs': {tab: {'name': name, 'rev': rev, 'embeds': []}}}))
    (version / f'{tab}.md').write_text(text)


def _plant_docs(root: Path) -> None:
    """Two held chats, each minting a Doc the store holds: the first, in the API capture, creates its
    tab with a date, a mention of the reader and a pending section, then replaces the section by
    its blocks, replaces words a find names, and inserts a table and replaces words within one of
    its cells in one call; the second, in a bulk export, creates its tab, and its next edit is
    answered a revision past the one the calls make - an edit made in the Doc's editor."""
    import json
    tab, gapped_tab = '3613cfc7-aca4', '0c5e8f6b-91d2'
    made = _docs_chat(MINTING, 'Cayley-Dickson construction identities', [
        _created(DOC, tab, '# Title\n\n<?claude block asof?> · <?claude block me?>\n\n<?claude block s1?>',
                 {'asof': {'type': 'date', 'value': '2026-10-14'}, 'me': {'type': 'mention', 'user': 'me'}, 's1': {'type': 'pending', 'intent': 'Part: what comes'}},
                 f"<doc><paragraph id='s.0' h='{_h('Title')}' heading='1'>Title</paragraph><paragraph id='.1' h='{_h(' · ')}'><date id='.2' value='2026-10-14'/>"
                 f"<text id='.3'> · </text><mention id='.4' user='u_1' name='Khalid' self='true'/></paragraph><pending id='.5' h='00000000' intent='Part: what comes'/></doc>"),
        _edited(DOC, tab, [{'op': 'replace', 'target': {'ids': ['s.5'], 'kind': 'blocks'}, 'with': {'as': 'markdown', 'from': {'content': '## Part\n\nSome *text* here.'}}}], 2,
                f"<doc op='0'><paragraph id='s.6' h='{_h('Part')}' heading='2'>Part</paragraph><paragraph id='.7' h='{_h('Some text here.')}'>Some</paragraph></doc>"),
        _edited(DOC, tab, [{'op': 'replace', 'target': {'kind': 'find', 'text': 'Some'}, 'with': {'as': 'text', 'from': {'content': 'Most', 'kind': 'inline'}}}], 3),
        _edited(DOC, tab, [{'op': 'insert', 'side': 'after', 'target': {'ids': ['s.7'], 'kind': 'blocks'}, 'with': {'as': 'markdown', 'from': {'content': '| a | y |\n|---|---|\n| x | y |'}}},
                           {'op': 'replace', 'target': {'kind': 'find', 'text': 'y', 'within': {'kind': 'cell', 'table': 's.8', 'row': 1, 'col': 1}},
                            'with': {'as': 'text', 'from': {'content': 'z', 'kind': 'inline'}}}], 5,
                "<doc op='0'><table id='s.8' h='00000000'/></doc>")])
    gapped = _docs_chat(GAPPED, 'Noh poem translation and wordplay', [
        _created(GAPPED_DOC, gapped_tab, 'First.', {}, f"<doc><paragraph id='s.0' h='{_h('First.')}'>First.</paragraph></doc>"),
        _edited(GAPPED_DOC, gapped_tab, [{'op': 'replace', 'target': {'kind': 'find', 'text': 'First'}, 'with': {'as': 'text', 'from': {'content': 'Third', 'kind': 'inline'}}}], 3)])
    (root / 'captures' / MINTING).mkdir(parents=True)
    (root / 'captures' / MINTING / f'{MINTING}.json').write_text(json.dumps(made))
    (root / 'exports' / 'batch-1').mkdir(parents=True)
    (root / 'exports' / 'batch-1' / 'conversations.json').write_text(json.dumps([gapped]))
    _held_doc(root / 'store', DOC, tab, 'Title.md', 5, '# Title\n\nOct 14, 2026 · @Khalid\n\n## Part\n\nMost *text* here.\n\n| a | y |\n|---|---|\n| x | z |\n')
    _held_doc(root / 'store', GAPPED_DOC, gapped_tab, 'Verse.md', 3, 'Third.\n')


DOC_REVISIONS = {
    'Title-v1.md': '# Title\n\nOct 14, 2026 · @Khalid\n\n<!-- pending: Part: what comes -->\n',
    'Title-v2.md': '# Title\n\nOct 14, 2026 · @Khalid\n\n## Part\n\nSome *text* here.\n',
    'Title-v3.md': '# Title\n\nOct 14, 2026 · @Khalid\n\n## Part\n\nMost *text* here.\n',
    'Title-v4.md': '# Title\n\nOct 14, 2026 · @Khalid\n\n## Part\n\nMost *text* here.\n\n| a | y |\n|---|---|\n| x | y |\n',
    'Verse-v1.md': 'First.\n',
}


@check(tier='code', says=('doc.revision_replayed_from_its_minting_chat', 'doc.revision_unvouched_named_uncapturable'),
       on=['src/main/cli/library/revision.py'])
def check_doc_revisions_replayed(run) -> None:
    """Each earlier revision of a held Doc's tab is replayed from the Claude Docs connector calls of
    the one held chat that minted it - block edits one revision together, each find one of its own,
    a chip written as the held export writes it - and named <tab name>-v<n>.md; and from the first
    revision the calls do not make, each is unvouched, with why (issues/1287). Held over planted
    chats and a planted store."""
    import tempfile
    found: dict = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        _plant_docs(root)
        try:
            import revision
            owing = revision.owed(root / 'captures', root / 'exports', root / 'store')
            found['texts'] = {owe.own: owe.text for owe in owing if owe.text is not None}
            found['unvouched'] = {owe.own: owe.why for owe in owing if owe.text is None}
            found['chats'] = sorted({owe.chat[:8] for owe in owing})
        except Exception as error:   # noqa: BLE001 - the failure IS the finding
            found['raised'] = f'{type(error).__name__}: {error}'
    replayed = found.get('texts') == DOC_REVISIONS and found.get('chats') == ['50eea711', 'eec062a0']
    run('doc: each earlier revision is replayed from the minting chat, its chips written as the export writes them', replayed,
        None if replayed else f'found {found}, where {DOC_REVISIONS}', check='doc.revision_replayed_from_its_minting_chat')
    why = (found.get('unvouched') or {}).get('Verse-v2.md') or ''
    unvouched = list(found.get('unvouched') or {}) == ['Verse-v2.md'] and 'an edit no record holds' in why
    run('doc: from the first revision the calls do not make, each is unvouched, with why', unvouched,
        None if unvouched else f'found {found}, where Verse-v2.md alone is unvouched, as an edit no record holds',
        check='doc.revision_unvouched_named_uncapturable')


@check(tier='code', says=('doc.revision_placed_beside_its_held_versions', 'doc.status_offers_collate_then_nothing'),
       on=['src/main/cli/library/revision.py', 'src/main/cli/library/library.py', 'src/main/browser/claude/place_artifact.py'])
def check_doc_revisions_placed(run) -> None:
    """The collate's placing of the held Doc versions writes each earlier revision the replay vouches
    for at data/output/claude/chat/exported-doc/<chat folder>/<doc uuid>/rebuilt/<tab name>-v<n>.md,
    beside the Doc's held versions, and names each it cannot vouch for at that path with .error.txt
    appended, holding why, the same bytes when placed again; the rebuild writes none of them
    (issues/1343); and the library's status says each minting chat's revisions in one line, offers
    the collate, then nothing. Held over planted chats and a planted store."""
    import tempfile
    found: dict = {}
    dressed = {MINTING: '124-cayley_dickson_construction_identities', GAPPED: '131-noh_poem_translation_and_wordplay'}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        _plant_docs(root)
        output = root / 'output'
        placed_root = output / 'chat' / 'exported-doc'
        rebuilt = lambda: {p.relative_to(placed_root).as_posix(): p.read_text() for p in placed_root.rglob('*') if p.is_file() and p.parent.name == 'rebuilt'}  # noqa: E731
        try:
            import library as shelves
            placing = _place_artifact()
            status = lambda: shelves.status_facts(root / 'captures', root / 'exports', org='ORG', pages=([], dressed),  # noqa: E731
                                                  store=root / 'store', captured=root / 'captured', staged=root / 'staged', output=output)
            before = status()
            found['said first'] = before.docs
            found['offered first'] = sorted(act.line for act in before.acts.acts) if before.acts else []
            found['rebuild writes'] = sorted(p.as_posix() for p in shelves.rebuilds(root / 'captures', root / 'exports', root / 'captured', output,
                                                                                   store=root / 'store', pages=([], dressed)))
            placing.place_docs(root / 'store', root / 'captures', root / 'exports', dressed, placed_root)
            found['held'] = rebuilt()
            placing.place_docs(root / 'store', root / 'captures', root / 'exports', dressed, placed_root)
            found['again'] = rebuilt()
            found['versions'] = sorted(p.relative_to(placed_root).as_posix() for p in placed_root.rglob('*.md') if p.parent.name != 'rebuilt')
            after = status()
            found['said last'] = after.docs
            found['offered last'] = sorted(act.line for act in after.acts.acts) if after.acts else []
        except Exception as error:   # noqa: BLE001 - the failure IS the finding
            found['raised'] = f'{type(error).__name__}: {error}'
    folder = lambda chat, doc: f'{dressed[chat]}-{chat[:8]}/{doc}/rebuilt'  # noqa: E731
    want = {f'{folder(GAPPED, GAPPED_DOC) if own.startswith("Verse") else folder(MINTING, DOC)}/{own}': text for own, text in DOC_REVISIONS.items()}
    held = found.get('held') or {}
    unvouched = f'{folder(GAPPED, GAPPED_DOC)}/Verse-v2.md.error.txt'
    placed = ({name: text for name, text in held.items() if not name.endswith('.error.txt')} == want
              and 'an edit no record holds' in (held.get(unvouched) or '') and sorted(held) == sorted([*want, unvouched])
              and found.get('again') == held and len(found.get('versions') or []) == 2 and found.get('rebuild writes') == [])
    run("doc: the collate places each vouched revision beside its Doc's held versions and names the rest, the same when placed again; the rebuild writes none", placed,
        None if placed else f'found {found}, where {sorted(want)} and {unvouched}', check='doc.revision_placed_beside_its_held_versions')
    key = f'{MINTING[:8]} Cayley-Dickson construction identities'
    said = ((found.get('said first') or {}).get(key) == '0 of 4 earlier Doc revision(s) held - 0 rebuilt, 0 the record cannot rebuild'
            and 'corpus-yoga pipeline collate' in found.get('offered first', [])
            and (found.get('said last') or {}).get(key) == '4 of 4 earlier Doc revision(s) held - 4 rebuilt, 0 the record cannot rebuild'
            and (found.get('said last') or {}).get(f'{GAPPED[:8]} Noh poem translation and wordplay') == '2 of 2 earlier Doc revision(s) held - 1 rebuilt, 1 the record cannot rebuild'
            and found.get('offered last') == [])
    run('doc: the library status says each minting chat in one line, offers the collate, then nothing', said,
        None if said else f'found {found}', check='doc.status_offers_collate_then_nothing')
