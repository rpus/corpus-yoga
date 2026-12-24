"""tree.py - the dev gate's checks of the repository's own files, names and cross-references."""
import ast
import csv
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from gate import (
    GATE_FILES,
    PIPELINES,
    PIPELINE_ROOT,
    REPO_ROOT,
    RSC,
    SRC,
    check,
    planted_environment,
)
import another_tree
from member import members
import provider
import xref  # the gate's sibling, src/test/dev/xref.py


@check(tier='code', says=('files.required_exists',), on='TREE')
def check_required_files(run):
    # Only files named independently of the live tree -- walking rsc/schema/ for v*.json and then
    # asserting those same paths exist is tautological (it requires whatever is present); a missing
    # schema dir simply has no versions and is invisible to the family walks instead.
    required = [
        *[PIPELINE_ROOT / name / 'validate.sh' for name in PIPELINES if name != 'browser'],
        PIPELINE_ROOT / 'browser' / 'claude' / 'validate.sh',
        SRC  / 'main' / 'validate.py',
        SRC  / 'main' / 'metamodel' / 'catalogue.py',
        SRC  / 'main' / 'metamodel' / 'metamodel.py',
        RSC  / 'test' / 'xref_expected_score',
        SRC  / 'test' / 'dev' / 'schema_recommendations.py',
        SRC  / 'run_python_script.sh',
    ]
    for path in required:
        run(f'exists: {path.relative_to(REPO_ROOT)}', path.exists(), check='files.required_exists')


@check(tier='code', says=(
    'structure.pipeline_declaration_validates',
    'structure.pipeline_implements_run',
    'structure.pipeline_mechanism_whole',
    'structure.pipeline_name_states_input',
    'structure.pipeline_provider_served',
    'structure.pipeline_skip_names_family',
))
def check_pipeline_declarations(run) -> None:
    """Membership is declaration: every directory under src/main holding a pipeline.json
    is a pipeline, its declaration valid against src/main/pipeline.schema.json, and
    implements run.sh - a member missing it is a named failure here, and a run.sh with
    no declaration beside it confers nothing."""
    import jsonschema
    schema = json.loads((PIPELINE_ROOT / 'pipeline.schema.json').read_text())
    validator = jsonschema.Draft4Validator(schema)
    for name in PIPELINES:
        decl = PIPELINE_ROOT / name / 'pipeline.json'
        errors = sorted(validator.iter_errors(json.loads(decl.read_text())),
                        key=lambda e: list(e.path))
        run(f'pipeline: {name}: declaration validates against pipeline.schema.json',
            not errors,
            None if not errors else
            f'{errors[0].message} at {"/".join(str(x) for x in errors[0].path) or "(root)"}',
            check='structure.pipeline_declaration_validates')
        undeclared = sorted(set(PIPELINES[name].diagnostic_skip) - set(PIPELINES[name].schemas))
        run(f'pipeline: {name}: every diagnostic skip names a declared family', not undeclared,
            None if not undeclared else
            f'diagnostic_skip names {", ".join(undeclared)}, no entry of schemas - a skip licenses one declared family',
            check='structure.pipeline_skip_names_family')
        # The name states the input (issues/1047, superseding issues/667's <channel>-<act>): the
        # pipeline is named for the noun whose promote deposits what it reads, so its declared
        # input, <provider> one it serves and <qualifier> any name, matches exactly the
        # directories `corpus-yoga <name> promote` declares it writes, and covers every provider; a
        # provider's store beyond the template's states its own input, and promote writes it too.
        facts = json.loads(decl.read_text())
        declared = facts.get('input', '')
        own = {store['input'] for stores in facts.get('provider', {}).values() for store in stores if 'input' in store}
        served = PIPELINES[name].providers
        promote = SRC / 'main' / 'cli' / name / 'promote.json'
        written = json.loads(promote.read_text()).get('w', []) if promote.is_file() else []
        pattern = re.escape(declared).replace(re.escape('<provider>'), '(' + '|'.join(map(re.escape, served)) + ')').replace(re.escape('<qualifier>'), '[^/]+')
        matched = [w for w in written if re.fullmatch(pattern, w) or w in own]
        stated = (bool(written) and len(matched) == len(written) and own <= set(written)
                  and all(any(w.split('/')[2] == p for w in written) for p in served))
        run(f'pipeline: {name}: name states its input', stated,
            None if stated else
            f'{declared} is not exactly what {promote.relative_to(REPO_ROOT)} declares it writes ({", ".join(written) or "nothing"}) - '
            f'a pipeline is named for the noun whose promote deposits its input',
            check='structure.pipeline_name_states_input')
        # A provider the declaration names is a row of the registry with a mechanism
        # directory of its name beside the declaration, and the reverse (issues/635).
        placed = {d.name for d in members(PIPELINE_ROOT / name)} & set(provider.provider_names())
        for p in sorted(set(served) | (placed if served else set())):
            ok = p in served and p in placed
            run(f'pipeline: {name}: provider {p} is declared, registered and has its mechanism', ok,
                None if ok else
                (f'src/main/{name}/{p}/ exists and pipeline.json names no provider {p}' if p in placed else
                 f'pipeline.json names provider {p}, which is '
                 + ('no row of rsc/provider/providers.csv' if p not in provider.provider_names()
                    else f'without src/main/{name}/{p}/')),
                check='structure.pipeline_provider_served')
            # run.sh reaches a provider's mechanism by the provider's name ($provider/<file>),
            # so no reference names these files: what run.sh reaches that way is held here,
            # less what it first tests for with -f, which a provider may lack.
            runner = (PIPELINE_ROOT / name / 'run.sh').read_text()
            reached = set(re.findall(r'\$provider/([A-Za-z_]+\.(?:sh|py))', runner))
            optional = set(re.findall(r'-f "\$SCRIPT_DIR/\$provider/([A-Za-z_]+\.(?:sh|py))"', runner))
            absent = [f for f in sorted(reached - optional) if ok and not (PIPELINE_ROOT / name / p / f).is_file()]
            run(f'pipeline: {name}: provider {p} holds its mechanism whole', not absent,
                None if not absent else
                f'src/main/{name}/{p}/ lacks {", ".join(absent)} - run.sh calls each by the provider\'s name',
                check='structure.pipeline_mechanism_whole')
        run_sh = PIPELINE_ROOT / name / 'run.sh'
        run(f'pipeline: {name}: implements run.sh', run_sh.is_file(),
            None if run_sh.is_file() else
            f'{run_sh.relative_to(REPO_ROOT)} missing — the run phase is the one every '
            f'pipeline must implement',
            check='structure.pipeline_implements_run')


