"""unit.py - the dev gate's checks of the stage and the store: rehearsal records, units, states and atoms."""
import json
from pathlib import Path

from gate import (
    REPO_ROOT,
    SRC,
    check,
    planted_environment,
)


@check(tier='code', on=['src/main/rehearsal.py', 'src/main/rehearsal.schema.json', 'src/main/corpus.py', 'src/main/tier.py', 'src/main/browser', 'src/main/export', 'src/main/agent', 'rsc/reference/JSONSchema'], says=(
    'rehearsal.record_is_whole',
    'rehearsal.states_are_decidable',
    'rehearsal.done_when_every_unit_is_judged',
    'rehearsal.a_record_from_newer_code_is_said_printably',
))
def check_rehearsal_record(run) -> None:
    """The stage's rehearsal record is one file, whole, of what the last rehearsal saw and
    judged. Over a scratch fixture - two units the run began over, one validated
    green and one refused with its log, a third staged after it began - the record reduced
    from the extent and the scratch's verdicts validates against
    src/main/rehearsal.schema.json, holds each unit of the extent with its digests and the
    validator's output where it refused, holds nothing of the later unit, is read back as
    written, and is told apart from a directory or from what is not a record. From it a
    unit's standing is decidable: valid, invalid, changed since, unseen, seen without
    verdict, judged by no family, superseded where origin/main has moved past the version
    judged at, or unlicensed where the record's version is ahead of main's, each said with
    the stamp."""
    import tempfile
    try:
        import rehearsal
    except ImportError:
        run('rehearsal: the record is one file, whole, validating against its schema', False,
            'src/main/rehearsal.py does not exist: a rehearsal leaves stamped directories under stage/rehearsal '
            'and no record of what it saw', check='rehearsal.record_is_whole')
        run("rehearsal: a unit's standing to the record is decidable from it", False,
            'there is no record to decide from', check='rehearsal.states_are_decidable')
        return
    import corpus
    import jsonschema
    stamp, sha = '2026-10-08T000000Z', lambda c: c * 64
    schema_digest = sha('c')
    def unit(name: str, pipeline: str | None = 'browser') -> corpus.Unit:
        address = Path('claude/chat/API-capture') / name
        judges = next(s for s in corpus.stores() if s.pipeline == 'browser' and s.provider == 'claude').globs[0].families if pipeline else ()
        return corpus.Unit(address, [address], [], [], 'message-uuids', pipeline, 'claude' if pipeline else None, subject=(name,), families=judges)
    a, b, c, d, e = unit('a'), unit('b'), unit('c'), unit('d'), unit('e', None)
    digests = {'a': {sha('a')}, 'b': {sha('b')}, 'c': {sha('c')}, 'd': {sha('d')}}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        for name, valid in (('a', True), ('b', False)):
            log_dir = root / 'cache' / name / 'validation' / 'apiConversation'
            log_dir.mkdir(parents=True)
            (log_dir / 'v1.verdict.json').write_text(json.dumps({
                'datum': f'{name}.json', 'datum_sha256': sha(name), 'datum_bytes': 2, 'datum_lines': 1,
                'schema': 'v1.json', 'schema_sha256': schema_digest, 'version': 'v1',
                'verdict': 'valid' if valid else 'invalid', 'reason': 'Valid!' if valid else 'Validation error',
                'at': '2026-10-08T00:00:01+00:00'}))
            (log_dir / 'v1.log').write_text('2026-10-08T00:00:01+00:00\nValidation error: x is not of type string\n')
        seen = rehearsal.extent([a, b, d], lambda u: digests[u.address.name])
        record = rehearsal.reduce(stamp, 'abc1234', 0, 'a-room/claude/e2d2039d', 0, seen, [a, b, c, d],
                                  lambda u: root / 'cache' / u.address.name, corpus.family_of)
        faults = rehearsal.faults(record)
        meta = json.loads((REPO_ROOT / 'rsc' / 'reference' / 'JSONSchema' / 'draft-04' / 'schema.json').read_text())
        schema_faults = sorted(e.message for e in jsonschema.Draft4Validator(meta).iter_errors(json.loads(rehearsal.SCHEMA.read_text())))
        held = record.get('units', {})
        refused = held.get(b.address.as_posix(), {}).get('verdicts', {}).get('claude/apiConversation', {})
        path = root / 'rehearsal.json'
        rehearsal.write(record, path)
        back = rehearsal.read(path)
        (root / 'layout').mkdir()
        before = rehearsal.read(root / 'layout')
        (root / 'broken').write_text('{"stamp": "x"}')
        broken = rehearsal.read(root / 'broken')
        # a record a newer schema wrote - a verdict with a key this checkout's schema does not admit
        newer = json.loads(json.dumps(record))
        next(iter(newer['units'][a.address.as_posix()]['verdicts'].values()))['holds_more'] = 'x'
        (root / 'newer').write_text(json.dumps(newer))
        from_newer = rehearsal.read(root / 'newer')
        wants = [
            ('the schema is draft-04', not schema_faults, '; '.join(schema_faults)),
            ('the record validates', not faults, '; '.join(faults)),
            ('it holds the units the run began over and no other', sorted(held) == sorted(u.address.as_posix() for u in (a, b, d)), sorted(held)),
            ("each with its digests", held.get(a.address.as_posix(), {}).get('digests') == [sha('a')], held.get(a.address.as_posix())),
            ("a refused verdict carries the validator's output", 'Validation error: x is not of type string' in refused.get('output', ''), refused),
            ('a green verdict carries none', 'output' not in held.get(a.address.as_posix(), {}).get('verdicts', {}).get('claude/apiConversation', {'output': 1}), None),
            ('a unit the run wrote no verdict for holds none', held.get(d.address.as_posix(), {}).get('verdicts') == {}, held.get(d.address.as_posix())),
            ('it reads back as written', back == record, str(back)[:120]),
            ('a directory at its address is told apart', isinstance(before, str) and 'is a directory' in before, before),
            ('what is not a record is told apart', isinstance(broken, str) and 'is not a record' in broken, broken),
        ]
        failed = [(what, detail) for what, ok, detail in wants if not ok]
        run('rehearsal: the record is one file, whole, validating against its schema', not failed,
            None if not failed else '; '.join(f'{what}: {str(detail)[:160]}' for what, detail in failed[:3]),
            check='rehearsal.record_is_whole')
        main = lambda pipeline, family: (schema_digest, 'v1')   # noqa: E731
        judged = lambda pipeline, family, version, schema_sha256: schema_sha256   # noqa: E731
        got = [corpus.verdict(a, record, digests['a'], main, judged), corpus.verdict(b, record, digests['b'], main, judged),
               corpus.verdict(a, record, {sha('f')}, main, judged), corpus.verdict(c, record, digests['c'], main, judged),
               corpus.verdict(d, record, digests['d'], main, judged), corpus.verdict(e, record, set(), main, judged),
               corpus.verdict(a, record, digests['a'], lambda pipeline, family: (sha('d'), 'v2'), judged),   # origin/main has moved past the record
               corpus.verdict(a, record, digests['a'], lambda pipeline, family: (sha('d'), 'v0'), judged),   # the record is a branch's mint ahead of main
               corpus.verdict(a, record, digests['a'], lambda pipeline, family: (sha('e'), 'v1'),
                              lambda pipeline, family, version, schema_sha256: sha('e')),   # reworded or moved here, admitting what main's admits
               corpus.verdict(a, record, digests['a'], main, lambda pipeline, family, version, schema_sha256: None)]   # changed here since the rehearsal
    expected = [(corpus.Judgement.VALID, f'validates at claude/apiConversation v1 (origin/main; rehearsal {stamp})'),
                (corpus.Judgement.INVALID, 'invalid at claude/apiConversation v1 - Validation error - a version is owed'),
                (corpus.Judgement.CHANGED, f'changed since rehearsal {stamp}'),
                (corpus.Judgement.UNSEEN, f'unseen by rehearsal {stamp}'),
                (corpus.Judgement.UNJUDGED, f'seen by rehearsal {stamp}, no verdict written'),
                (corpus.Judgement.NONE, 'no pipeline selects it'),
                (corpus.Judgement.SUPERSEDED, 'judged at claude/apiConversation v1; origin/main holds v2'),
                (corpus.Judgement.UNLICENSED, 'valid at claude/apiConversation v1 - a version of this checkout, which origin/main does not hold (v0 there)'),
                (corpus.Judgement.VALID, f'validates at claude/apiConversation v1 (origin/main; rehearsal {stamp})'),
                (corpus.Judgement.UNJUDGED, 'the verdict at claude/apiConversation v1 is on a schema this checkout no longer holds - rehearse again')]
    wrong = [(g, e) for g, e in zip(got, expected) if g[0] is not e[0] or not g[1].startswith(e[1])]
    refusal = got[1][2]
    at = '/'.join(('browser', 'claude/apiConversation', 'v1.json'))   # the fixture's version file under rsc/schema, which no tree holds
    if not wrong and (refusal is None or (refusal.path, refusal.reason) != (at, 'Validation error')):
        wrong = [(got[1], (corpus.Judgement.INVALID, f'a refusal as data - family, version, reason - where it is {refusal}'))]
    states = [corpus.state(a, corpus.Relation.ABSENT, j) for j in (corpus.Judgement.UNSEEN, corpus.Judgement.CHANGED, corpus.Judgement.SUPERSEDED, corpus.Judgement.NONE)]
    counted = states == ['unjudged', 'unjudged', 'unjudged', 'promotable']
    run("rehearsal: a unit's standing to the record is decidable from it", not wrong and counted,
        None if not wrong and counted else
        f'{wrong[0][0][0].value}: {wrong[0][0][1][:100]!r}, where it is {wrong[0][1][0].value}: {wrong[0][1][1]!r}' if wrong
        else f'unseen, changed, superseded and no family count as {states}, where they are unjudged, unjudged, unjudged and promotable',
        check='rehearsal.states_are_decidable')
    # A record from newer code is not a record to this checkout, and the reason is said in words the
    # one printer can say (issues/1149): a validator's message passed through broke every status
    # that read it - a colon followed by a space is a pair to the printer.
    import facts
    printable = isinstance(from_newer, str) and 'is not a record' in from_newer and facts.faults({'record': from_newer}) is None
    run('rehearsal: a record from newer code is said as not a record, in words the printer can say', printable,
        None if printable else f'the reader says {from_newer!r}; the printer finds {facts.faults({"record": from_newer})!r}',
        check='rehearsal.a_record_from_newer_code_is_said_printably')
    # A rehearsal is done when it has judged every unit it saw that a family judges, whatever
    # the verdicts; the exit of the run it wraps is a fact of its line (issues/1145).
    outcome = getattr(rehearsal, 'outcome', None)
    seen = {'units': {'a': {'verdicts': {'f': {'verdict': 'invalid'}}}, 'b': {'verdicts': {}}, 'c': {'verdicts': {}}}}
    got_outcome = ([outcome(stamp, seen, {'a', 'b'}, 1), outcome(stamp, seen, {'a'}, 1), outcome(stamp, seen, {'a'}, 0)]
                   if outcome else None)
    shaped = (bool(got_outcome)
              and got_outcome[0][0] == 1 and ': NOT DONE - ' in got_outcome[0][1] and 'b' in got_outcome[0][1].split(' - ')[-1]
              and got_outcome[1][0] == 0 and ': DONE - ' in got_outcome[1][1] and got_outcome[1][1].endswith('; the run exited 1')
              and got_outcome[2][0] == 0 and ': DONE - ' in got_outcome[2][1] and 'exited' not in got_outcome[2][1])
    run('rehearsal: done when it has judged every unit it saw that a family judges, whatever it found', shaped,
        None if shaped else f'the outcomes read {got_outcome}, where an unjudged unit a family judges is NOT DONE and exit 1, '
        "and a whole judgement is DONE and exit 0 with the run's exit said",
        check='rehearsal.done_when_every_unit_is_judged')


@check(tier='code', on=['src/main/corpus.py'], says=('stage.unlicensed_counts_every_family',))
def check_unlicensed_every_family(run) -> None:
    """A unit valid at two families that origin/main does not hold is unlicensed at each: the stage's
    unlicensed section counts it under each family's version file, so that no family it waits on
    goes unsaid (issues/1277). Held over a planted record, origin/main holding neither family."""
    import corpus
    from append_only import Relation
    sha = lambda c: c * 64   # noqa: E731
    families = ('claude/readResponse', 'claude/exportMetadata')
    subject = ('d0d0d0d0-0000-4000-8000-000000000000', 'rev-1')
    address = Path('claude', 'chat', 'exported-doc', *subject)
    unit = corpus.Unit(address, [address], [], [], 'whole', 'browser', 'claude', subject=subject, families=families)
    record = {'stamp': '2026-12-15T000000Z', 'units': {address.as_posix(): {'digests': [sha('a')], 'verdicts': {
        family: {'version': 'v1', 'datum_sha256': sha('a'), 'schema_sha256': sha('c'), 'verdict': 'valid', 'reason': 'Valid!'}
        for family in families}}}}
    try:
        judged = corpus.verdict(unit, record, {sha('a')}, lambda pipeline, family: (None, None),
                                lambda pipeline, family, version, schema_sha256: schema_sha256)
        counted = sorted(corpus.unlicensed_by([corpus.Judged(unit, Relation.ABSENT, '', *judged)]))
    except Exception as error:   # noqa: BLE001 - the failure IS the finding
        counted = [f'raised {type(error).__name__}: {error}']
    want = sorted(f'browser/{family}/v1.json' for family in families)
    run('stage: a unit unlicensed at two families is counted under each', counted == want,
        None if counted == want else f'the unlicensed section counts it under {counted}, where {want}', check='stage.unlicensed_counts_every_family')


@check(tier='code', on=['src/main/corpus.py', 'src/main/validate_versions.py', 'src/main/validation_audit.py'], says=(
    'stage.a_held_item_is_valid_when_a_passing_staged_copy_supersedes_it',
    'stage.a_refusal_at_an_unlicensed_version_is_invalid',
))
def check_held_item_superseded(run) -> None:
    """A held item is valid when its held copy passes, or when the promote would replace that copy with a
    staged copy the rehearsal judged valid at this checkout's versions (issues/1233). Over a planted store
    and stage of claude API captures, under a schema requiring a key the held copies lack: the copy a
    passing staged copy extends is stated failing and superseded, never as a FAIL; one the staged copy
    would lose messages of, one whose staged copy is invalid, and one no copy is staged for, each FAIL."""
    import contextlib
    import io
    import tempfile
    import corpus
    import validate_versions
    from corpus import Judgement
    store = next(s for s in corpus.stores() if s.pipeline == 'browser' and s.provider == 'claude')
    conversation = lambda *uuids, **keys: json.dumps({'chat_messages': [{'uuid': u} for u in uuids], **keys})   # noqa: E731
    planted = {   # name: (held copy, staged copy or None, the staged copy's judgement)
        'extended':  (conversation('m1'), conversation('m1', 'm2', key=1), Judgement.UNLICENSED),
        'identical': (conversation('m1'), conversation('m1', key=1), Judgement.VALID),
        'losing':    (conversation('m1', 'm2'), conversation('m1', key=1), Judgement.VALID),
        'refused':   (conversation('m1'), conversation('m1', 'm2'), Judgement.INVALID),
        'unstaged':  (conversation('m1'), None, Judgement.VALID),
    }
    kept = {name: getattr(corpus, name) for name in ('STAGED', 'HELD', 'verdict', 'store_cache_of', 'SCHEMA_ROOT')}
    said: dict[str, str] = {}
    stated_in_status: object = None
    try:
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            held_root, stage_root, schema_dir = root / 'store', root / 'stage', root / 'schema' / 'browser' / 'claude' / 'apiConversation'
            schema_dir.mkdir(parents=True)
            (schema_dir / 'v1.json').write_text(json.dumps({'$schema': 'http://json-schema.org/draft-04/schema#', 'type': 'object', 'required': ['key']}))
            for name, (held, staged, _) in planted.items():
                for tier_root, body in ((held_root, held), (stage_root, staged)):
                    if body is not None:
                        (tier_root / store.input / name).mkdir(parents=True)
                        (tier_root / store.input / name / f'{name}.json').write_text(body)
            setattr(corpus, 'STAGED', stage_root)
            setattr(corpus, 'HELD', held_root)
            setattr(corpus, 'verdict', lambda unit: (planted[unit.address.name][2], f'judged {planted[unit.address.name][2].value}', None, ()))
            for name in planted:
                printed = io.StringIO()
                with contextlib.redirect_stdout(printed):
                    validate_versions.validate_versions(str(held_root / store.input / name / f'{name}.json'), str(schema_dir),
                                                        str(root / 'cache' / name / 'validation' / 'apiConversation'), name)
                said[name] = printed.getvalue()
            # the store's status states each held copy a passing staged copy supersedes, by the version it fails
            setattr(corpus, 'store_cache_of', lambda store: root / 'cache')
            setattr(corpus, 'SCHEMA_ROOT', str(root / 'schema'))
            rows = [corpus.Judged(u, corpus.relation(u)[0], '', planted[u.address.name][2], '') for u in corpus.select(stage_root, store)]
            stated_in_status = corpus.superseded_held(rows)
    finally:
        for name, value in kept.items():
            setattr(corpus, name, value)
    failing = {name for name, out in said.items() if f'FAIL: {name}:' in out}
    stated = {name for name, out in said.items() if 'does not validate at latest v1' in out and 'superseded by its staged copy' in out}
    want_failing, want_stated = {'losing', 'refused', 'unstaged'}, {'extended', 'identical'}
    held = failing == want_failing and stated == want_stated
    run('stage: a held item is valid when a passing staged copy supersedes its held copy, the held copy stated failing', held,
        None if held else f'FAIL for {sorted(failing)}, stated superseded for {sorted(stated)}, where FAIL for {sorted(want_failing)} '
        f'and superseded for {sorted(want_stated)}', check='stage.a_held_item_is_valid_when_a_passing_staged_copy_supersedes_it')
    want_status = {f'data/input/{store.input.as_posix()}/{store.globs[0].pattern}': {'fails apiConversation v1, superseded by its staged copy': 2}}
    run("stage: the store's status counts the held copies a passing staged copy supersedes, by the version each fails",
        stated_in_status == want_status, None if stated_in_status == want_status else f'it states {stated_in_status!r}, where {want_status!r}',
        check='stage.a_held_item_is_valid_when_a_passing_staged_copy_supersedes_it')

    # The verdict a staged copy is superseded by reads every family's recorded verdict before its licence: a
    # refusal at a version origin/main does not hold is INVALID, never an unlicensed pass, and a later
    # family's refusal is read past an earlier family's licence - the rehearsal record's own words, with
    # origin/main at v1 and this checkout at v2.
    record_of = lambda *verdicts: {'stamp': 's', 'units': {'x/u': {'digests': ['d'], 'verdicts': {   # noqa: E731
        family: {'version': version, 'datum_sha256': 'd', 'schema_sha256': version, 'verdict': said, 'reason': 'Valid!' if said == 'valid' else 'Validation error: y',
                 'path': None, 'schema_path': None, 'rule': None, 'holds': None} for family, version, said in verdicts}}}}
    unit = corpus.Unit(Path('x/u'), [], [], [], 'message-uuids', 'browser', 'claude',
                       families=('claude/apiConversation', 'claude/markdownConversation'))
    main = lambda pipeline, family: ('v1', 'v1')   # noqa: E731
    judged = lambda pipeline, family, version, schema_sha256: schema_sha256   # noqa: E731
    cases = {
        'refused at an unlicensed version': (record_of(('claude/apiConversation', 'v2', 'invalid')), Judgement.INVALID),
        "refused by a later family, past an earlier one's licence": (record_of(('claude/apiConversation', 'v2', 'valid'), ('claude/markdownConversation', 'v1', 'invalid')), Judgement.INVALID),
        'valid at an unlicensed version': (record_of(('claude/apiConversation', 'v2', 'valid'), ('claude/markdownConversation', 'v1', 'valid')), Judgement.UNLICENSED),
    }
    read = {what: corpus.verdict(unit, record, {'d'}, main, judged)[0] for what, (record, _) in cases.items()}
    wrong = {what: (got.value, cases[what][1].value) for what, got in read.items() if got is not cases[what][1]}
    run("stage: a staged copy's verdict reads every family's recorded refusal before its licence", not wrong,
        None if not wrong else '; '.join(f'{what} read {got}, where {want}' for what, (got, want) in wrong.items()),
        check='stage.a_refusal_at_an_unlicensed_version_is_invalid')


@check(tier='code', says=('stage.promote_runs_every_pipelines_promote',), on=['src/main/cli/stage', 'src/main/frontier.py', 'src/main/spell.py'])
def check_stage_promote(run) -> None:
    """corpus-yoga stage promote promotes every promotable staged unit with one command (issues/1203): it runs
    `corpus-yoga <pipeline> promote` for every pipeline bare corpus-yoga pipeline lists, --all where the verb
    declares it, in turn, never halting - a promote that leaves units staged is named in its verdict, which
    is DONE, exit 0; a noun with no pipeline, forge, is not run. The runner is a stand-in: the first command
    it is given exits 1, as a promote that leaves an unlicensed unit staged does. And the stage's acts offer
    it beside the noun's own promote, for a promotable unit of a pipeline."""
    import importlib.util
    import io
    from contextlib import redirect_stdout
    spec = importlib.util.spec_from_file_location('stage_noun', SRC / 'main' / 'cli' / 'stage' / 'stage.py')
    assert spec is not None and spec.loader is not None
    stage = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(stage)
    promote = getattr(stage, 'promote', None)
    ran: list[str] = []

    class Ran:
        def __init__(self, code: int) -> None:
            self.returncode = code

    def runner(argv, **_) -> Ran:
        ran.append(' '.join(['corpus-yoga', *argv[1:]]))
        return Ran(1 if len(ran) == 1 else 0)

    said = io.StringIO()
    code = None
    if promote is not None:
        with redirect_stdout(said):
            code = promote(runner)
    expected = ['corpus-yoga agent promote --all', 'corpus-yoga browser promote --all', 'corpus-yoga export promote', 'corpus-yoga indexing promote']
    verdict = said.getvalue().strip().splitlines()[-1] if said.getvalue().strip() else ''
    why = ('src/main/cli/stage/stage.py has no promote' if promote is None else
           f'it ran {ran}, where {expected}' if ran != expected else
           f'it exited {code}, where a promote leaving units staged halts nothing' if code != 0 else
           f'its verdict reads {verdict!r}, where DONE naming agent promote' if not (verdict.startswith('stage promote: DONE') and 'corpus-yoga agent promote --all' in verdict) else None)
    if why is None:
        import corpus
        from append_only import Relation
        store = next(s for s in corpus.stores() if s.pipeline == 'export')
        unit = corpus.Unit(store.input / 'data-2026-01-01-promotable', [store.input / 'data-2026-01-01-promotable'], [], [], 'atoms', 'export', None)
        offered = [act.line for act in corpus.acts_on_staged([corpus.Judged(unit, Relation.ABSENT, '', corpus.Judgement.VALID, '')], elsewhere=None)]
        if offered != ['corpus-yoga export promote', 'corpus-yoga stage promote']:
            why = f'a promotable export is offered {offered}, where its noun\'s promote and corpus-yoga stage promote'
    run("stage: one command runs every pipeline's promote in turn, never halting, names what one left staged, and is offered beside each noun's",
        why is None, why, check='stage.promote_runs_every_pipelines_promote')


@check(tier='code', says=('stage.export_is_one_unit',), on=['src/main/corpus.py', 'src/main/validation_audit.py', 'src/main/browser', 'src/main/export', 'src/main/agent'])
def check_export_one_folder(run) -> None:
    """A bulk export is one folder, data-<X>/, in the stage and the store alike (issues/1204): its manifest,
    where its capture kept one, stands within it as manifest.json, and the export is complete when it holds
    every member the manifest lists; an export with no manifest within - one from before, or held - reads
    complete, and a held one is owed its run like any unit. A manifest beside the folders is no export's.
    The fixture is synthetic - one export whole, one lacking a member its manifest lists, one with no manifest."""
    import json
    import tempfile
    import corpus
    import validation_audit
    store = next(s for s in corpus.stores() if s.pipeline == 'export')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        base = root / store.input
        listing = {'data_files': [{'category': 'conversations'}, {'category': 'memories'}]}
        for name, manifest, members in (('data-2026-01-01-whole', listing, ('conversations.json', 'memories.json')),
                                        ('data-2026-02-02-lacking', listing, ('conversations.json',)),
                                        ('data-2026-03-03-unrecorded', None, ('conversations.json',))):
            (base / name).mkdir(parents=True)
            for member in members:
                (base / name / member).write_text('[]')
            if manifest is not None:
                (base / name / 'manifest.json').write_text(json.dumps(manifest))
        (base / 'manifest-2026-04-04-beside.json').write_text(json.dumps(listing))
        got = sorted((unit.address.name, [m.name for m in unit.members], list(unit.missing)) for unit in corpus.select(root, store))
        owed = validation_audit.owed_units(store, root, root / 'cache')
    expected = [('data-2026-01-01-whole', ['data-2026-01-01-whole'], []),
                ('data-2026-02-02-lacking', ['data-2026-02-02-lacking'], ['memories.json']),
                ('data-2026-03-03-unrecorded', ['data-2026-03-03-unrecorded'], [])]
    owed_expected = {'data-2026-01-01-whole': 'unprocessed', 'data-2026-03-03-unrecorded': 'unprocessed'}
    why = (f'selected {got}, where the exports are {expected}' if got != expected else
           f'owed a run {owed}, where {owed_expected}' if owed != owed_expected else None)
    run('stage: a bulk export is one folder, its manifest within it, complete when it holds what the manifest lists, and owed its run in the store',
        why is None, why, check='stage.export_is_one_unit')


