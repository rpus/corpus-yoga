"""join.py - the dev gate's checks of the cross-family model: the join, its kinds and the table it obliges."""
import csv
import json
import re

from gate import (
    REPO_ROOT,
    RSC_METAMODEL,
    _admits_instance_pointer,
    _check_csv_pointers,
    check,
)
import curation


@check(tier='schema', on=['rsc/schema', 'rsc/metamodel'], says=(
    'metamodel.join_kind_declared',
    'metamodel.join_pointers_valid',
))
def check_schema_join(run):
    join = RSC_METAMODEL / 'join.csv'
    if not join.exists():
        run('schema join.csv exists', False, check='metamodel.join_pointers_valid')
        return
    kinds_table = RSC_METAMODEL / 'join_kinds.csv'
    declared_kinds = {r['kind'] for r in csv.DictReader(kinds_table.open())}
    unknown = [f'row {i}: {r["relationship"]!r}'
               for i, r in enumerate(csv.DictReader(join.open()), 2)
               if r['relationship'] not in declared_kinds]
    run('join: every relationship names a declared kind (rsc/metamodel/join_kinds.csv)',
        not unknown, '; '.join(unknown[:4]) if unknown else None,
        check='metamodel.join_kind_declared')
    fails: list[str] = []
    # One grammar, one base: every cell is a versioned family dir relative to the
    # repo root ('rsc/schema/export/claude/conversations#…', 'rsc/reference/mcp#…'),
    # resolved against its latest version or lineage (src/main/latest.py). No per-column
    # tribal knowledge to resolve a cell.
    _check_csv_pointers(join,
                        curation.JOIN_PATH_COLUMNS,
                        {c: REPO_ROOT for c in curation.JOIN_PATH_COLUMNS},
                        fails)
    run('schema join.csv: all pointers valid', not fails,
        '\n    '.join(fails[:5]) if fails else None, check='metamodel.join_pointers_valid')


@check(tier='schema', says=('metamodel.join_family_grammar',), on=['rsc/schema', 'rsc/metamodel'])
def check_metamodel_join_versions(run):
    """The versioned columns must use the de-versioned grammar — a family dir per
    cell ('<pipeline>/<family>#/definitions/…'), never a vN.json pin. A pinned cell
    would churn on every mint, and its bare filename names neither the family nor
    its pipeline, so a search for the family's references would miss it. check_schema_join resolves family dirs against
    their latest version, so currency is enforced by resolution, not by rewriting."""
    join = RSC_METAMODEL / 'join.csv'
    if not join.exists():
        return
    pins: list[str] = []
    with join.open() as fh:
        for i, row in enumerate(csv.DictReader(fh), 2):
            for col in curation.JOIN_PATH_COLUMNS:
                file_part = (row.get(col) or '').strip().partition('#')[0]
                if re.search(r'v\d+\.json$', file_part):
                    pins.append(f'row {i} {col}: {file_part}')
    run('join: de-versioned pointer grammar (family dirs, no vN.json pins)',
        not pins,
        '\n    '.join(pins[:5]) if pins else None, check='metamodel.join_family_grammar')


@check(tier='schema', says=('metamodel.table_valid',), on=['rsc/metamodel'])
def check_metamodel_table(run) -> None:
    """rsc/metamodel/metamodel.json is the table of documented shared types - a name, its
    description, its occurrences by family - and rsc/metamodel/metamodel.schema.json is
    the row shape (draft-04) every reader of the table relies on: the table
    validates against it, so a malformed entry fails by name."""
    import jsonschema
    table, schema = RSC_METAMODEL / 'metamodel.json', RSC_METAMODEL / 'metamodel.schema.json'
    validator = jsonschema.Draft4Validator(json.loads(schema.read_text()))
    errors = sorted(validator.iter_errors(json.loads(table.read_text())), key=lambda e: list(e.path))
    detail = None
    if errors:
        first = errors[0]
        detail = (f'{table.relative_to(REPO_ROOT)} #/{"/".join(str(x) for x in first.path)}: {first.message[:160]}'
                  + (f' ({len(errors)} errors)' if len(errors) > 1 else ''))
    run(f'model: {table.relative_to(REPO_ROOT)} validates against {schema.relative_to(REPO_ROOT)}', not errors, detail,
        check='metamodel.table_valid')