@check(tier='code', says=('imports.at_the_top', 'imports.path_declared_once'), on=['src', 'pyrightconfig.json'])
def check_import_path(run) -> None:
    """Python's import roots are pyrightconfig.json's, which src/run_python_script.sh sets for every
    python it starts (issues/1038): no file under src edits sys.path - a module, or the python a
    shell script passes to -c - and every module's imports stand before any other statement, so
    that no import depends on code above it, and no lint marker excuses one."""
    editing, late = [], []
    for source in sorted(SRC.rglob('*')):
        if not source.is_file() or source.relative_to(SRC).parts[0] == 'gen' or source.suffix not in ('.py', '.sh'):
            continue
        rel = str(source.relative_to(REPO_ROOT))
        text = source.read_text()
        if source.suffix == '.sh':
            if re.search(r'\bsys\.path\.(insert|append)\(', text):
                editing.append(rel)
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        if any(isinstance(node, ast.Attribute) and node.attr == 'path' and isinstance(node.value, ast.Name) and node.value.id in ('sys', '_sys')
               and isinstance(parent, ast.Attribute) and parent.attr in ('insert', 'append')
               for parent in ast.walk(tree) for node in ast.iter_child_nodes(parent)):
            editing.append(rel)
        body = tree.body
        first = next((i for i, node in enumerate(body) if not (isinstance(node, (ast.Import, ast.ImportFrom))
                                                             or (i == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)))), len(body))
        after = [node.lineno for node in body[first:] if isinstance(node, (ast.Import, ast.ImportFrom))]
        if after:
            late.append(f'{rel}:{after[0]}')
    run('imports: no file under src edits sys.path; the roots are pyrightconfig.json\'s, set by src/run_python_script.sh', not editing,
        None if not editing else f'{", ".join(editing[:8])}{" ..." if len(editing) > 8 else ""} - declare the directory in pyrightconfig.json\'s extraPaths, '
                                 f'or import a noun\'s own module through its noun, as forge.aim', check='imports.path_declared_once')
    run('imports: every module\'s imports stand before any other statement', not late,
        None if not late else f'{", ".join(late[:8])}{" ..." if len(late) > 8 else ""} - move the import above the first statement that is not one',
        check='imports.at_the_top')


@check(tier='code', says=('imports.step_module_imports',))
def check_step_imports(run) -> None:
    """A step module that cannot import fails here, not at the first pipeline run: the run.sh steps exec these under python, so an unresolvable
    import inside them is a commit-time defect the tiers' cache reads
    cannot see. Each import runs in a FRESH interpreter, as the step's own does, so that
    nothing this process has already imported stands in for what the step resolves. Both modules are
    __main__-guarded, so importing executes only their top level."""
    for name in ('project_markdown', 'compare_sources'):
        proc = subprocess.run(
            [sys.executable, '-c',
             f"import {name}"],
            capture_output=True, text=True, cwd=REPO_ROOT)
        lines = (proc.stdout + proc.stderr).strip().splitlines()
        run(f'imports: {name}: the step module imports in a fresh interpreter',
            proc.returncode == 0,
            None if proc.returncode == 0 else
            (lines[-1] if lines else f'exit {proc.returncode}'),
            check='imports.step_module_imports')


@check(tier='code', says=('structure.root_is_handed',), on=['src/run_python_script.sh', 'src/import_roots.sh', 'src/main/tier.py', 'corpus-yoga'])
def check_root_handed(run) -> None:
    """The repository root is found once, by the launcher standing at it, and handed to every run it
    starts (issues/1173): no script derives its root from its own address, so one moved runs where it
    stands, given the root. In a scratch copy of the code, the python runner copied to an address it
    never stood at, handed that copy's root, starts a python whose tier.REPO is the copy."""
    import os
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as scratch:
        room = Path(scratch).resolve() / 'room'
        shutil.copytree(SRC, room / 'src', ignore=shutil.ignore_patterns('__pycache__'))
        (room / 'rsc').symlink_to(REPO_ROOT / 'rsc')
        shutil.copy(REPO_ROOT / 'pyrightconfig.json', room / 'pyrightconfig.json')   # the import roots the runner sets
        moved = room / 'src' / 'moved' / 'elsewhere' / 'run_python_script.sh'
        moved.parent.mkdir(parents=True)
        shutil.copy(room / 'src' / 'run_python_script.sh', moved)
        environment = another_tree.environment(room, CORPUS_YOGA_VENV=sys.prefix)
        ran = subprocess.run([str(moved), '-c', 'import tier; print(tier.REPO)'], cwd=room, env=environment,
                             capture_output=True, text=True, timeout=60)
        said = (ran.stdout.strip() or ran.stderr.strip()).replace(str(room), '<room>').splitlines()
        ok = ran.returncode == 0 and ran.stdout.strip() == str(room)
    run('structure: a script runs where it stands, handed the root, never deriving it from its own address',
        ok, None if ok else f'the moved runner exited {ran.returncode}: {said[-1] if said else "silently"}',
        check='structure.root_is_handed')