@check(tier='code', on=['src/main/validation_audit.py', 'src/main/corpus.py', 'src/main/append_only.py'], says=(
    'audit.counts_what_pipelines_were_shown',
    'audit.input_changed_since_output',
    'stage.empty_selection_is_incomplete',
    'stage.recapture_names_a_full_id',
    'stage.re_rendered_is_told_apart',
    'stage.re_rendered_promote_says_so',
    'stage.promote_counts_by_the_state_before_the_copy',
    'stage.rehearsal_offered_where_judged_elsewhere',
    'stage.states_are_told_apart',
))
def check_unit_state(run) -> None:
    """A staged unit is in one of eight states, and the stage's counts are of those states: promotable, re-rendered -
    the held unit by its measure, in other bytes - held already, invalid - a family gave its verdict against it -
    would lose - its relation would cost the held copy something, which the promote, asked,
    refuses - unlicensed - valid at a version origin/main does not hold - incomplete, and
    unjudged, the state before any verdict, whose remedy is a rehearsal. No status line
    prescribes a removal: a unit that would lose is the reader's to reconcile, an incomplete
    one the janitor's; and no state of a status is refused, since a status asks for no act."""
    import corpus
    from append_only import Relation
    state = getattr(corpus, 'state', None)
    judgement = getattr(corpus, 'Judgement', None)
    if state is None or judgement is None:
        run('stage: a unit not yet judged is counted unjudged, never held back', False,
            'src/main/corpus.py derives no state: its counts hold back whatever is not promotable',
            check='stage.states_are_told_apart')
        return
    whole = corpus.Unit(Path('a/b'), [Path('a/b')], [], [], 'prefix', 'browser', 'claude')
    lacking = corpus.Unit(Path('a/c'), [Path('a/c')], [], [], 'whole', 'export', None, missing=['x.json'])
    got = [state(lacking, Relation.ABSENT, judgement.UNJUDGED), state(whole, Relation.ABSENT, judgement.UNJUDGED),
           state(whole, Relation.EXTENDS, judgement.UNLICENSED), state(whole, Relation.DIVERGED, judgement.NONE),
           state(whole, Relation.ABSENT, judgement.VALID)]
    expected = ['incomplete', 'unjudged', 'unlicensed', 'would lose', 'promotable']
    run('stage: a unit not yet judged is counted unjudged, never held back', got == expected,
        None if got == expected else f'the states read {got}, where they are {expected}',
        check='stage.states_are_told_apart')
    prescribed = [line.strip() for line in (SRC / 'main' / 'corpus.py').read_text().splitlines()
                  if '→ run: rm' in line]
    run('stage: no status line prescribes a removal', not prescribed,
        None if not prescribed else f'src/main/corpus.py prints {prescribed[0]}', check='stage.states_are_told_apart')
    # A directory a store's selection names with no file under it has no payload (issues/988): an
    # interrupted capture leaves exactly this, and it is the janitor's, never a rehearsal's
    # input - held over a planted root, since the room's stage may hold none.
    import tempfile
    store = next(s for s in corpus.stores() if s.pipeline == 'browser' and s.provider == 'claude')
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        (root / store.input / 'empty').mkdir(parents=True)
        (root / store.input / 'full').mkdir(parents=True)
        (root / store.input / 'full' / 'full.json').write_text('{}')
        states = {u.address.name: state(u, Relation.ABSENT, judgement.UNJUDGED) for u in corpus.select(root, store)}
    ok = states.get('empty') == 'incomplete' and states.get('full') == 'unjudged'
    # A staged unit its measure finds identical to the held one, in other bytes, is re-rendered
    # (issues/1138): the conversation has not moved, and the state says so - held over a planted
    # stage and store of gemini units, whose measure is the turns.
    gemini = next(s for s in corpus.stores() if s.pipeline == 'browser' and s.provider == 'gemini')
    turn = '## Human ({n})\n\nask {n}\n\n---\n\n## Gemini ({n})\n\n* {sep}**answer {n}**\n\n---\n\n'
    page = lambda turns, sep: '# t\n\n' + ''.join(turn.format(n=n, sep=sep) for n in range(1, turns + 1))   # noqa: E731
    planted = {'re-rendered': (page(2, '\n'), page(2, '')), 'byte-equal': (page(2, ''), page(2, '')), 'grown': (page(2, ''), page(3, ''))}
    kept = {name: getattr(corpus, name) for name in ('STAGED', 'HELD')}
    try:
        with tempfile.TemporaryDirectory() as scratch:
            stage_root, store_root = Path(scratch) / 'stage', Path(scratch) / 'store'
            for name, (held, staged) in planted.items():
                for root, body in ((store_root, held), (stage_root, staged)):
                    (root / gemini.input / name).mkdir(parents=True)
                    (root / gemini.input / name / 't.md').write_text(body)
            setattr(corpus, 'STAGED', stage_root)
            setattr(corpus, 'HELD', store_root)
            told = {u.address.name: state(u, corpus.relation(u)[0], judgement.VALID) for u in corpus.select(stage_root, gemini)}
            judged = [corpus.Judged(u, corpus.relation(u)[0], '', judgement.VALID, '') for u in corpus.select(stage_root, gemini)]
            promotes = [act for act in corpus.acts_on_staged(judged) if ' promote' in act.line]
            unseen = [corpus.Judged(u, corpus.relation(u)[0], '', judgement.UNSEEN, '') for u in corpus.select(stage_root, gemini)][:1]
            refused = None
            try:
                rehearsals = [act for act in corpus.acts_on_staged(judged + unseen, elsewhere='deadbeef') if act.line.endswith(' --stage-rehearsal')]
            except TypeError as error:
                rehearsals, refused = [], f'raised {error}'
            kind = f'stage/data/input/{judged[0].unit.selection}' if judged else None
            # the promote over the same units, each judged valid: its verdict counts each by the state
            # it stood in before the copy (issues/1157)
            import contextlib
            import io
            kept_survey = corpus.survey
            setattr(corpus, 'survey', lambda selected=None: [corpus.Judged(u, corpus.relation(u)[0], '', judgement.VALID, 'valid')
                                                             for u in corpus.select(stage_root, gemini)])
            printed = io.StringIO()
            try:
                with contextlib.redirect_stdout(printed):
                    corpus.promote('browser', [])
            finally:
                setattr(corpus, 'survey', kept_survey)
            promoted = next((line.strip() for line in printed.getvalue().splitlines() if 'browser promote:' in line), '')
    finally:
        for name, value in kept.items():
            setattr(corpus, name, value)
    want = {'re-rendered': 're-rendered', 'byte-equal': 'held already', 'grown': 'promotable'}
    run('stage: a unit of the held turns in other bytes is re-rendered, told apart from one with new turns', told == want,
        None if told == want else f'the states read {told}, where they are {want}',
        check='stage.re_rendered_is_told_apart')
    import facts
    said = facts.Acts(tuple(promotes)).facts() if promotes else {}
    offered = next((by_would for by_line in said.values() for by_would in by_line.values()), None)
    want_offer = {kind: {'promotable': 1, 're-rendered': 1}}
    run("stage: the promote a status offers counts the re-rendered apart from the promotable", offered == want_offer,
        None if offered == want_offer else f'the promote is offered over {offered}, where it is {want_offer}',
        check='stage.re_rendered_promote_says_so')
    counted_before = 'promoted 2, of them re-rendered 1, held already 1,' in promoted
    run("stage: a promote counts each unit by the state it stood in before the copy", counted_before,
        None if counted_before else f'the promote over one re-rendered, one byte-equal and one grown unit ended {promoted!r}',
        check='stage.promote_counts_by_the_state_before_the_copy')
    # A verdict recorded at another commit than the checkout's is offered a rehearsal, valid or
    # invalid, saying the commit; one with no standing verdict says why (issues/1143).
    judged_at = getattr(corpus, 'judged_at', None)
    anchored = (judged_at({'commit': '2d5dfa86'}, '4f5b9b08e2a1'), judged_at({'commit': '2d5dfa86'}, '2d5dfa86c3d0'), judged_at(None, '2d5dfa86c3d0')) if judged_at else None
    said = facts.Acts(tuple(rehearsals)).facts()
    offered = refused or next((by_would for by_line in said.values() for by_would in by_line.values()), None)
    want_offer = {kind: {'judged at deadbeef': 2, 'unseen': 1}}   # the byte-equal unit is held already, and waits on no verdict
    ok_offer = anchored == ('2d5dfa86', None, None) and offered == want_offer
    run("stage: a rehearsal is offered for every unit judged at another commit than the checkout's that the store does not hold already, and says why", ok_offer,
        None if ok_offer else f'judged_at reads {anchored}, where (2d5dfa86, None, None); the rehearsal is offered over {offered}, where it is {want_offer}',
        check='stage.rehearsal_offered_where_judged_elsewhere')
    run('stage: a directory the selection names with no file under it is incomplete', ok,
        None if ok else f'the states read {states}, where an empty directory is incomplete and a full one unjudged',
        check='stage.empty_selection_is_incomplete')
    # A rehearsal passes over an incomplete unit and judges the rest (issues/996): the audit
    # counts as owed output only the units the pipelines were shown, so an empty directory
    # is never an input unprocessed - held over a planted root through the audit's own reader.
    import validation_audit as audit
    subjects = getattr(audit, 'input_subjects', None)
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        (root / store.input / 'empty').mkdir(parents=True)
        (root / store.input / 'full').mkdir(parents=True)
        (root / store.input / 'full' / 'full.json').write_text('{}')
        try:
            counted = subjects(store, root) if subjects else None
        except TypeError:
            counted = None                # the reader takes no root: it counts the room's input alone
    ok = counted == ['full']
    run('stage: the audit counts only the units a rehearsal shows the pipelines', ok,
        None if ok else f'the audit counts {counted}, where the whole unit alone is owed output',
        check='audit.counts_what_pipelines_were_shown')
    # An input whose output was built from other bytes is owed a run (issues/1005): the output
    # records the digest of what it was built from, and the audit holds it to the input now -
    # over a planted input and cache, in process.
    owed = getattr(audit, 'owed_units', None)
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch) / 'input'; cache = Path(scratch) / 'cache'
        for name, body, recorded in (('fresh', b'{"a": 1}', None), ('stale', b'{"a": 2}', 'other bytes'), ('unprocessed', b'{"a": 3}', 'absent')):
            (root / store.input / name).mkdir(parents=True); (root / store.input / name / f'{name}.json').write_bytes(body)
            if recorded != 'absent':
                (cache / name / 'validation').mkdir(parents=True)
        read = getattr(audit, '_listing', None)      # absent where a unit's record is of its captures alone
        held = {u.address.name: read(root, u) for u in corpus.select(root, store)} if read else {}
        for name, listing in (('fresh', held['fresh']), ('stale', 'other bytes')) if read else ():
            (cache / name / audit.BUILT).write_text(listing + '\n')
        found = owed(store, root, cache) if owed and read else None
    ok = found == {'stale': 'changed since its output', 'unprocessed': 'unprocessed'}
    run('audit: an input whose output was built from other bytes is owed a run', ok,
        None if ok else f'the audit owes {found}, where the stale and the unprocessed inputs alone are owed a run',
        check='audit.input_changed_since_output')
    # The capture an empty unit is offered again names the unit's directory as the id, and a
    # capture files under the full id (issues/990): so the offer stands only where the directory
    # is a full id of the provider's declared shape (issues/994) - a prefix-named directory, which
    # an interrupted capture of a typed prefix left, is the janitor's alone.
    recapture = getattr(corpus, 'recapture_of', None)
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        for name in ('d11565d6', 'd11565d6-640e-465a-9aca-b77a96404d49'):
            (root / store.input / name).mkdir(parents=True)
        offered = {u.address.name: (recapture(u) if recapture else None) for u in corpus.select(root, store)}
    full = 'corpus-yoga browser capture --provider claude --id d11565d6-640e-465a-9aca-b77a96404d49'
    ok = recapture is not None and offered.get('d11565d6') is None and offered.get('d11565d6-640e-465a-9aca-b77a96404d49') == full
    run('stage: an empty unit is offered its capture again only where its directory is a full id', ok,
        None if ok else f'the offers read {offered}, where a prefix-named directory gets none and a full-id one gets {full!r}',
        check='stage.recapture_names_a_full_id')


@check(tier='code', on=['src/main/corpus.py', 'src/main/pipeline.schema.json', 'src/main/browser', 'src/main/export', 'src/main/agent'],
       says=('store.each_chats_file_is_its_own',))
def check_each_chats_file_is_its_own(run) -> None:
    """Two units are duplicates only where they name the same datum (issues/1311): over a
    scratch root, one file of one name and content held for two chats - an upload, a presented
    file, a refusal - and one Doc version of one name and content held for two Docs, are no one's
    duplicate."""
    import tempfile
    import corpus
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        for species in ('uploaded-file', 'presented-file', 'download-refusal'):
            for chat in ('11111111-aaaa', '22222222-bbbb'):
                (root / 'claude' / 'chat' / species / chat).mkdir(parents=True)
                (root / 'claude' / 'chat' / species / chat / 'Screenshot-v1.png').write_bytes(b'same')
        for doc in ('33333333-cccc', '44444444-dddd'):
            version = root / 'claude' / 'chat' / 'exported-doc' / doc / 'rev-1'
            version.mkdir(parents=True)
            for name in ('readResponse.json', 'exportMetadata.json'):
                (version / name).write_text('{}')
        got = [f'{d.unit.address.as_posix()} {d.how} {d.holder.address.as_posix()}' for d in corpus.held_twice(root)]
    run("store: a file held for two chats, or a version for two Docs, is each one's own", not got,
        None if not got else '; '.join(got), check='store.each_chats_file_is_its_own')


@check(tier='code', on=['src/main/corpus.py', 'src/main/browser', 'src/main/export', 'src/main/agent'], says=(
    'store.held_twice_is_found',
    'store.surplus_is_found',
    'store.unit_names_its_kind',
))
def check_store(run) -> None:
    """A unit knows what it is called, and a unit another of its kind holds whole is found: over a scratch root, a session whose log is a prefix of the same
    session's under another project is contained, a session equal to the same session's
    under another project is identical, and what differs is neither."""
    import tempfile
    import corpus
    twice = getattr(corpus, 'held_twice', None)
    if twice is None:
        run('store: a unit another of its kind holds whole is found', False,
            'src/main/corpus.py relates a staged unit to the held one of its address and nothing else: '
            'one thing held at two addresses is found by no one', check='store.held_twice_is_found')
        return
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        store = root / 'claude' / 'code' / 'machine-transport' / 'a-room'
        for project, session, log in (('one', '11111111-aaaa', b'abc\n'), ('two', '11111111-aaaa', b'abc\ndef\n'),
                                      ('three', '22222222-bbbb', b'xyz\n'), ('four', '33333333-cccc', b'same\n'),
                                      ('five', '33333333-cccc', b'same\n')):
            (store / project).mkdir(parents=True)
            (store / project / f'{session}.jsonl').write_bytes(log)
        found = corpus.units(root)
        kinds = sorted({u.kind for u in found})
        run('store: a unit is called what its selection\'s declaration calls it', kinds == ['session'],
            None if kinds == ['session'] else f'the kinds read {kinds}', check='store.unit_names_its_kind')
        got = [(u.address.relative_to(store.relative_to(root)).as_posix(), h.address.relative_to(store.relative_to(root)).as_posix(), how)
               for u, h, how in ((d.unit, d.holder, d.how) for d in twice(root))]
    expected = [('four/33333333-cccc.jsonl', 'five/33333333-cccc.jsonl', 'identical'), ('one/11111111-aaaa.jsonl', 'two/11111111-aaaa.jsonl', 'contained')]
    run('store: a unit another of its kind holds whole is found', got == expected,
        None if got == expected else f'held twice read {got}', check='store.held_twice_is_found')
    # a file inside a held unit that its measure does not read is surplus (issues/833): iCloud's
    # conflict copy beside a capture
    extra = getattr(corpus, 'surplus', None)
    if extra is None:
        run('store: a file inside a held unit that its measure does not read is found', False,
            'src/main/corpus.py finds no file inside a held unit that no capture wrote', check='store.surplus_is_found')
        return
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        capture = root / 'claude' / 'chat' / 'API-capture' / 'aaaaaaaa-0000-4000-8000-000000000000'
        capture.mkdir(parents=True)
        (capture / 'aaaaaaaa-0000-4000-8000-000000000000.json').write_text('{}')
        (capture / 'aaaaaaaa-0000-4000-8000-000000000000 2.json').write_text('{}')
        got = sorted(rel.as_posix() for unit, rel in extra(root))
    expected = ['claude/chat/API-capture/aaaaaaaa-0000-4000-8000-000000000000/aaaaaaaa-0000-4000-8000-000000000000 2.json']
    run('store: a file inside a held unit that its measure does not read is found', got == expected,
        None if got == expected else f'surplus read {got}, where it is {expected}', check='store.surplus_is_found')


@check(tier='code', on=['src/main'], says=('facts.an_offer_counts_units_by_their_path',))
def check_offer_counts_units_by_path(run) -> None:
    """Every count of input units an offer gives is labelled by a path from the repository root, in
    the tier where the units it counts stand (issues/1326): a live session by its mount under
    ext/mnt, a staged unit under stage/data/input, a held one under data/input - over planted
    sessions, in each tier."""
    import subprocess
    import tempfile
    import corpus
    import live
    import tier
    import validation_audit
    judgement = corpus.Judgement
    pattern = 'claude/code/machine-transport/*/*/*.jsonl'
    ahead = live.Ahead('claude', 'session', 'aaaa0000', 'new', '10 bytes', '').facts()['act']
    said = {'ext/mnt': [ahead.acts_on]}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        session = Path('claude/code/machine-transport/reading-room/one/aaaa0000.jsonl')
        for under in ('stage/data/input', 'data/input'):
            (root / under / session).parent.mkdir(parents=True)
            (root / under / session).write_text('{}\n')
        kept = corpus.HELD, corpus.STAGED, tier.DATA
        try:
            corpus.HELD, corpus.STAGED, tier.DATA = root / 'data' / 'input', root / 'stage' / 'data' / 'input', root / 'data'
            staged = next(u for u in corpus.units(corpus.STAGED) if u.pipeline == 'agent')
            said['stage/data/input'] = [act.acts_on for state in (judgement.VALID, judgement.UNSEEN)
                                        for act in corpus.acts_on_staged([corpus.Judged(staged, corpus.Relation.ABSENT, '', state, '')], elsewhere=None)]
            said['data/input'] = [validation_audit.owed_by_selection('agent', corpus.pipelines()['agent'])]
        finally:
            corpus.HELD, corpus.STAGED, tier.DATA = kept
    wrong = [f'under {under} an offer counts {sorted(acts_on)}' for under, offers in said.items()
             for acts_on in offers or [{'nothing': 0}] if list(acts_on) != [f'{under}/{pattern}']]
    with tempfile.TemporaryDirectory() as scratch:
        clone, tree = Path(scratch) / 'clone', Path(scratch) / 'tree'
        tree.mkdir()
        subprocess.run(['git', 'init', '-q', str(clone)], check=True, env=planted_environment())
        (clone / 'draft.html').write_text('uncommitted')
        (tree / 'page.html').write_text('new')
        script = f'REPO_DIR={str(REPO_ROOT)!r}; for part in tier report send enact cli/site/landing; do source "$REPO_DIR/src/main/$part.sh"; done; landing "$@"'
        rows = subprocess.run(['bash', '-c', script, 'landing', str(clone), str(tree)], capture_output=True, text=True, env=planted_environment()).stdout
        status = subprocess.run([str(SRC / 'run_python_script.sh'), str(SRC / 'main' / 'cli' / 'site' / 'status.py')], input=rows, capture_output=True, text=True, cwd=REPO_ROOT, timeout=60).stdout
    # corpus-yoga site publish lists the rows' names as they stand, and the status labels by them
    named = [row.split('\t')[1] for row in rows.splitlines()]
    if named != [f'{clone}/page.html', f'{clone}'] or not all(f'{name}: ' in status for name in named):
        wrong.append(f"the site's landing names {named}, where the clone's path and each file's within it; the status said {status!r}")
    run('status: each offer counts input units by their path from the repository root, in the tier where they stand', not wrong,
        '; '.join(wrong) or None, check='facts.an_offer_counts_units_by_their_path')


@check(tier='code', on=['src/main/corpus.py', 'src/main/export/atoms.py', 'src/main/export/vintage.py'], says=(
    'store.export_is_held_within_a_later_one',
    'store.identical_exports_keep_the_newer',
    'store.an_export_alone_holding_a_chat_is_kept',
))
def check_export_atoms(run) -> None:
    """An earlier export is held whole within a later one by its atoms: over a
    scratch root, an export whose conversations, memories and users are all among a later
    export's is contained, and one holding a message the later lacks is not; a memory state
    the deposits hold counts for nothing the export must still hold. Of two exports holding the same
    conversations, the older by its name's vintage is the duplicate and the newer its holder (issues/1209),
    though the older's address sorts first. An export holding a chat a later one lacks is not contained by it,
    whether the chat holds a message or none (issues/1433)."""
    import json as json_
    import shutil
    import tempfile
    import corpus
    if 'atoms' not in corpus.MEASURE:
        run('store: an export is held whole within a later one by its atoms', False,
            'src/main/corpus.py relates two exports by the bytes of their trees alone: no earlier export is ever read as held within a later one',
            check='store.export_is_held_within_a_later_one')
        return
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch) / 'data' / 'input'
        bulk = root / 'claude' / 'chat' / 'bulk-export'
        account = '0fc4c1e0-4719-4e10-997a-697bf05599af'
        def export(name, convs, memory):
            d = bulk / name
            d.mkdir(parents=True)
            (d / 'conversations.json').write_text(json_.dumps(
                [{'uuid': c, 'name': c, 'summary': f's-{c}', 'chat_messages': [{'uuid': f'{c}-{i}'} for i in range(n)]} for c, n in convs]))
            (d / 'memories.json').write_text(json_.dumps({'account_uuid': account, 'note': memory}))
            (d / 'users.json').write_text(json_.dumps([{'uuid': 'u1', 'full_name': 'me'}]))
        export(f'data-{account}-1700000000-aaaaaaaa-2026-01-01-00-00-00', [('c1', 2)], 'early')
        export(f'data-{account}-1700000100-bbbbbbbb-2026-01-02-00-00-00', [('c1', 3), ('c2', 3)], 'later')
        export(f'data-{account}-1700000200-cccccccc-2026-01-03-00-00-00', [('c1', 4)], 'later')   # a message the second lacks, and lacking its c2
        deposits = root / 'claude' / 'chat' / 'memory-state'
        deposits.mkdir(parents=True)
        (deposits / '2026-01-01T000000Z.json').write_text(json_.dumps({'account_uuid': account, 'note': 'early'}))
        got = [(d.unit.address.name[-28:-20], d.holder.address.name[-28:-20], d.how) for d in corpus.held_twice(root)]
        for name in list(bulk.iterdir()):
            shutil.rmtree(name)
        export(f'data-{account}-1795788896-dddddddd-2026-11-27-14-15-37', [('c1', 2)], 'early')
        export(f'data-{account}-1795860771-eeeeeeee-2026-11-28-10-13-27', [('c1', 2)], 'early')
        same = [(d.unit.address.name[-28:-20], d.holder.address.name[-28:-20], d.how) for d in corpus.held_twice(root)]
        alone = {}
        for messages in (1, 0):
            for name in list(bulk.iterdir()):
                shutil.rmtree(name)
            export(f'data-{account}-1700000000-aaaaaaaa-2026-01-01-00-00-00', [('c1', 2), ('c2', messages)], 'early')
            export(f'data-{account}-1700000100-bbbbbbbb-2026-01-02-00-00-00', [('c1', 2), ('c3', 1)], 'early')
            for conversations in bulk.glob('*/conversations.json'):   # no summary, which is an atom of its own
                conversations.write_text(json_.dumps([{**c, 'summary': ''} for c in json_.loads(conversations.read_text())]))
            alone[messages] = [(d.unit.address.name[-28:-20], d.how) for d in corpus.held_twice(root)]
    expected = [('aaaaaaaa', 'bbbbbbbb', 'contained')]
    run('store: an export is held whole within a later one by its atoms', got == expected,
        None if got == expected else f'held twice read {got}', check='store.export_is_held_within_a_later_one')
    kept = [('dddddddd', 'eeeeeeee', 'identical')]
    run('store: of two exports holding the same conversations, the newer is kept', same == kept,
        None if same == kept else f'held twice read {same}, where the older is the duplicate and the newer its holder',
        check='store.identical_exports_keep_the_newer')
    run('store: an export is kept while it alone holds a chat, whether or not the chat holds a message', alone == {1: [], 0: []},
        None if alone == {1: [], 0: []} else f'by how many messages the chat holds, held twice read {alone}',
        check='store.an_export_alone_holding_a_chat_is_kept')


@check(tier='code', says=('agent.renamed_checkout_is_one_project', 'migration.a_halt_is_a_finding'),
       on=['src/main/cli/agent', 'rsc/naming/checkout_paths.csv', 'src/main/cli/migration'])
def check_renamed_checkout(run) -> None:
    """A checkout's former paths, rsc/naming/checkout_paths.csv, name one project: a copy
    writes a peer's session held under a former path's key under the current key, a capture
    reads a session the store holds under a former key as the one it holds (issues/1058); and a
    migration script that halts is a finding, never an act. The fixtures are synthetic: a peer's
    bundle and a store under temporary roots, and a halted script's bare run."""
    import tempfile
    import transport
    harness = transport.adapter('claude')
    assert harness is not None, 'transport serves no claude adapter'
    current, former = transport._checkout_keys()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bundle, live, outbox, held = root / 'bundle', root / 'live', root / 'outbox', root / 'store' / 'held'
        (bundle / former[0]).mkdir(parents=True)
        (bundle / former[0] / 'bbbbbbbb-0000-0000-0000-000000000000.jsonl').write_text('{"a": 1}\n')
        copying = getattr(harness, 'copy', None)
        if copying is not None:
            copying(bundle / former[0] / 'bbbbbbbb-0000-0000-0000-000000000000.jsonl', 'a-room', live, 'cccccccc-0000-0000-0000-000000000000')
        installed = sorted(p.relative_to(live).as_posix() for p in live.rglob('*.jsonl'))
        (held / former[1]).mkdir(parents=True)
        (held / former[1] / 'aaaaaaaa-0000-0000-0000-000000000000.jsonl').write_text('{"a": 1}\n')
        (live / current).mkdir(parents=True, exist_ok=True)
        (live / current / 'aaaaaaaa-0000-0000-0000-000000000000.jsonl').write_text('{"a": 1}\n')
        log = harness.capture_all(live, outbox, held)
        restaged = sorted(p.relative_to(outbox).as_posix() for p in outbox.rglob('*.jsonl')) if outbox.is_dir() else []
        same = installed == [f'{current}/cccccccc-0000-0000-0000-000000000000.jsonl'] and restaged == installed
        run("agent: a peer's session under a former path's key is copied under the current key, and a capture reads the store's copy under a former key",
            same, None if same else f'installed {installed}; the capture staged {restaged}, saying {log.facts()}',
            check='agent.renamed_checkout_is_one_project')

    import facts
    import importlib.util
    spec = importlib.util.spec_from_file_location('migration_status', SRC / 'main' / 'cli' / 'migration' / 'migration.py')
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    import standing
    halted_facts = migration.status_facts({'halting': (1, ['mv a b', 'FAIL: c and d both exist'])})
    offered, found = facts.now_of(halted_facts), getattr(standing, 'failing', lambda said: None)(facts.plain(halted_facts))
    finding = offered == {} and found == {'scripts': {'halting': {'halted': 'c and d both exist'}}}
    run('migration: a halted script is a finding - its FAIL a fact the room gathers, and no entry of now:, which holds acts alone', finding,
        None if finding else f'now: says {offered!r}; the findings gathered are {found!r}',
        check='migration.a_halt_is_a_finding')


@check(tier='code', says=('agent.offers_only_effective_acts', 'status.an_act_has_something_to_act_on', 'migration.merge_records_are_stripped'),
       on=['src/main/cli/agent', 'src/main/facts.py', 'rsc/migration'])
def check_effective_acts(run) -> None:
    """An act a status offers has something to act on (issues/1064): facts.would gives the act of
    what a dry run found, and none where it found nothing, and no act stands over nothing. The
    agent moves a session between rooms by copy alone (issues/1373), and declares no pull and no
    undo; and rsc/migration/1063.sh strips the merge records a room's memory index holds, its
    index lines kept (issues/1063)."""
    import importlib.util
    import os
    import shutil
    import subprocess
    import tempfile
    import facts
    import transport
    would = getattr(facts, 'would', None)
    orphan = '/'.join(('logs', 'site', 'one'))
    built = (would('corpus-yoga logs clean', {}), would('corpus-yoga logs clean', {orphan: 2})) if callable(would) else None
    try:
        facts.Would('corpus-yoga logs clean', {})
        empty = 'an act over nothing was built'
    except (AssertionError, ValueError):
        empty = None
    effective = built is not None and built[0] is None and built[1] == facts.Would('corpus-yoga logs clean', {orphan: 2}) and empty is None
    run('status: an act is built of what a dry run found, and none stands over nothing', effective,
        None if effective else 'src/main/facts.py has no would(line, found)' if built is None else f'would gave {built!r}; {empty}',
        check='status.an_act_has_something_to_act_on')
    verbs = sorted(d.stem for d in (SRC / 'main' / 'cli' / 'agent').glob('*.json') if d.stem != 'agent')
    undone = {'install', 'demerge', 'pull'} & set(verbs)
    run('agent: a session reaches another room as a copy alone, and the agent declares no install, no pull and no undo', 'copy' in verbs and not undone,
        None if 'copy' in verbs and not undone else f'the agent declares {verbs}', check='agent.offers_only_effective_acts')

    with tempfile.TemporaryDirectory() as tmp:
        checkout, projects = Path(tmp) / 'checkout', Path(tmp) / 'projects'
        for part in ('rsc/migration/step.sh', 'rsc/migration/1063.sh'):
            (checkout / part).parent.mkdir(parents=True, exist_ok=True)
            if (REPO_ROOT / part).is_file():
                shutil.copy2(REPO_ROOT / part, checkout / part)
        (checkout / 'machine-name.txt').write_text('room\n')
        mount = checkout / 'ext/mnt/claude/code/machine-transport'
        mount.mkdir(parents=True)
        (mount / 'room').symlink_to(projects)
        index = projects / '-p' / 'memory' / 'MEMORY.md'
        index.parent.mkdir(parents=True)
        index.write_text('- [mine](mine.md)\n<!-- merge:begin 2026-11-11T151001Z from=peer -->\n- [theirs](theirs.md)\n'
                         '<!-- merge:act new theirs.md sha=0 len=1 -->\n<!-- merge:end -->\n')
        script = checkout / 'rsc/migration/1063.sh'
        def ran(*flags: str) -> subprocess.CompletedProcess:
            if not script.is_file():
                return subprocess.CompletedProcess([str(script)], 127, '', 'rsc/migration/1063.sh is absent')
            return subprocess.run([str(script), *flags], capture_output=True, text=True, env={**os.environ, 'CORPUS_YOGA_ROOT': str(checkout)}, timeout=60)
        bare, applied, again = ran(), ran('--apply'), ran()
        stripped = (bare.returncode == 0 and len(bare.stdout.splitlines()) == 1 and applied.returncode == 0 and again.stdout == ''
                    and index.read_text() == '- [mine](mine.md)\n- [theirs](theirs.md)\n')
        run("migration: rsc/migration/1063.sh strips the merge records a memory index holds, its index lines kept - bare the step, applied, again nothing",
            stripped, None if stripped else f'bare said {bare.stdout!r} {bare.stderr!r}; applied said {applied.stdout!r} {applied.stderr!r}; '
            f'again said {again.stdout!r}; the index holds {index.read_text()!r}', check='migration.merge_records_are_stripped')


@check(tier='code', says=('python.bytecode_stands_under_pycache', 'migration.bytecode_leaves_src', 'cache.stale_bytecode_is_named'),
       on=['src/import_roots.sh', 'src/run_python_script.sh', 'corpus-yoga', 'rsc/migration', 'src/main/cli/cache', 'rsc/cache_io.csv'])