@check(tier='schema', on=['rsc/schema', 'rsc/metamodel', 'src'], says=(
    'metamodel.occurrence_family_grammar',
    'metamodel.occurrence_pointers_resolve',
    'metamodel.occurrences_cover_edges',
))
def check_metamodel_occurrences(run):
    """metamodel.json's occurrence paths obey the de-versioned family-dir grammar
    join.csv earned (check_metamodel_join_versions) and RESOLVE:
    each occurrences key is '<pipeline>/<family>' and each instance pointer must resolve against the
    family's LATEST version by walking the schema's structure. A mint that
    renames a documented field fails here, the join review prompt; one
    that keeps it costs nothing."""
    doc = json.loads((RSC_METAMODEL / 'metamodel.json').read_text())
    fams = curation.latest_versions()
    pins, bad = [], []
    for tname, entry in doc.items():
        for key, pointers in entry.get('occurrences', {}).items():
            if re.search(r'v\d+\.json$', key.partition('#')[0]):
                pins.append(f'{tname}: {key}')
                continue
            latest = fams.get(key)
            if latest is None:
                bad.append(f'{tname}: no such family dir: {key}')
                continue
            schema = json.loads(latest.read_text())
            for ptr in pointers:
                if not _admits_instance_pointer(schema, ptr):
                    bad.append(f'{tname}: {key} {ptr} does not resolve against {latest.name}')
    run('model: occurrences use family-dir grammar (no vN.json pins)', not pins,
        '\n    '.join(pins[:5]) if pins else None, check='metamodel.occurrence_family_grammar')
    run('model: occurrence pointers resolve against latest versions', not bad,
        '\n    '.join(bad[:5]) if bad else None, check='metamodel.occurrence_pointers_resolve')
    # Completeness (issues/19 follow-up, the foolproof-index fix, user + reading-room):
    # grounds() needs one family to match, so a type can be documented with a
    # dressing missing and still ground — metamodel.json would then answer "where does
    # this type occur" incompletely, the non-foolproof grep the account-uuid thread
    # exposed. Every DATA family a grounding edge asserts must be an occurrence, so
    # the index is the complete, reliable answer the four-dressing schemas cannot be.
    gaps = curation.coverage_gaps()
    run('model: documented types occur completely (occurrences cover their edges\' data families)',
        not gaps,
        '\n    '.join(f'{n}: grounding edge asserts {", ".join(f)} — not in occurrences'
                      for n, f in list(gaps.items())[:5]) if gaps else None, check='metamodel.occurrences_cover_edges')


@check(tier='schema', on=['rsc/schema', 'rsc/metamodel', 'src'], says=(
    'metamodel.documented_type_grounded',
    'metamodel.shared_type_disposed',
))
def check_metamodel_obligations(run) -> None:
    """The blocking half of metamodel.json's curate discipline, BOTH directions of the one
    grounding relation (curation.grounds — by containing-definition name,
    or by property trail for inline field types whose semantic name no schema
    definition can supply, e.g. UserUUID's account uuid):

    - edge→doc: every join edge whose relationship kind asserts ONE
      shared type (identical, snake_cased) is grounded by a documented entry or
      covered by a rejection in rsc/metamodel/rejected.txt. One check per
      distinct shared type, so a regression names what it broke.
    - doc→edge: every documented type is grounded by >=1 obligating edge — no
      orphan documentation.

    Together: metamodel.json documents exactly the shared types join asserts,
    minus rejections. GATES (schema tier): an edge is a human-asserted
    identity, and an undocumented asserted identity — or a documented type no
    edge asserts — is a defect, not a queue. The raw name scan is `corpus-yoga
    model`'s FAIL pointed at join, since a name_collision is a
    false friend no scan can tell from a shared type."""
    queue = curation.edge_queue()
    for names, rows in sorted(curation.shared_types().items(),
                              key=lambda kv: sorted(kv[0])):
        pending = queue.get(names)
        run(f'model: shared type disposed: {"/".join(sorted(names))}', not pending,
            None if not pending else
            f'join row(s) {", ".join(map(str, pending))} assert one shared type: '
            'document it in rsc/metamodel/metamodel.json or reject it in rsc/metamodel/rejected.txt', check='metamodel.shared_type_disposed')
    orphans = set(curation.orphan_entries())
    for name in sorted(curation.documented()):
        run(f'model: documented type grounded: {name}', name not in orphans,
            None if name not in orphans else
            'no join edge asserts this type: curate the asserting edge '
            '(relationship identical | snake_cased), or retire the entry', check='metamodel.documented_type_grounded')