@check(tier='code', on='TREE', says=(
    'anchor.names_its_sequence',
    'structure.corpus_roots_ignored',
    'structure.no_machine_facts_committed',
))
def check_committed_tree(run) -> None:
    """L2 held over every tracked file, not only the report the gate writes itself. Git carries machinery only, as two facts. The corpus's
    roots (data, tmp, ext) and the machine binding are ignored and track nothing, so a
    corpus datum or a machine fact is unrepresentable in a commit. And no tracked text
    names a macOS home path or its project-slug form, the two shapes that embed a
    username; /home/claude/ is the provider's container, a datum's path and no machine
    fact, so the shape is /Users/ alone. The declared machine names in
    rsc/machine/machines.csv are vocabulary, not machine facts (the one exemption).
    Committed files only: code tier."""
    roots = ['cache', 'data', 'ext', 'fetch', 'logs', 'pycache', 'stage', 'tmp', 'machine-name.txt']
    tracked = subprocess.run(['git', '-C', str(REPO_ROOT), 'ls-files', '--cached', '--'] + roots,
                             capture_output=True, text=True).stdout.split()
    unignored = [r for r in roots
                 if subprocess.run(['git', '-C', str(REPO_ROOT), 'check-ignore', '-q', r]).returncode != 0]
    run('tree: the corpus roots and the machine binding are ignored and track nothing',
        not tracked and not unignored,
        '; '.join(filter(None, [f'tracked: {", ".join(tracked)}' if tracked else None,
                                f'not ignored: {", ".join(unignored)}' if unignored else None])) or None,
        law='L2', check='structure.corpus_roots_ignored')
    home = re.compile(r'/Users/[A-Za-z0-9_.-]+/|-Users-[A-Za-z0-9_.]+-')
    files = subprocess.run(['git', '-C', str(REPO_ROOT), 'ls-files', '--cached', '-z'],
                           capture_output=True, text=True).stdout.split('\0')
    hits = []
    for rel in files:
        if not rel:
            continue
        try:
            text = (REPO_ROOT / rel).read_text()
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if home.search(line):
                hits.append(f'{rel}:{number}')
    run(f'tree: no tracked file names a home path or its slug ({len(files) - 1} files)',
        not hits, f'machine facts in committed text: {", ".join(hits[:8])}'
        + (f' (+{len(hits) - 8})' if len(hits) > 8 else '') if hits else None,
        law='L2', check='structure.no_machine_facts_committed')
    # An anchor to the forge names its sequence, issues/N or pull/N (issues/922): a hash is
    # YAML's comment, a URL's fragment and a shell's, and #N says nothing of which sequence
    # holds N. A CSS colour stands after a colon or a border style; a fixture of GitHub's
    # own grammar, which the forge writes for its parser, says so on its line.
    hash_anchor = re.compile(r"(?<![\w&{#$:])(?<!solid )(?<!dashed )(?<!dotted )#\d{1,4}\b")
    hashed = []
    for rel in files:
        if not rel or rel.endswith(('.html', '.css')):
            continue
        try:
            text = (REPO_ROOT / rel).read_text()
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if "GitHub's grammar, hashed" not in line and hash_anchor.search(line):
                hashed.append(f'{rel}:{number}')
    run(f'tree: no tracked file anchors the forge by a hash ({len(files) - 1} files)',
        not hashed, f'hashed anchors, each written as issues/N or pull/N: {", ".join(hashed[:8])}'
        + (f' (+{len(hashed) - 8})' if len(hashed) > 8 else '') if hashed else None,
        check='anchor.names_its_sequence')


@check(tier='code', says=('templates.teach_signature',), on=['.github'])
def check_templates(run) -> None:
    """Both templates teach the Signature line, so a body raised through either
    route — the web form or the copy-from-prototype --body-file — opens with the same
    triad the commit hook stamps. A bare-line match, not a substring one: the teaching
    prose itself mentions the phrase mid-sentence, backticked, which must not pass for
    the line the body actually opens with."""
    signature_line = 'Signature: <machine>/<provider>/<session>'
    for path in [REPO_ROOT / '.github' / 'ISSUE_TEMPLATE.md',
                 REPO_ROOT / '.github' / 'PULL_REQUEST_TEMPLATE.md']:
        lines = path.read_text().splitlines() if path.exists() else []
        taught = signature_line in lines
        run(f'{path.relative_to(REPO_ROOT)}: teaches the Signature line', taught,
            f'Add a `{signature_line}` line to {path.relative_to(REPO_ROOT)}'
            if not taught else None, check='templates.teach_signature')


@check(tier='code', on='TREE', says=(
    'xref.no_bad_pointers',
    'xref.score_matches_expectation',
    'xref.version_named_inside_its_family',
))
def check_xref(run):
    """The table is computed here, in-process; only render writes rsc/test/xref.csv
    (a check computes, it never writes). `check`
    stays xref.py's own writing verb for a standalone `corpus-yoga test xref`."""
    rows   = xref.build_table()
    counts = xref.count(rows)
    actual = xref.score_line(counts)

    score_file = RSC / 'test' / 'xref_expected_score'
    expected   = score_file.read_text().strip()

    run('xref: no bad pointers', counts.stale_pointer == 0,
        xref.summary_line(counts, xref.DEFAULT_OUT.relative_to(REPO_ROOT))
        if counts.stale_pointer else None, check='xref.no_bad_pointers')
    run(f'xref: {actual}', actual == expected,
        f'expected: {expected}  →  consider updating {score_file.relative_to(REPO_ROOT)}'
        if actual != expected else None, law='L9', check='xref.score_matches_expectation')
    # L9 is cited from here, a check that cannot be skipped: a citation inside a network
    # fetch never happens when the fetch fails, and a law must not look unenforced
    # because a request timed out.
    # A family's version file is named only from inside the family (issues/986): a version
    # number written elsewhere is a second home for the family's latest, which src/main/latest.py
    # reads from the directory, restated by hand at every mint - and two mints in flight meet
    # on that one line at relocation.
    version_file = re.compile(r'^(rsc/schema/.+)/v\d+\.json$')
    outside = sorted({(str(r[0]), str(r[1])) for r in rows
                      if r[0] and (named := version_file.match(str(r[3])))    # an unreferenced file's row has no referrer
                      and not str(r[0]).startswith(named.group(1) + '/')})
    run("xref: a family's version file is named only from inside the family", not outside,
        None if not outside else 'named outside its family at ' + ', '.join(f'{f}:{line}' for f, line in outside[:8]),
        check='xref.version_named_inside_its_family')
    return rows