def check_bytecode(run) -> None:
    """Python's bytecode stands under pycache, never beside the sources nor in the cache (issues/1052,
    issues/1333): every python the launcher starts is given that prefix; rsc/migration/1052.sh
    discards the bytecode a room's src already holds and retires each directory that held nothing else; and bytecode
    under the prefix whose source no longer stands is an orphan the cache names. The fixtures are
    synthetic: a checkout with a src of its own, and a prefix under a temporary root."""
    import os
    import shutil
    import subprocess
    import sys
    import tempfile
    import cache_io
    asked = subprocess.run([str(REPO_ROOT / 'src' / 'run_python_script.sh'), '-c', 'import sys; print(sys.pycache_prefix)'],
                           capture_output=True, text=True, cwd=REPO_ROOT, env={**os.environ, 'CORPUS_YOGA_VENV': sys.prefix}, timeout=60)
    prefix = (REPO_ROOT / 'pycache').as_posix()
    given = asked.stdout.strip() == prefix
    run('python: every python the launcher starts keeps its bytecode under pycache', given,
        None if given else f'sys.pycache_prefix is {asked.stdout.strip() or asked.stderr.strip()[:120]!r}, where the prefix is {prefix}',
        check='python.bytecode_stands_under_pycache')

    with tempfile.TemporaryDirectory() as tmp:
        checkout = Path(tmp) / 'checkout'
        for part in ('rsc/migration/step.sh', 'rsc/migration/1052.sh'):
            (checkout / part).parent.mkdir(parents=True, exist_ok=True)
            if (REPO_ROOT / part).is_file():
                shutil.copy2(REPO_ROOT / part, checkout / part)
        def under_src(*parts: str) -> str:
            return '/'.join(('src', *parts))
        for held in (under_src('__pycache__', 'top.cpython-314.pyc'),
                     under_src('main', 'kept', '__pycache__', 'kept.cpython-314.pyc'), under_src('main', 'kept', 'kept.py'),
                     under_src('main', 'gone', '__pycache__', 'gone.cpython-314.pyc'),
                     under_src('main', 'gone', 'deeper', '__pycache__', 'deeper.cpython-314.pyc'), under_src('gen', 'made', 'made.txt')):
            (checkout / held).parent.mkdir(parents=True, exist_ok=True)
            (checkout / held).write_text('')
        script = checkout / 'rsc/migration/1052.sh'
        def ran(*flags: str) -> subprocess.CompletedProcess:
            if not script.is_file():
                return subprocess.CompletedProcess([str(script)], 127, '', 'rsc/migration/1052.sh is absent')
            return subprocess.run([str(script), *flags], capture_output=True, text=True, env={**os.environ, 'CORPUS_YOGA_ROOT': str(checkout)}, timeout=60)
        bare, applied, again = ran(), ran('--apply'), ran()
        left = sorted(p.relative_to(checkout).as_posix() for p in (checkout / 'src').rglob('*'))
        cleared = (bare.returncode == 0 and len(bare.stdout.splitlines()) == 6 and applied.returncode == 0 and again.stdout == ''
                   and left == [under_src('gen'), under_src('gen', 'made'), under_src('gen', 'made', 'made.txt'),
                                under_src('main'), under_src('main', 'kept'), under_src('main', 'kept', 'kept.py')])
        run("migration: rsc/migration/1052.sh discards the bytecode under src and retires each directory that held nothing else - bare the steps, applied, again nothing",
            cleared, None if cleared else f'bare said {bare.stdout!r} {bare.stderr!r}; applied said {applied.stdout!r} {applied.stderr!r}; '
            f'again said {again.stdout!r}; src holds {left}', check='migration.bytecode_leaves_src')

    with tempfile.TemporaryDirectory() as tmp:
        source, under = Path(tmp).resolve() / 'source', Path(tmp).resolve() / 'prefix'
        source.mkdir()
        (source / 'kept.py').write_text('')
        mirror = under / source.relative_to(source.anchor)
        mirror.mkdir(parents=True)
        for name in ('kept.cpython-314.pyc', 'gone.cpython-314.pyc'):
            (mirror / name).write_text('')
        (under / 'nowhere' / 'left').mkdir(parents=True)
        (under / 'nowhere' / 'left' / 'x.cpython-314.pyc').write_text('')
        found = sorted(p.relative_to(under).as_posix() for p in cache_io.stale_bytecode(under))
    wanted = sorted([(mirror / 'gone.cpython-314.pyc').relative_to(under).as_posix(), 'nowhere'])
    named = found == wanted
    run('cache: bytecode whose source no longer stands is an orphan - a file where its directory stands, the directory where it does not', named,
        None if named else f'named {found}, where the stale are {wanted}',
        check='cache.stale_bytecode_is_named')


@check(tier='code', says=('agent.status_counts_by_kind', 'tmp.run_file_stands_under_its_command', 'tmp.dead_run_file_is_named'),
       on=['src/main/cli/agent', 'src/main/tier.sh', 'src/main/cli/tmp', 'src'])
def check_screen_and_scratch(run) -> None:
    """The agent status counts what it holds by kind and names only what a reader acts on
    (issues/1004): sessions by room and provider - the per-session listing a verb of its own, list-sessions.
    A disposable file a script keeps stands directly under tmp/, named for the act the launcher
    dispatched, <command>.<verb>, or the running script where it dispatched none, then with the pid of
    the run that keeps it, through the tier's scratch_file and scratch_dir alone, no directory made
    for it to be left empty (issues/906, issues/1170); and the tmp noun names every entry under tmp/
    but a live run's own. The fixtures are synthetic."""
    import importlib.util
    import os
    import subprocess
    import sys
    import tempfile
    import cache_io
    tmp_spec = importlib.util.spec_from_file_location('tmp_noun', SRC / 'main' / 'cli' / 'tmp' / 'tmp.py')
    spec = importlib.util.spec_from_file_location('agent_status', SRC / 'main' / 'cli' / 'agent' / 'agent.py')
    assert spec is not None and spec.loader is not None
    agent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(agent)
    tally = getattr(agent, 'tally', None)
    verbs = sorted(d.stem for d in (SRC / 'main' / 'cli' / 'agent').glob('*.json') if d.stem != 'agent')
    counted = tally([('local', 'claude', 1_500_000), ('local', 'claude', 500_000), ('home-room', 'claude', 2_000_000)]) if callable(tally) else None
    human = cache_io.human
    same = (counted == {'local': {'claude': f'2 session(s), {human(2_000_000)}'}, 'home-room': {'claude': f'1 session(s), {human(2_000_000)}'}}
            and 'list-sessions' in verbs)
    run('agent: the status counts sessions by room and provider, and list-sessions lists each session',
        same, None if same else 'src/main/cli/agent/agent.py has no tally(sized)' if counted is None
        else f'sessions counted as {counted!r}; the agent declares {verbs}', check='agent.status_counts_by_kind')

    loose = sorted(f'{path.relative_to(REPO_ROOT)}:{number}' for path in SRC.rglob('*.sh') if path.name != 'tier.sh'
                   for number, line in enumerate(path.read_text().splitlines(), 1) if 'mktemp' in line and not line.lstrip().startswith('#'))
    placed: dict[str, object] = {}
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / 'probe.sh'
        script.write_text(f'source "{SRC}/main/tier.sh"; TMP_DIR="$PROBE_TMP"\n'
                          'f="$(scratch_file probe)"; d="$(scratch_dir probe)"; echo "$f"; echo "$d"; echo $$; [[ -f "$f" && -d "$d" ]]\n')
        for case, env, under in (('dispatched', {'CORPUS_YOGA_ACT': 'probe verb'}, 'probe.verb'), ('undispatched', {}, 'probe')):
            under_tmp = Path(tmp) / case
            under_tmp.mkdir()
            environment = {k: v for k, v in os.environ.items() if k != 'CORPUS_YOGA_ACT'} | env | {'PROBE_TMP': str(under_tmp)}
            made = subprocess.run(['bash', str(script)], capture_output=True, text=True, timeout=30, env=environment)
            lines = made.stdout.split()
            ok = (made.returncode == 0 and len(lines) == 3 and all(line.startswith(f'{under_tmp}/{under}.probe.{lines[2]}.') for line in lines[:2])
                  and sorted(p.name for p in under_tmp.iterdir() if p.is_dir() and not p.name.startswith(f'{under}.probe.')) == [])
            placed[case] = True if ok else f'{made.stdout!r} {made.stderr.strip()[:160]!r}'
    kept = not loose and all(v is True for v in placed.values())
    run('tmp: a disposable file a script keeps stands directly under tmp/, named <command>.<verb>, or <script> where no command dispatched it, then with its run\'s pid, through the tier\'s scratch_file and scratch_dir alone, no directory made for it',
        kept, None if kept else f'mktemp is called at {", ".join(loose)}' if loose else f'the tier made {placed}',
        check='tmp.run_file_stands_under_its_command')

    gone = subprocess.run([sys.executable, '-c', 'import os; print(os.getpid())'], capture_output=True, text=True, timeout=30).stdout.strip()
    found: list[str] | str = 'src/main/cli/tmp/tmp.py is absent'
    if tmp_spec is not None and tmp_spec.loader is not None and (SRC / 'main' / 'cli' / 'tmp' / 'tmp.py').is_file():
        tmp_noun = importlib.util.module_from_spec(tmp_spec)
        tmp_spec.loader.exec_module(tmp_noun)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for held in (f'probe.verb.live.{os.getpid()}.aaaaaa', f'probe.verb.left.{gone}.bbbbbb', f'probe.left.{gone}.cccccc',
                         f'probe.verb.work.{gone}.dddddd/file', 'forge/merge/a-worktree/file', 'stray.txt'):
                (root / held).parent.mkdir(parents=True, exist_ok=True)
                (root / held).write_text('')
            (root / 'status').mkdir()
            try:
                found = sorted(p.relative_to(root).as_posix() for p, _why in tmp_noun.orphans(root))
            except Exception as error:   # noqa: BLE001 - the failure IS the finding
                found = f'raised {type(error).__name__}: {error}'
    want = ['forge', f'probe.left.{gone}.cccccc', f'probe.verb.left.{gone}.bbbbbb', f'probe.verb.work.{gone}.dddddd', 'status', 'stray.txt']
    named = found == want
    run('tmp: every entry directly under tmp/ but a live run\'s own is an orphan - a working file or directory whose run is gone, and anything no run keeps',
        named, None if named else f'named {found}, where {want}', check='tmp.dead_run_file_is_named')


@check(tier='code', says=('command.a_moved_verb_is_a_fault', 'reference.pointer_reads_the_declared_lineage', 'migration.raise_bodies_stand_with_the_record',
                          'python.no_file_names_its_interpreter', 'python.the_venv_runs_every_script', 'requirements.only_the_parser_runtime_is_pinned'),
       on=['src', 'corpus-yoga', 'rsc/migration', 'pyrightconfig.json'])
def check_sweep(run) -> None:
    """What the reading of 2026-11-12 found (issues/1069), held: a word after a declared noun that
    is another noun's verb is a spelling fault; a pointer into a reference project resolves
    against the lineage its derivation declares; a raise keeps its body beside the act's record,
    and rsc/migration/1069.sh moves a room's bodies there; no python file opens with a shebang or is
    executable, which would start it outside the venv, and no shell script runs a python of the PATH, but
    where no venv need stand (issues/1449); and no requirement is pinned but the antlr runtime, which the generated parsers
    are generated for - every other takes the latest release, and its fixes with it. The
    migration's fixture is synthetic."""
    import importlib
    import importlib.util
    import os
    import re
    import shutil
    import subprocess
    import tempfile
    import factoring
    import latest
    spell = importlib.import_module('spell')
    said = {text: [fault for _spelling, fault in spell.mentions(text)] for text in
            ('`corpus-yoga reference promote` holds every lineage', 'corpus-yoga reference fetch records them', 'corpus-yoga reference says what differs')}
    moved = bool(said['`corpus-yoga reference promote` holds every lineage'][0]) and not any(said['corpus-yoga reference fetch records them']) and not any(said['corpus-yoga reference says what differs'])
    run("spelling: a word after a declared noun that is another noun's verb is a fault, and prose after a noun is not", moved,
        None if moved else f'the mentions read as {said!r}', check='command.a_moved_verb_is_a_fault')

    read = getattr(latest, 'reference_file', None)
    pointed = read(factoring.SNAPSHOT_DIR) if callable(read) else latest.latest_file(factoring.SNAPSHOT_DIR)
    declared = callable(read) and pointed == factoring.WITNESS
    run('reference: a pointer into a reference project resolves against the lineage its derivation declares', declared,
        None if declared else 'src/main/latest.py has no reference_file(directory)' if not callable(read) else f'it resolves {pointed}, where the derivation declares {factoring.WITNESS}',
        check='reference.pointer_reads_the_declared_lineage')

    raise_at = importlib.util.spec_from_file_location('forge_raise', SRC / 'main' / 'cli' / 'forge' / 'raise.py')
    assert raise_at is not None and raise_at.loader is not None
    raising = importlib.util.module_from_spec(raise_at)
    raise_at.loader.exec_module(raising)
    import tier
    kept = raising.RECORD == tier.LOGS_ROOT / 'forge' / 'raise' and not raising.RECORD.is_relative_to(tier.TMP)
    with tempfile.TemporaryDirectory() as tmp:
        checkout = Path(tmp) / 'checkout'
        for part in ('rsc/migration/step.sh', 'rsc/migration/1069.sh'):
            (checkout / part).parent.mkdir(parents=True, exist_ok=True)
            if (REPO_ROOT / part).is_file():
                shutil.copy2(REPO_ROOT / part, checkout / part)
        old, new = checkout / 'tmp' / 'forge' / 'raise', checkout / 'tmp' / 'logs' / 'forge' / 'raise'
        old.mkdir(parents=True)
        new.mkdir(parents=True)
        (old / '2026-11-11T134619Z.md').write_text('a body\n')
        (new / '2026-11-11T134618Z.log').write_text('its record\n')
        script = checkout / 'rsc/migration/1069.sh'
        def ran(*flags: str) -> subprocess.CompletedProcess:
            if not script.is_file():
                return subprocess.CompletedProcess([str(script)], 127, '', 'rsc/migration/1069.sh is absent')
            return subprocess.run([str(script), *flags], capture_output=True, text=True, env={**os.environ, 'CORPUS_YOGA_ROOT': str(checkout)}, timeout=60)
        bare, applied, again = ran(), ran('--apply'), ran()
        stands = sorted(p.name for p in new.iterdir()) if new.is_dir() else []
        moved_bodies = (bare.returncode == 0 and len(bare.stdout.splitlines()) == 2 and applied.returncode == 0 and again.stdout == ''
                        and stands == ['2026-11-11T134618Z.log', '2026-11-11T134619Z.md'] and not old.exists())
    run("migration: a raise keeps its body under logs/forge/raise, and rsc/migration/1069.sh moves a room's bodies there and retires tmp/forge/raise",
        kept and moved_bodies, None if kept and moved_bodies else f'a raise keeps its body under {raising.RECORD}; bare said {bare.stdout!r} {bare.stderr!r}; '
        f'applied said {applied.stdout!r} {applied.stderr!r}; again said {again.stdout!r}; the record holds {stands}', check='migration.raise_bodies_stand_with_the_record')

    listed = [row.split('\t', 1) for row in subprocess.run(['git', 'ls-files', '-s', '--', 'src', 'rsc/migration', 'corpus-yoga'], capture_output=True, text=True, cwd=REPO_ROOT, timeout=60).stdout.splitlines()]
    held = {name: mode.startswith('100755') for mode, name in listed if (REPO_ROOT / name).is_file()}
    direct = sorted(name for name, executable in held.items() if name.endswith('.py') and (executable or (REPO_ROOT / name).read_bytes()[:2] == b'#!'))
    run('python: no python file opens with a shebang or is executable - src/run_python_script.sh starts each', not direct,
        None if not direct else f'{len(direct)} file(s) could be started outside the venv - {", ".join(direct[:5])}', check='python.no_file_names_its_interpreter')

    # each line of a shell script that names python3, by a part of it, and why it may
    before_the_venv = {
        ('corpus-yoga', '== walkthrough ]] && command -v python3'): 'whether the walk can run where no venv stands',
        ('corpus-yoga', 'set -- python3 '): 'the walk, where no venv stands',
        ('src/main/cli/status/status.sh', 'else command -v python3; fi'): 'the report, where no venv stands',
        ('src/main/cli/status/status.sh', 'if command -v python3 &>/dev/null; then'): 'the report says whether it is there',
        ('src/main/cli/status/status.sh', 'ok python3 "'): 'the report says its version',
        ('src/main/cli/status/status.sh', 'bad "python3 / installed"'): 'the report says it is not there',
        ('src/main/cli/status/status.sh', 'python3 -m venv '): 'the mint',
    }
    of_the_path = re.compile(r"""python3|(?<![\w./$"-])python(?=\s+(?:["'$./]|-[cm]\b))""")
    named = [(name, number, line.strip()) for name in held if name.endswith('.sh') or name == 'corpus-yoga'
             for number, line in enumerate((REPO_ROOT / name).read_text().splitlines(), 1)
             if not line.lstrip().startswith('#') and of_the_path.search(line)]
    unruled = [f'{name}:{number}' for name, number, line in named if not any(at == name and part in line for at, part in before_the_venv)]
    stale = [f'{at}: {part}' for at, part in before_the_venv if sum(name == at and part in line for name, _number, line in named) != 1]
    run('python: every shell script runs the python of the venv, but where no venv need stand', not unruled and not stale,
        None if not unruled and not stale else f'{len(unruled)} line(s) name the python of the PATH - {", ".join(unruled)}; {len(stale)} exception(s) match no one line - {"; ".join(stale)}',
        check='python.the_venv_runs_every_script')

    required = [line.strip() for line in (SRC / 'requirements.txt').read_text().splitlines() if line.strip() and not line.startswith('#')]
    pinned = sorted(line.split('==')[0] for line in required if '==' in line)
    ruled = pinned == ['antlr4-python3-runtime']
    run('requirements: no requirement is pinned but the antlr runtime the parsers are generated for', ruled,
        None if ruled else f'src/requirements.txt pins {", ".join(pinned) or "nothing"}, where only antlr4-python3-runtime is pinned - every other takes the latest release',
        check='requirements.only_the_parser_runtime_is_pinned')


@check(tier='code', says=('agent.each_room_keeps_its_own_memory',), on=['src/main/cli/agent'])
def check_rooms_settle_each_with_its_own_memory(run) -> None:
    """Two rooms that capture and copy each other's session settle with no conflict, each room's
    memory its own (issues/1090): a copy writes none of the other room's memory, and a capture
    stages none, an edit included; the rooms hold two sessions, each its own to continue, and once
    captured the store's live reading offers neither room a capture (issues/1077). The fixtures
    are synthetic: two rooms' live stores and their store dirs under a temporary root."""
    import tempfile
    import live
    import transport
    harness = transport.adapter('claude')
    assert harness is not None, 'transport serves no claude adapter'
    project = '-'.join(('', 'Users', 'someone', 'dev', 'project'))   # a project key, as the harness finds them
    session = 'aaaaaaaa-0000-0000-0000-000000000000.jsonl'
    def tree(root: Path) -> dict[str, str]:
        return {p.relative_to(root).as_posix(): p.read_text() for p in sorted(root.rglob('*')) if p.is_file()}
    def captured(root: Path) -> int:
        """Each room captured into its store dir, twice, the second changing nothing: the conflicts, or one where it did."""
        conflicts = 0
        for room in ('a', 'b'):
            conflicts += harness.capture_all(root / room / 'live', root / 'store' / room, root / 'store' / room).conflicts
        before = tree(root)
        for room in ('a', 'b'):
            conflicts += harness.capture_all(root / room / 'live', root / 'store' / room, root / 'store' / room).conflicts
        return conflicts + (tree(root) != before)
    def offered(root: Path) -> dict[str, list]:
        """What the store's live reading of each room offers to capture: (session, state) pairs."""
        return {room: [(r.name, r.state) for r in live.sessions('claude', harness, root / room / 'live',
                                                                 {'staged': root / 'stage' / room, 'held': root / 'store' / room})
                       if r.facts()['act'] is not None] for room in ('a', 'b')}
    def memories(root: Path) -> dict[str, dict[str, dict[str, str]]]:
        """Each room's memory, live and in its store dir."""
        return {room: {'live': tree(root / room / 'live' / project / 'memory'), 'store': tree(root / 'store' / room / project / 'memory')}
                for room in ('a', 'b')}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for room in ('a', 'b'):
            memory = root / room / 'live' / project / 'memory'
            memory.mkdir(parents=True)
            (memory / 'x.md').write_text(f'the fact, as {room} holds it\n')
        (root / 'a' / 'live' / project / session).write_text('{"n": 1}\n')
        conflicts = captured(root)
        copied = getattr(harness, 'copy', lambda *_: None)(root / 'store' / 'a' / project / session, 'a', root / 'b' / 'live', session.removesuffix('.jsonl').replace('a', 'b'))
        conflicts += captured(root)
        held = memories(root)
        kept = copied is not None and conflicts == 0 and held == {room: {'live': {'x.md': f'the fact, as {room} holds it\n'}, 'store': {}} for room in ('a', 'b')}
        run("agent: two rooms, one continuing a copy of the other's session, settle with no conflict, each room's memory its own and none in the store",
            kept, None if kept else f'{conflicts} conflict(s), the copy at {copied}, holding {held}', check='agent.each_room_keeps_its_own_memory')
        (root / 'a' / 'live' / project / 'memory' / 'x.md').write_text('the fact, as a has rewritten it\n')
        for room in ('a', 'b'):
            for log in (root / room / 'live' / project).glob('*.jsonl'):
                with log.open('a') as fh:
                    fh.write(f'{{"{room}": 2}}\n')
        conflicts = captured(root)
        held = memories(root)
        edited = (conflicts == 0 and held == {'a': {'live': {'x.md': 'the fact, as a has rewritten it\n'}, 'store': {}},
                                              'b': {'live': {'x.md': 'the fact, as b holds it\n'}, 'store': {}}})
        run("agent: a fact one room edits stays that room's, reaching no store and no other room, with no conflict",
            edited, None if edited else f'{conflicts} conflict(s), holding {held}', check='agent.each_room_keeps_its_own_memory')
        apart, sessions = offered(root), sorted(p.relative_to(root / 'store').as_posix() for p in (root / 'store').glob('*/*/*.jsonl'))
        quiet = apart == {'a': [], 'b': []} and len(sessions) == 2 and len({Path(name).name for name in sessions}) == 2
        run("agent: once each room has continued its own, the store holds two sessions and its live reading offers neither room a capture",
            quiet, None if quiet else f'the store holds {sessions}; the live reading offers {apart}', check='agent.each_room_keeps_its_own_memory')


@check(tier='code', says=('site.an_unprojected_corpus_page_is_a_fact', 'report.an_effect_line_names_a_declared_act'),
       on=['src/main/cli/site', 'src/main/facts.py', 'src/main/report.sh', 'src/main'])
def check_effect_lines_and_unprojected_page(run) -> None:
    """A room with no projected corpus has no corpus page to build: the site status says so as a
    fact, never as a finding, as the build skips, stated - so that a rehearsal of an empty stage
    passes where the code is sound (issues/1090); and with a corpus, an unbuilt page is a step not
    yet taken, said with what it waits on or its build, since no run builds it (issues/1125). And every effect line names its
    act from the act's declaration, facts.act or the shell's act: a verb no declaration holds
    raises, and no source types `<noun> <verb>: DONE` or `NOT DONE` by hand, so that a renamed
    noun strands no effect line, as `model derive` was stranded after the metamodel's rename, and
    `model accept` after it in an f-string the plain pattern could not see (issues/1106)."""
    import re
    import subprocess
    import facts
    def said(rows: str) -> str:
        return subprocess.run([str(SRC / 'run_python_script.sh'), str(SRC / 'main' / 'cli' / 'site' / 'status.py')], input=rows,
                              capture_output=True, text=True, cwd=REPO_ROOT, timeout=60).stdout
    bare, built = said('corpus\tunprojected\nindex\tABSENT\n'), said('index\tABSENT\n')
    fact = ('FAIL' not in bare and 'unbuilt - no projected corpus to build it from' in bare
            and 'FAIL' not in built and 'absent - the corpus page is unbuilt' in built)
    run('site: an absent corpus page is a fact, with no projected corpus and with one', fact,
        None if fact else f'unprojected said {bare!r}; projected said {built!r}', check='site.an_unprojected_corpus_page_is_a_fact')
    builder = getattr(facts, 'act', None)
    named = None
    refused = False
    if callable(builder):
        named = builder('metamodel', 'derive')
        try:
            builder('model', 'derive')
        except KeyError:
            refused = True
    word = r"(?:[a-z-]+|\{[^}]+\}|\$\{?\w+\}?)"   # a word, or a placeholder an f-string or the shell fills in
    typed = re.compile(r"[\"'`]" + word + " " + word + r": (NOT )?DONE")
    hand = [f'{path.relative_to(REPO_ROOT)}:{number}' for path in sorted((SRC / 'main').rglob('*')) if path.suffix in ('.py', '.sh') and path.is_file()
            for number, line in enumerate(path.read_text().splitlines(), 1) if typed.search(line)]
    declared = named == 'metamodel derive' and refused and not hand
    run('report: every effect line names its act from the declaration, and no source types one', declared,
        None if declared else f'facts.act gave {named!r}, refusing an undeclared verb: {refused}; typed by hand at {len(hand)} line(s): {", ".join(hand[:6])}',
        check='report.an_effect_line_names_a_declared_act')


@check(tier='code', says=('migration.no_step_touches_the_cache',), on=['rsc/migration/step.sh'])
def check_migration_leaves_the_cache(run) -> None:
    """No migration moves or discards anything under a cache (issues/1333): every subtree there is
    rebuildable, so what a former layout left is residue for corpus-yoga cache clean. Each step
    rsc/migration/step.sh declares refuses a path with a cache segment - the room's, the stage's
    or a former tmp/cache - before it looks at what stands there, with a planted file at each, and
    leaves it standing. The fixture is synthetic: one script per step, in a room of its own."""
    import os
    import shutil
    import subprocess
    import tempfile
    steps = {'move': ('{path}', 'elsewhere'), 'fold': ('{path}', 'elsewhere'), 'discard': ('{path}',), 'dispose': ('{path}',),
             'strip': ('{path}', 'x'), 'sever': ('{path}',), 'retire': ('{path}',)}
    paths = ('cache/site/a', 'stage/cache/pipeline/a', 'tmp/cache/python/a', 'stage/scratch/tmp/cache/a')
    wrong = []
    with tempfile.TemporaryDirectory() as tmp:
        checkout = Path(tmp)
        (checkout / 'rsc' / 'migration').mkdir(parents=True)
        shutil.copy2(REPO_ROOT / 'rsc' / 'migration' / 'step.sh', checkout / 'rsc' / 'migration' / 'step.sh')
        for path in paths:
            (checkout / path).mkdir(parents=True)
            (checkout / path / 'held').write_text('planted\n')
        for step, arguments in steps.items():
            for path in paths:
                script = checkout / 'rsc' / 'migration' / '9999.sh'
                called = ' '.join(argument.format(path=path) for argument in arguments)
                script.write_text(f'#!/usr/bin/env bash\nset -euo pipefail\nsource "${{BASH_SOURCE[0]%/*}}/step.sh"\n{step} {called}\n')
                script.chmod(0o755)
                got = subprocess.run([str(script), '--apply'], capture_output=True, text=True, env={**os.environ, 'CORPUS_YOGA_ROOT': str(checkout)}, timeout=60)
                if got.returncode == 0 or 'FAIL' not in got.stderr or not (checkout / path / 'held').is_file():
                    wrong.append(f'{step} {called}: exit {got.returncode}, said {(got.stdout + got.stderr).strip()!r}')
    run('migration: every step rsc/migration/step.sh declares refuses a path under a cache, and leaves it standing', not wrong,
        '; '.join(wrong) or None, check='migration.no_step_touches_the_cache')


@check(tier='code', says=('migration.scripts_run_in_merge_order',), on=['src/main/cli/migration', 'rsc/migration'])
def check_migration_merge_order(run) -> None:
    """The scripts under rsc/migration have one order, merge order (issues/1094): rsc/migration/1063.sh,
    which main held at 1881e5f1, before rsc/migration/1052.sh, held at 556b13c8 after it, whatever
    their names sort as. The status says a script after one that halts as waiting on it, with no
    act; and the apply runs every script with --apply in that order and runs none after the first
    that halts. The fixtures are synthetic: three bare runs, and three scripts of a room of their own."""
    import importlib.util
    import tempfile
    def loaded():
        spec = importlib.util.spec_from_file_location('migration_order', SRC / 'main' / 'cli' / 'migration' / 'migration.py')
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    migration = loaded()
    order = [script.stem for script in migration.scripts()]
    merged = '1063' in order and '1052' in order and order.index('1063') < order.index('1052')
    run('migration: the scripts run in merge order, rsc/migration/1063.sh before rsc/migration/1052.sh', merged,
        None if merged else f'the scripts run as {order}', check='migration.scripts_run_in_merge_order')
    said = migration.status_facts({'first': (0, ['mv a b']), 'second': (1, ['FAIL: c and d both exist']), 'third': (0, ['mv e f'])}).scripts
    third = said['third']
    waits = getattr(third, 'waiting', None) is not None and third.act is None and not third.steps
    run('migration: the status says a script after one that halts as waiting on it, with no act', waits,
        None if waits else f'the status said {third!r}', check='migration.scripts_run_in_merge_order')
    with tempfile.TemporaryDirectory() as tmp:
        room = Path(tmp)
        (room / 'rsc' / 'migration').mkdir(parents=True)
        scripts = []
        for name, body in (('1', 'echo "touch one"; [[ "${1-}" == --apply ]] && touch one; exit 0'),
                           ('2', 'echo "FAIL: two and its pair both exist" >&2; exit 1'),
                           ('3', 'echo "touch three"; [[ "${1-}" == --apply ]] && touch three; exit 0')):
            script = room / 'rsc' / 'migration' / f'{name}.sh'
            script.write_text('#!/usr/bin/env bash\ncd "$(dirname "$0")/../.."\n' + body + '\n')
            script.chmod(0o755)
            scripts.append(script)
        migration = loaded()
        setattr(migration, 'REPO', room)
        setattr(migration, 'scripts', lambda: scripts)
        code = migration.apply()
        stopped = code == 1 and (room / 'one').is_file() and not (room / 'three').exists()
    run('migration: the apply runs every script in order and none after the first that halts', stopped,
        None if stopped else f'it exits {code}; one {"stands" if (room / "one").is_file() else "is absent"}, three {"stands" if (room / "three").exists() else "is absent"}',
        check='migration.scripts_run_in_merge_order')