@check(tier='schema', says=('metamodel.identity_holds',))
def check_metamodel_identity(run) -> None:
    """Identity-class join edges hold at their families' latest versions: a one-sided mint that breaks an
    identical/snake_cased edge reds the dev gate until the edge is re-judged
    or the identity restored. Hermetic — schemas only, no corpus."""
    violations = curation.identity_violations()
    run('model: identity edges hold at latest', not violations,
        None if not violations else
        '; '.join(f'row {line} ({kind}): {cells}' for line, kind, cells in violations)
        + ' — re-judge the relationship kind (rsc/metamodel/join_kinds.csv) '
          'or restore the identity in the schemas', check='metamodel.identity_holds')


def _one_sided_faults(rows: list[dict[str, str]]) -> list[str]:
    """Each existence row the schemas contradict: one that fills two families' cells, and one whose
    field another family of the join declares under the same definition name, or that name with or
    without the Api prefix (issues/1362)."""
    existence = {kind for kind, claim in curation.kinds().items() if claim == 'existence'}
    families = {column: f'rsc/schema/{family}' if family else 'rsc/reference/mcp' for column, family in curation.COLUMN_FAMILY.items()}
    latest = {column: json.loads(path.read_text()) if (path := curation.latest_file(REPO_ROOT / family)) else {} for column, family in families.items()}
    faults = []
    for line, row in enumerate(rows, 2):
        if row['relationship'] not in existence:
            continue
        filled = [column for column in curation.JOIN_PATH_COLUMNS if row[column]]
        if len(filled) > 1:
            faults.append(f'row {line} ({row["relationship"]}) fills the cells of {len(filled)} families')
            continue
        found = re.match(r'/(?:definitions|\$defs)/([^/]+)((?:/.+)?)$', row[filled[0]].partition('#')[2])
        if found is None:
            continue
        name, below = found.groups()
        for column in curation.JOIN_PATH_COLUMNS:
            for counterpart in sorted({name, f'Api{name}', name.removeprefix('Api')}) if column != filled[0] else ():
                node = (latest[column].get('$defs') or latest[column].get('definitions') or {}).get(counterpart)
                for token in below.split('/')[1:]:
                    node = node.get(token) if isinstance(node, dict) else None
                if node is not None:
                    faults.append(f'row {line} ({row["relationship"]}) says no counterpart of {name}{below}, which {families[column]} declares as {counterpart}{below}')
    return faults


@check(tier='schema', says=('metamodel.one_sided_row_has_no_counterpart',), on=['rsc/schema', 'rsc/metamodel', 'src/main/metamodel'])
def check_metamodel_one_sided(run) -> None:
    """A row saying a field stands in one family alone is refused where another family of the join
    declares it under the same definition name, or that name with or without the Api prefix, and
    where it fills two families' cells. Hermetic - schemas only, no corpus."""
    with (RSC_METAMODEL / 'join.csv').open(newline='') as fh:
        faults = _one_sided_faults(list(csv.DictReader(fh)))
    run('model: no other family declares the field a one-sided row names', not faults,
        None if not faults else f'{len(faults)} row(s) contradicted: ' + '; '.join(faults[:4]) + ' - re-judge each in rsc/metamodel/join.csv',
        check='metamodel.one_sided_row_has_no_counterpart')