@check(tier='code', on=['src/main', 'src/test', 'README.md', 'CONTRIBUTING.md', 'AGENTS.md', 'rsc/CALCULUS.md', 'rsc/schema/WORKFLOW.md', '.github'], says=(
    'command.every_spelling_is_declared',
    'command.undeclared_is_unrepresentable',
    'prescription.names_a_command',
))
def check_spelling(run) -> None:
    """Every spelling of a corpus-yoga command the sources and documents carry is one the
    declarations hold (G17): the noun, the verb and each flag, read by
    src/main/spell.py - the one API that spells a command from its declaration - over every
    string literal of src/main and src/test, every line of the shell, applescript and
    declaration files, and the live documents. A site that types a command the declarations
    do not hold fails here.
    The API itself refuses what is undeclared. A prescription in prose names a command,
    never a repository path."""
    import ast
    import importlib
    try:
        spell = importlib.import_module('spell')
    except ImportError:
        run('spelling: src/main/spell.py spells a command from its declaration', False,
            'src/main/spell.py does not exist: every site types its command', law='G17', check='command.every_spelling_is_declared')
        return
    refused = {}
    for name, ask in (('export promote --all', lambda: spell.line('export', 'promote', all=True)),
                      ('forge merge without its pr', lambda: spell.line('forge', 'merge')),
                      ('a noun no declaration holds', lambda: spell.line('nonesuch'))):
        try:
            refused[name] = f'spelt {ask()!r}'
        except spell.Undeclared:
            refused[name] = None
    spelt = {'agent capture --provider claude --id e2d2039d': spell.line('agent', 'capture', provider='claude', id='e2d2039d'),
             'server start --daemon': spell.line('server', 'start', daemon=True), 'export promote': spell.line('export', 'promote'),
             'forge merge 946': spell.line('forge', 'merge', 946)}
    wrong = {k: v for k, v in spelt.items() if v != f'corpus-yoga {k}'}
    ok = not any(refused.values()) and not wrong
    run('spelling: the API refuses an undeclared noun, verb or flag and spells the declared as typed', ok,
        None if ok else '; '.join([f'{k} was not refused: {v}' for k, v in refused.items() if v] + [f'{k} spelt as {v!r}' for k, v in wrong.items()]),
        law='G17', check='command.undeclared_is_unrepresentable')

    def python_texts(path: Path) -> list[tuple[int, str]]:
        try:
            tree = ast.parse(path.read_text())
        except SyntaxError:
            return []
        out = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and 'corpus-yoga' in node.value:
                out.append((node.lineno, node.value))
            elif isinstance(node, ast.JoinedStr):
                text = ''.join(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else '{}' for v in node.values)
                if 'corpus-yoga' in text:
                    out.append((node.lineno, text))
        return out
    files = [p for p in sorted((SRC / 'main').rglob('*')) if p.suffix in ('.py', '.sh', '.applescript', '.json')]
    files += [p for p in sorted((SRC / 'test').rglob('*.py')) if p not in GATE_FILES]     # the gate's files hold fixtures that spell no command
    files += [REPO_ROOT / name for name in ('README.md', 'CONTRIBUTING.md', 'AGENTS.md', 'rsc/CALCULUS.md', 'rsc/schema/WORKFLOW.md')]
    files += sorted((REPO_ROOT / '.github').glob('*.md'))
    faults = []
    for path in files:
        if not path.is_file():
            continue
        rel = path.relative_to(REPO_ROOT)
        texts = python_texts(path) if path.suffix == '.py' else [(i, l) for i, l in enumerate(path.read_text(errors='ignore').splitlines(), 1) if 'corpus-yoga' in l]
        for lineno, text in texts:
            for spelling, fault in spell.mentions(text):
                if fault:
                    faults.append(f'{rel}:{lineno} `{spelling[:60]}` - {fault}')
    run('spelling: every spelling of a corpus-yoga command in the sources and documents is one the declarations hold', not faults,
        None if not faults else '; '.join(faults)[:600], law='G17', check='command.every_spelling_is_declared')

    # A prescription in prose names a command, never a path: "run src/main/<p>/run.sh first"
    # tells a reader to type a path. The imperative identifies it - `run` followed by a
    # repository script - and a line that merely mentions a path prescribes nothing.
    imperative = re.compile(r'\b[Rr]un\s+\.?/?((?:src|rsc)/\S+\.(?:sh|py))')
    told = []
    for path in sorted(REPO_ROOT.rglob('*')):
        if not path.is_file() or path.suffix not in ('.py', '.sh', '.md', '.json'):
            continue
        rel = path.relative_to(REPO_ROOT)
        if rel.parts[0] in xref.IGNORED_ROOTS | {'.git'} or str(rel) == 'rsc/test/xref.csv' or path in GATE_FILES:
            continue
        for i, line in enumerate(path.read_text(errors='ignore').splitlines(), 1):
            m = imperative.search(line)
            if m:
                told.append(f'{rel}:{i} tells a reader to run {m.group(1)}: `{line.strip()[:80]}`')
    run('prescription: no line tells a reader to run a repository path - a prescription names a command', not told,
        None if not told else '; '.join(told)[:600] + ' - name the corpus-yoga command that does it, or there is none and that is the defect',
        law='G17', check='prescription.names_a_command')