@check(tier='code', says=('migration.every_script_changes_nothing_twice',), on=['rsc/migration', 'src/main/cli/migration'])
def check_migration_idempotent(run) -> None:
    """Every script under rsc/migration changes nothing when it runs a second time (issues/1093): a
    room planted with what each script moves - a merge record in a live memory index, bytecode under src, a raise body at its former home, an agent memory
    folder in the store and the stage - applied in merge order, then applied again: the second
    pass prints no step, exits as the first did, and changes no file. The fixture is synthetic."""
    import importlib.util
    import os
    import shutil
    import subprocess
    import tempfile
    spec = importlib.util.spec_from_file_location('migration_twice', SRC / 'main' / 'cli' / 'migration' / 'migration.py')
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    order = [script.name for script in migration.scripts()]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        checkout, home = root / 'checkout', root / 'home'
        for part in [f'rsc/migration/{name}' for name in ['step.sh', *order]]:
            (checkout / part).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO_ROOT / part, checkout / part)
        (checkout / 'machine-name.txt').write_text('room\n')
        projects = home / 'projects'
        (checkout / 'ext/mnt/claude/code/machine-transport').mkdir(parents=True)
        (checkout / 'ext/mnt/claude/code/machine-transport/room').symlink_to(projects)
        planted = {f'{projects}/-p/memory/MEMORY.md': '- [a fact](a.md)\n<!-- merge: from home-room -->\n',
                   f'{projects}/-p/cccccccc.jsonl': '{}\n',
                   f'{checkout}/src/__pycache__/a.cpython-314.pyc': '', f'{checkout}/src/main/gone/__pycache__/b.cpython-314.pyc': '',
                   f'{checkout}/tmp/forge/raise/body.md': 'a body\n',
                   f'{checkout}/data/input/claude/code/machine-transport/room/p/memory/x.md': 'a fact\n',
                   f'{checkout}/tmp/stage/input/claude/code/machine-transport/room/p/memory/x.md': 'a fact\n'}
        for path, text in planted.items():
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(text)
        env = {**os.environ, 'HOME': str(home), 'CORPUS_YOGA_ROOT': str(checkout)}
        def state() -> dict[str, str]:
            return {p.relative_to(root).as_posix(): ('-> ' + os.readlink(p)) if p.is_symlink() else p.read_text() if p.is_file() else '/'
                    for p in sorted(root.rglob('*')) if 'rsc' not in p.relative_to(root).parts}
        def applied() -> list[tuple[str, int, str]]:
            out = []
            for name in order:
                done = subprocess.run([str(checkout / 'rsc/migration' / name), '--apply'], capture_output=True, text=True, env=env, cwd=checkout, timeout=60)
                out.append((name, done.returncode, (done.stdout + done.stderr).strip()))
            return out
        first = applied()
        after = state()
        second = applied()
        moved = [name for name, code, said in first if said]
        again = [(name, code, said) for name, code, said in second if code != 0 or said]
        unchanged = state() == after
        twice = all(code == 0 for _name, code, _said in first) and not again and unchanged and bool(moved)
    run('migration: every script applied a second time, in merge order over a planted room, prints no step and changes nothing', twice,
        None if twice else f'the first pass said {[(n, c, s[:160]) for n, c, s in first]}; the second {[(n, c, s[:160]) for n, c, s in again]}; '
        f'the room {"is unchanged" if unchanged else "changed"} between them', check='migration.every_script_changes_nothing_twice')


@check(tier='code', says=('migration.status_relays_each_step',), on=['src/main/cli/migration'])
def check_migration_status_relays_steps(run) -> None:
    """corpus-yoga migration's status says each pending step as the line its script prints for it
    bare, and a halted script's steps before the halt with what it said there: the checkout runs
    corpus-yoga commands only, so the status is where a reader sees what the apply would take
    (issues/1090). The fixture is synthetic: two scripts' bare runs."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('migration_status', SRC / 'main' / 'cli' / 'migration' / 'migration.py')
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    said = migration.status_facts({'first': (0, ['mv a b', 'rm c']), 'second': (1, ['mv d e', 'FAIL: f and g both exist'])}).scripts
    pending, halted = said['first'], said['second']
    relayed = pending.steps == ['mv a b', 'rm c'] and halted.steps == ['mv d e']
    run("migration: the status says each pending step as its script's line, a halted script's steps before the halt included", relayed,
        None if relayed else f'the status said {pending.steps!r} and {halted.steps!r}', check='migration.status_relays_each_step')


@check(tier='code', says=('migration.agent_memory_is_disposed',), on=['rsc/migration/step.sh', 'rsc/migration/1090.sh'])
def check_agent_memory_disposed(run) -> None:
    """rsc/migration/1090.sh disposes of the agent memory the store and the stage hold (issues/1090):
    bare, one line per memory directory, its file count and bytes - the disposal record a
    reader reviews before the apply; applied, each directory goes and its line is the log's;
    again, nothing. The sessions beside it stay. The fixture is synthetic: a checkout with a
    store and a stage of its own."""
    import os
    import shutil
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        checkout = Path(tmp) / 'checkout'
        for part in ('rsc/migration/step.sh', 'rsc/migration/1090.sh'):
            (checkout / part).parent.mkdir(parents=True, exist_ok=True)
            if (REPO_ROOT / part).is_file():
                shutil.copy2(REPO_ROOT / part, checkout / part)
        store = checkout / 'data/input/claude/code/machine-transport/here'
        stage = checkout / 'tmp/stage/input/claude/code/machine-transport/here'
        for root in (store, stage):
            (root / 'p' / 'memory').mkdir(parents=True)
            (root / 'p' / 'aaaaaaaa.jsonl').write_text('{}\n')
            (root / 'p' / 'memory' / 'kept.md').write_text('a fact\n')
        (store / 'q' / 'memory').mkdir(parents=True)
        (store / 'q' / 'memory' / 'unwritten.md').write_text('a fact no session wrote\n')
        script = checkout / 'rsc/migration/1090.sh'
        def ran(*flags: str) -> subprocess.CompletedProcess:
            if not script.is_file():
                return subprocess.CompletedProcess([str(script)], 127, '', 'rsc/migration/1090.sh is absent')
            return subprocess.run([str(script), *flags], capture_output=True, text=True, env={**os.environ, 'CORPUS_YOGA_ROOT': str(checkout)}, timeout=60)
        bare, applied, again = ran(), ran('--apply'), ran()
        left = sorted(p.relative_to(checkout).as_posix() for p in checkout.rglob('memory') if p.is_dir())
        sessions = sorted(p.relative_to(checkout).as_posix() for p in checkout.rglob('*.jsonl'))
        record = bare.stdout.splitlines()
        disposed = (bare.returncode == 0 and bare.stderr == '' and len(record) == 3
                    and record == ['rm -r data/input/claude/code/machine-transport/here/p/memory - 1 file(s), 7 bytes',
                                   'rm -r data/input/claude/code/machine-transport/here/q/memory - 1 file(s), 24 bytes',
                                   'rm -r tmp/stage/input/claude/code/machine-transport/here/p/memory - 1 file(s), 7 bytes']
                    and applied.returncode == 0 and applied.stdout.splitlines() == record and again.returncode == 0 and again.stdout == '' and left == []
                    and sessions == ['data/input/claude/code/machine-transport/here/p/aaaaaaaa.jsonl', 'tmp/stage/input/claude/code/machine-transport/here/p/aaaaaaaa.jsonl'])
        run("migration: rsc/migration/1090.sh says one line per memory directory the store and the stage hold, with its files and bytes, and disposes of each - bare the record, applied the same lines, again nothing, the sessions kept",
            disposed, None if disposed else f'bare said {bare.stdout!r} {bare.stderr!r}; applied said {applied.stdout!r} {applied.stderr!r}; again said {again.stdout!r}; '
            f'memory stands at {left}; sessions at {sessions}', check='migration.agent_memory_is_disposed')


@check(tier='code', says=('agent.a_session_continued_apart_is_each_rooms_own', 'agent.a_session_moves_as_a_copy_of_its_own'),
       on=['src/main/cli/agent', 'src/main/live.py', 'src/main/agent'])
def check_session_moves_as_a_copy(run) -> None:
    """A session reaches another room as a session of that room's own (issues/1373): a copy writes it
    under a new id, each record's sessionId that id, its workspace beside it with the source's room,
    id, length and digest, and leaves the source's bytes; each file of its workspace that its logs
    name stands where they name it, whichever project folder the source's named, and the source's
    log is read back from the copy's and that record; its projection begins where it leaves the
    source, which its rendering names. A live session whose every turn another room's held copy has
    is that room's: no capture stages it, and the live reading offers none, whatever records without
    a turn opening it added (issues/1071). Over planted stores under temporary roots."""
    import hashlib
    import importlib.util
    import tempfile
    import live
    import transport
    harness = transport.adapter('claude')
    assert harness is not None, 'transport serves no claude adapter'
    project = '-'.join(('', 'Users', 'someone', 'dev', 'project'))   # a project key, as the harness finds them
    ids = {name: f'{letter * 8}-0000-4000-8000-000000000000' for name, letter in
           (('source', 'a'), ('copy', 'b'), ('opened', 'c'))}

    def log(session: str, *turns: str, closing: str = '') -> str:
        """A session's log: a turn a word, then a record with no turn where `closing` names one."""
        return ''.join(json.dumps({'type': 'user', 'uuid': f'{turn}-uuid', 'sessionId': session, 'timestamp': f'2026-12-01T00:00:0{at}Z',
                                   'message': {'content': turn}}) + '\n' for at, turn in enumerate(turns)) + (
            json.dumps({'type': closing, 'sessionId': session}) + '\n' if closing else '')
    found: dict = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        store = root / 'store'

        def plant(room: str, name: str, text: str, workspace: str | None = None) -> Path:
            at = store / room / project / f'{ids[name]}.jsonl'
            at.parent.mkdir(parents=True, exist_ok=True)
            at.write_text(text)
            if workspace is not None:
                (at.with_suffix('') / 'tool-results').mkdir(parents=True)
                (at.with_suffix('') / 'tool-results' / f'{workspace}.txt').write_text(workspace)
            return at
        former = '-'.join(('', 'Users', 'someone', 'dev', 'former'))
        saved = [f'{home}/.claude/projects/{key}/{ids["source"]}/tool-results/answer.txt'
                 for home, key in (('/Users/someone', former), ('/Users/someone', project), ('~', project), ('/Users/someone', former))]
        source = plant('there', 'source', log(ids['source'], 'one', *saved), 'answer')
        beneath = source.with_suffix('') / 'subagents' / 'agent.jsonl'
        beneath.parent.mkdir()
        beneath.write_text(log(ids['source'], saved[0]))
        whole = source.read_bytes()
        plant('here', 'opened', log(ids['opened'], 'one', closing='cost-state'), 'answer')
        plant('there', 'opened', log(ids['opened'], 'one', 'two'), 'answer')
        projects = root / 'live'
        pulled = projects / project / f'{ids["opened"]}.jsonl'
        pulled.parent.mkdir(parents=True)
        pulled.write_text(log(ids['opened'], 'one', closing='mode'))
        staged = harness.capture_all(projects, root / 'outbox', store / 'elsewhere')
        rows = live.sessions('claude', harness, projects, {'staged': root / 'stage' / 'elsewhere', 'held': store / 'elsewhere'})
        apart = (not list((root / 'outbox').rglob('*.jsonl')), [row.facts()['act'] for row in rows])
        run("agent: a live session whose every turn another room's held copy has is that room's - no capture stages it, and none is offered",
            apart == (True, [None]), None if apart == (True, [None]) else f'the capture said {staged.facts()!r}; the live reading offers {apart[1]!r}',
            check='agent.a_session_continued_apart_is_each_rooms_own')
        try:
            placed = harness.copy(source, 'there', projects, ids['copy'])
            found['placed'] = placed.relative_to(projects).as_posix()
            found['ids'] = sorted({json.loads(line)['sessionId'] for line in placed.read_text().splitlines()})
            found['workspace'] = sorted(p.relative_to(placed.with_suffix('')).as_posix() for p in placed.with_suffix('').rglob('*') if p.is_file())
            recorded = json.loads((placed.with_suffix('') / 'copied-from.json').read_text())
            folders = recorded.pop('folders', [])
            found['recorded'] = recorded
            named = [json.loads(line)['message']['content'] for path in (placed, placed.with_suffix('') / 'subagents' / 'agent.jsonl')
                     for line in path.read_text().splitlines()]
            found['saved files named where they stand'] = [Path(name).is_file() for name in named if name != 'one']
            back = placed.read_text().replace(f'"sessionId": "{ids["copy"]}"', f'"sessionId": "{ids["source"]}"')
            for folder in folders:
                back = back.replace(str(placed.resolve().with_suffix('')) + '/', folder['folder'] + '/', folder['mentions'])
            found['source read back'] = back.encode() == whole
            found['source left'] = source.read_bytes() == whole
            projection = importlib.util.spec_from_file_location('claude_projection', SRC / 'main' / 'agent' / 'claude' / 'project_conversation.py')
            assert projection is not None and projection.loader is not None
            projecting = importlib.util.module_from_spec(projection)
            projection.loader.exec_module(projecting)
            records = [json.loads(line) for line in (placed.read_text() + log(ids['copy'], 'three')).splitlines()]
            conversation = projecting.project_session(records, ids['copy'], project, recorded['records'])
            found['turns'] = [message['content'] for message in conversation['messages']]
            rendering = importlib.util.spec_from_file_location('session_render', SRC / 'main' / 'agent' / 'render.py')
            assert rendering is not None and rendering.loader is not None
            rendered = importlib.util.module_from_spec(rendering)
            rendering.loader.exec_module(rendered)
            found['named'] = f"- Copied from there's session `{ids['source']}`" in rendered.render_session(conversation, recorded)
        except (AttributeError, TypeError, ImportError) as absent:
            found['raised'] = f'{type(absent).__name__}: {absent}'
    want = {'placed': f'{project}/{ids["copy"]}.jsonl', 'ids': [ids['copy']], 'workspace': ['copied-from.json', '/'.join(('subagents', 'agent.jsonl')), '/'.join(('tool-results', 'answer.txt'))],
            'recorded': {'room': 'there', 'session': ids['source'], 'bytes': len(whole), 'sha256': hashlib.sha256(whole).hexdigest(), 'records': 5},
            'saved files named where they stand': [True] * 5, 'source read back': True,
            'source left': True, 'turns': ['three'], 'named': True}
    run("agent: a peer's session is copied as a session of its own, its source recorded and left, and read from where it leaves it", found == want,
        None if found == want else f'found {found!r}, where {want!r}', check='agent.a_session_moves_as_a_copy_of_its_own')


@check(tier='code', says=('migration.roots_named_for_what_they_hold',), on=['rsc/migration'])
def check_roots_migration(run) -> None:
    """A room's machine-local files, laid out before issues/1170 under tmp/, take the roots named for
    what they hold by rsc/migration/1170.sh, even where the new code has already written beside
    them: the logs and the stage fold into logs and stage; each provider's chat listing moves to
    fetch/<provider>/chat/listing.json and upstream's references to fetch/reference; a stage
    scratch's logs move beside its data; every cache stays where it stands (issues/1333); a red settle's evidence the forge kept moves beside the record of the act that kept it - the
    latest whose stamp is not after the worktree's - named by that act's stamp, as the logs noun reads
    it; and tmp keeps what lasts one run. The fixture is synthetic: a checkout holding a
    planted room of the old layout, with a log and bytecode the new code wrote."""
    import os
    import shutil
    import subprocess
    import tempfile
    def under(*parts: str) -> str:
        return '/'.join(parts)
    with tempfile.TemporaryDirectory() as tmp:
        checkout = Path(tmp) / 'checkout'
        for part in ('rsc/migration/step.sh', 'rsc/migration/1170.sh'):
            (checkout / part).parent.mkdir(parents=True, exist_ok=True)
            if (REPO_ROOT / part).is_file():
                shutil.copy2(REPO_ROOT / part, checkout / part)
        for held in (under('tmp', 'cache', 'scratch', 'rows.1.abcdef'), under('tmp', 'cache', 'agent', 'a.json'),
                     under('tmp', 'logs', 'pipeline', 'run', 'a.log'), under('tmp', 'stage', 'usr', 'input', 'u.json'),
                     under('tmp', 'stage', 'usr', 'scratch', 'tmp', 'cache', 'v.json'), under('tmp', 'browser', 'fetch', 'claude.json'),
                     under('tmp', 'reference', 'fetch', 'mcp', 's.json'), under('tmp', 'forge', 'merge', 'w', 'f'),
                     under('logs', 'migration', 'apply', 'now.log'), under('cache', 'python', 'n.pyc'),
                     under('tmp', 'cache', 'python', 'n.pyc'), under('tmp', 'cache', 'python', 'old.pyc'),
                     under('tmp', 'forge', 'merge', '2026-11-24T222849Z-head-settle', 'run.log'),
                     under('tmp', 'logs', 'forge', 'merge', '2026-11-24T222840Z.log'), under('tmp', 'logs', 'forge', 'merge', '2026-11-24T222900Z.log')):
            (checkout / held).parent.mkdir(parents=True, exist_ok=True)
            (checkout / held).write_text('planted\n')
        script = checkout / 'rsc/migration/1170.sh'
        def ran(*flags: str) -> subprocess.CompletedProcess:
            if not script.is_file():
                return subprocess.CompletedProcess([str(script)], 127, '', 'rsc/migration/1170.sh is absent')
            return subprocess.run([str(script), *flags], capture_output=True, text=True, env={**os.environ, 'CORPUS_YOGA_ROOT': str(checkout)}, timeout=60)
        bare, applied, again = ran(), ran('--apply'), ran()
        left = sorted(p.relative_to(checkout).as_posix() for p in checkout.rglob('*')
                      if p.is_file() and p.relative_to(checkout).parts[0] != 'rsc')
        want = sorted([under('tmp', 'cache', 'scratch', 'rows.1.abcdef'), under('tmp', 'cache', 'agent', 'a.json'),
                       under('tmp', 'cache', 'python', 'n.pyc'), under('tmp', 'cache', 'python', 'old.pyc'),
                       under('cache', 'python', 'n.pyc'), under('fetch', 'claude', 'chat', 'listing.json'),
                       under('fetch', 'reference', 'mcp', 's.json'), under('logs', 'forge', 'merge', '2026-11-24T222840Z', 'run.log'),
                       under('logs', 'forge', 'merge', '2026-11-24T222840Z.log'), under('logs', 'forge', 'merge', '2026-11-24T222900Z.log'),
                       under('logs', 'migration', 'apply', 'now.log'), under('logs', 'pipeline', 'run', 'a.log'),
                       under('stage', 'usr', 'input', 'u.json'), under('stage', 'usr', 'scratch', 'tmp', 'cache', 'v.json'), under('tmp', 'forge', 'merge', 'w', 'f')])
        moved = (bare.returncode == 0 and bare.stdout.strip() != '' and applied.returncode == 0 and again.stdout == '' and left == want)
        run("migration: rsc/migration/1170.sh moves a room's files to the roots named for what they hold - bare the steps, applied, again nothing",
            moved, None if moved else f'bare said {bare.stdout!r} {bare.stderr!r}; applied said {applied.stdout!r} {applied.stderr!r}; '
            f'again said {again.stdout!r}; the room holds {left}', check='migration.roots_named_for_what_they_hold')


@check(tier='code', says=('migration.stage_is_one_directory',), on=['rsc/migration'])
def check_stage_migration(run) -> None:
    """A room's stage, laid out before issues/1171 as stage/usr, becomes stage/ by
    rsc/migration/1171.sh - its input, scratch and rehearsal record one level up - and stage/dev,
    the dev gate's, which every gate run made afresh with its input read-only, is discarded
    with every empty directory it held. The fixture is synthetic: a checkout holding a planted
    room of the old layout."""
    import os
    import shutil
    import stat
    import subprocess
    import tempfile
    def under(*parts: str) -> str:
        return '/'.join(parts)
    with tempfile.TemporaryDirectory() as tmp:
        checkout = Path(tmp) / 'checkout'
        for part in ('rsc/migration/step.sh', 'rsc/migration/1171.sh'):
            (checkout / part).parent.mkdir(parents=True, exist_ok=True)
            if (REPO_ROOT / part).is_file():
                shutil.copy2(REPO_ROOT / part, checkout / part)
        for held in (under('stage', 'usr', 'input', 'claude', 'chat', 'API-capture', 'u', 'apiConversation.json'),
                     under('stage', 'usr', 'scratch', 'cache', 'v.json'), under('stage', 'usr', 'rehearsal.json'),
                     under('stage', 'dev', 'scratch', 'cache', 'w.json')):
            (checkout / held).parent.mkdir(parents=True, exist_ok=True)
            (checkout / held).write_text('planted\n')
        for empty in (under('stage', 'dev', 'scratch', 'data', 'output', 'markdown'), under('stage', 'dev', 'scratch', 'tmp'),
                      under('stage', 'dev', 'input')):
            (checkout / empty).mkdir(parents=True, exist_ok=True)
        (checkout / 'stage' / 'dev' / 'scratch' / 'data' / 'input').symlink_to('../../input')
        (checkout / 'stage' / 'dev' / 'input').chmod(stat.S_IRUSR | stat.S_IXUSR)
        script = checkout / 'rsc/migration/1171.sh'
        def ran(*flags: str) -> subprocess.CompletedProcess:
            if not script.is_file():
                return subprocess.CompletedProcess([str(script)], 127, '', 'rsc/migration/1171.sh is absent')
            return subprocess.run([str(script), *flags], capture_output=True, text=True, env={**os.environ, 'CORPUS_YOGA_ROOT': str(checkout)}, timeout=60)
        bare, applied, again = ran(), ran('--apply'), ran()
        if (checkout / 'stage' / 'dev' / 'input').is_dir():
            (checkout / 'stage' / 'dev' / 'input').chmod(stat.S_IRWXU)
        left = sorted(p.relative_to(checkout).as_posix() for p in checkout.rglob('*')
                      if (p.is_file() or p.is_symlink() or not any(p.iterdir())) and p.relative_to(checkout).parts[0] != 'rsc')
        want = sorted([under('stage', 'input', 'claude', 'chat', 'API-capture', 'u', 'apiConversation.json'),
                       under('stage', 'scratch', 'cache', 'v.json'), under('stage', 'rehearsal.json')])
        moved = (bare.returncode == 0 and bare.stdout.strip() != '' and applied.returncode == 0 and again.stdout == '' and left == want)
        run("migration: rsc/migration/1171.sh makes the stage one directory, stage, and discards the dev gate's - bare the steps, applied, again nothing",
            moved, None if moved else f'bare said {bare.stdout!r} {bare.stderr!r}; applied said {applied.stdout!r} {applied.stderr!r}; '
            f'again said {again.stdout!r}; the room holds {left}', check='migration.stage_is_one_directory')


@check(tier='code', says=('migration.stage_mirrors_the_checkout',), on=['rsc/migration'])
def check_stage_layout_migration(run) -> None:
    """A room's stage, laid out before issues/1163 with its input at stage/input and the last
    rehearsal's run under stage/scratch, its data/input a link to that input, takes the
    checkout's layout by rsc/migration/1163.sh: the input folded into stage/data/input, the
    run's output and logs moved to stage/data/output and stage/logs, its working files and the
    link discarded, its cache left where it stands (issues/1333), and the rehearsal record left
    where it stands. The
    fixture is synthetic: a checkout holding a planted room of the old layout."""
    import os
    import shutil
    import subprocess
    import tempfile
    def under(*parts: str) -> str:
        return '/'.join(parts)
    with tempfile.TemporaryDirectory() as tmp:
        checkout = Path(tmp) / 'checkout'
        for part in ('rsc/migration/step.sh', 'rsc/migration/1163.sh'):
            (checkout / part).parent.mkdir(parents=True, exist_ok=True)
            if (REPO_ROOT / part).is_file():
                shutil.copy2(REPO_ROOT / part, checkout / part)
        for held in (under('stage', 'input', 'claude', 'chat', 'API-capture', 'u', 'apiConversation.json'),
                     under('stage', 'scratch', 'data', 'output', 'markdown', 'm.md'), under('stage', 'scratch', 'cache', 'v.json'),
                     under('stage', 'scratch', 'logs', 'pipeline', 'run', 'r.log'), under('stage', 'scratch', 'tmp', 'w.1.abcdef'),
                     under('stage', 'scratch', 'extent.json'), under('stage', 'rehearsal.json')):
            (checkout / held).parent.mkdir(parents=True, exist_ok=True)
            (checkout / held).write_text('planted\n')
        (checkout / 'stage' / 'scratch' / 'data' / 'input').symlink_to('../../input')
        script = checkout / 'rsc/migration/1163.sh'
        def ran(*flags: str) -> subprocess.CompletedProcess:
            if not script.is_file():
                return subprocess.CompletedProcess([str(script)], 127, '', 'rsc/migration/1163.sh is absent')
            return subprocess.run([str(script), *flags], capture_output=True, text=True, env={**os.environ, 'CORPUS_YOGA_ROOT': str(checkout)}, timeout=60)
        bare, applied, again = ran(), ran('--apply'), ran()
        left = sorted(p.relative_to(checkout).as_posix() for p in checkout.rglob('*')
                      if (p.is_file() or p.is_symlink() or not any(p.iterdir())) and p.relative_to(checkout).parts[0] != 'rsc')
        want = sorted([under('stage', 'data', 'input', 'claude', 'chat', 'API-capture', 'u', 'apiConversation.json'),
                       under('stage', 'data', 'output', 'markdown', 'm.md'), under('stage', 'scratch', 'cache', 'v.json'),
                       under('stage', 'logs', 'pipeline', 'run', 'r.log'), under('stage', 'rehearsal.json')])
        moved = (bare.returncode == 0 and bare.stdout.strip() != '' and applied.returncode == 0 and again.stdout == '' and left == want)
        run("migration: rsc/migration/1163.sh lays the stage out as the checkout is - bare the steps, applied, again nothing",
            moved, None if moved else f'bare said {bare.stdout!r} {bare.stderr!r}; applied said {applied.stdout!r} {applied.stderr!r}; '
            f'again said {again.stdout!r}; the room holds {left}', check='migration.stage_mirrors_the_checkout')


@check(tier='code', says=('migration.indexing_judgement_retired',), on=['rsc/migration'])
def check_indexing_judgement_migration(run) -> None:
    """A room's indexing judgement - the accepted headwords and the rejected concepts - retires with
    it by rsc/migration/1189.sh (issues/1189), each counted in lines and bytes on the line before it
    goes, every other indexing file left where it stands, the cache's candidate list among them
    (issues/1333). The fixture is
    synthetic: a checkout holding a planted room."""
    import os
    import shutil
    import subprocess
    import tempfile
    def under(*parts: str) -> str:
        return '/'.join(parts)
    with tempfile.TemporaryDirectory() as tmp:
        checkout = Path(tmp) / 'checkout'
        for part in ('rsc/migration/step.sh', 'rsc/migration/1189.sh'):
            (checkout / part).parent.mkdir(parents=True, exist_ok=True)
            if (REPO_ROOT / part).is_file():
                shutil.copy2(REPO_ROOT / part, checkout / part)
        for held in (under('data', 'output', 'indexing', 'accepted-semantic-concepts.txt'), under('data', 'output', 'indexing', 'rejected-semantic-concepts.txt'),
                     under('cache', 'indexing', 'candidate-semantic-concepts.txt'), under('data', 'output', 'indexing', 'inferred-semantic-concepts.json')):
            (checkout / held).parent.mkdir(parents=True, exist_ok=True)
            (checkout / held).write_text('planted\n')
        script = checkout / 'rsc/migration/1189.sh'
        def ran(*flags: str) -> subprocess.CompletedProcess:
            if not script.is_file():
                return subprocess.CompletedProcess([str(script)], 127, '', 'rsc/migration/1189.sh is absent')
            return subprocess.run([str(script), *flags], capture_output=True, text=True, env={**os.environ, 'CORPUS_YOGA_ROOT': str(checkout)}, timeout=60)
        bare, applied, again = ran(), ran('--apply'), ran()
        left = sorted(p.relative_to(checkout).as_posix() for p in checkout.rglob('*') if p.is_file() and p.relative_to(checkout).parts[0] != 'rsc')
        counted = bare.stdout.count(' - 1 line(s), 8 bytes') == 2
        moved = (bare.returncode == 0 and counted and applied.returncode == 0 and again.stdout == ''
                 and left == sorted([under('cache', 'indexing', 'candidate-semantic-concepts.txt'), under('data', 'output', 'indexing', 'inferred-semantic-concepts.json')]))
        run("migration: rsc/migration/1189.sh disposes of the indexing judgement's records, each counted first - bare the steps, applied, again nothing",
            moved, None if moved else f'bare said {bare.stdout!r} {bare.stderr!r}; applied said {applied.stdout!r} {applied.stderr!r}; '
            f'again said {again.stdout!r}; the room holds {left}', check='migration.indexing_judgement_retired')