@check(tier='schema', says=('metamodel.corpus_decides_one_sided_rows',), on=['src/main/metamodel'])
def check_metamodel_corpus_decides_one_sided(run) -> None:
    """Of one chat held as an API capture and in a bulk export, a one-sided row is falsified where
    both records hold its field at one place, whatever definition declares it there, and stands
    where the other record lacks it (issues/1362). Held over a planted chat and three planted rows."""
    import tempfile
    from pathlib import Path
    from unittest import mock
    chat, said = 'a0a0a0a0-0000-4000-8000-000000000000', 'a0a0a0a0-0000-4000-8000-000000000001'
    export, capture = 'rsc/schema/export/claude/conversations#/definitions', 'rsc/schema/browser/claude/apiConversation#/definitions'
    definitions = {f'{export}/Said': {'required': ['uuid', 'text'], 'additionalProperties': False, 'properties': {'uuid': {}, 'text': {}, 'sender': {}, 'colour': {}}},
                   f'{capture}/Uttered': {'required': ['uuid', 'text', 'index'], 'additionalProperties': False, 'properties': {'uuid': {}, 'text': {}, 'index': {}, 'sender': {}}}}
    empty = {column: '' for column in curation.JOIN_PATH_COLUMNS}
    rows = [{**empty, 'conversations_path': f'{export}/Said/properties/sender', 'relationship': 'export_only'},
            {**empty, 'conversations_path': f'{export}/Said/properties/colour', 'relationship': 'envelope'},
            {**empty, 'apiConversation_path': f'{capture}/Uttered/properties/index', 'relationship': 'api_only'}]
    exported = {'uuid': chat, 'chat_messages': [{'uuid': said, 'text': 'hi', 'sender': 'human', 'colour': 'blue'}]}
    captured = {'uuid': chat, 'chat_messages': [{'uuid': said, 'text': 'hi', 'sender': 'human', 'index': 0}]}
    decide = getattr(curation, 'existence_violations', None)
    got = None
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        held, piece = root / 'data' / 'input' / 'claude' / 'chat' / 'API-capture' / chat / f'{chat}.json', root / 'exports' / 'batch' / 'json' / '1-a_chat.json'
        for path, record in ((held, captured), (piece, exported)):
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(record))
        with (mock.patch.object(curation.tier, 'DATA', root / 'data'), mock.patch.object(curation.corpus, 'store_cache', lambda pipeline: root / 'exports'),
              mock.patch.object(curation, '_join_rows', lambda: rows), mock.patch.object(curation, '_resolve', definitions.get)):
            got = [line for line, *_ in decide(root)] if decide is not None else None
    run('model: a one-sided row is falsified where both records of one chat hold its field at one place, and only there', got == [2],
        None if got == [2] else 'nothing reads the corpus against a one-sided row' if got is None else f'the rows falsified are {got}, where row 2 alone names a field both records hold',
        check='metamodel.corpus_decides_one_sided_rows')


def _unnamed_reads(rows: list[dict[str, str]], read: dict[str, tuple[str, ...]], tools: list[str]) -> list[str]:
    """Each field the rerun reads of a declared tool that no row says is the same in both records or
    held by one alone."""
    bases = {'tool_use': ('ToolUseBlockBase', 'ApiToolUseBlockBase'), 'tool_result': ('ToolResultBlockBase', 'ApiToolResultBlockBase')}
    claims = {kind for kind, claim in curation.kinds().items() if claim in ('agreement', 'emptiness', 'existence')}
    named: dict[str, list[set[str]]] = {}
    for row in rows:
        if row['relationship'] in claims:
            for cell in (row['conversations_path'], row['apiConversation_path']):
                named.setdefault(cell.partition('#/definitions/')[2], []).append(set((row.get('tools') or '').split()))
    return [f'{tool}: {field} of its {block}' for tool in tools for block, fields in read.items() for field in fields
            if not any(not about or tool in about for base in bases[block] for about in named.get(f'{base}/properties/{field}', []))]


@check(tier='schema', says=('metamodel.each_field_the_rerun_reads_is_joined',), on=['rsc/schema', 'rsc/metamodel', 'rsc/sandbox', 'src/main/metamodel', 'src/main/cli/library/rerun.py'])
def check_metamodel_rerun_reads(run) -> None:
    """Each field the rerun reads of a tool rsc/sandbox/sandbox.json declares is named by a row saying
    the API capture and the bulk export hold the same value, or that one of them holds none
    (issues/1363), and each tool a row names is one both schemas admit."""
    import rerun
    with (RSC_METAMODEL / 'join.csv').open(newline='') as fh:
        rows = list(csv.DictReader(fh))
    read = getattr(rerun, 'READ', {'tool_use': ('input', 'start_timestamp'), 'tool_result': ('content', 'is_error', 'file_deliveries')})
    unnamed = _unnamed_reads(rows, read, list(rerun.declared()['tool']))
    admitted = [{name for definition in json.loads(curation.latest_versions()[family].read_text())['definitions'].values()
                 for name in ((definition.get('properties') or {}).get('name') or {}).get('enum') or []}
                for family in ('export/claude/conversations', 'browser/claude/apiConversation')]
    unknown = sorted({tool for row in rows for tool in (row.get('tools') or '').split()} - (admitted[0] & admitted[1]))
    run('model: each field the rerun reads of a declared tool is named by a row on its agreement', not unnamed and not unknown,
        None if not unnamed and not unknown else f'{len(unnamed)} field(s) no row names: ' + '; '.join(unnamed[:4]) if unnamed
        else f'no schema admits the tool(s) {unknown}', check='metamodel.each_field_the_rerun_reads_is_joined')