def _alive(pid: int) -> bool:
    """Whether a process holds the pid."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


@check(tier='code', says=('tier.paths_from_contract', 'tier.stage_is_one_directory', 'tier.stage_mirrors_the_checkout', 'tier.dev_gate_keeps_its_data_under_tmp'), on=['src/main', 'src/test/dev/run.sh'])
def check_tier_contract(run) -> None:
    """Every machine-local path under src/main derives from the tier contract:
    src/main/tier.py and its shell twin are the one home, and no other script builds a
    path through the literal segment of a machine-local root from a root of its own - REPO,
    parents[3], $REPO_DIR - by hand - a rehearsal is
    the checkout's own code run over other tiers, which such a path would escape."""
    # a Path built through the literal segment of a machine-local root from any root-shaped
    # expression - REPO, repo, parents[3], _root[0] - and the shell's $<ROOT>/data, /cache and the rest
    py = re.compile(r"/\s*'(data|cache|logs|tmp|fetch|stage)'\s*/")
    sh = re.compile(r'\$\{?[A-Z_]*(DIR|ROOT)\}?/(data|cache|logs|tmp|fetch|stage)(/|")')
    found = []
    for f in sorted((SRC / 'main').rglob('*')):
        if f.suffix not in ('.py', '.sh') or f.name in ('tier.py', 'tier.sh') or '__pycache__' in f.parts or 'gen' in f.parts:
            continue
        pat = py if f.suffix == '.py' else sh
        for i, line in enumerate(f.read_text().splitlines(), 1):
            if line.strip().startswith('#'):
                continue
            if pat.search(line):
                found.append(f'{f.relative_to(REPO_ROOT)}:{i}')
    run('tier: every machine-local path under src/main derives from src/main/tier.py or tier.sh', not found,
        ('; '.join(found[:8]) + (f'; ... {len(found)} total' if len(found) > 8 else '')) if found else None,
        check='tier.paths_from_contract')

    # The stage is one directory, stage/ (issues/1171): no level beneath it names a person or a
    # gate - in python and in a shell sourcing tier.sh alike, wherever the dev gate is not running.
    outside_gate = {k: v for k, v in os.environ.items() if not k.startswith('CORPUS_YOGA_') or k in ('CORPUS_YOGA_VENV', 'CORPUS_YOGA_ROOT')}
    python_side = subprocess.run([sys.executable, '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import tier; print(tier.STAGE)', str(SRC / 'main')],
                                 capture_output=True, text=True, env=outside_gate).stdout.strip()
    shell_side = subprocess.run(['bash', '-c', 'source "$1"; echo "$STAGE_DIR"', '_', str(SRC / 'main' / 'tier.sh')],
                                capture_output=True, text=True, env=outside_gate).stdout.strip()
    resolved = sorted({Path(side).relative_to(REPO_ROOT).as_posix() if side else '?' for side in (python_side, shell_side)})
    run('tier: the stage is one directory, stage, in python and the shell alike', resolved == ['stage'],
        None if resolved == ['stage'] else f'the stage resolved as {resolved}', check='tier.stage_is_one_directory')

    # The stage is laid out as the checkout is (issues/1163): a rehearsal's data and cache are the
    # stage's own data/ and cache/, its input the stage's data/input - no scratch, no link.
    rehearsing = {**outside_gate, 'CORPUS_YOGA_REHEARSAL': 'probe'}
    python_side = subprocess.run([sys.executable, '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import tier; print(tier.DATA, tier.CACHE, tier.STAGE_INPUT)', str(SRC / 'main')],
                                 capture_output=True, text=True, env=rehearsing).stdout.split()
    shell_side = subprocess.run(['bash', '-c', 'source "$1"; echo "$DATA_DIR" "$CACHE_ROOT"', '_', str(SRC / 'main' / 'tier.sh')],
                                capture_output=True, text=True, env=rehearsing).stdout.split()
    def at(side: list[str]) -> list[str]:
        return [Path(p).relative_to(REPO_ROOT).as_posix() if Path(p).is_relative_to(REPO_ROOT) else p for p in side]
    mirrored = {'python': at(python_side), 'shell': at(shell_side)}
    want = {'python': ['stage/data', 'stage/cache', 'stage/data/input'], 'shell': ['stage/data', 'stage/cache']}
    run("tier: a rehearsal's data, cache and input are the stage's data, cache and data/input, laid out as the checkout's, in python and the shell alike",
        mirrored == want, None if mirrored == want else f'they resolved as {mirrored}', check='tier.stage_mirrors_the_checkout')

    # The dev gate keeps its data under a root of its own (issues/1171): as the gate runs, data, cache,
    # logs, tmp and the stage resolve beneath one directory directly under tmp/, named for
    # corpus-yoga test run and the pid of the run it lasts, in this process and in a shell sourcing
    # tier.sh, and its input is empty and read-only.
    import tier
    shell_side = subprocess.run(['bash', '-c', 'source "$1"; printf "%s\\n" "$DATA_DIR" "$TMP_DIR" "$STAGE_DIR" "$CACHE_ROOT" "$LOGS_ROOT"', '_', str(SRC / 'main' / 'tier.sh')],
                                capture_output=True, text=True).stdout.split()
    sides = {'DATA': tier.DATA, 'TMP': tier.TMP, 'CACHE': tier.CACHE, 'LOGS_ROOT': tier.LOGS_ROOT, 'STAGE': tier.STAGE,
             **dict(zip(('DATA_DIR', 'TMP_DIR', 'STAGE_DIR', 'CACHE_ROOT', 'LOGS_ROOT (shell)'), shell_side))}
    roots = {Path(path).relative_to(REPO_ROOT).parts[:2] if Path(path).is_relative_to(REPO_ROOT) else (str(path),) for path in sides.values()}
    root = REPO_ROOT.joinpath(*next(iter(roots))) if len(roots) == 1 else None
    named = re.fullmatch(r'test\.run\.[a-z]+\.(\d+)\.[A-Za-z0-9]{6,}', root.name) if root is not None and root.parent == REPO_ROOT / 'tmp' else None
    held = sorted(p.name for p in (tier.DATA / 'input').iterdir()) if (tier.DATA / 'input').is_dir() else None
    writable = (tier.DATA / 'input').is_dir() and os.access(tier.DATA / 'input', os.W_OK)
    why = (f'they resolve beneath {sorted("/".join(r) for r in roots)}, not one directory under tmp/' if root is None or root.parent != REPO_ROOT / 'tmp' else
           f'tmp/{root.name} is not named test.run.<name>.<pid>.<random>' if named is None else
           f'tmp/{root.name} names pid {named.group(1)}, which no process holds' if not _alive(int(named.group(1))) else
           'its data/input is absent' if held is None else
           f'its data/input holds {held}' if held else
           'its data/input is writable' if writable else None)
    run("tier: as the dev gate runs, data, cache, logs, tmp and the stage are beneath one directory under tmp/, named for corpus-yoga test run and its run, whose input is empty and read-only",
        why is None, why, check='tier.dev_gate_keeps_its_data_under_tmp')