@check(tier='code', says=('stage.clean_leaves_no_spent_stage',), on=['src/main/corpus.py', 'src/main/cli/stage', 'src/main/cleaner.py'])
def check_spent_stage(run) -> None:
    """Once no unit is staged, the stage's input, scratch and rehearsal record serve none: the
    janitor removes stage/ whole, and the status names it with the janitor as its act; while
    a unit stays staged, neither touches them (issues/1127). Held over a planted stage, the tier's
    paths pointed at it, never the room's."""
    import importlib
    import importlib.util
    import sys
    import tempfile
    tier = importlib.import_module('tier')
    corpus = importlib.import_module('corpus')
    spec = importlib.util.spec_from_file_location('stage_janitor', SRC / 'main' / 'cli' / 'stage' / 'stage.py')
    assert spec is not None and spec.loader is not None
    janitor = importlib.util.module_from_spec(spec)
    sys.modules['stage_janitor'] = janitor
    spec.loader.exec_module(janitor)
    names = ('STAGE', 'STAGE_INPUT', 'STAGE_OUTPUT', 'STAGE_CACHE', 'STAGE_REHEARSAL')
    kept_tier = {name: getattr(tier, name) for name in names}
    kept_corpus = {name: getattr(corpus, name) for name in ('STAGED', 'HELD')}
    said: dict[str, object] = {}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for case in ('spent', 'held'):
                stage = Path(tmp) / case / 'stage'
                (stage / 'data' / 'input').mkdir(parents=True)
                (stage / 'data' / 'output').mkdir(parents=True)
                (stage / 'data' / 'output' / 'projected.md').write_text('a projection of a promoted unit\n')
                (stage / 'rehearsal.json').write_text('{}\n')
                if case == 'held':
                    claimed = stage / 'data' / 'input' / corpus.roots_of('forge')[0]
                    claimed.mkdir(parents=True)
                    (claimed / 'awaiting-promotion.txt').write_text('a staged unit\n')
                store = Path(tmp) / case / 'store'
                store.mkdir()
                for name, path in (('STAGE', stage), ('STAGE_INPUT', stage / 'data' / 'input'), ('STAGE_OUTPUT', stage / 'data' / 'output'),
                                   ('STAGE_CACHE', stage / 'cache'), ('STAGE_REHEARSAL', stage / 'rehearsal.json')):
                    setattr(tier, name, path)
                setattr(corpus, 'STAGED', stage / 'data' / 'input')
                setattr(corpus, 'HELD', store)
                try:
                    entries = janitor.entries()
                    named = sorted(corpus.stage_orphans())
                    for entry in entries:
                        entry.act()
                    said[case] = ([e.kind for e in entries], [Path(k).name for k in named], stage.exists())
                except Exception as error:   # noqa: BLE001 - the failure IS the finding
                    said[case] = f'raised {type(error).__name__}: {error}'
    finally:
        for name, value in kept_tier.items():
            setattr(tier, name, value)
        for name, value in kept_corpus.items():
            setattr(corpus, name, value)
    want = {'spent': (['spent stage'], ['stage'], False), 'held': ([], [], True)}
    run('stage: once no unit is staged, the janitor removes stage/ whole and the status names it; while one is, neither does',
        said == want, None if said == want else f'(kinds, named, stage left) were {said!r}', check='stage.clean_leaves_no_spent_stage')


@check(tier='code', says=('stage.unclaimed_entry_is_an_orphan',), on=['src/main/corpus.py', 'src/main/cli', 'src/main/cleaner.py'])
def check_unclaimed_staged_entry(run) -> None:
    """An entry under the stage's input that no capture declares it writes is an orphan: the status
    names it, outermost, and the janitor removes it, while a unit under a capture's root stays staged
    (issues/1277). A store renamed leaves its staged data at an address nothing writes or promotes;
    counted as staged units, it would stand for ever. Held over a planted stage, the tier's paths
    pointed at it, never the room's."""
    import importlib
    import importlib.util
    import sys
    import tempfile
    tier = importlib.import_module('tier')
    corpus = importlib.import_module('corpus')
    spec = importlib.util.spec_from_file_location('stage_janitor', SRC / 'main' / 'cli' / 'stage' / 'stage.py')
    assert spec is not None and spec.loader is not None
    janitor = importlib.util.module_from_spec(spec)
    sys.modules['stage_janitor'] = janitor
    spec.loader.exec_module(janitor)
    names = ('STAGE', 'STAGE_INPUT', 'STAGE_OUTPUT', 'STAGE_CACHE', 'STAGE_REHEARSAL')
    kept_tier = {name: getattr(tier, name) for name in names}
    kept_corpus = {name: getattr(corpus, name) for name in ('STAGED', 'HELD')}
    claimed = corpus.roots_of('forge')[0] / '2026-01-01T000000Z' / 'issues.json'
    unclaimed = (Path('claude') / 'chat' / 'doc' / 'd0d0d0d0-0000-4000-8000-000000000000' / 'rev-1' / 'readResponse.json', Path('stray.txt'))
    try:
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / 'stage'
            store = Path(tmp) / 'store'
            store.mkdir()
            for rel in (claimed, *unclaimed):
                (stage / 'data' / 'input' / rel).parent.mkdir(parents=True, exist_ok=True)
                (stage / 'data' / 'input' / rel).write_text('{}\n')
            for name, path in (('STAGE', stage), ('STAGE_INPUT', stage / 'data' / 'input'), ('STAGE_OUTPUT', stage / 'data' / 'output'),
                               ('STAGE_CACHE', stage / 'cache'), ('STAGE_REHEARSAL', stage / 'rehearsal.json')):
                setattr(tier, name, path)
            setattr(corpus, 'STAGED', stage / 'data' / 'input')
            setattr(corpus, 'HELD', store)
            def under_input(name: str) -> str:
                return Path(name).relative_to(stage / 'data' / 'input').as_posix() if Path(name).is_absolute() else name
            try:
                entries = janitor.entries()
                named = sorted(under_input(k) for k in corpus.stage_orphans())
                staged = sorted(u.address.as_posix() for u in corpus.units(corpus.STAGED))
                for entry in entries:
                    entry.act()
                left = sorted(f.relative_to(stage / 'data' / 'input').as_posix() for f in (stage / 'data' / 'input').rglob('*') if f.is_file())
                said: object = ([e.kind for e in entries], named, staged, left)
            except Exception as error:   # noqa: BLE001 - the failure IS the finding
                said = f'raised {type(error).__name__}: {error}'
    finally:
        for name, value in kept_tier.items():
            setattr(tier, name, value)
        for name, value in kept_corpus.items():
            setattr(corpus, name, value)
    want = (['orphan', 'orphan'], ['claude/chat/doc', 'stray.txt'], [claimed.as_posix()], [claimed.as_posix()])
    run('stage: an entry under the stage\'s input that no capture declares it writes is an orphan - named outermost, removed by the janitor - and a unit under a capture\'s root stays staged',
        said == want, None if said == want else f'(kinds, orphans named, units staged, files left after the clean) were {said!r}', check='stage.unclaimed_entry_is_an_orphan')


@check(tier='code', on=['src/main/cli/library', 'src/main/held.py'], says=(
    'library.names_every_file_handed_over',
))
def check_library_handed_over(run) -> None:
    """Bare `corpus-yoga library` says each conversation that lacks a file handed over in one line, and the
    revisions it lacks as the work-list of the capture that fetches them, by the name each is written under -
    <stem>-v<n><ext> in the conversation's folder of the stage's presented-file store - and nowhere else (issues/1270, issues/1247); a
    missing organization once, as the fetch that records it. A revision held at its own name, or a file
    handed over once held by its bare name, is level and fetched by no capture. Asked after one conversation,
    the library says its folder once and each revision it lacks by the file's uuid, with its name, which
    revision of how many, when it was handed over, the address that serves it, and a standing mapping each
    name read there to what it holds: its own name, and the bare name - held, which revision unknown, for a
    file handed over more than once (issues/1267). Over planted stores: a conversation's API capture hands a
    path over twice by present_files and a second path by SendUserFile, its export repeating the first and
    writing SendUserFile with no deliveries; a second conversation is held in the export alone, holding
    nothing; the presented-file store holds the first path's bare name and its second revision, and a folder
    for a conversation no record holds."""
    import importlib
    import importlib.util
    import tempfile
    spell = importlib.import_module('spell')
    spec = importlib.util.spec_from_file_location('library_status', SRC / 'main' / 'cli' / 'library' / 'library.py')
    assert spec is not None and spec.loader is not None
    status = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(status)
    first, second = 'c1aaaaaa-0000-4000-8000-000000000001', 'c2bbbbbb-0000-4000-8000-000000000002'
    presented = lambda path, uuid: {'type': 'tool_result', 'name': 'present_files', 'content': [   # noqa: E731
        {'type': 'local_resource', 'file_path': path, 'name': Path(path).stem, 'uuid': uuid}]}
    delivered = lambda deliveries: {'type': 'tool_result', 'name': 'SendUserFile', 'content': [], **deliveries}   # noqa: E731
    message = lambda at, *blocks: {'created_at': at, 'content': list(blocks)}   # noqa: E731
    capture = {'uuid': first, 'name': 'first', 'chat_messages': [
        message('t1', presented('/mnt/user-data/outputs/a.pdf', 'u1')),
        message('t2', presented('/mnt/user-data/outputs/a.pdf', 'u2'), delivered({'file_deliveries': [{'file_uuid': 'u3', 'path': '/home/claude/out/b.pdf'}]}))]}
    export = [
        {'uuid': first, 'name': 'first', 'chat_messages': [
            message('t1', presented('/mnt/user-data/outputs/a.pdf', 'u1')),
            message('t2', presented('/mnt/user-data/outputs/a.pdf', 'u2'), delivered({}))]},
        {'uuid': second, 'name': 'second', 'chat_messages': [message('t3', presented('/mnt/user-data/outputs/c.txt', 'u4'))]}]
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        presented_store = root / 'captured' / 'claude' / 'chat' / 'presented-file'
        held_dir = presented_store / first
        gone = 'dddddddd-0000-4000-8000-000000000004'
        (root / 'captures' / first).mkdir(parents=True)
        (root / 'captures' / first / f'{first}.json').write_text(json.dumps(capture))
        (root / 'exports' / 'batch').mkdir(parents=True)
        (root / 'exports' / 'batch' / 'conversations.json').write_text(json.dumps(export))
        held_dir.mkdir(parents=True)
        for name in ('a.pdf', 'a-v2.pdf', 'upload.png'):
            (held_dir / name).write_text(name)
        (presented_store / gone).mkdir()
        (presented_store / gone / 'x.txt').write_text('unheld')
        try:
            stores = {'captured': root / 'captured', 'staged': root / 'staged'}
            said = status.status_facts(root / 'captures', root / 'exports', org='ORG', pages=([], {}), output=root / 'output', **stores)
            unorganized = status.status_facts(root / 'captures', root / 'exports', org=None, pages=([], {}), output=root / 'output', **stores)
            asked = {key: status.conversation_facts(prefix, root / 'captures', root / 'exports', org, output=root / 'output', dressed={}, **stores)
                     for key, prefix, org in (('first', first[:6], 'ORG'), ('second', second, 'ORG'), ('unorganized', first[:6], None))}
        except (TypeError, AttributeError) as e:
            run('library: each conversation lacking a file is said in one line, and the revisions it lacks as the capture\'s work-list', False,
                f'src/main/cli/library/library.py says no conversation asked after on its own ({e})', check='library.names_every_file_handed_over')
            return
    phrase = status.facts.phrase
    plain = status.facts.plain
    want_library = phrase('{held} of {names} files held by name - {revisions} revisions handed over in {conversations} conversations',
                          held=1, names=3, revisions=4, conversations=2)
    lacks = '{missing_files} of {files} files missing - {missing} of {revisions} revisions'
    want_lacking = {'c1aaaaaa first': phrase(lacks, missing_files=1, files=2, missing=2, revisions=3),
                    'c2bbbbbb second': phrase(lacks, missing_files=1, files=1, missing=1, revisions=1)}
    want_unexplained = {'c1aaaaaa first': phrase('{n} held, which no record explains', n=1),
                        gone: phrase('{n} held - no record holds its conversation', n=1)}
    want = {'library': want_library, 'lacking': want_lacking, 'unexplained': want_unexplained}
    got = plain(said)
    run('library: each conversation lacking a file is said in one line, and the revisions it lacks as the capture\'s work-list', got == want,
        None if got == want else f'it states {got!r}, where {want!r}', check='library.names_every_file_handed_over')
    capture_line = lambda conversation: spell.line('browser', 'capture', provider='claude', id=conversation)   # noqa: E731
    fetch_line = spell.line('browser', 'fetch', provider='claude')
    capturing = lambda line: line.startswith(spell.line('browser', 'capture', provider='claude'))   # noqa: E731
    offered = {line: next(iter(acts.values())) for line, acts in status.facts.now_of(said).get('MAY', {}).items() if capturing(line)}
    presented = f'{root}/staged/claude/chat/presented-file'
    want_offered = {capture_line(first): {f'{presented}/{first}/a-v1.pdf': 1, f'{presented}/{first}/b-v1.pdf': 1},
                    capture_line(second): {f'{presented}/{second}/c-v1.txt': 1}}
    unorganized_offered = sorted(line for line in status.facts.now_of(unorganized).get('MAY', {}) if line != spell.line('pipeline', 'collate'))
    rebuild_line = spell.line('browser', 'rebuild')
    offers = offered == want_offered and unorganized_offered == [fetch_line, rebuild_line] and plain(unorganized) == want
    run('library: the capture of each conversation lacking a revision is offered with the names it writes, and with no organization recorded, the fetch that records it', offers,
        None if offers else f'now: offered {offered!r}, where {want_offered!r}; with no organization {unorganized_offered!r} and {plain(unorganized)!r}',
        check='library.names_every_file_handed_over')
    address = lambda uuid: f'https://claude.ai/api/organizations/ORG/files/{uuid}/contents'   # noqa: E731
    revision = lambda name, n, of, at, uuid, standing: {'title': name, 'revision': phrase('{n} of {of}', n=n, of=of), 'handed over': at,   # noqa: E731
                                                        'address': address(uuid), 'standing': standing}
    want_asked = {
        'first': {'conversation': 'c1aaaaaa first', 'folder': f'{root}/output/chat/rebuilt/{first[:8]}/',
                  'histories': f'{root}/output/chat/file-history/{first[:8]}/',
                  'lacking': {'u1': revision('a.pdf', 1, 2, 't1', 'u1', {'a-v1.pdf': phrase('nothing'), 'a.pdf': phrase('held, which revision unknown')}),
                              'u3': revision('b.pdf', 1, 1, 't2', 'u3', {'b-v1.pdf': phrase('nothing'), 'b.pdf': phrase('nothing')})},
                  'unexplained': ['upload.png']},
        'second': {'conversation': 'c2bbbbbb second', 'folder': f'{root}/output/chat/rebuilt/{second[:8]}/',
                   'histories': f'{root}/output/chat/file-history/{second[:8]}/',
                   'lacking': {'u4': revision('c.txt', 1, 1, 't3', 'u4', {'c-v1.txt': phrase('nothing'), 'c.txt': phrase('nothing')})}}}
    got_asked = {key: plain(asked[key]) for key in ('first', 'second')}
    unaddressed = plain(asked['unorganized'])
    unaddressed_said = (unaddressed or {}).get('lacking', {}).get('u1', {}) if isinstance(unaddressed, dict) else {}
    one = (got_asked == want_asked and 'address' not in unaddressed_said
           and sorted(status.facts.now_of(asked['unorganized']).get('MAY', {})) == [fetch_line])
    run('library: one conversation asked after says its directory once and each revision it lacks with its uuid, address and the names read for it', one,
        None if one else f'it states {got_asked!r}, where {want_asked!r}; with no organization {unaddressed!r}',
        check='library.names_every_file_handed_over')


@check(tier='code', on=['src/main/cli/library'], says=('library.revisions_numbered_by_name',))
def check_library_numbers_by_name(run) -> None:
    """The revisions of a file handed over are numbered by the name they are written under, across
    every path the conversation handed that name over at, in the order they were handed over - so
    that two paths sharing a name never number the same <stem>-v<n><ext> - and a name is held at
    any depth of the conversation's folder of a store (issues/1270). Over a planted capture that
    hands README.md over at two paths, three times in all, and x.txt once, with x.txt held only in a
    folder beneath the conversation's folder of the presented-file store."""
    import importlib.util
    import tempfile
    spec = importlib.util.spec_from_file_location('library_status', SRC / 'main' / 'cli' / 'library' / 'library.py')
    assert spec is not None and spec.loader is not None
    status = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(status)
    conversation = 'c3cccccc-0000-4000-8000-000000000003'
    presented = lambda at, path, uuid: {'created_at': at, 'content': [{'type': 'tool_result', 'name': 'present_files', 'content': [   # noqa: E731
        {'type': 'local_resource', 'file_path': path, 'uuid': uuid}]}]}
    capture = {'uuid': conversation, 'name': 'third', 'chat_messages': [
        presented('t1', '/mnt/user-data/outputs/README.md', 'u1'), presented('t2', '/home/claude/README.md', 'u2'),
        presented('t3', '/mnt/user-data/outputs/README.md', 'u3'), presented('t4', '/mnt/user-data/outputs/x.txt', 'u4')]}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        (root / 'captures' / conversation).mkdir(parents=True)
        (root / 'captures' / conversation / f'{conversation}.json').write_text(json.dumps(capture))
        beneath = root / 'captured' / 'claude' / 'chat' / 'presented-file' / conversation / 'kept'
        beneath.mkdir(parents=True)
        (beneath / 'x.txt').write_text('beneath')
        said = status.status_facts(root / 'captures', root / 'exports', org='ORG', pages=([], {}),
                                   captured=root / 'captured', staged=root / 'staged')
    acts = {line: next(iter(acts.values())) for line, acts in status.facts.now_of(said).get('MAY', {}).items()}
    numbered = next(iter(acts.values()), None)
    want = {f'{root}/staged/claude/chat/presented-file/{conversation}/{name}': 1 for name in ('README-v1.md', 'README-v2.md', 'README-v3.md')}
    run('library: the revisions of a name are numbered across every path that handed it over, and a name is held at any depth of a store',
        numbered == want, None if numbered == want else f'the capture would write {numbered!r}, where {want!r}', check='library.revisions_numbered_by_name')


@check(tier='code', on=['src/main/cli/library'], says=('library.refused_is_uncapturable',))
def check_library_refused_is_uncapturable(run) -> None:
    """A revision whose <stem>-v<n><ext>.txt stands in the conversation's folder of the refusal store
    was refused when a capture asked for it, and the file holds the answer claude.ai gave:
    the library says it under uncapturable, with that answer, and neither counts it lacking nor
    offers a capture of it, and the record is explained (issues/1270, issues/1273); the capture of
    what it lacks is offered over the stage's presented-file store, and the folder that lacks it
    is the store's (issues/1300). Over a planted capture that hands x.svg and y.txt over once each, x.svg refused,
    its answer promoted into the store, and the rerun's why it cannot remake x.svg standing in
    the chat's folder of data/output/claude/chat/rebuilt (issues/1335)."""
    import importlib.util
    import tempfile
    spec = importlib.util.spec_from_file_location('library_status', SRC / 'main' / 'cli' / 'library' / 'library.py')
    assert spec is not None and spec.loader is not None
    status = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(status)
    conversation = 'c4cccccc-0000-4000-8000-000000000004'
    presented = lambda at, path, uuid: {'created_at': at, 'content': [{'type': 'tool_result', 'name': 'present_files', 'content': [   # noqa: E731
        {'type': 'local_resource', 'file_path': path, 'uuid': uuid}]}]}
    capture = {'uuid': conversation, 'name': 'fourth', 'chat_messages': [
        presented('t1', '/mnt/user-data/outputs/x.svg', 'u1'), presented('t2', '/mnt/user-data/outputs/y.txt', 'u2')]}
    refusal = 'answered: 404 Missing files\naddress: https://claude.ai/api/organizations/ORG/files/u1/contents\non: 2026-12-14T12:20:00Z\n'
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        (root / 'captures' / conversation).mkdir(parents=True)
        (root / 'captures' / conversation / f'{conversation}.json').write_text(json.dumps(capture))
        directory = root / 'captured' / 'claude' / 'chat' / 'download-refusal' / conversation
        stores = {'captured': root / 'captured', 'staged': root / 'staged'}
        directory.mkdir(parents=True)
        (directory / 'x-v1.svg.txt').write_text(refusal)
        remade = root / 'output' / 'chat' / 'rebuilt' / conversation[:8]
        remade.mkdir(parents=True)
        (remade / 'x-v1.svg.error.txt').write_text('the rerun leaves no file at its path\n')
        record, rebuilt = status.refusal_name('x-v1.svg'), status.rebuilt_name('x-v1.svg')
        said = status.status_facts(root / 'captures', root / 'exports', org='ORG', pages=([], {}), output=root / 'output', **stores)
        asked = status.conversation_facts('c4cc', root / 'captures', root / 'exports', org='ORG', output=root / 'output', dressed={}, **stores)
        lacking = status.lacking_of(root / 'captures', root / 'exports', **stores)
    acts = {line: next(iter(acts.values())) for line, acts in status.facts.now_of(said).get('MAY', {}).items()}
    offered = next(iter(acts.values()), None)
    uncapturable = getattr(said, 'uncapturable', None)
    want_status = {'c4cccccc fourth': f"1 revision(s) refused - claude.ai's answer to each stands in {directory}/"}
    revisions = getattr(asked, 'uncapturable', None)
    standing = {uuid: revision.standing.found for uuid, revision in revisions.items()} if isinstance(revisions, dict) else revisions
    want_standing = {'u1': {record: '404 Missing files on 2026-12-14T12:20:00Z',
                            rebuilt: 'not rebuildable - the rerun leaves no file at its path'}}
    still = sorted(asked.lacking) if isinstance(getattr(asked, 'lacking', None), dict) else getattr(asked, 'lacking', None)
    whole = (uncapturable == want_status and offered == {f'{root}/staged/claude/chat/presented-file/{conversation}/y-v1.txt': 1} and said.unexplained == status.facts.phrase('none')
             and standing == want_standing and still == ['u2'] and lacking == {conversation: {root / 'captured' / 'claude' / 'chat' / 'presented-file' / conversation: 1}})
    run('library: a revision claude.ai refused is said under uncapturable with its answer, and neither lacking nor offered', whole,
        None if whole else (f'the status says uncapturable {uncapturable!r}, offers {offered!r}, unexplained {said.unexplained!r}; '
                            f'the conversation says uncapturable {standing!r}, lacking {still!r}; lacking_of reads {lacking!r}'),
        check='library.refused_is_uncapturable')


@check(tier='code', on=['src/main/cli/library', 'src/main/cli/browser'], says=('library.offers_each_upload_the_capture_fetches',))
def check_library_offers_each_upload_the_capture_fetches(run) -> None:
    """The capture a status offers names each file the person attached that the capture would fetch,
    and the library says each it cannot, with why (issues/1300): over a planted capture naming three
    uploads and no revision Claude presented - a.png at an asset the record addresses, c.py a blob the
    record says claude.ai's files API serves, b.json a blob it gives no route to - the status offers the
    capture over the stage's uploaded-file paths of a.png and c.py, says b.json uncapturable, and
    lacking_of counts the two in the conversation's uploaded-file store."""
    import importlib.util
    import tempfile
    spec = importlib.util.spec_from_file_location('library_status', SRC / 'main' / 'cli' / 'library' / 'library.py')
    assert spec is not None and spec.loader is not None
    status = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(status)
    conversation = 'c5cccccc-0000-4000-8000-000000000005'
    files = [{'file_kind': 'image', 'file_name': 'a.png', 'file_uuid': 'f1', 'preview_url': '/api/ORG/files/f1/preview'},
             {'file_kind': 'blob', 'file_name': 'b.json', 'file_uuid': 'f2'},
             {'file_kind': 'blob', 'file_name': 'c.py', 'file_uuid': 'f3', 'download_source': 'files-api'}]
    capture = {'uuid': conversation, 'name': 'fifth', 'chat_messages': [{'sender': 'human', 'created_at': 't1', 'content': [], 'files': files}]}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        (root / 'captures' / conversation).mkdir(parents=True)
        (root / 'captures' / conversation / f'{conversation}.json').write_text(json.dumps(capture))
        stores = {'captured': root / 'captured', 'staged': root / 'staged'}
        said = status.status_facts(root / 'captures', root / 'exports', org='ORG', pages=([], {}), **stores)
        lacking = status.lacking_of(root / 'captures', root / 'exports', **stores)
    acts = {line: next(iter(acts.values())) for line, acts in status.facts.now_of(said).get('MAY', {}).items()}
    offered = next(iter(acts.values()), None)
    uploaded = f'{root}/staged/claude/chat/uploaded-file/{conversation}'
    want_offer = {f'{uploaded}/a.png': 1, f'{uploaded}/c.py': 1}
    uncapturable = getattr(said, 'uncapturable', None)
    want_uncapturable = {'c5cccccc fifth': '1 upload(s) the record gives no route to - b.json'}
    want_lacking = {conversation: {root / 'captured' / 'claude' / 'chat' / 'uploaded-file' / conversation: 2}}
    whole = offered == want_offer and uncapturable == want_uncapturable and lacking == want_lacking
    run('library: the offered capture names each upload it would fetch, and the library says each it cannot', whole,
        None if whole else f'the status offers {offered!r}, says uncapturable {uncapturable!r}; lacking_of reads {lacking!r}',
        check='library.offers_each_upload_the_capture_fetches')


@check(tier='code', on=['src/main/cli/library', 'src/main/cli/browser'], says=('library.numbers_each_repeated_upload',))
def check_library_numbers_each_repeated_upload(run) -> None:
    """A name the person attached more than once in one conversation is held once per upload: the
    first at its name, each later one at <stem>-v<n><ext> (issues/1300) - so that no upload's bytes
    are lost to an earlier one's name. Over a planted capture attaching a.png twice, at two assets."""
    import importlib.util
    import tempfile
    spec = importlib.util.spec_from_file_location('library_status', SRC / 'main' / 'cli' / 'library' / 'library.py')
    assert spec is not None and spec.loader is not None
    status = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(status)
    conversation = 'c6cccccc-0000-4000-8000-000000000006'
    upload = lambda uuid: {'file_kind': 'image', 'file_name': 'a.png', 'file_uuid': uuid, 'preview_url': f'/api/ORG/files/{uuid}/preview'}  # noqa: E731
    capture = {'uuid': conversation, 'name': 'sixth', 'chat_messages': [{'sender': 'human', 'created_at': 't1', 'content': [], 'files': [upload('f1')]},
                                                                        {'sender': 'human', 'created_at': 't2', 'content': [], 'files': [upload('f2')]}]}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        (root / 'captures' / conversation).mkdir(parents=True)
        (root / 'captures' / conversation / f'{conversation}.json').write_text(json.dumps(capture))
        stores = {'captured': root / 'captured', 'staged': root / 'staged'}
        said = status.status_facts(root / 'captures', root / 'exports', org='ORG', pages=([], {}), **stores)
    acts = {line: next(iter(acts.values())) for line, acts in status.facts.now_of(said).get('MAY', {}).items()}
    offered = next(iter(acts.values()), None)
    uploaded = f'{root}/staged/claude/chat/uploaded-file/{conversation}'
    want = {f'{uploaded}/a.png': 1, f'{uploaded}/a-v2.png': 1}
    run('library: a name attached more than once in one conversation is held once per upload', offered == want,
        None if offered == want else f'the status offers {offered!r}, where {want!r}', check='library.numbers_each_repeated_upload')


@check(tier='code', on=['src/main/cli/library', 'src/main/cli/browser/claude/api.py', 'rsc/migration'],
       says=('library.a_preview_is_named_as_one', 'library.an_original_is_held_to_its_size'))
def check_upload_original(run) -> None:
    """An image the person attached is held under its name only where the bytes are the original's, by
    the size the record gives, and claude.ai's preview of it stands under a name that says it is one
    (issues/1274). Over a planted chat attaching a.png, b.png and c.png, whose download is stood in
    for: claude.ai serves a.png's original, refuses b.png's, and serves for c.png a file of another
    size. Then a preview held under the original's name, as earlier captures wrote it, is named by the
    status and moved by rsc/migration/1274.sh."""
    import contextlib
    import importlib.util
    import io
    import os
    import subprocess
    import tempfile
    from unittest import mock
    import library
    import safari
    spec = importlib.util.spec_from_file_location('claude_capture', SRC / 'main' / 'cli' / 'browser' / 'claude' / 'api.py')
    assert spec is not None and spec.loader is not None
    capture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(capture)
    conversation = 'cacccccc-0000-4000-8000-00000000000a'
    original, preview = b'\x89PNG' + b'0' * 96, b'RIFF0000WEBP' + b'1' * 20
    attached = lambda name: {'file_kind': 'image', 'file_name': name, 'file_uuid': f'u-{name}', 'size_bytes': len(original),  # noqa: E731
                             'preview_url': f'/api/ORG/files/u-{name}/preview'}
    record = {'uuid': conversation, 'name': 'tenth', 'chat_messages': [
        {'sender': 'human', 'created_at': 't1', 'content': [], 'files': [attached(name) for name in ('a.png', 'b.png', 'c.png')]}]}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        asked: list[str] = []

        def served(url, name):
            asked.append(url)
            if url.endswith('/contents') and 'b.png' in url:
                return safari.Refused(404, 'not found')
            (root / 'download').write_bytes(original if url.endswith('/contents') and 'a.png' in url else preview)
            return root / 'download'

        folder = root / 'data' / 'input' / 'claude' / 'chat' / 'API-capture' / conversation
        folder.mkdir(parents=True)
        (folder / f'{conversation}.json').write_text(json.dumps(record))
        with (mock.patch.object(capture, 'safari_fetch_asset', served), mock.patch.object(library, 'organization', lambda: 'ORG'),
              mock.patch.object(library, 'INPUT', root / 'none'), mock.patch.object(capture.tier, 'STAGE_INPUT', root / 'staged')):
            with contextlib.redirect_stdout(io.StringIO()):
                capture.complete_files(conversation, folder)
                first = len(asked)
                capture.complete_files(conversation, folder)
        store = root / 'staged' / 'claude' / 'chat' / 'uploaded-file' / conversation
        held_now = {path.name: path.read_bytes() for path in store.iterdir()} if store.is_dir() else {}
        want = {'a.png': original, 'b.png.preview.webp': preview, 'c.png.preview.webp': preview}
        run('library: a file attached is held under its name only at the size the record gives, else as a preview named as one', held_now == want,
            None if held_now == want else f'the capture leaves {({name: len(data) for name, data in held_now.items()})!r}, where '
            f'{({name: len(data) for name, data in want.items()})!r} is the original and two previews', check='library.an_original_is_held_to_its_size')
        again = asked[first:]
        run('library: a second capture asks for no file the first settled', not again,
            f'the second capture asked for {again}' if again else None, check='library.an_original_is_held_to_its_size')

        uploaded = root / 'data' / 'input' / 'claude' / 'chat' / 'uploaded-file' / conversation
        uploaded.mkdir(parents=True)
        (uploaded / 'a.png').write_bytes(preview)
        (uploaded / 'b.png').write_bytes(original)
        script = SRC.parent / 'rsc' / 'migration' / '1274.sh'
        (root / 'src').symlink_to(SRC)
        (root / 'pyrightconfig.json').symlink_to(SRC.parent / 'pyrightconfig.json')
        room = {name: value for name, value in os.environ.items() if name != 'CORPUS_YOGA_DEV_GATE'} | {'CORPUS_YOGA_ROOT': str(root)}
        said = subprocess.run([str(script), '--apply'], capture_output=True, text=True, env=room) if script.is_file() else None
        moved = sorted(path.name for path in uploaded.iterdir())
        ok = moved == ['a.png.preview.webp', 'b.png']
        run('library: a preview an earlier capture wrote under the name of the original takes a name that says so', ok,
            None if ok else f'the store holds {moved} after the migration' + (f' - {said.stderr.strip()[-300:]}' if said else ', which does not exist'),
            check='library.a_preview_is_named_as_one')