@check(tier='schema', says=('metamodel.corpus_decides_same_value_rows',), on=['src/main/metamodel'])
def check_metamodel_corpus_decides_same_value(run) -> None:
    """A same_value row is falsified by a call, of a tool it names, whose value differs between one
    chat's bulk export and API capture, the call named; a key null in one and absent in the other is
    no difference, nor is a call of another tool (issues/1363). Held over a planted chat."""
    import tempfile
    from pathlib import Path
    from unittest import mock
    chat, said = 'a0a0a0a0-0000-4000-8000-000000000000', 'a0a0a0a0-0000-4000-8000-000000000001'
    export, capture = 'rsc/schema/export/claude/conversations#/definitions', 'rsc/schema/browser/claude/apiConversation#/definitions'
    use, result = {'required': ['id', 'input'], 'properties': {'input': {}}}, {'required': ['tool_use_id', 'content'], 'properties': {'content': {}}}
    definitions = {f'{family}/{name}': definition for family in (export, capture) for name, definition in (('Use', use), ('Result', result))}

    def row(name: str, field: str, tools: str) -> dict:
        return {**{column: '' for column in curation.JOIN_PATH_COLUMNS}, 'conversations_path': f'{export}/{name}/properties/{field}',
                'apiConversation_path': f'{capture}/{name}/properties/{field}', 'tools': tools, 'relationship': 'same_value'}

    def record(command: str, path: str, uuid: dict, name: str) -> dict:
        return {'uuid': chat, 'chat_messages': [{'uuid': said, 'content': [
            {'type': 'tool_use', 'id': 'toolu_1', 'name': 'run', 'input': {'command': command}},
            {'type': 'tool_result', 'tool_use_id': 'toolu_1', 'name': name, 'content': [{'text': 'ok', **uuid}]},
            {'type': 'tool_use', 'id': 'toolu_2', 'name': 'recall', 'input': {'path': path}}]}]}

    rows = [row('Use', 'input', 'run'), row('Use', 'input', 'recall'), row('Result', 'content', 'run'), row('Use', 'input', '')]
    decide = getattr(curation, 'agreement_violations', None)
    got = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        held, piece = root / 'data' / 'input' / 'claude' / 'chat' / 'API-capture' / chat / f'{chat}.json', root / 'exports' / 'batch' / 'json' / '1-a_chat.json'
        for path in (held, piece):
            path.parent.mkdir(parents=True)
        held.write_text(json.dumps(record('ls', '/a', {}, 'run')))
        with (mock.patch.object(curation.tier, 'DATA', root / 'data'), mock.patch.object(curation.corpus, 'store_cache', lambda pipeline: root / 'exports'),
              mock.patch.object(curation, '_join_rows', lambda: rows), mock.patch.object(curation, '_resolve', definitions.get)):
            for case, command, path in (('level', 'ls', '/a'), ('differing', 'ls', '/b')):
                piece.write_text(json.dumps(record(command, path, {'uuid': None}, '')))
                got[case] = [(line, datum) for line, _, _, datum, _ in decide(root)] if decide is not None else None
    want = {'level': [], 'differing': [(3, 'tool_use toolu_2'), (5, 'tool_use toolu_2')]}
    run('model: a same_value row is falsified by the first datum of its tools whose two records differ', got == want,
        None if got == want else 'nothing compares the two records of a chat' if decide is None else f'found {got}, where {want} was planted',
        check='metamodel.corpus_decides_same_value_rows')