@check(tier='code', says=('tree.a_table_row_holds_its_header_fields',), on='TREE')
def check_table_widths(run) -> None:
    """Every row of a tracked table holds as many fields as its header names: a reader by
    header files a surplus field under no name, so a split note reads as a shorter one."""
    tables = subprocess.run(['git', '-C', str(REPO_ROOT), 'ls-files', '--cached', '-z', '--', '*.csv'],
                            capture_output=True, text=True).stdout.split('\0')
    uneven = []
    for rel in filter(None, tables):
        with (REPO_ROOT / rel).open(newline='') as fh:
            rows = list(csv.reader(fh))
        uneven += [f'{rel}:{number} holds {len(row)} of {len(rows[0])}' for number, row in enumerate(rows, 1) if row and len(row) != len(rows[0])]
    run(f"tree: every row of a tracked table holds its header's fields ({len(tables) - 1} tables)",
        not uneven, '; '.join(uneven) or None, check='tree.a_table_row_holds_its_header_fields')


@check(tier='code', says=('cache.levels_name_a_command_and_its_verb', 'cache.clean_keeps_what_the_layout_types'),
       on=['rsc/layout.csv', 'src/main/cli/cache', 'src/main/cli/layout'])
def check_cache_clean(run) -> None:
    """corpus-yoga cache offers to remove whatever stands where no row of rsc/layout.csv types it
    (issues/1333): in a scratch checkout holding a verb's own address, the pipeline run's, and what
    a former layout left - a command's level with no verb, a verb's name no command holds, a
    pipeline's name where a verb stands - it names the residue as orphans, and nothing typed; a
    directory holding no file a row types - empty, or holding only residue, at a command's level,
    a verb's address or beneath one - is named whole."""
    import importlib
    import shutil
    import tempfile
    layout = importlib.import_module('layout.layout')
    named = layout.commands()
    untyped = [row.path for row in layout.rows() if row.segments[0] == 'cache' and len(row.segments) > 1
               and not (len(row.segments) >= 3 and (row.segments[1:3] == ('<command>', '<verb>') or row.segments[2] in named.get(row.segments[1], set())))]
    run('cache: every row of rsc/layout.csv beneath cache/ stands at cache/<command>/<verb>/', not untyped,
        f'{", ".join(untyped)} stand(s) at no command and verb' if untyped else None, check='cache.levels_name_a_command_and_its_verb')
    planted = {'cache/browser/rebuild/a': False, 'cache/pipeline/run/claude/a': False, 'cache/site/data.json': True,
               'cache/browser/rerun/a': True, 'cache/pipeline/agent/a': True, 'cache/no-such-command/a': True,
               'cache/metamodel/a': True, 'cache/indexing/': True, 'cache/mcp/derive/': True,
               'cache/pipeline/run/claude/empty/': True}
    whole = {'cache/metamodel', 'cache/indexing', 'cache/mcp', 'cache/pipeline/run/claude/empty'}
    with tempfile.TemporaryDirectory() as scratch:
        room = Path(scratch).resolve()
        subprocess.run(['git', 'init', '-q', str(room)], check=True, env=planted_environment(room))
        for name in ('src', 'rsc', 'corpus-yoga', 'pyrightconfig.json'):
            (room / name).symlink_to(REPO_ROOT / name)
        shutil.copy(REPO_ROOT / '.gitignore', room / '.gitignore')
        for path in planted:
            if path.endswith('/'):
                (room / path).mkdir(parents=True, exist_ok=True)
            else:
                (room / path).parent.mkdir(parents=True, exist_ok=True)
                (room / path).write_text('held\n')
        environment = {name: value for name, value in another_tree.environment(room).items()
                       if not name.startswith('CORPUS_YOGA_') or name == 'CORPUS_YOGA_ROOT'} | {'CORPUS_YOGA_VENV': sys.prefix}
        said = subprocess.run([str(room / 'src' / 'run_python_script.sh'), str(room / 'src' / 'main' / 'cli' / 'cache' / 'cache.py')],
                              capture_output=True, text=True, env=environment, timeout=120)
    named = {line.strip().rstrip(':').rstrip('/') for line in said.stdout.split('orphans:', 1)[-1].split('now:', 1)[0].splitlines()
             if line.startswith('  ') and not line.startswith('    ')} if 'orphans:' in said.stdout else set()
    wrong = sorted(path for path, residue in planted.items() if residue != any(path.rstrip('/') == n or path.startswith(n + '/') for n in named))
    wrong += sorted(f'{path} (not whole)' for path in whole - named)
    ok = said.returncode == 0 and not wrong
    run('cache: corpus-yoga cache names as orphans what no row of rsc/layout.csv types and each directory holding no file one types, and nothing else',
        ok, None if ok else (f'the status failed: {said.stderr.strip()[-200:]}' if said.returncode else f'misjudged {wrong}; it named {sorted(named)}'),
        check='cache.clean_keeps_what_the_layout_types')


@check(tier='code', says=('layout.effects_stand_under_a_row', 'layout.gitignore_anchors_the_roots', 'layout.status_names_the_undeclared'),
       on=['rsc/layout.csv', '.gitignore', 'src/main/cli', 'src/test/dev/xref.py'])