@check(tier='code', on=['src/main/cli/library', 'src/main/cli/browser/claude/api.py', 'src/main/safari.py'],
       says=('library.a_held_preview_is_not_fetched_again', 'library.a_passing_failure_is_asked_again', 'library.a_refused_preview_is_settled', 'library.a_preview_arrives_whatever_its_format'))
def check_refused_original(run) -> None:
    """What a capture asks for once claude.ai has not served an attached image's original (issues/1274). Over
    planted chats attaching a.png, the download stood in for: a preview already held is not fetched again; a
    failure that may pass, as an error of the server's or a dropped connection, records no refusal and is asked
    again; where the preview is refused too, nothing more is asked and each answer kept is explained; and
    the preview is asked for under a name that Safari, which may add a format to a name without one, leaves alone."""
    import contextlib
    import importlib.util
    import io
    import tempfile
    from unittest import mock
    import library
    import safari
    spec = importlib.util.spec_from_file_location('claude_capture', SRC / 'main' / 'cli' / 'browser' / 'claude' / 'api.py')
    assert spec is not None and spec.loader is not None
    capture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(capture)
    conversation = 'cacccccc-0000-4000-8000-00000000000b'
    preview = b'RIFF0000WEBP' + b'1' * 20
    record = {'uuid': conversation, 'name': 'eleventh', 'chat_messages': [{'sender': 'human', 'created_at': 't1', 'content': [], 'files': [
        {'file_kind': 'image', 'file_name': 'a.png', 'file_uuid': 'u-a', 'size_bytes': 100, 'preview_url': '/preview'}]}]}

    def captured(answers: dict[str, object], holds: bool = False) -> tuple[list[list[str]], list[str], list[str]]:
        """The kinds of file each of two captures asks for, what the stage then holds, and what no record explains."""
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            asked: list[list[str]] = []

            def served(url, name):
                kind = 'original' if url.endswith('/contents') else 'preview'
                asked[-1].append(kind)
                answer = answers[kind]
                if isinstance(answer, int):
                    return safari.Refused(answer, 'planted')
                arrived = root / (name if Path(name).suffix in ('.png', '.jpeg', '.webp') else f'{name}.webp')
                arrived.write_bytes(preview)
                return arrived if safari.own_download(arrived.name, name) else None

            folder = root / 'data' / 'API-capture' / conversation
            folder.mkdir(parents=True)
            (folder / f'{conversation}.json').write_text(json.dumps(record))
            if holds:
                store = root / 'held' / 'claude' / 'chat' / 'uploaded-file' / conversation
                store.mkdir(parents=True)
                (store / 'a.png.preview.webp').write_bytes(preview)
            with (mock.patch.object(capture, 'safari_fetch_asset', served), mock.patch.object(library, 'organization', lambda: 'ORG'),
                  mock.patch.object(library, 'INPUT', root / 'held'), mock.patch.object(capture.tier, 'STAGE_INPUT', root / 'staged'), contextlib.redirect_stdout(io.StringIO())):
                for _ in range(2):
                    asked.append([])
                    capture.complete_files(conversation, folder)
                read = library.reading(conversation, '', [], captured=root / 'held', staged=root / 'staged', record=record)
            staged = root / 'staged'
            return asked, sorted(path.relative_to(staged / 'claude' / 'chat').as_posix().replace(f'/{conversation}', '') for path in staged.rglob('*') if path.is_file()), read.unexplained()

    refusal, refused_preview, kept_preview = ('/'.join(parts) for parts in (('download-refusal', 'a.png.txt'), ('download-refusal', 'a.png.preview.txt'), ('uploaded-file', 'a.png.preview.webp')))
    got = captured({'original': 404, 'preview': 'served'}, holds=True)
    want = ([['original'], []], [refusal], [])
    run('library: a preview already held is not fetched again', got == want, None if got == want else f'the captures ask, leave and cannot explain {got}, where {want}',
        check='library.a_held_preview_is_not_fetched_again')
    wrong = [f'{status}: {got}' for status in (500, 429, 401, 0) for got in [captured({'original': status, 'preview': 'served'})] if got != ([['original'], ['original']], [], [])]
    run('library: a failure that may pass settles nothing, and the next capture asks again', not wrong,
        '; '.join(wrong) + ' - where each capture should ask for the original alone and leave nothing' if wrong else None, check='library.a_passing_failure_is_asked_again')
    got = captured({'original': 404, 'preview': 404})
    want = ([['original', 'preview'], []], sorted([refusal, refused_preview]), [])
    run('library: where claude.ai refuses the original and the preview, nothing more is asked', got == want, None if got == want else f'the captures ask, leave and cannot explain {got}, where {want}',
        check='library.a_refused_preview_is_settled')
    got = captured({'original': 404, 'preview': 'served'})
    want = ([['original', 'preview'], []], [refusal, kept_preview], [])
    run('library: a preview arrives under the name it was asked for, whatever its format', got == want, None if got == want else f'the captures ask, leave and cannot explain {got}, where {want}',
        check='library.a_preview_arrives_whatever_its_format')


@check(tier='code', on=['src/main/cli/library', 'src/main/cli/browser'], says=('library.holds_claudes_files_as_claudes',))
def check_library_holds_claudes_files_as_claudes(run) -> None:
    """A file the record lists on one of Claude's messages is Claude's, never the person's upload, and
    is held once (issues/1307): over a planted capture where the person attaches a.png and Claude's
    message lists x.pdf, which it also presents, and y.py, which it does not, the capture offered
    fetches a.png as an upload and x.pdf and y.py as Claude's revisions, x.pdf once."""
    import importlib.util
    import tempfile
    spec = importlib.util.spec_from_file_location('library_status', SRC / 'main' / 'cli' / 'library' / 'library.py')
    assert spec is not None and spec.loader is not None
    status = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(status)
    conversation = 'c7cccccc-0000-4000-8000-000000000007'
    served = lambda name, uuid: {'file_kind': 'blob', 'file_name': name, 'file_uuid': uuid, 'download_source': 'files-api'}  # noqa: E731
    capture = {'uuid': conversation, 'name': 'seventh', 'chat_messages': [
        {'sender': 'human', 'created_at': 't1', 'content': [],
         'files': [{'file_kind': 'image', 'file_name': 'a.png', 'file_uuid': 'f1', 'preview_url': '/api/ORG/files/f1/preview'}]},
        {'sender': 'assistant', 'created_at': 't2', 'files': [served('x.pdf', 'h1'), served('y.py', 'k1')],
         'content': [{'type': 'tool_result', 'name': 'present_files', 'content': [
             {'type': 'local_resource', 'file_path': '/mnt/user-data/outputs/x.pdf', 'uuid': 'h1'}]}]}]}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        (root / 'captures' / conversation).mkdir(parents=True)
        (root / 'captures' / conversation / f'{conversation}.json').write_text(json.dumps(capture))
        stores = {'captured': root / 'captured', 'staged': root / 'staged'}
        said = status.status_facts(root / 'captures', root / 'exports', org='ORG', pages=([], {}), **stores)
    acts = {line: next(iter(acts.values())) for line, acts in status.facts.now_of(said).get('MAY', {}).items()}
    offered = next(iter(acts.values()), None)
    staged = f'{root}/staged/claude/chat'
    want = {f'{staged}/uploaded-file/{conversation}/a.png': 1,
            f'{staged}/presented-file/{conversation}/x-v1.pdf': 1, f'{staged}/presented-file/{conversation}/y-v1.py': 1}
    run("library: a file on Claude's message is held as Claude's, once, never as the person's upload", offered == want,
        None if offered == want else f'the status offers {offered!r}, where {want!r}', check='library.holds_claudes_files_as_claudes')


def planted_session() -> dict:
    """A conversation record whose calls write, edit, view, copy and hand over files on two branches,
    with one edit claude.ai answered as done that finds its old text nowhere, and a PDF no call writes."""
    def use(at, name, uid, **inp):
        return {'type': 'tool_use', 'id': uid, 'name': name, 'input': inp, 'start_timestamp': at}

    def done(uid, said='ok', handed=()):
        return {'type': 'tool_result', 'tool_use_id': uid, 'is_error': False,
                'content': [{'type': 'text', 'text': said}] + [{'type': 'local_resource', 'file_path': path, 'uuid': file} for path, file in handed]}

    out = '/mnt/user-data/outputs/x.tex'
    return {'uuid': 'c5cccccc-0000-4000-8000-000000000005', 'name': 'fifth', 'chat_messages': [
        {'uuid': 'h1', 'parent_message_uuid': None, 'sender': 'human', 'created_at': '2026-03-01T00:00:00Z', 'content': []},
        {'uuid': 'a1', 'parent_message_uuid': 'h1', 'sender': 'assistant', 'created_at': '2026-03-01T00:00:01Z', 'content': [
            use('2026-03-01T00:00:01Z', 'create_file', 'c1', path=out, file_text='a\nb\n'), done('c1'),
            use('2026-03-01T00:00:02Z', 'present_files', 'p1', filepaths=[out]), done('p1', handed=[(out, 'u1')]),
            use('2026-03-01T00:00:03Z', 'str_replace', 'r1', path=out, old_str='b', new_str='c'), done('r1'),
            use('2026-03-01T00:00:04Z', 'view', 'v1', path=out), done('v1', '     1\ta\n     2\tc\n     3\t'),
            use('2026-03-01T00:00:05Z', 'present_files', 'p2', filepaths=[out]), done('p2', handed=[(out, 'u2')])]},
        {'uuid': 'h2', 'parent_message_uuid': 'a1', 'sender': 'human', 'created_at': '2026-03-01T00:00:06Z', 'content': []},
        {'uuid': 'a3', 'parent_message_uuid': 'h3', 'sender': 'assistant', 'created_at': '2026-03-01T00:00:09Z', 'content': [
            use('2026-03-01T00:00:09Z', 'present_files', 'p3', filepaths=[out]), done('p3', handed=[(out, 'u3')]),
            use('2026-03-01T00:00:10Z', 'bash_tool', 'b1', command="cat > /home/claude/y.tex << 'EOF'\nfresh\nEOF\ncp /home/claude/y.tex /mnt/user-data/outputs/y.tex"), done('b1'),
            use('2026-03-01T00:00:11Z', 'present_files', 'p4', filepaths=['/mnt/user-data/outputs/y.tex']), done('p4', handed=[('/mnt/user-data/outputs/y.tex', 'u4')]),
            use('2026-03-01T00:00:12Z', 'str_replace', 'r3', path=out, old_str='zzz', new_str='q'), done('r3'),
            use('2026-03-01T00:00:13Z', 'present_files', 'p5', filepaths=[out, '/mnt/user-data/outputs/x.pdf']),
            done('p5', handed=[(out, 'u5'), ('/mnt/user-data/outputs/x.pdf', 'u6')])]},
        {'uuid': 'h3', 'parent_message_uuid': 'a1', 'sender': 'human', 'created_at': '2026-03-01T00:00:07Z', 'content': []},
        {'uuid': 'a2', 'parent_message_uuid': 'h2', 'sender': 'assistant', 'created_at': '2026-03-01T00:00:08Z', 'content': [
            use('2026-03-01T00:00:08Z', 'str_replace', 'r2', path=out, old_str='c', new_str='d'), done('r2')]}]}


@check(tier='code', on=['src/main/cli/library', 'src/main/cli/browser/rebuild.json'], says=('rebuild.remakes_its_folders_from_data_input',))
def check_rebuild_remakes_its_folders_from_data_input(run) -> None:
    """corpus-yoga browser rebuild remakes data/output/claude/chat/rebuilt/ whole by the rerun alone
    (issues/1313, issues/1335): each revision whose refusal data/input holds, at
    rebuilt/<chat>/<stem>-v<n><ext>, <chat> the chat's dressing then its uuid's first 8 characters,
    as the rerun leaves it, else at that path with .error.txt appended, holding why; a refusal the
    stage alone holds is rerun for nothing; a file an earlier run left that no refused revision
    names goes, with its folder; rerun, it writes the same bytes. The status offers the rebuild over
    the chat's folder, never rerun here, and over the stale folder, no longer rebuilt, then
    nothing. Over the planted record of planted_session held as an API capture, x-v1.tex, x-v4.tex
    and x-v1.pdf refused in data/input, x-v2.tex refused in the stage alone, and a stale file in a
    folder named by the chat's whole uuid, rerun in an in-memory sandbox."""
    import importlib.util
    import tempfile
    spec = importlib.util.spec_from_file_location('library_status', SRC / 'main' / 'cli' / 'library' / 'library.py')
    assert spec is not None and spec.loader is not None
    status = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(status)
    session = planted_session()
    conversation = session['uuid']
    refusal = 'answered: 404 Missing files\naddress: https://claude.ai/api/organizations/ORG/files/u/contents\non: 2026-12-14T12:20:00Z\n'
    found: dict = {}
    try:
        import rerun
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            (root / 'captures' / conversation).mkdir(parents=True)
            (root / 'captures' / conversation / f'{conversation}.json').write_text(json.dumps(session))
            captured, staged, output, inputs = root / 'captured', root / 'staged', root / 'output', root / 'cache' / 'rebuild'
            for tree, owns in ((captured, ('x-v1.tex', 'x-v4.tex', 'x-v1.pdf')), (staged, ('x-v2.tex',))):
                refused = tree / 'claude' / 'chat' / 'download-refusal' / conversation
                refused.mkdir(parents=True)
                for own in owns:
                    (refused / f'{own}.txt').write_text(refusal)
            dressed = {conversation: '001-planted_chat'}
            folder = output / 'chat' / 'rebuilt' / f'001-planted_chat-{conversation[:8]}'
            unnamed = output / 'chat' / 'rebuilt' / conversation
            unnamed.mkdir(parents=True)
            (unnamed / 'old-v1.tex').write_text('stale')
            stores = {'captured': captured, 'staged': staged, 'output': output}
            facts_of = lambda: status.status_facts(root / 'captures', root / 'exports', org='ORG', pages=([], dressed),  # noqa: E731
                                                   image='image-a', inputs=inputs, **stores)
            offered = {line: acts for line, acts in status.facts.now_of(facts_of()).get('MAY', {}).items()}

            def rebuilt() -> None:
                reruns, read = status.chat_reruns(dressed, planted_rerun({}),
                                                  root / 'captures', root / 'exports', captured, output, image='image-a')
                status.write_reruns(reruns, read, output, inputs)
                status.write_histories(status.file_histories(dressed, 'image-a', root / 'captures', root / 'exports', captured, output, inputs)[0], output)
            rebuilt()
            found['written'] = {p.relative_to(folder).as_posix(): p.read_text() for p in sorted(folder.rglob('*')) if p.is_file()}
            rebuilt()
            found['again'] = {p.relative_to(folder).as_posix(): p.read_text() for p in sorted(folder.rglob('*')) if p.is_file()}
            found['unnamed'] = unnamed.exists()
            found['beside'] = sorted(p.name for p in (output / 'chat').iterdir())
            found['offered after'] = sorted(status.facts.now_of(facts_of()).get('MAY', {}))
    except (ImportError, AttributeError, TypeError, KeyError, ValueError) as missing:
        run('rebuild: its folders are remade whole by the rerun alone, and offered by content', False,
            f'the rerun remakes no folder under data/output/claude/chat/rebuilt ({missing!r})', check='rebuild.remakes_its_folders_from_data_input')
        return
    rebuild_line = status.spell.line('browser', 'rebuild')
    phrase = status.facts.phrase
    got_offer = offered.get(rebuild_line)
    counts = next(iter(got_offer.values())) if isinstance(got_offer, dict) and got_offer else None
    want_counts = {f'{folder}/': {phrase('never rerun here'): 3}, f'{unnamed}/': {phrase('no longer rebuilt'): 1}}
    want_written = {'x-v1.pdf.error.txt': 'the rerun leaves no file at its path\n', 'x-v1.tex': 'a\nb\n',
                    'x-v4.tex.error.txt': 'an edit the rerun finds its old text 0 times for, which the record answers as done\n'}
    whole = (counts == want_counts and found.get('written') == want_written and found.get('again') == want_written
             and found.get('unnamed') is False and found.get('beside') == ['file-history', 'rebuilt'] and rebuild_line not in found.get('offered after', []))
    run('rebuild: its folders are remade whole by the rerun alone, and offered by content', whole,
        None if whole else f'offered {got_offer!r}, where {want_counts!r}; found {found!r}, where written {want_written!r}',
        check='rebuild.remakes_its_folders_from_data_input')


@check(tier='code', on=['src/main/cli/library', 'src/main/markdown_projection.py'], says=('rebuild.deletes_only_what_it_no_longer_rebuilds',))
def check_rebuild_deletes_only_what_it_no_longer_rebuilds(run) -> None:
    """corpus-yoga browser rebuild deletes only the files it no longer rebuilds (issues/1319): rerun,
    a file it rebuilds to the same bytes stands untouched - the same inode, the same modification
    time - a file whose bytes change is written over in place, a file it no longer rebuilds goes,
    with a folder it leaves empty, and the side's folder itself stands throughout. Over a planted
    tree of three files in two sessions' folders, then the same tree with one file's text changed and
    one session's file dropped."""
    import importlib.util
    import tempfile
    spec = importlib.util.spec_from_file_location('library_status', SRC / 'main' / 'cli' / 'library' / 'library.py')
    assert spec is not None and spec.loader is not None
    status = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(status)
    found: dict = {}
    with tempfile.TemporaryDirectory() as scratch:
        output = Path(scratch).resolve() / 'output'
        root = status.rebuilt_root(output, 'code')
        same, changed, dropped = root / '001-a-aaaaaaaa' / 'x-v1.tex', root / '001-a-aaaaaaaa' / 'y-v1.tex', root / '002-b-bbbbbbbb' / 'z-v1.tex'
        status.write_rebuilds({same: 'same\n', changed: 'before\n', dropped: 'gone\n'}, output)
        before = {'root': root.stat().st_ino, 'same': (same.stat().st_ino, same.stat().st_mtime_ns), 'changed': changed.stat().st_ino}
        status.write_rebuilds({same: 'same\n', changed: 'after\n'}, output)
        found = {'root stands': root.is_dir() and root.stat().st_ino == before['root'],
                 'same untouched': (same.stat().st_ino, same.stat().st_mtime_ns) == before['same'],
                 'changed in place': changed.read_text() == 'after\n' and changed.stat().st_ino == before['changed'],
                 'dropped gone': not dropped.exists() and not dropped.parent.exists(),
                 'nothing beside': sorted(p.name for p in root.parent.iterdir()) == ['rebuilt']}
    whole = all(found.values())
    run('rebuild: a rerun deletes only the files it no longer rebuilds, and writes a changed file in place', whole,
        None if whole else f'found {found!r}', check='rebuild.deletes_only_what_it_no_longer_rebuilds')


class PlantedSandbox:
    """A sandbox held in memory for the dev gate: each command's answer and the files it leaves,
    as the planting scripts them - no container, no docker."""

    def __init__(self, scripted: dict) -> None:
        self.files: dict[str, bytes] = {}
        self.writes: dict[str, str] = {}
        self.scripted = scripted

    def write(self, path: str, data: bytes) -> None:
        self.files[path] = data
        self.writes[path] = str(int(self.writes.get(path, '0')) + 1)

    def read(self, path: str) -> bytes | None:
        return self.files.get(path)

    def copy(self, source: str, target: str) -> None:
        if source in self.files:
            self.write(target, self.files[source])

    def run(self, command: str, epoch: int | None, merged: bool):
        answer, leaves = self.scripted[command]
        for path, data in leaves.items():
            if data is None:
                self.files.pop(path, None)
            else:
                self.write(path, data)
        return answer

    def dated(self, epoch: int | None) -> None:
        pass

    def tree(self) -> dict[str, str]:
        import hashlib
        return {path: hashlib.sha256(data).hexdigest() for path, data in self.files.items()}

    def written(self) -> dict[str, str]:
        return {path: self.writes[path] for path in self.files}


def planted_rerun(scripted: dict):
    """What reruns a chat for the rebuild, in a sandbox held in memory."""
    def rerun_chat(record: dict, _):
        import rerun
        given, tally = rerun.rerun(record, PlantedSandbox(scripted))
        return given, {}, tally.calls
    return rerun_chat


@check(tier='code', on=['src/main/cli/library'], says=('library.rerun_untrusts_what_a_diverging_call_changed',))
def check_library_rerun_untrusts_what_a_diverging_call_changed(run) -> None:
    """The second rebuild strategy reruns a chat's calls in a sandbox, the record its oracle call by
    call (issues/1318): a file a write gives is exact; one a command whose answer matches the
    record's made is consistent; each file a command whose answer differs changed is untrusted, a
    matched command later changing it trusts it no more, and a later write of its whole text trusts
    it again; an edit whose old text the rerun finds otherwise than the record says untrusts its
    file. Over a planted record in an in-memory sandbox: a.txt written then edited where the rerun
    finds no old text, b.txt made by a matched command then changed by a diverging one, c.txt made
    by the diverging command and then written whole."""
    home = '/home/claude'

    def use(at, name, uid, **inp):
        return {'type': 'tool_use', 'id': uid, 'name': name, 'input': inp, 'start_timestamp': at}

    def done(uid, said='ok', handed=()):
        return {'type': 'tool_result', 'tool_use_id': uid, 'is_error': False,
                'content': [{'type': 'text', 'text': said}] + [{'type': 'local_resource', 'file_path': path, 'uuid': file} for path, file in handed]}

    answered = lambda code: json.dumps({'returncode': code, 'stdout': '', 'stderr': ''})   # noqa: E731
    record = {'uuid': 'c7cccccc-0000-4000-8000-000000000007', 'name': 'seventh', 'chat_messages': [
        {'uuid': 'a1', 'parent_message_uuid': None, 'sender': 'assistant', 'created_at': '2026-03-01T00:00:00Z', 'content': [
            use('2026-03-01T00:00:01Z', 'create_file', 'c1', path=f'{home}/a.txt', file_text='one\n'), done('c1', handed=[(f'{home}/a.txt', 'ua1')]),
            use('2026-03-01T00:00:02Z', 'bash_tool', 'b1', command='make b'), done('b1', answered(0), [(f'{home}/b.txt', 'ub1')]),
            use('2026-03-01T00:00:03Z', 'bash_tool', 'b2', command='make c'), done('b2', answered(0), [(f'{home}/c.txt', 'uc1')]),
            use('2026-03-01T00:00:04Z', 'bash_tool', 'b3', command='touch b'), done('b3', answered(0), [(f'{home}/b.txt', 'ub2')]),
            use('2026-03-01T00:00:05Z', 'create_file', 'c2', path=f'{home}/c.txt', file_text='sea\n'), done('c2', handed=[(f'{home}/c.txt', 'uc2')]),
            use('2026-03-01T00:00:06Z', 'str_replace', 'r1', path=f'{home}/a.txt', old_str='zzz', new_str='q'), done('r1', handed=[(f'{home}/a.txt', 'ua2')])]}]}
    try:
        import rerun
        box = PlantedSandbox({
            'make b': (rerun.Answer(0, b'', b''), {f'{home}/b.txt': b'bee\n'}),
            'make c': (rerun.Answer(1, b'', b'no rule\n'), {f'{home}/c.txt': b'wrong\n', f'{home}/b.txt': b'bent\n'}),
            'touch b': (rerun.Answer(0, b'', b''), {f'{home}/b.txt': b'bent again\n'})})
        given, _ = rerun.rerun(record, box)
        got = {uuid: (made.data, made.evidence, made.why) for uuid, made in given.items()}
    except (ImportError, AttributeError, TypeError, KeyError) as missing:
        got = {'error': repr(missing)}
    diverged = 'a command whose answer differs from the record changed it'
    want = {'ua1': (b'one\n', 'exact', None), 'ub1': (b'bee\n', 'consistent', None), 'uc1': (None, None, diverged),
            'ub2': (None, None, diverged), 'uc2': (b'sea\n', 'exact', None),
            'ua2': (None, None, 'an edit the rerun finds its old text 0 times for, which the record answers as done')}
    run('library: the rerun untrusts each file a diverging call changed, and trusts a whole write again', got == want,
        None if got == want else f'rerun {got!r}, where {want!r}', check='library.rerun_untrusts_what_a_diverging_call_changed')


@check(tier='code', on=['src/main/cli/library'], says=('library.rerun_untrusts_a_copy_of_an_untrusted_file',))
def check_library_rerun_untrusts_a_copy_of_an_untrusted_file(run) -> None:
    """A file a command copies from an untrusted file is untrusted, whether or not the copy changes its
    bytes, and so is one a diverging command writes again with the same bytes. Over a planted record
    in an in-memory sandbox: d.tex written, copied out and handed over; edited where the rerun finds
    no old text, copied out again to the same bytes and handed over; written whole, copied out and
    handed over, trusted again; e.tex edited so before its first copy; f.txt written, then written again the
    same by a command whose answer differs; g.tex edited where the rerun finds no old text, then changed
    and copied out by one command; h.tex, trusted, changed and copied out by one command."""
    home, outputs = '/home/claude', '/mnt/user-data/outputs'
    seconds = iter(range(1, 60))

    def call(name, answer='ok', handed=(), **given):
        at = next(seconds)
        return [{'type': 'tool_use', 'id': f'c{at}', 'name': name, 'input': given, 'start_timestamp': f'2026-03-01T00:00:{at:02}Z'},
                {'type': 'tool_result', 'tool_use_id': f'c{at}', 'is_error': False, 'content': [{'type': 'text', 'text': answer}] + [
                    {'type': 'local_resource', 'file_path': path, 'uuid': own} for path, own in handed]}]
    ran = json.dumps({'returncode': 0, 'stdout': '', 'stderr': ''})
    unfound = {'old_str': 'zzz', 'new_str': 'q'}
    record = {'uuid': 'c8cccccc-0000-4000-8000-000000000008', 'name': 'eighth', 'chat_messages': [
        {'uuid': 'a1', 'parent_message_uuid': None, 'sender': 'assistant', 'created_at': '2026-03-01T00:00:00Z', 'content': [
            *call('create_file', path=f'{home}/d.tex', file_text='one'), *call('bash_tool', ran, [(f'{outputs}/d.tex', 'd1')], command='copy d'),
            *call('str_replace', path=f'{home}/d.tex', **unfound), *call('bash_tool', ran, [(f'{outputs}/d.tex', 'd2')], command='copy d'),
            *call('create_file', path=f'{home}/d.tex', file_text='three'), *call('bash_tool', ran, [(f'{outputs}/d.tex', 'd3')], command='copy d anew'),
            *call('create_file', path=f'{home}/e.tex', file_text='two'), *call('str_replace', path=f'{home}/e.tex', **unfound),
            *call('bash_tool', ran, [(f'{outputs}/e.tex', 'e1')], command='copy e'),
            *call('create_file', path=f'{home}/f.txt', file_text='four'), *call('bash_tool', ran, [(f'{home}/f.txt', 'f1')], command='make f'),
            *call('create_file', path=f'{home}/g.tex', file_text='five'), *call('str_replace', path=f'{home}/g.tex', **unfound),
            *call('bash_tool', ran, [(f'{outputs}/g.tex', 'g1')], command='change g and copy it'),
            *call('create_file', path=f'{home}/h.tex', file_text='seven'),
            *call('bash_tool', ran, [(f'{outputs}/h.tex', 'h1')], command='change h and copy it')]}]}
    try:
        import rerun
        given, _ = rerun.rerun(record, PlantedSandbox({
            'copy d': (rerun.Answer(0, b'', b''), {f'{outputs}/d.tex': b'one'}), 'copy d anew': (rerun.Answer(0, b'', b''), {f'{outputs}/d.tex': b'three'}),
            'copy e': (rerun.Answer(0, b'', b''), {f'{outputs}/e.tex': b'two'}), 'make f': (rerun.Answer(1, b'', b'no rule\n'), {f'{home}/f.txt': b'four'}),
            'change g and copy it': (rerun.Answer(0, b'', b''), {f'{home}/g.tex': b'six', f'{outputs}/g.tex': b'six'}),
            'change h and copy it': (rerun.Answer(0, b'', b''), {f'{home}/h.tex': b'eight', f'{outputs}/h.tex': b'eight'})}))
        got = {own: (made.data, made.why) for own, made in given.items()}
    except (ImportError, AttributeError, TypeError, KeyError) as missing:
        got = {'error': repr(missing)}
    edited = 'an edit the rerun finds its old text 0 times for, which the record answers as done'
    want = {'d1': (b'one', None), 'd2': (None, edited), 'd3': (b'three', None), 'e1': (None, edited),
            'f1': (None, 'a command whose answer differs from the record changed it'), 'g1': (None, edited), 'h1': (b'eight', None)}
    run('library: the rerun untrusts a copy of an untrusted file, its bytes changed by the copy or not', got == want,
        None if got == want else f'rerun {got!r}, where {want!r}', check='library.rerun_untrusts_a_copy_of_an_untrusted_file')