def check_layout(run) -> None:
    """A checkout's files stand where rsc/layout.csv says (issues/1169): every path a command's
    declaration writes, consumes or reads is named by a row of it, as the undeclared are found; .gitignore anchors exactly the
    machine-local roots it declares, in their order, one line each and nothing more; and in a scratch
    checkout holding a declared directory, an undeclared one at the root and a cache/ directory no
    command names, corpus-yoga layout names the two undeclared and not the declared."""
    import importlib
    import shutil
    import tempfile
    layout = importlib.import_module('layout.layout')
    declared, named = layout.rows(), layout.commands()
    stray = sorted({f'corpus-yoga {act} {effect}:{path}' for act, effect, path in layout.effects() if not layout.stands_declared(path, declared, named)})
    run('layout: every path a declaration writes, consumes or reads is named by a row of rsc/layout.csv, as corpus-yoga layout reads it',
        not stray, '; '.join(stray) or None, check='layout.effects_stand_under_a_row')
    anchored = [line.strip() for line in (REPO_ROOT / '.gitignore').read_text().splitlines() if line.strip().startswith('/')]
    want = [f'/{root}' for root in layout.roots(declared)]
    run('layout: .gitignore anchors exactly the machine-local roots rsc/layout.csv declares, in their order',
        anchored == want, None if anchored == want else f'.gitignore anchors {anchored}, where {want}', check='layout.gitignore_anchors_the_roots')
    with tempfile.TemporaryDirectory() as scratch:
        room = Path(scratch).resolve()
        subprocess.run(['git', 'init', '-q', str(room)], check=True, env=planted_environment(room))
        for name in ('src', 'rsc', 'corpus-yoga', 'pyrightconfig.json'):
            (room / name).symlink_to(REPO_ROOT / name)
        shutil.copy(REPO_ROOT / '.gitignore', room / '.gitignore')
        (room / 'data' / 'input').mkdir(parents=True)
        (room / 'cache' / 'pipeline').mkdir(parents=True)
        (room / 'cache' / 'no-such-command').mkdir()
        (room / 'stray').mkdir()
        environment = {name: value for name, value in another_tree.environment(room).items()
                       if not name.startswith('CORPUS_YOGA_') or name == 'CORPUS_YOGA_ROOT'} | {'CORPUS_YOGA_VENV': sys.prefix}
        said = subprocess.run([str(room / 'src' / 'run_python_script.sh'), str(room / 'src' / 'main' / 'cli' / 'layout' / 'layout.py')],
                              capture_output=True, text=True, env=environment, timeout=120)
    undeclared = said.stdout.split('undeclared:', 1)[1] if 'undeclared:' in said.stdout else ''
    names = [path for path in ('stray', 'cache/no-such-command') if f'{path}:' in undeclared]
    wrong = [path for path in ('data', 'data/input', 'cache/pipeline', 'src', 'rsc') if f' {path}:' in undeclared]
    ok = said.returncode == 0 and len(names) == 2 and not wrong
    run('layout: the status names what stands undeclared - at the root, and where a directory\'s children are declared - and nothing declared',
        ok, None if ok else (f'the status failed: {said.stderr.strip()[-200:]}' if said.returncode else f'it named {names} of the two undeclared, and {wrong} declared'),
        check='layout.status_names_the_undeclared')


OWN_TREE = {'REPO', 'REPO_ROOT', 'REPO_DIR', 'CORPUS_YOGA_ROOT'}   # what a call site names its own tree


Scope = dict[str, list[ast.expr]]   # each name one function binds, with what it is bound to


def _python_starts(source: str) -> list[tuple[int, str]]:
    """Each call site of a python source that starts git or a script in another tree without handing it
    what src/main/another_tree.py makes, or writes CORPUS_YOGA_ROOT itself, by its line."""
    returned: dict[str, tuple[Scope, list[ast.expr]]] = {}

    def scope_of(statement: ast.stmt) -> Scope:
        assigned: Scope = {}
        for node in ast.walk(statement):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        assigned.setdefault(target.id, []).append(node.value)
            elif isinstance(node, ast.FunctionDef):
                named = [*node.args.posonlyargs, *node.args.args]
                for argument, default in [*zip(reversed(named), reversed(node.args.defaults)), *zip(node.args.kwonlyargs, node.args.kw_defaults)]:
                    if default is not None:
                        assigned.setdefault(argument.arg, []).append(default)
        return assigned

    def handed(value: ast.expr, scope: Scope, seen: frozenset[str] = frozenset()) -> bool:
        for node in ast.walk(value):
            if isinstance(node, ast.Call):
                name = str(getattr(node.func, 'attr', None) or getattr(node.func, 'id', None))
                if name in ('environment', 'planted_environment'):
                    return True
                within, returns = returned.get(name, ({}, []))
                calls = frozenset(each for each in seen if each.endswith('()')) | {f'{name}()'}   # a name is its own function's
                if f'{name}()' not in seen and returns and all(handed(each, within, calls) for each in returns):
                    return True
            elif isinstance(node, ast.Name) and node.id not in seen and node.id in scope and all(
                    handed(each, scope, seen | {node.id}) for each in scope[node.id]):
                return True
        return False
    body = ast.parse(source).body
    module: Scope = {}
    scopes = []
    for statement in body:
        scope = scope_of(statement)
        scopes.append((statement, scope))
        if isinstance(statement, ast.FunctionDef):
            returned[statement.name] = (scope, [node.value for node in ast.walk(statement) if isinstance(node, ast.Return) and node.value is not None])
        else:
            module |= scope
    found = []
    for node, scope in ((node, {**module, **scope}) for statement, scope in scopes for node in ast.walk(statement)):
        writes = (node.keys if isinstance(node, ast.Dict) else [target.slice for target in node.targets if isinstance(target, ast.Subscript)]
                  if isinstance(node, ast.Assign) else [])
        if isinstance(node, (ast.Dict, ast.Assign)) and any(isinstance(key, ast.Constant) and key.value == 'CORPUS_YOGA_ROOT' for key in writes):
            found.append((node.lineno, 'writes CORPUS_YOGA_ROOT'))
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and getattr(node.func.value, 'id', None) == 'subprocess'
                and node.args and isinstance(node.args[0], ast.List) and node.args[0].elts):
            continue
        words = node.args[0].elts
        given = {keyword.arg: keyword.value for keyword in node.keywords}
        literal = [word.value if isinstance(word, ast.Constant) else None for word in words]
        if literal[0] == 'git':
            where = (words[literal.index('-C') + 1] if '-C' in literal else words[-1] if len(literal) > 1 and literal[1] in ('init', 'clone')
                     else given.get('cwd'))
        elif literal[0] is None and 'executable' not in ast.unparse(words[0]):
            where = given.get('cwd')
        else:
            continue
        if isinstance(where, ast.Call) and getattr(where.func, 'id', None) == 'str':
            where = where.args[0]
        if where is not None and ast.unparse(where) not in OWN_TREE and not ('env' in given and handed(given['env'], scope)):
            found.append((node.lineno, f'starts {literal[0] or ast.unparse(words[0])} in {ast.unparse(where)}'))
    return found


def _shell_starts(source: str) -> list[tuple[int, str]]:
    """Each call site of a shell source that starts git or a corpus-yoga script in another tree but not
    through src/main/another_tree.sh's in_tree, or writes CORPUS_YOGA_ROOT itself, by its line. A tree
    git names as the one it is run for (rev-parse --show-toplevel) is the starter's own."""
    own = OWN_TREE | set(re.findall(r'(\w+)="\$\(git rev-parse --show-toplevel', source))
    starts = re.compile(r'(?P<git>\bgit -C "\$\{?(\w+))|(?P<moved>\(cd "\$\{?(\w+)[^"]*" && (?!pwd))|(?P<root>\bCORPUS_YOGA_ROOT="\$\{?(\w+))'
                        r'|(?P<script>(?:^|(?<=[\s;(]))"\$\{?(\w+)\}?/(?:corpus-yoga|src/[^"]*\.sh)")')
    found = []
    for number, line in enumerate(source.splitlines(), 1):
        if line.lstrip().startswith(('#', 'source ', '. ', '[[ ', 'if [[ ')) and 'git -C' not in line:
            continue
        for match in starts.finditer(line):
            kind = str(match.lastgroup)
            tree = next(name for name in match.groups()[1::2] if name)
            before = re.split(r'\$\(|<\(|&&|\|\||;|\|', line[:match.start()])[-1]
            if tree in own or 'in_tree ' in before or before.count('"') % 2:
                continue
            found.append((number, f'{"writes CORPUS_YOGA_ROOT" if kind == "root" else "starts a run"} in {tree}'))
    return found


@check(tier='code', on='TREE', says=('structure.another_tree_is_handed_its_root',))
def check_another_tree(run) -> None:
    """A run started in a tree other than the starter's is handed that tree's root and none of the
    starter's git environment, through one function in python and one in shell (issues/1232): each
    call site that starts git or a corpus-yoga script in another tree without it is named. Both are
    held over a planted git environment, and the reading over planted call sites of each kind."""
    import tempfile
    kept = {name: os.environ.get(name) for name in ('GIT_DIR', 'GIT_INDEX_FILE')}
    shell_face, python_face = SRC / 'main' / 'another_tree.sh', SRC / 'main' / 'another_tree.py'
    said = {}
    with tempfile.TemporaryDirectory() as scratch:
        tree = Path(scratch).resolve()
        probe = ['bash', '-c', 'echo "$CORPUS_YOGA_ROOT ${!GIT_@}"']
        os.environ.update({'GIT_DIR': '/planted', 'GIT_INDEX_FILE': '/planted/index'})
        try:
            if python_face.is_file():
                import another_tree
                said['python'] = subprocess.run(probe, capture_output=True, text=True, env=another_tree.environment(tree)).stdout.strip()
            if shell_face.is_file():
                said['shell'] = subprocess.run(['bash', '-c', 'source "$1"; in_tree "$2" "${@:3}"', '_', str(shell_face), str(tree), *probe],
                                               capture_output=True, text=True).stdout.strip()
        finally:
            for name, value in kept.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
        want = {'python': str(tree), 'shell': str(tree)}
    run('structure: a run started in another tree is handed its root and no git environment, in python and the shell alike', said == want,
        None if said == want else f'handed {said}, where {want}', check='structure.another_tree_is_handed_its_root')

    planted = {'python': (_python_starts, {
        "subprocess.run(['git', '-C', str(room), 'add', 'f'])": 1, "subprocess.run(['git', '-C', str(REPO_ROOT), 'add', 'f'])": 0,
        "subprocess.run(['git', 'init', str(room)], env=environment(room))": 0, "subprocess.run([str(script)], cwd=room, env=os.environ)": 1,
        "env = environment(room)\nsubprocess.run([str(script)], cwd=room, env=env)": 0, "env = {**os.environ, 'CORPUS_YOGA_ROOT': str(room)}": 1}),
        'shell': (_shell_starts, {
            'enact git -C "$wt" add f': 1, 'in_tree "$wt" enact git -C "$wt" add f': 0, 'git -C "$REPO_DIR" add f': 0,
            '(cd "$wt" && send enact push)': 1, 'here="$(cd "$wt" && pwd)"': 0, 'CORPUS_YOGA_ROOT="$wt" run': 1, '"$wt/src/test/dev/run.sh" --settle': 1,
            'in_tree "$wt" labour "$wt/corpus-yoga" test': 0, 'top="$(git rev-parse --show-toplevel)"\nexport CORPUS_YOGA_ROOT="$top"': 0})}
    misread = [f'{language}: {source!r} read as {len(reads(source))} site(s), not {count}'
               for language, (reads, sources) in planted.items() for source, count in sources.items() if len(reads(source)) != count]
    run('structure: the reading of call sites tells each planted one that hands nothing', not misread, '; '.join(misread) or None,
        check='structure.another_tree_is_handed_its_root')

    sites = []
    faces = {shell_face, python_face}
    shells = [*SRC.rglob('*.sh'), *(REPO_ROOT / 'rsc').rglob('*.sh')]
    for reads, paths in ((_python_starts, SRC.rglob('*.py')), (_shell_starts, shells)):
        for path in sorted(paths):
            if path not in faces and 'gen' not in path.relative_to(REPO_ROOT).parts[:2]:
                sites += [f'{path.relative_to(REPO_ROOT)}:{line} {what}' for line, what in reads(path.read_text())]
    run('structure: every run started in another tree goes through src/main/another_tree', not sites,
        None if not sites else f'{len(sites)} call site(s) hand it nothing: ' + '; '.join(sites), check='structure.another_tree_is_handed_its_root')