class PlantedCompiler(PlantedSandbox):
    """An in-memory sandbox whose `compile` answers with the length of t.tex and leaves t.pdf made
    from it, and whose `make` leaves n.txt and answers nothing."""

    def __init__(self) -> None:
        super().__init__({})

    def __enter__(self):
        return self

    def __exit__(self, *_) -> None:
        pass

    def run(self, command: str, epoch: int | None, merged: bool):
        import rerun
        home = '/home/claude'
        if command == 'make':
            self.write(f'{home}/n.txt', b'n')
            return rerun.Answer(0, b'', b'')
        text = self.files.get(f'{home}/t.tex', b'')
        self.write(f'{home}/t.pdf', b'pdf of ' + text)
        return rerun.Answer(0, f'written {len(text)} bytes\n'.encode(), b'')


@check(tier='code', on=['src/main/cli/library'], says=('library.suggested_revision_is_vetted_by_the_record', 'library.accepted_suggestion_stands_among_the_remade',
                                                          'library.accepted_suggestion_names_the_later_answer_it_does_not_fit'))
def check_library_vets_suggested_revisions(run) -> None:
    """A copy the person saved is accepted as the revision they suggest it is only where every answer
    the record holds that turns on it is answered with it in place (issues/1334). Over a planted chat:
    t.tex written, compiled and handed over with t.pdf; compiled again to an answer only a longer
    t.tex gives, both handed over again; n.txt made by a command and handed over. A t-v2.tex of that
    length is accepted and t.pdf made from it given; one of another length is rejected by that answer;
    a t-v2.pdf of other bytes than the accepted t.tex makes is rejected; n-v1.txt of other bytes than the rerun's is accepted
    as well as it, a defect; and README.md is no suggestion. An edit of t.tex answered as done whose old
    text t-v2.tex does not hold leaves it accepted, that edit named; one of n.txt after it is written
    whole says nothing of n-v1.txt."""
    import tempfile
    uuid, home = 'dacccccc-0000-4000-8000-00000000000d', '/home/claude'

    def call(minute, name, uid, answer, files=(), **inp):
        at = f'2026-03-01T00:{minute:02}:00Z'
        return [{'type': 'tool_use', 'id': uid, 'name': name, 'input': inp, 'start_timestamp': at},
                {'type': 'tool_result', 'tool_use_id': uid, 'is_error': False, 'stop_timestamp': at, 'content': [{'type': 'text', 'text': answer}] + [
                    {'type': 'local_resource', 'file_path': f'{home}/{file}', 'uuid': own} for file, own in files]}]
    ran = lambda out: json.dumps({'returncode': 0, 'stdout': out, 'stderr': ''})   # noqa: E731
    paths = lambda *names: [f'{home}/{name}' for name in names]   # noqa: E731
    record = {'uuid': uuid, 'name': 'thirteenth', 'chat_messages': [{'uuid': 'm', 'sender': 'assistant', 'created_at': '2026-03-01T00:00:00Z', 'content': [
        *call(1, 'create_file', 'c1', 'done', path=f'{home}/t.tex', file_text='one'), *call(2, 'bash_tool', 'c2', ran('written 3 bytes\n'), command='compile'),
        *call(3, 'present_files', 'c3', '', [('t.tex', 'x1'), ('t.pdf', 'p1')], filepaths=paths('t.tex', 't.pdf')),
        *call(4, 'bash_tool', 'c4', ran('written 5 bytes\n'), command='compile'),
        *call(5, 'present_files', 'c5', '', [('t.tex', 'x2'), ('t.pdf', 'p2')], filepaths=paths('t.tex', 't.pdf')),
        *call(6, 'bash_tool', 'c6', ran(''), command='make'), *call(7, 'present_files', 'c7', '', [('n.txt', 'n1')], filepaths=paths('n.txt')),
        *call(8, 'str_replace', 'c8', 'done', path=f'{home}/t.tex', old_str='zzz', new_str='q'), *call(9, 'create_file', 'c9', 'done', path=f'{home}/n.txt', file_text='whole'),
        *call(10, 'str_replace', 'c10', 'done', path=f'{home}/n.txt', old_str='zzz', new_str='q')]}]}

    def vetted(saved: dict[str, bytes]) -> tuple[dict, dict]:
        import library
        import rerun
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            chat = lambda species: root / 'data' / 'claude' / 'chat' / species / uuid   # noqa: E731
            for folder in ('download-refusal', 'suggested-revision'):
                chat(folder).mkdir(parents=True)
            (root / 'captures' / uuid).mkdir(parents=True)
            (root / 'captures' / uuid / f'{uuid}.json').write_text(json.dumps(record))
            for own in ('t-v1.tex', 't-v2.tex', 't-v1.pdf', 't-v2.pdf', 'n-v1.txt'):
                (chat('download-refusal') / f'{own}.txt').write_text('answered: 404\non: t\n')
            for name, data in {**saved, 'README.md': b'an account'}.items():
                (chat('suggested-revision') / name).write_bytes(data)
            out, read = library.chat_reruns({}, lambda *_: ({}, {}, []), root / 'captures', root / 'exports', root / 'data', root / 'output',
                                            vet_chat=lambda chat, _, suggested: rerun.vetted(chat, suggested, PlantedCompiler))
        return ({path.name: data for path, data in out.items()},
                {name: (verdict.accepted, verdict.defect, verdict.why) for name, verdict in read[uuid].verdicts.items()})
    try:
        files, verdicts = vetted({'t-v2.tex': b'three', 't-v2.pdf': b'pdf of other', 'n-v1.txt': b'm', 't-v1.tex': b'one'})
        _, other = vetted({'t-v2.tex': b'seven!!'})
        _, pair = vetted({'t-v2.tex': b'three', 't-v2.pdf': b'pdf of three'})
    except (ImportError, AttributeError, TypeError, KeyError) as missing:
        files, verdicts, other, pair = {}, {'error': repr(missing)}, {}, {}
    says = {name: verdict[:2] if isinstance(verdict, tuple) else verdict for name, verdict in {**verdicts, 'other t-v2.tex': other.get('t-v2.tex')}.items()}
    want = {'t-v1.tex': (True, False), 't-v2.tex': (True, False), 't-v2.pdf': (False, False), 'n-v1.txt': (True, True), 'other t-v2.tex': (False, False)}
    named = 'written 5 bytes' in str(verdicts.get('t-v2.tex')) and 'written 7 bytes' in str(other.get('t-v2.tex')) and 'written 5 bytes' in str(other.get('t-v2.tex'))
    run('library: a suggested revision is accepted only where every answer that turns on it is the record\'s, the answer named', says == want and named,
        None if says == want and named else f'judged {says}, where {want}; the reasons read {verdicts} and {other}', check='library.suggested_revision_is_vetted_by_the_record')
    compared = pair.get('t-v2.pdf', (None, None, 'unvetted'))
    run('library: a suggestion made from another is judged with the other in place, whatever their names', compared == (True, False, 'the rerun gives the same file, up to the declared latitude'),
        None if compared[2].startswith('the rerun gives the same file') else f'the t-v2.pdf made from the saved t-v2.tex is judged {compared}',
        check='library.suggested_revision_is_vetted_by_the_record')
    stands = {name: files.get(name) for name in ('t-v1.tex', 't-v2.tex', 't-v2.pdf', 'n-v1.txt')}
    due = {'t-v1.tex': b'one', 't-v2.tex': b'three', 't-v2.pdf': b'pdf of three', 'n-v1.txt': b'n'}
    beside = sorted(name for name in files if name.endswith('.suggestion.txt'))
    kept = beside == [f'{name}.suggestion.txt' for name in ('n-v1.txt', 't-v1.tex', 't-v2.pdf', 't-v2.tex')]
    run('library: an accepted suggestion stands where the rerun gives no file, what is made from it after it, and its verdict beside it', stands == due and kept,
        None if stands == due and kept else f'the rebuild leaves {stands}, where {due}, and the verdicts {beside}', check='library.accepted_suggestion_stands_among_the_remade')
    later = {name: [line for line in files.get(f'{name}.suggestion.txt', b'').decode().splitlines() if 'does not fit' in line] for name in ('t-v2.tex', 'n-v1.txt')}
    fits = len(later['t-v2.tex']) == 1 and '2026-03-01T00:08:00Z' in later['t-v2.tex'][0] and not later['n-v1.txt']
    run('library: an accepted suggestion names the first later answer it does not fit, until its file is written whole', fits,
        None if fits else f'the verdicts say {later}', check='library.accepted_suggestion_names_the_later_answer_it_does_not_fit')


class PlantedPatcher(PlantedCompiler):
    """An in-memory sandbox whose commands answer by the files they find: `patch <name>` adds a word to a
    file that lacks it and says so, `count <name>` says how long a file is, `copy <name>` hands it out."""

    def run(self, command: str, epoch: int | None, merged: bool):
        import rerun
        verb, name = command.split()
        path = f'/home/claude/{name}'
        text = self.files.get(path, b'')
        if verb == 'patch':
            self.write('/home/claude/patch.py', b'patch')
            if text.endswith(b' two'):
                return rerun.Answer(0, b'Not found.\n', b'')
            self.write(path, text + b' two')
            return rerun.Answer(0, b'Done.\n', b'')
        if verb == 'copy':
            self.write(f'/mnt/user-data/outputs/{name}', text)
            return rerun.Answer(0, b'', b'')
        return rerun.Answer(0, f'{len(text)}\n'.encode(), b'')


@check(tier='code', on=['src/main/cli/library', 'src/main/sandbox'], says=('library.rerun_undoes_a_failed_command_where_an_answer_says_so',
                                                                          'library.file_resting_on_an_undone_command_says_so'))
def check_library_rerun_undoes_a_failed_command(run) -> None:
    """A command that failed in the chat and has further effects in the rerun has them undone only where
    the first later answer that turns on them is the record's with them undone and not with them left in; a
    file that holds or copies one put back says so beside it, and one written whole since does not. Over a
    planted chat of files written, then patched by a command the chat answers as failed: a.txt patched again to
    `Done.`, copied and handed over, then written whole; b.txt counted at the length the patch gives; c.txt never
    answered for again."""
    import tempfile
    from unittest import mock
    home, outputs, uuid = '/home/claude', '/mnt/user-data/outputs', 'c9cccccc-0000-4000-8000-000000000009'
    seconds = iter(range(1, 60))
    ran = lambda out, code=0, err='': json.dumps({'returncode': code, 'stdout': out, 'stderr': err})   # noqa: E731

    def call(name, answer='ok', handed=(), **given):
        at = next(seconds)
        return [{'type': 'tool_use', 'id': f'c{at}', 'name': name, 'input': given, 'start_timestamp': f'2026-03-01T00:00:{at:02}Z'},
                {'type': 'tool_result', 'tool_use_id': f'c{at}', 'is_error': False, 'content': [{'type': 'text', 'text': answer}] + [
                    {'type': 'local_resource', 'file_path': f'{outputs}/{path}', 'uuid': own} for path, own in handed]}]
    refused = ran('', 1, "Traceback (most recent call last):\nFileNotFoundError: no such file\n")
    record = {'uuid': uuid, 'name': 'ninth', 'chat_messages': [{'uuid': 'm', 'sender': 'assistant', 'created_at': '2026-03-01T00:00:00Z', 'content': [
        *(item for name in 'abc' for item in call('create_file', path=f'{home}/{name}.txt', file_text=f'{name}ne')),
        *(item for name in 'abc' for item in call('bash_tool', refused, command=f'patch {name}.txt')),
        *call('bash_tool', ran('Done.\n'), command='patch a.txt'), *call('bash_tool', ran('7\n'), command='count b.txt'),
        *(item for name in 'abc' for item in call('bash_tool', ran(''), [(f'{name}.txt', f'{name}1')], command=f'copy {name}.txt')),
        *call('create_file', path=f'{home}/a.txt', file_text='whole'), *call('bash_tool', ran(''), [('a.txt', 'a2')], command='copy a.txt')]}]}
    try:
        import library
        import sandbox
        with tempfile.TemporaryDirectory() as scratch, mock.patch.object(sandbox, 'Docker', lambda *_: PlantedPatcher()):
            root = Path(scratch).resolve()
            refusals = root / 'data' / 'claude' / 'chat' / 'download-refusal' / uuid
            refusals.mkdir(parents=True)
            (root / 'captures' / uuid).mkdir(parents=True)
            (root / 'captures' / uuid / f'{uuid}.json').write_text(json.dumps(record))
            for own in ('a-v1.txt', 'a-v2.txt', 'b-v1.txt', 'c-v1.txt'):
                (refusals / f'{own}.txt').write_text('answered: 404\non: t\n')
            out, _ = library.chat_reruns({}, sandbox.rerun_chat, root / 'captures', root / 'exports', root / 'data', root / 'output')
        files = {path.name: data.decode() for path, data in out.items()}
    except (ImportError, AttributeError, TypeError, KeyError) as missing:
        files = {'error': repr(missing)}
    said = 'a command whose answer differs from the record changed it\n'
    given = {name: text for name, text in files.items() if not name.endswith('.working.txt')}
    want = {'a-v1.txt': 'ane two', 'a-v2.txt': 'whole', 'b-v1.txt.error.txt': said, 'c-v1.txt.error.txt': said}
    run('library: what a command that failed in the chat did here is undone only where a later answer says so', given == want,
        None if given == want else f'the rebuild leaves {given}, where {want}', check='library.rerun_undoes_a_failed_command_where_an_answer_says_so')
    working = {name: text for name, text in files.items() if name.endswith('.working.txt')}
    note = working.get('a-v1.txt.working.txt', '')
    shown = list(working) == ['a-v1.txt.working.txt'] and all(part in note for part in (
        '2026-03-01T00:00:04Z', 'patch a.txt', 'FileNotFoundError: no such file', f'{home}/a.txt', '2026-03-01T00:00:07Z', 'Done.', 'Not found.', 'not known'))
    run('library: a file that rests on a command undone says so beside it, with the answers that say why', shown,
        None if shown else f'the notes are {working}', check='library.file_resting_on_an_undone_command_says_so')


@check(tier='code', on=['src/main/cli/library'], says=('rebuild.reruns_each_refused_revision',))
def check_rebuild_reruns_each_refused_revision(run) -> None:
    """corpus-yoga browser rebuild writes, for each revision whose refusal data/input holds, its
    bytes as the chat's calls rerun leave them at rebuilt/<chat>/<stem>-v<n><ext>, else why not at
    that path with .error.txt appended (issues/1318, issues/1335). Over the planted record of
    planted_session, x-v1.tex, x-v4.tex and x-v1.pdf refused, rerun in an in-memory sandbox:
    x-v1.tex written by its calls, x-v4.tex untrusted by the edit that finds nothing, x-v1.pdf left
    by no call."""
    import tempfile
    session = planted_session()
    conversation = session['uuid']
    try:
        import library
        import rerun
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            (root / 'captures' / conversation).mkdir(parents=True)
            (root / 'captures' / conversation / f'{conversation}.json').write_text(json.dumps(session))
            refused = root / 'captured' / 'claude' / 'chat' / 'download-refusal' / conversation
            refused.mkdir(parents=True)
            for own in ('x-v1.tex', 'x-v4.tex', 'x-v1.pdf'):
                (refused / f'{own}.txt').write_text('answered: 404 Missing files\n')
            output = root / 'output'
            given, _ = library.chat_reruns({conversation: '001-planted_chat'}, planted_rerun({}),
                                           root / 'captures', root / 'exports', root / 'captured', output)
            folder = output / 'chat' / 'rebuilt' / f'001-planted_chat-{conversation[:8]}'
            got = {path.relative_to(folder).as_posix(): data for path, data in given.items()}
    except (ImportError, AttributeError, TypeError, KeyError, ValueError) as missing:
        got = {'error': repr(missing)}
    want = {'x-v1.tex': b'a\nb\n', 'x-v4.tex.error.txt': b'an edit the rerun finds its old text 0 times for, which the record answers as done\n',
            'x-v1.pdf.error.txt': b'the rerun leaves no file at its path\n'}
    run('rebuild: each refused revision is rerun into rebuilt/<chat>/', got == want,
        None if got == want else f'rerun {got!r}, where {want!r}', check='rebuild.reruns_each_refused_revision')


@check(tier='code', on=['src/main/cli/library', 'src/main/export/files_from_output.py'], says=(
    'history.each_version_cites_its_stretch_and_its_calls', 'history.an_unrebuilt_version_names_the_answer_that_differs',
    'history.a_change_the_record_lacks_is_a_possible_gap', 'history.each_cited_call_is_found_by_its_pointer', 'history.a_commit_is_found_by_its_bytes', 'history.stands_where_it_cannot_be_made'))
def check_history(run) -> None:
    """Each file a chat handed over has a history (issues/1450): each version with the messages since the
    one before it, linked where the chat's markdown holds them, the calls that changed the file - a copy
    of it no change - and what is held for it and against it. Over a planted chat, rerun in memory: x.md
    written and handed over; copied and searched, its word found on a line no call puts it on, edited, copied back and
    handed over; compiled to an answer the rerun does not give and handed over; y.md made by a command
    that differs, and z.md counted beside it to another answer, which says nothing of z.md. A commit
    holds the first version's bytes. A second chat, owed no rerun, says its commands were not rerun, and
    hands one name over from two folders, then again unchanged from the first;
    with no image, the first chat's histories stand as they were."""
    import importlib
    import re
    import tempfile
    from typing import Any, cast
    from unittest import mock
    home, outputs = '/home/claude', '/mnt/user-data/outputs'
    first, second = 'cbcccccc-0000-4000-8000-00000000000b', 'ceeeeeee-0000-4000-8000-00000000000e'
    ran = lambda out: json.dumps({'returncode': 0, 'stdout': out, 'stderr': ''})   # noqa: E731

    def call(minute, name, answer='ok', handed=(), **given):
        at = f'2026-03-01T00:{minute:02}:00Z'
        return [{'type': 'tool_use', 'id': f'c{minute}', 'name': name, 'input': given, 'start_timestamp': at},
                {'type': 'tool_result', 'tool_use_id': f'c{minute}', 'is_error': False, 'content': [{'type': 'text', 'text': answer}] + [
                    {'type': 'local_resource', 'file_path': path, 'uuid': own} for path, own in handed]}]
    message = lambda uuid, minute, sender, *calls: {'uuid': uuid, 'sender': sender, 'created_at': f'2026-03-01T00:{minute:02}:00Z',   # noqa: E731
                                                    'content': [block for made in calls for block in made]}
    x, copy, y, z = f'{outputs}/x.md', f'{home}/x.md', f'{home}/y.md', f'{home}/z.md'
    record = {'uuid': first, 'name': 'eleventh', 'chat_messages': [
        message('m1', 1, 'human'),
        message('m2', 2, 'assistant', call(2, 'create_file', path=x, file_text='one\n', description='Write x'), call(3, 'present_files', handed=[(x, 'x1')], filepaths=[x])),
        message('m3', 4, 'human'), message('m4', 5, 'human'),
        message('m5', 6, 'assistant', call(6, 'bash_tool', ran('9:one\n'), command=f'cp {x} {copy}; grep -n one {copy}'),
                call(7, 'str_replace', path=copy, old_str='one', new_str='two', description='Say two'),
                call(8, 'bash_tool', ran(''), [(x, 'x2')], command=f'cp {copy} {x}')),
        message('m6', 9, 'assistant', call(9, 'bash_tool', ran('made\n'), [(x, 'x3')], command=f'make {x}')),
        message('m7', 10, 'assistant', call(10, 'create_file', path=z, file_text='z\n'), call(11, 'bash_tool', ran('made\n'), [(y, 'y1')], command='make y'),
                call(12, 'bash_tool', ran('7\n'), [(z, 'z1')], command='count y.md z.md'))]}
    other = {'uuid': second, 'name': 'twelfth', 'chat_messages': [message(
        'n1', 1, 'assistant', *(call(minute, 'create_file', path=f'{outputs}/{at}/x.md', file_text=at) for minute, at in ((1, 'a'), (2, 'b'))),
        call(3, 'bash_tool', ran(''), [(f'{outputs}/{at}/x.md', f'w{at}') for at in 'ab'], command='touch x.md'),
        call(4, 'present_files', handed=[(f'{outputs}/a/x.md', 'wa2')], filepaths=[f'{outputs}/a/x.md']))]}
    got: dict[str, str] = {}
    stood = offered = None
    met: dict = {}
    try:
        library, history, rerun = (importlib.import_module(name) for name in ('library', 'history', 'rerun'))
        said = lambda out: rerun.Answer(0, out, b'')   # noqa: E731
        script = {f'cp {x} {copy}; grep -n one {copy}': (said(b'1:one\n'), {copy: b'one\n'}), f'cp {copy} {x}': (said(b''), {x: b'two\n'}),
                  f'make {x}': (said(b'failed\n'), {x: b'three\n'}), 'make y': (said(b'failed\n'), {y: b'y\n'}), 'count y.md z.md': (said(b'2\n'), {})}
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            for chat in (record, other):
                (root / 'captures' / chat['uuid']).mkdir(parents=True)
                (root / 'captures' / chat['uuid'] / f'{chat["uuid"]}.json').write_text(json.dumps(chat))
            refused = root / 'data' / 'claude' / 'chat' / 'download-refusal' / first
            refused.mkdir(parents=True)
            for own in ('x-v1.md', 'x-v2.md', 'x-v3.md', 'y-v1.md', 'z-v1.md'):
                (refused / f'{own}.txt').write_text('answered: 404\non: t\n')
            markdown = root / 'markdown' / 'claude' / 'chat' / 'conversations'
            markdown.mkdir(parents=True)
            (markdown / f'001-planted-{first[:8]}.md').write_text(''.join(f'## Human (1) <a id="m{n}"></a>\n' for n in range(1, 7)))
            dressed, output, inputs = {first: '001-planted'}, root / 'output', root / 'inputs'
            where = (root / 'captures', root / 'exports', root / 'data', output, inputs)
            with (mock.patch.object(history, 'commits', lambda: {history.blob(b'one\n'): history.Commit('abcdef0123456789', '2026-03-02', 'x.md')})):
                reruns, read = library.chat_reruns(dressed, planted_rerun(script), root / 'captures', root / 'exports', root / 'data', output, image='image-a')
                library.write_reruns(reruns, read, output, inputs)
                made, _, met = history.histories(dressed, 'image-a', *where, root / 'markdown')
                library.write_histories(made, output)
                got = {f'{path.parent.name[-8:]}/{path.name}': text for path, text in made.items()}
                left, _ = library.file_histories(dressed, None, *where)
                stood = {path for path, text in left.items() if made.get(path) != text}
                offered = library.rebuild_act(left, output)
    except (ImportError, AttributeError, TypeError, KeyError, ValueError) as missing:
        got = {'error': repr(missing)}
    text = got.get(f'{first[:8]}/x.md.history.md', '')
    parts = {part.split('\n', 1)[0]: part for part in text.split('\n## ')[1:]}
    version = {n: next((part for title, part in parts.items() if title.startswith(f'version {n} ')), '') for n in (1, 2, 3)}
    link = lambda uuid: f'conversations/001-planted-{first[:8]}.md#{uuid})'   # noqa: E731
    changed = {n: version[n].split('- evidence:')[0] for n in version}
    unchanged = got.get(f'{second[:8]}/x.md.history.md', '').split('## version 3')[-1]
    cited = (link('m1') in version[1] and link('m2') in version[1] and '2 message(s), everything since the chat began' in version[1]
             and link('m3') in version[2] and link('m5') in version[2] and '3 message(s), everything since version 1' in version[2]
             and 'c2]' in version[1] and 'Write x' in version[1] and 'c7]' in changed[2] and 'Say two' in changed[2]
             and 'c6]' not in changed[2] and 'c8]' not in version[2] and 'changed by no call the record holds since version 1' in unchanged and "every byte from the record's own text" in version[1])
    run('history: each version cites the messages since the one before it and the calls that changed the file, a copy no change', cited,
        None if cited else f'the histories are {got!r}', check='history.each_version_cites_its_stretch_and_its_calls')
    def pointed(pointer: str):
        import functools
        return functools.reduce(lambda node, step: node[int(step) if isinstance(node, list) else step], pointer.split('/')[1:], cast(Any, record))
    called = [(own, pointed(pointer)) for own, pointer in re.findall(r' (c\d+)\](?:\([^)]*\))? `(/[^`]*)`', text)]
    top = text.split('\n## ')[0]
    points = (len(called) >= 5 and all(isinstance(block, dict) and own in (block.get('id'), block.get('tool_use_id')) for own, block in called)
              and '/chat_messages/1/content/0' in top and '/chat_messages/4/content/1' in top and 'line 9' in top and top.count('    jq ') == 2 and f'{first}.json' in top)
    run('history: each cited call or answer is found in the record by its pointer, and the top shows how', points,
        None if points else f'the pointers lead to {called!r}, and the top reads {top!r}', check='history.each_cited_call_is_found_by_its_pointer')
    differs = 'against - not rebuilt' in version[3] and 'c9]' in version[3] and 'the chat has `made`, where the rerun has `failed`' in version[3] and 'for - rebuilt' not in version[3]
    run('history: a version that cannot be rebuilt names the answer that says so, and what each side says', differs,
        None if differs else f'version 3 reads {version[3]!r}', check='history.an_unrebuilt_version_names_the_answer_that_differs')
    gaps = [part for title, part in parts.items() if title.startswith('possible gap')]
    beside = got.get(f'{first[:8]}/z.md.history.md', 'none')
    gapped = (len(gaps) == 1 and 'c6]' in gaps[0] and 'since ' in gaps[0] and 'c2]' in gaps[0] and '`9:one`' in gaps[0] and '`1:one`' in gaps[0]
              and list(parts).index(next(title for title in parts if title.startswith('possible gap'))) == 1 and 'version 1' in beside and 'possible gap' not in beside
              and {path.name: times for path, times in met.items()} == {'x.md.history.md': ['2026-03-01 00:06:00']})
    run('history: an answer that differs about a trusted file no call had changed is a possible gap, one an untrusted file may explain is not', gapped,
        None if gapped else f'the gaps are {gaps!r}, told as {met!r}, in {list(parts)}, and z.md reads {beside!r}', check='history.a_change_the_record_lacks_is_a_possible_gap')
    committed = 'commit abcdef0123 of 2026-03-02' in version[1] and '`x.md`' in version[1] and 'commit' not in version[2] + version[3]
    run('history: a commit is cited for the version whose bytes it holds, and for no other', committed,
        None if committed else f'the versions read {version!r}', check='history.a_commit_is_found_by_its_bytes')
    unrerun = 'were not rerun' in got.get(f'{second[:8]}/x.md.history.md', '') and 'were not rerun' not in text
    kept = unrerun and stood == set() and offered is None
    run("history: a chat owed no rerun says its commands were not rerun, and one that cannot be rerun here keeps the histories that stand", kept,
        None if kept else f'the histories are {sorted(got)}, {stood} would change, and the rebuild is offered as {offered}', check='history.stands_where_it_cannot_be_made')


@check(tier='code', on=['src/main/cli/library'], says=('library.offers_each_owed_rerun',))
def check_library_offers_each_owed_rerun(run) -> None:
    """The library's status offers corpus-yoga browser rebuild over each chat folder of rebuilt/ the
    rerun owes, where a sandbox image stands (issues/1318): never rerun here, where no rerun has
    recorded what it read; not standing, each refused revision whose file and .error.txt are both
    absent; rerun from other inputs, where the image, the record or an upload has changed since;
    not what the last rerun here left, where a file in the folder has changed since (issues/1335);
    nothing where the folder holds what it recorded; under another name, image or none, where only the
    chat's name has changed since, and nothing once the rebuild has renamed it (issues/1432); and no rerun offer where no image stands.
    Over the planted record of planted_session, x-v1.tex, x-v4.tex and x-v1.pdf refused."""
    import tempfile
    session = planted_session()
    conversation = session['uuid']
    found: dict = {}
    try:
        import library
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            (root / 'captures' / conversation).mkdir(parents=True)
            (root / 'captures' / conversation / f'{conversation}.json').write_text(json.dumps(session))
            refused = root / 'captured' / 'claude' / 'chat' / 'download-refusal' / conversation
            refused.mkdir(parents=True)
            for own in ('x-v1.tex', 'x-v4.tex', 'x-v1.pdf'):
                (refused / f'{own}.txt').write_text('answered: 404 Missing files\n')
            output, inputs = root / 'output', root / 'cache' / 'rebuild'
            folder = output / 'chat' / 'rebuilt' / f'001-planted_chat-{conversation[:8]}'
            line = library.spell.line('browser', 'rebuild')

            def offered(image):
                said = library.status_facts(root / 'captures', root / 'exports', org='ORG', pages=([], {conversation: '001-planted_chat'}),
                                            captured=root / 'captured', staged=root / 'staged', output=output, image=image, inputs=inputs)
                acts = library.facts.now_of(said).get('MAY', {}).get(line) or {}
                return next(iter(acts.values()), {}).get(library.held.shown(folder))
            found['no image'] = offered(None)
            found['never'] = offered('image-a')
            read = library.rerun_inputs(conversation, 'image-a', root / 'captures', root / 'captured')
            folder.mkdir(parents=True)
            (folder / 'x-v1.tex').write_text('a\nb\n')
            (folder / 'x-v4.tex.error.txt').write_text('why\n')
            library.record_rerun(conversation, read, folder, inputs, '{"calls": [], "endings": {}}')
            found['absent'] = offered('image-a')
            found['other image'] = offered('image-b')
            (folder / 'x-v1.pdf.error.txt').write_text('why\n')
            library.record_rerun(conversation, read, folder, inputs, '{"calls": [], "endings": {}}')
            found['as left'] = offered('image-a')
            folder.rename(folder.with_name(f'7-a_former_title-{conversation[:8]}'))
            found['renamed'] = offered('image-a'), offered(None)
            library.redress({conversation: '001-planted_chat'}, output / 'chat' / 'rebuilt')
            found['named again'] = offered('image-a')
            (folder / 'x-v1.tex').write_text('read\n')
            found['altered'] = offered('image-a')
    except (ImportError, AttributeError, TypeError, KeyError) as missing:
        found = {'error': repr(missing)}
    want = {'no image': None, 'never': {'never rerun here': 3}, 'absent': {'not standing': 1}, 'other image': {'rerun from other inputs': 3},
            'as left': None, 'renamed': ({'under another name': 1}, {'under another name': 1}), 'named again': None, 'altered': {'not what the last rerun here left': 3}}
    run('library: the status offers each rerun owed - never rerun, not standing, from other inputs, not as the rerun left it', found == want,
        None if found == want else f'offered {found!r}, where {want!r}', check='library.offers_each_owed_rerun')


@check(tier='code', on=['src/main/cli/library', 'src/main/sandbox', 'rsc/sandbox'], says=('library.rerun_clock_is_never_before_the_call', 'library.written_time_is_compared_within_its_call'))
def check_library_written_time(run) -> None:
    """The rerun's clock stands at the first whole second at or after a call's start, and a time a
    command wrote into a .docx's docProps/core.xml is the same as the rerun's where it lies in the
    interval the record gives the call that wrote it (issues/1337): of four copies a person saved of
    one revision, the one whose times lie in the call is the same, one before the call and one after
    its result are named with the time and the interval, and one whose title differs is other. A .pdf is
    compared so too, by its two dates, its identifier left out. Over a
    planted record of two calls and planted documents."""
    import io
    import tempfile
    import zipfile
    began, ended, later = '2026-03-15T14:49:07.585987Z', '2026-03-15T14:50:32.066685Z', '2026-03-15T15:00:00Z'
    chat = {'uuid': 'c6cccccc-0000-4000-8000-000000000006', 'chat_messages': [{'created_at': began, 'content': [
        {'type': 'tool_use', 'id': 'one', 'name': 'bash_tool', 'input': {}, 'start_timestamp': began},
        {'type': 'tool_result', 'tool_use_id': 'one', 'start_timestamp': ended, 'stop_timestamp': ended, 'content': []},
        {'type': 'tool_use', 'id': 'two', 'name': 'bash_tool', 'input': {}, 'start_timestamp': later},
        {'type': 'tool_result', 'tool_use_id': 'two', 'start_timestamp': later, 'stop_timestamp': '2026-03-15T15:00:09Z', 'content': []}]}]}

    def document(stamp: str, title: str = 'a') -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as archive:
            archive.writestr(zipfile.ZipInfo('docProps/core.xml'), f'<cp:coreProperties><dc:title>{title}</dc:title>' + ''.join(
                f'<dcterms:{kind} xsi:type="dcterms:W3CDTF">{stamp}</dcterms:{kind}>' for kind in ('created', 'modified')) + '</cp:coreProperties>')
        return out.getvalue()
    clock, made = None, document('2026-03-15T14:49:08.000Z')
    saved = {'within': document('2026-03-15T14:50:21.972Z'), 'before': document('2026-03-15T14:49:07.000Z'),
             'after': document('2026-03-15T15:00:03Z'), 'title': document('2026-03-15T14:50:21.972Z', 'b')}
    def paged(stamp: str, text: str = 'a', own: str = 'AB') -> bytes:
        return f'%PDF {text} /CreationDate (D:{stamp}Z) /ModDate (D:{stamp}Z) /ID [<{own}> <{own}>]'.encode()
    papers = {'within': paged('20260315145021', own='CD'), 'started': paged('20260315144907'), 'after': paged('20260315150003'), 'text': paged('20260315145021', 'b')}
    got: dict[str, object] = {}
    try:
        import library
        import rerun
        clock = rerun.epoch({'start_timestamp': began}), rerun.epoch({'start_timestamp': later})
        got = {f'{name}-v1.docx': rerun.difference(data, made, f'{name}-v1.docx', calls=rerun.windows(chat)) for name, data in saved.items()}
        got.update({f'{name}-v1.pdf': rerun.difference(data, paged('20260315144908'), f'{name}-v1.pdf', calls=rerun.windows(chat)) for name, data in papers.items()})
    except (ImportError, AttributeError, TypeError, KeyError) as missing:
        got = {'error': repr(missing)}
    want_clock = (1773586148, 1773586800)
    run("library: the rerun's clock stands at the first whole second at or after the call's start", clock == want_clock,
        None if clock == want_clock else f'the clock stands at {clock}, where {want_clock}', check='library.rerun_clock_is_never_before_the_call')
    outside = lambda stamp: f'dcterms:created of docProps/core.xml is {stamp}, outside its call - 2026-03-15T14:49:07.585987+00:00 to 2026-03-15T14:50:32.066685+00:00'  # noqa: E731
    want = {'within-v1.docx': None, 'before-v1.docx': outside('2026-03-15T14:49:07.000Z'), 'after-v1.docx': outside('2026-03-15T15:00:03Z'),
            'title-v1.docx': 'member docProps/core.xml differs', 'within-v1.pdf': None, 'started-v1.pdf': None, 'text-v1.pdf': 'other bytes',
            'after-v1.pdf': 'CreationDate of the PDF is 20260315150003, outside its call - 2026-03-15T14:49:07.585987+00:00 to 2026-03-15T14:50:32.066685+00:00'}
    run('library: a time a command wrote is compared within the interval of the call that wrote it', got == want,
        None if got == want else f'found {got!r}, where {want!r}', check='library.written_time_is_compared_within_its_call')


@check(tier='code', on=['src/main/cli/library', 'src/main/folder.py', 'rsc/sandbox'], says=('library.rerun_differs_beyond_the_declared_latitude',))
def check_library_rerun_differs_beyond_the_declared_latitude(run) -> None:
    """Two makings of a file are the same up to the latitude rsc/sandbox/sandbox.json declares for
    its kind, and differ by anything else (issues/1318): an .xlsx whose zip members' times alone
    differ is the same, one whose member's content or extra field differs is not, and a .tex
    whose bytes differ is not; one that holds the same members in another order is named so, and one
    whose member differs too by that member, never by one that only moved; folder.reconcile leaves a held file it is told is the same
    untouched. Over planted zips and a planted folder."""
    import io
    import tempfile
    import zipfile

    def zipped(stamp, text, extra=b''):
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as archive:
            member = zipfile.ZipInfo('xl/sheet1.xml', date_time=stamp)
            member.extra = extra
            archive.writestr(member, text)
        return out.getvalue()
    def listed(*members: tuple[str, str]) -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as archive:
            for name, text in members:
                archive.writestr(zipfile.ZipInfo(name), text)
        return out.getvalue()
    early, late = (2026, 3, 1, 12, 0, 0), (2026, 12, 21, 14, 2, 48)
    try:
        import folder
        import rerun
        got: dict[str, object] = {'times': rerun.difference(zipped(early, 'a'), zipped(late, 'a'), 'w.xlsx'),
               'content': rerun.difference(zipped(early, 'a'), zipped(late, 'b'), 'w.xlsx'),
               'extra': rerun.difference(zipped(early, 'a'), zipped(early, 'a', b'\x55\x54\x01\x00\x00'), 'w.xlsx'),
               'text': rerun.difference(b'a', b'b', 'x.tex'),
               'moved': rerun.difference(listed(('a', '1'), ('b', '2')), listed(('b', '2'), ('a', '1')), 'w.xlsx'),
               'moved and changed': rerun.difference(listed(('a', '1'), ('b', '2')), listed(('b', '3'), ('a', '1')), 'w.xlsx'),
               'renamed': rerun.difference(listed(('a', '1'), ('b', '2')), listed(('a', '1'), ('c', '2')), 'w.xlsx')}
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / 'w.xlsx').write_bytes(zipped(early, 'a'))
            folder.reconcile(root, {'w.xlsx': zipped(late, 'a')}, same=lambda name, held, made: rerun.difference(held, made, name) is None)
            got['held'] = (root / 'w.xlsx').read_bytes() == zipped(early, 'a')
    except (ImportError, AttributeError, TypeError, KeyError) as missing:
        got = {'error': repr(missing)}
    want = {'times': None, 'content': 'member xl/sheet1.xml differs', 'extra': 'member xl/sheet1.xml differs', 'text': 'other bytes',
            'moved': 'the same members in another order', 'moved and changed': 'member b differs', 'renamed': 'other members', 'held': True}
    run('library: two makings are the same up to the declared latitude, and differ by anything else', got == want,
        None if got == want else f'found {got!r}, where {want!r}', check='library.rerun_differs_beyond_the_declared_latitude')


@check(tier='code', on=['src/main/cli/library', 'rsc/naming'], says=('library.rerun_names_uploads_as_the_sandbox',))
def check_library_rerun_names_uploads_as_the_sandbox(run) -> None:
    """A chat's uploads are staged under the names its sandbox gave them (issues/1318), by the rule
    rsc/naming/sandbox_upload_names.csv holds: each space and each dot before the last dot becomes
    an underscore - Screenshot 2026-03-31 at 18.11.20.png is listed as
    Screenshot_2026-03-31_at_18_11_20.png in chat c233a466's ls."""
    names = {'Screenshot 2026-03-31 at 18.11.20.png': 'Screenshot_2026-03-31_at_18_11_20.png', 'IMG_0825.jpeg': 'IMG_0825.jpeg'}
    try:
        import rerun
        got = {name: rerun.upload_name(name) for name in names}
    except (ImportError, AttributeError) as missing:
        got = {'error': repr(missing)}
    run('library: an upload is staged under the name its sandbox gave it', got == names,
        None if got == names else f'named {got!r}, where {names!r}', check='library.rerun_names_uploads_as_the_sandbox')


@check(tier='code', on=['src/main/sandbox'], says=('sandbox.names_each_orphaned_image',))
def check_sandbox_names_each_orphaned_image(run) -> None:
    """Every image of the sandbox's name but the one the current content builds is an orphan, which
    bare corpus-yoga sandbox names and corpus-yoga sandbox prune removes (issues/1318): over
    planted image names - a superseded tag, an untagged image by its id, and the current one."""
    current = 'corpus-yoga-sandbox:caf80f712f74'
    try:
        import sandbox
        got = sandbox.orphans(['corpus-yoga-sandbox:3a3080085576', '4b417f781538', current], current)
    except (ImportError, AttributeError) as missing:
        got = [repr(missing)]
    want = ['4b417f781538', 'corpus-yoga-sandbox:3a3080085576']
    run('sandbox: every image but the current content\'s is named an orphan', got == want,
        None if got == want else f'named {got!r}, where {want!r}', check='sandbox.names_each_orphaned_image')


@check(tier='code', on=['src/main/sandbox', 'rsc/sandbox'], says=('sandbox.sends_nothing',))
def check_sandbox_sends_nothing(run) -> None:
    """The container a chat's calls are rerun in has no network, drops every capability, and mounts
    one folder - the chat's uploads, read-only (issues/1318): read from the docker command
    sandbox.started builds from rsc/sandbox/sandbox.json, without docker."""
    try:
        import sandbox
        argv = sandbox.started(Path('/staged'), image='image')
        pairs = list(zip(argv, argv[1:]))
        mounts = [value for flag, value in pairs if flag in ('--volume', '-v', '--mount')]
        problems = [problem for problem, holds in (
            ('a network other than none', ('--network', 'none') not in pairs or sum(flag in ('--network', '--net') for flag in argv) != 1),
            ('capabilities kept', ('--cap-drop', 'ALL') not in pairs or any(flag == '--cap-add' for flag in argv)),
            ('a mount other than the uploads, read-only', mounts != ['/staged:/mnt/user-data/uploads:ro']),
            ('privilege', any(flag.startswith('--privileged') for flag in argv))) if holds]
    except (ImportError, AttributeError, KeyError, TypeError) as missing:
        problems = [repr(missing)]
    run('sandbox: the rerun container has no network, no capabilities and one read-only mount', not problems,
        None if not problems else f'the container is started with {", ".join(problems)}', check='sandbox.sends_nothing')


def rerun_in_listing_stage(chat: dict, judged) -> tuple[bool, str | None]:
    """A planted chat rerun through sandbox.Docker in the Dockerfile's listing stage, which holds no
    clock library, and what `judged` says of the files it gives and its calls. The stage's build is
    sandbox build's image-build send, so CORPUS_YOGA_NO_SEND=1 skips the run, as does a machine whose
    docker daemon does not answer: it passes where the run did not happen."""
    import os
    import shutil
    import subprocess
    import tempfile
    import tier
    import send
    import rerun
    import sandbox
    docker = shutil.which('docker') or ''
    if not docker or subprocess.run([docker, 'info'], capture_output=True).returncode != 0:
        return True, None
    declared = {**rerun.declared(), 'clock': ''}
    image = f'{declared["image"]}-listing:check-{os.getpid()}'
    kept = os.environ.get(tier.DECLARATION)
    os.environ[tier.DECLARATION] = send.dispatched('src/main/cli/sandbox/build.json')
    try:
        with tempfile.TemporaryDirectory(prefix='corpus-yoga-skills-') as skills:
            built = send.process('image-build', '--platform', declared['platform'], '--target', 'listing', '--tag', image,
                                 '--build-context', f'skills={skills}', str(sandbox.SANDBOX), capture_output=True, text=True, timeout=None)
        if built.returncode != 0:
            return False, f'the listing stage did not build: {(built.stdout + built.stderr).strip().splitlines()[-1:]}'
        with tempfile.TemporaryDirectory(prefix='corpus-yoga-uploads-') as uploads:
            os.chmod(uploads, 0o755)
            with sandbox.Docker(Path(uploads), declared, image) as box:
                given, tally = rerun.rerun(chat, box)
        return judged(given, tally.calls)
    except send.SendRefused:
        return True, None
    finally:
        if kept is None:
            os.environ.pop(tier.DECLARATION, None)
        else:
            os.environ[tier.DECLARATION] = kept
        subprocess.run([docker, 'image', 'rm', image], capture_output=True)


@check(tier='code', on=['src/main/sandbox', 'rsc/sandbox', 'src/main/cli/library/rerun.py'], says=('sandbox.lists_by_name',))
def check_sandbox_lists_by_name(run) -> None:
    """Every command the rerun runs lists each folder in the order of its entries' names, whatever
    order the room's disk keeps them in (issues/1367): a planted chat whose one command writes twelve
    files in reverse order of their names and zips the folder in the order it lists, as the docx
    skill's pack.py does, is rerun in the listing stage (rerun_in_listing_stage), and the zip's
    members stand in the order of their names."""
    import io
    import zipfile
    names = ['lima', 'kilo', 'juliet', 'india', 'hotel', 'golf', 'foxtrot', 'echo', 'delta', 'charlie', 'bravo', 'alpha']
    command = ('mkdir -p /home/claude/listed /mnt/user-data/outputs && cd /home/claude/listed && for n in '
               + ' '.join(names) + '; do echo $n > $n; done && python3 -c "import pathlib, zipfile; '
               "z = zipfile.ZipFile('/mnt/user-data/outputs/listed.zip', 'w'); "
               "[z.write(f, f.name) for f in pathlib.Path('/home/claude/listed').rglob('*')]; z.close()\"")
    chat = {'chat_messages': [{'created_at': '', 'content': [
        {'type': 'tool_use', 'id': 'toolu_listed', 'name': 'bash_tool', 'input': {'command': command}},
        {'type': 'tool_result', 'tool_use_id': 'toolu_listed', 'content': [{'type': 'text', 'text': json.dumps({'returncode': 0, 'stdout': '', 'stderr': ''})}]},
        {'type': 'tool_use', 'id': 'toolu_presented', 'name': 'present_files', 'input': {'filepaths': ['/mnt/user-data/outputs/listed.zip']}},
        {'type': 'tool_result', 'tool_use_id': 'toolu_presented', 'content': [{'type': 'local_resource', 'file_path': '/mnt/user-data/outputs/listed.zip', 'uuid': 'listed'}]},
    ]}]}
    def judged(given: dict, _) -> tuple[bool, str | None]:
        made = given.get('listed')
        listed = [member.filename for member in zipfile.ZipFile(io.BytesIO(made.data)).infolist()] if made and made.data else None
        return listed == sorted(names), (None if listed == sorted(names) else f'the zip lists {listed!r}' if listed is not None
                                         else f'the rerun made no zip: {made.why if made else "nothing handed over"}')
    ok, detail = rerun_in_listing_stage(chat, judged)
    run('sandbox: a command the rerun runs lists each folder in the order of its names', ok, detail, check='sandbox.lists_by_name')


@check(tier='code', on=['src/main/sandbox', 'rsc/sandbox', 'src/main/cli/library/rerun.py'], says=('sandbox.files_have_their_calls_time',))
def check_sandbox_files_have_their_calls_time(run) -> None:
    """A file or folder a call makes or changes has that call's time, to each command that reads it,
    in that call or a later one, and a time a command sets itself stays (issues/1477): a planted chat
    whose first call writes one file with a tool, whose second sets the time of another, and whose
    third, a day later, makes a third file and reads the time of each and of their folder - by
    coreutils' statx, by python's stat of a name, of an open file and of a folder's entry, and by
    the system call itself, as node asks - is rerun in the listing stage."""
    import datetime
    at = [datetime.datetime(2026, 3, day, 10, 0, tzinfo=datetime.timezone.utc) for day in (1, 2, 3)]
    first, _, third = (int(each.timestamp()) for each in at)
    folder = '/home/claude/dated'
    asked = (f"cd {folder} && echo three > three && stat -c '%Y %n' one two three . && python3 -c \"import os; "
             "print([int(os.stat(n).st_mtime) for n in ('one', 'two', 'three')], int(os.fstat(os.open('three', os.O_RDONLY)).st_mtime), "
             "sorted(int(e.stat(follow_symlinks=False).st_mtime) for e in os.scandir('.')))\" && python3 -c \"import ctypes, platform; "
             "of = ctypes.create_string_buffer(256); number = {'x86_64': 332, 'aarch64': 291}[platform.machine()]; "
             "ctypes.CDLL(None).syscall(number, -100, b'three', 0, 0x7ff, of); print(int.from_bytes(of[112:120], 'little'))\"")
    want = (f'{first} one\n1000000000 two\n{third} three\n{third} .\n'
            f'{[first, 1000000000, third]} {third} {sorted([first, 1000000000, third])}\n{third}\n')
    answered = lambda out: [{'type': 'text', 'text': json.dumps({'returncode': 0, 'stdout': out, 'stderr': ''})}]   # noqa: E731
    calls = [('create_file', {'path': f'{folder}/one', 'file_text': 'one'}, [{'type': 'text', 'text': 'File created'}]),
             ('bash_tool', {'command': f'echo two > {folder}/two && touch -d @1000000000 {folder}/two'}, answered('')),
             ('bash_tool', {'command': asked}, answered(want))]
    chat = {'chat_messages': [{'created_at': '', 'content': [block for n, (name, given, content) in enumerate(calls) for block in (
        {'type': 'tool_use', 'id': f'toolu_{n}', 'name': name, 'input': given, 'start_timestamp': at[n].isoformat()},
        {'type': 'tool_result', 'tool_use_id': f'toolu_{n}', 'content': content})]}]}

    def judged(_, made: list) -> tuple[bool, str | None]:
        return made[-1].agrees, None if made[-1].agrees else f'the times read are {made[-1].have!r}, where {want!r}'
    ok, detail = rerun_in_listing_stage(chat, judged)
    run('sandbox: a file has the time of the call that made it', ok, detail, check='sandbox.files_have_their_calls_time')


@check(tier='code', on=['src/main/sandbox', 'rsc/sandbox', 'src/main/cli/library/rerun.py'], says=('sandbox.orders_a_set_the_same_again',))
def check_sandbox_orders_a_set_the_same_again(run) -> None:
    """Two commands that print one set in python print it in one order (issues/1477): a planted
    chat that prints a set of twenty words twice is rerun in the listing stage."""
    command = "python3 -c \"print(*{f'word{n}' for n in range(20)})\""
    chat = {'chat_messages': [{'created_at': '', 'content': [block for n in range(2) for block in (
        {'type': 'tool_use', 'id': f'toolu_{n}', 'name': 'bash_tool', 'input': {'command': command}, 'start_timestamp': f'2026-03-01T00:00:0{n}Z'},
        {'type': 'tool_result', 'tool_use_id': f'toolu_{n}', 'content': [
            {'type': 'text', 'text': json.dumps({'returncode': 0, 'stdout': '', 'stderr': ''})}]})]}]}

    def judged(_, made: list) -> tuple[bool, str | None]:
        once, again = (call.have for call in made)
        same = once == again and 'word19' in (once or '')
        return same, None if same else f'printed {once!r}, then {again!r}'
    ok, detail = rerun_in_listing_stage(chat, judged)
    run('sandbox: a set is printed in one order each time', ok, detail, check='sandbox.orders_a_set_the_same_again')


@check(tier='code', on=['src/main/export/memories.py', 'src/main/markdown_projection.py'], says=('memories.each_deposit_is_rendered',))
def check_memories_each_deposit_is_rendered(run) -> None:
    """The collate's memory rendering writes one markdown file for each deposit the memories store
    holds (issues/1322), a snapshot declaring no turn counts as a memory never does, and counts, for
    the collate's offer, each file it would write or remove until it has run; while a
    conversation whose frontmatter's turn counts disagree with its headings is still refused where
    it is written (issues/1001). Over three planted deposits, one already rendered in another form,
    a memory file no deposit gives, and a planted
    conversation declaring two human turns that holds one."""
    import contextlib
    import io
    import tempfile
    import markdown_projection
    import memories
    found: dict = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        store, out, conversations = root / 'memories', root / 'markdown', root / 'conversations'
        store.mkdir()
        stamps = ('2026-11-06T184224Z', '2026-11-13T110726Z', '2026-12-08T161907Z')
        for n, stamp in enumerate(stamps):
            (store / f'{stamp}.json').write_text(json.dumps({'account_uuid': 'a', 'conversations_memory': f'remembered {n}'}))
        out.mkdir()
        (out / f'{stamps[0]}.md').write_text('# Claude memory - as an earlier collate wrote it\n')
        (out / 'gone.md').write_text('# Claude memory - of a deposit no longer held\n')
        try:
            found['unrendered before'] = memories.unrendered(store, out)
        except AttributeError as missing:
            found['unrendered before'] = f'no count of unrendered memories ({missing})'
        with contextlib.redirect_stdout(io.StringIO()):
            memories.render(sorted(store.glob('*.json')), out)
        found['rendered'] = sorted(p.stem for p in out.glob('*.md'))
        found['unrendered after'] = memories.unrendered(store, out) if hasattr(memories, 'unrendered') else None
        found['remembered'] = all(f'remembered {n}' in (out / f'{stamp}.md').read_text() for n, stamp in enumerate(stamps))
        bad = '---\nhuman: 2\nassistant: 1\n---\n\n## Human (1)\n\nhi\n\n## Claude (2)\n\nhello\n'
        said = io.StringIO()
        try:
            with contextlib.redirect_stdout(said):
                markdown_projection.deposit(conversations, {'c.md': bad}, 'conversations', refuses=markdown_projection.disagreement)
            found['conversation refused'] = not (conversations / 'c.md').exists() and 'REFUSED: c.md' in said.getvalue()
        except TypeError as missing:
            found['conversation refused'] = f'deposit takes no refusal ({missing})'
    whole = found == {'unrendered before': 4, 'rendered': list(stamps), 'unrendered after': 0, 'remembered': True, 'conversation refused': True}
    run('memories: each deposit is rendered, and a conversation whose turn counts disagree is still refused', whole,
        None if whole else f'found {found!r}', check='memories.each_deposit_is_rendered')


@check(tier='code', on=['src/main/export/memories.py'], says=('memories.each_memory_file_is_markdown',))
def check_memories_each_memory_file_is_markdown(run) -> None:
    """The collate writes each memory file a snapshot holds as markdown (issues/1327): under
    memory_files, each file under a heading of its path and the time it was updated, its content
    as the deposit holds it, and no field of a deposit as Python's repr. Over one planted deposit
    holding two memory files and a field of another shape."""
    import contextlib
    import io
    import tempfile
    import memories
    files = [{'path': '/memories/a.md', 'content': '# A\n\nfirst line\nsecond line\n', 'updated_at': '2026-11-11T00:21:29+00:00'},
             {'path': '/memories/b/c.md', 'content': '---\nname: c\n---\n\nbody of c', 'updated_at': '2026-12-07T10:00:00+00:00'}]
    with tempfile.TemporaryDirectory() as scratch:
        store, out = Path(scratch) / 'memories', Path(scratch) / 'markdown'
        store.mkdir()
        (store / '2026-12-08T161907Z.json').write_text(json.dumps(
            {'account_uuid': 'a', 'conversations_memory': 'remembered', 'memory_files': files, 'other': {'n': [1, 2]}}))
        with contextlib.redirect_stdout(io.StringIO()):
            memories.render(sorted(store.glob('*.json')), out)
        text = (out / '2026-12-08T161907Z.md').read_text()
    found = {'headed': [f"### {f['path']} - updated {f['updated_at']}" in text.splitlines() for f in files],
             'content as held': [f['content'].rstrip() in text for f in files],
             'repr': [token for token in ("[{'", "{'", "\\n") if token in text]}
    whole = found == {'headed': [True, True], 'content as held': [True, True], 'repr': []}
    run('memories: each memory file a snapshot holds is written as markdown, and no field as a repr', whole,
        None if whole else f'found {found!r} in {text!r}', check='memories.each_memory_file_is_markdown')


@check(tier='code', on=['src/main/cli', 'src/main/corpus.py'], says=('status.each_graft_is_a_mapping_or_a_list',))
def check_graft_is_a_mapping_or_a_list(run) -> None:
    """Each spot corpus-yoga status grafts into its short report is a field its noun's status
    types as a mapping, a list or a dataclass, which the printer says as a mapping: the short report shows a spot's facts as they stand and drops
    a spot that holds a line, so a graft of a line never shows (issues/1245). The field is
    sought in the dataclasses the noun's module holds or reaches through a module it imports - for
    a noun whose target is a shell script, each Python module of the noun's directory."""
    import dataclasses
    import importlib.util
    import re
    import types
    import typing
    grafts = re.findall(r'^\s*graft (\S+) "(/[^"/]*)', (SRC / 'main' / 'cli' / 'status' / 'status.sh').read_text(), re.M)
    for noun, pointer in grafts:
        target = REPO_ROOT / json.loads((SRC / 'main' / 'cli' / noun / f'{noun}.json').read_text())['target']
        reached = []
        for source in ([target] if target.suffix == '.py' else sorted(target.parent.glob('*.py'))):
            spec = importlib.util.spec_from_file_location(f'graft_{noun}_{source.stem}', source)
            assert spec is not None and spec.loader is not None
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            reached += list(vars(module).values()) + [value for imported in vars(module).values()
                                                      if isinstance(imported, types.ModuleType) for value in vars(imported).values()]
        field = pointer[1:]
        hints = [typing.get_type_hints(value)[field] for value in reached
                 if isinstance(value, type) and dataclasses.is_dataclass(value) and field in {f.name for f in dataclasses.fields(value)}]
        typed = {str(hint) for hint in hints}
        listed = any('dict[' in kind or 'list[' in kind for kind in typed) or any(
            isinstance(part, type) and dataclasses.is_dataclass(part) for hint in hints for part in (hint, *typing.get_args(hint)))
        run(f'status: the graft {noun} {pointer} is a field corpus-yoga {noun} types as a mapping or a list', listed,
            None if listed else f'corpus-yoga {noun} types {field} as {sorted(typed) or "nothing"}',
            check='status.each_graft_is_a_mapping_or_a_list')


@check(tier='code', on=['src/main/corpus.py', 'src/main/tier.py', 'src/main/browser', 'src/main/export', 'src/main/agent'],
       says=('stage.each_unit_is_judged_where_its_run_writes',))
def check_each_unit_is_judged_where_its_run_writes(run) -> None:
    """A unit's cache address - where the rehearsal reads its verdicts, and the status its
    derivations - is the address its run writes them at, tier.cache_of of the unit's input
    (issues/1309). Over one input planted for every selection each pipeline declares, a file
    named with a suffix of its own, as a captured file and its refusal are named."""
    import tempfile
    import corpus
    import tier
    def sample(pattern: str) -> tuple[str, bool]:
        is_dir = pattern.endswith('/')
        parts = pattern.rstrip('/').split('/')
        named = [part.replace('*', 'sample') for part in parts]
        if not is_dir and parts[-1] == '*':
            named[-1] = 'sample-v1.pdf.txt'
        return '/'.join(named), is_dir
    wrong: list[str] = []
    seen = 0
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        for store in corpus.stores():
            if store.pipeline is None:
                continue
            for selection in store.globs:
                if not selection.pattern:
                    continue
                rel, is_dir = sample(selection.pattern)
                planted = root / store.input / rel
                if is_dir:
                    (planted / 'member').parent.mkdir(parents=True, exist_ok=True)
                    (planted / 'member').write_text('{}')
                else:
                    planted.parent.mkdir(parents=True, exist_ok=True)
                    planted.write_text('{}')
            for unit in corpus.select(root, store):
                seen += 1
                read = corpus.shadow(unit)
                written = tier.cache_of(tier.DATA / 'input' / unit.address)
                if read != written:
                    said = read.relative_to(tier.CACHE) if read is not None else 'nowhere'
                    wrong.append(f'{unit.address.as_posix()}: read at {said}, written at {written.relative_to(tier.CACHE)}')
    run("stage: each unit's verdicts are read where its run writes them", seen > 0 and not wrong,
        None if seen and not wrong else ('no declared selection selected a planted input' if not seen else '; '.join(wrong)),
        check='stage.each_unit_is_judged_where_its_run_writes')
