"""upstream.py - the dev gate's checks of what arrives from outside: grammars, references and the mcp schema."""
import csv
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from gate import (
    planted_environment,
    REPO_ROOT,
    check,
    did_not_run,
)
from latest import lineages
import send
import tier
import grammar as grammar_module
import extraction
import face
import factoring
import facts


def grammar_reading(project) -> dict | None:
    """What antlr4 generates from the project now, run under the grammar noun's declaration,
    whose send the tool's first use is; None where the send is refused."""
    held = os.environ.get(tier.DECLARATION)
    os.environ[tier.DECLARATION] = send.dispatched('src/main/cli/grammar/grammar.json')
    try:
        return grammar_module.generated(project)
    except send.SendRefused:
        return None
    finally:
        if held is None:
            os.environ.pop(tier.DECLARATION)
        else:
            os.environ[tier.DECLARATION] = held


@check(tier='schema', on=['rsc/rpus/grammar', 'src/main/grammar', 'src/gen/grammar'], says=(
    'grammar.parser_current',
))
def check_grammar(run) -> None:
    """Every parser under src/gen/grammar/<project>/ (machine-local, gitignored) is
    present and, where the tool is present, what antlr4 generates from
    rsc/rpus/grammar/<project>/ now. Absence fails by name - the mcp checks
    need the parser, and corpus-yoga status satisfy generates it. The
    currency half needs the tool (antlr4 from antlr4-tools in the venv, java), whose
    first use fetches the tool jar, a send: CORPUS_YOGA_NO_SEND=1 skips that half and so does
    a machine without the tool - the label is CONSTANT and the result passes on
    presence alone, as mcp.reproducible does, so the report is byte-identical
    everywhere."""
    for project in grammar_module.projects():
        have = grammar_module.held(project)
        ok, detail = bool(have), None
        if not have:
            detail = (f'src/gen/grammar/{project.name} is absent - corpus-yoga grammar generate generates it from '
                      f'rsc/rpus/grammar/{project.name} (corpus-yoga status satisfy does so with the rest)')
        elif grammar_module.tool() and (want := grammar_reading(project)) is not None:
            differing = sorted(n for n in set(have) | set(want) if have.get(n) != want.get(n))
            ok = not differing
            detail = None if ok else (f'src/gen/grammar/{project.name}: {", ".join(differing)} differ from what '
                                      f'antlr4 {grammar_module.TOOL_VERSION} generates - corpus-yoga grammar generate regenerates')
        run(f'grammar: {project.name}: the parser is generated and what its grammar generates', ok, detail,
            check='grammar.parser_current')


@check(tier='schema', on=['rsc/reference'], says=(
    'reference.lineage_changelog',
    'reference.lineage_declared',
    'reference.provenance_declared',
    'reference.verbatim',
))
def check_reference(run) -> None:
    """Every upstream reference artefact under rsc/reference is what its
    project's provenance.csv pins, hermetically: the committed bytes hash to the
    pinned SHA256; every lineage directory is declared and every declared lineage
    held; and every lineage's CHANGELOG.md carries a section per pin its rows name.
    Currency against upstream is not held here - `corpus-yoga reference fetch` records
    what upstream publishes, and `corpus-yoga reference` reads that record."""
    root = REPO_ROOT / 'rsc' / 'reference'
    for project in sorted(p for p in root.iterdir() if p.is_dir()):
        name = project.name
        provenance = project / 'provenance.csv'
        rows = list(csv.DictReader(provenance.open(newline=''))) if provenance.is_file() else []
        run(f'reference: {name}: provenance.csv pins its files', bool(rows),
            None if rows else f'add {provenance.relative_to(REPO_ROOT)} (lineage, file, url, pin, sha256)',
            check='reference.provenance_declared')
        held = sorted(d.name for d in project.iterdir() if d.is_dir())
        declared = sorted({r['lineage'] for r in rows})
        undeclared = [d for d in held if d not in declared]
        unheld = [d for d in declared if d not in held]
        run(f'reference: {name}: every lineage directory is declared and every declared lineage held',
            not undeclared and not unheld,
            None if not undeclared and not unheld else
            '; '.join([f'{project.relative_to(REPO_ROOT)}/{d} has no provenance.csv row' for d in undeclared]
                      + [f'provenance.csv names {d} but {project.relative_to(REPO_ROOT)}/{d} is absent - '
                         'corpus-yoga reference fetch records it under fetch/reference, and a commit copies it in' for d in unheld]),
            check='reference.lineage_declared')
        for row in rows:
            path = project / row['lineage'] / row['file']
            rel = path.relative_to(REPO_ROOT)
            local = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            run(f'reference: {rel} verbatim (bytes hash to the pinned SHA256)', local == row['sha256'],
                None if local == row['sha256'] else
                (f'{rel} is absent - corpus-yoga reference fetch records it under fetch/reference, and a commit copies it in' if local is None else
                 f'{rel} hashes {local}, provenance.csv pins {row["sha256"]} - the committed file is not the pinned upstream file'),
                check='reference.verbatim')
        for lineage in declared:
            changelog = project / lineage / 'CHANGELOG.md'
            text = changelog.read_text() if changelog.is_file() else ''
            missing = sorted({r['pin'] for r in rows if r['lineage'] == lineage and f'## {r["pin"]}' not in text})
            run(f'reference: {name}/{lineage}: changelog carries a section per pin', changelog.is_file() and not missing,
                None if changelog.is_file() and not missing else
                (f'{changelog.relative_to(REPO_ROOT)} is absent' if not changelog.is_file() else
                 f'{changelog.relative_to(REPO_ROOT)} has no section ' + ', '.join(f'`## {pin}`' for pin in missing)),
                check='reference.lineage_changelog')


@check(tier='schema', on=['rsc/reference/mcp', 'rsc/schema/mcp', 'src/main/mcp', 'src/gen/grammar'], says=(
    'mcp.faces_derivable',
    'mcp.factoring_agrees',
    'mcp.factoring_current',
    'mcp.lineages_parse',
))
def check_mcp_factoring(run) -> None:
    """The house MCP factoring is a committed derivation: the latest
    rsc/schema/mcp/<lineage>/mcpMessage version must be byte-identical to what
    corpus-yoga mcp derive generates from the committed schema.ts and the family's
    tables (mcp.factoring_current), and every definition of upstream's schema.json -
    the witness, never a source - must equal its house counterpart flattened and
    normalized, the declared additions set back (mcp.factoring_agrees); every held
    lineage's schema.ts must parse (mcp.lineages_parse)."""
    target = factoring.latest_version(factoring.FAMILY_DIR)
    if not target:
        run('mcp: rsc/schema/mcp/<lineage>/mcpMessage has a version', False,
            'corpus-yoga mcp derive derives v1.json', check='mcp.factoring_current')
        return
    rel = target.relative_to(REPO_ROOT)
    try:
        wanted = factoring.current_text()
    except AssertionError as e:
        run(f'mcp: {target.stem} derivable from the snapshot', False, str(e), check='mcp.factoring_current')
        return
    have = target.read_text()
    run(f'mcp: {target.stem} current with the snapshot', have == wanted,
        None if have == wanted else
        f'{rel} differs from what schema.ts generates - corpus-yoga mcp derive prints the diff and mints the next version; write its changelog section and commit',
        check='mcp.factoring_current')
    _, snap = factoring.snapshot()
    bad = factoring.disagreements(json.loads(have), snap, factoring.additions(), factoring.generated().constants)
    run(f'mcp: {target.stem} flattens to the snapshot', not bad,
        '\n    '.join(bad[:5]) if bad else None, check='mcp.factoring_agrees')
    import jsonschema
    meta = json.loads((REPO_ROOT / 'rsc' / 'reference' / 'JSONSchema' / 'draft-04' / 'schema.json').read_text())
    for which in face.FACES:
        detail = None
        try:
            derived = face.face(json.loads(have), which)
            errors = sorted(jsonschema.Draft4Validator(meta).iter_errors(derived), key=lambda e: list(e.path))
            if errors:
                detail = f'{which} face: #/{"/".join(str(x) for x in errors[0].path)}: {errors[0].message[:160]}'
        except (factoring.Conflict, AssertionError, KeyError) as e:
            detail = f'{which} face: cannot derive from {rel} ({e})'
        run(f'mcp: the {which} face derives from {target.stem} and is valid draft-04', detail is None, detail, check='mcp.faces_derivable')
    for lineage in lineages(factoring.SNAPSHOT_DIR):
        ts = lineage / 'schema.ts'
        rel = ts.relative_to(REPO_ROOT)
        detail = None
        try:
            extraction.parsed(ts.read_text(), str(rel))
        except (extraction.ParseRefused, extraction.ParserAbsent) as refused:
            detail = str(refused)
        run(f'mcp: {rel} parses through the house TypeScript grammar', detail is None, detail, check='mcp.lineages_parse')


def loaded(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@check(tier='schema', says=('mcp.reproducible',), on=['rsc/reference/mcp', 'src/main/mcp'])
def check_mcp_reproducible(run) -> None:
    """The mcp snapshot's schema.json is what upstream's own generator makes of the
    committed schema.ts: src/main/mcp/reproduce.sh runs upstream's generator unchanged, at
    the pinned commit, in a node container and diffs the result against the committed file.
    Its inputs are pinned and no corpus, so it reads the checkout's own cache/mcp/reproduce, not
    the gate's, and sends only for what that lacks. Where a fetch is refused or fails, or no
    docker daemon answers, the comparison did not run: the label is CONSTANT and the result
    passes, so the committed report is byte-identical on a machine that cannot run it, the
    report says so, and nothing is remembered for a later run to replay (issues/1298)."""
    script = REPO_ROOT / 'src' / 'main' / 'mcp' / 'reproduce.sh'
    docker = shutil.which('docker')
    daemon = bool(docker) and subprocess.run([docker, 'info'], capture_output=True).returncode == 0
    ok, detail = True, None
    if daemon:
        # The script runs under the declaration whose sends it makes, and a refused send is a skip.
        env = planted_environment(**{tier.DECLARATION: send.dispatched('src/main/cli/mcp/reproduce.json')})
        env.pop('CORPUS_YOGA_DEV_GATE', None)
        proc = subprocess.run([str(script)], capture_output=True, text=True, cwd=REPO_ROOT, env=env)
        ok = proc.returncode in (0, send.REFUSED_STATUS)
        if proc.returncode == send.REFUSED_STATUS:
            did_not_run('check_mcp_reproducible', next((l for l in reversed(proc.stdout.splitlines()) if l.strip()), 'its fetch was refused'))
        if not ok:
            lines = [l for l in (proc.stdout + proc.stderr).splitlines() if l.strip()]
            detail = '\n    '.join(lines[-12:])
    else:
        did_not_run('check_mcp_reproducible', 'no docker daemon answers')
    run("mcp: schema.json reproduces from schema.ts through upstream's generator", ok, detail,
        check='mcp.reproducible')


@check(tier='schema', says=('mcp.reproduction_fetches_once', 'mcp.reproduction_says_it_did_not_run', 'mcp.reproduction_keeps_the_first_placed', 'mcp.reproduction_keeps_only_whole_packages', 'mcp.reproduction_says_it_could_not_tell', 'mcp.status_says_what_reproduces'), on=['rsc/reference/mcp', 'src/main/mcp', 'src/main/send.sh', 'src/main/enact.sh'])
def check_mcp_reproduction_inputs(run) -> None:
    """The reproduction fetches each pinned input once, into cache/mcp/reproduce, and sends nothing
    once it holds them; where it lacks one and cannot fetch it, it says it did not run and exits 75, as
    a refused send does, and the next run fetches (issues/1298); and a set of packages that lacks one
    this platform needs is named, not kept and fetched again (issues/1442). Where it cannot tell which are
    missing it says so, and compares nothing. Held with a planted git and docker that record what they are
    asked, and a python3 first on the PATH that cannot run, since every python here is the venv's
    (issues/1449), over a cache of the check's own: nothing is sent. The noun's
    status says which node, image and packages the cache holds, and where it holds none says so."""
    import tempfile
    script = REPO_ROOT / 'src' / 'main' / 'mcp' / 'reproduce.sh'
    planted = {'git': """#!/bin/bash
[[ "$1" == -C ]] && { cd "$2"; shift 2; }
case "$1" in
  init) mkdir -p .git ;;
  fetch) echo "git fetch" >> "$ASKED"; [[ -z "${OFFLINE:-}" ]] ;;
  checkout) mkdir -p scripts "schema/$LINEAGE"; echo '{}' > package.json; echo "$LOCK" > package-lock.json; echo v24.2.0 > .nvmrc ;;
esac
""", 'docker': """#!/bin/bash
case "$1" in
  info) exit 0 ;;
  image) [[ "$*" == *RepoDigests* ]] && echo node@sha256:abc; [[ "$*" == *Architecture* ]] && echo linux arm64; exit 0 ;;
  pull) echo "docker pull" >> "$ASKED" ;;
  run)
    for word in "$@"; do [[ "$word" == *:/work ]] && at="${word%:/work}"; done
    if [[ "$*" == *"npm ci"* ]]; then echo "npm ci" >> "$ASKED"; mkdir -p "$at/node_modules/.bin"; for name in ${INSTALLED:-}; do mkdir -p "$at/node_modules/$name"; done; [[ -z "${PLACED:-}" ]] || mkdir -p "$PLACED/node_modules/.bin"; fi
    if [[ "$*" == *generate-schemas* ]]; then
      [[ "$*" == *"--network none"* ]] || echo "a generation with a network" >> "$ASKED"
      cp "$COMMITTED" "$at/schema/$LINEAGE/"
    fi ;;
esac
""", 'python3': "#!/bin/bash\necho 'the python3 of the PATH was run' >&2\nexit 1\n"}
    lineage = max(p.name for p in (REPO_ROOT / 'rsc' / 'reference' / 'mcp').iterdir() if (p / 'schema.json').is_file())
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        (root / 'bin').mkdir()
        for name, text in planted.items():
            (root / 'bin' / name).write_text(text)
            (root / 'bin' / name).chmod(0o755)

        def reproduced(cache: str, offline: str = '', placed: str = '', refused: bool = False, lock: str = '{"locked": 1}', installed: str = '') -> tuple[int, list[str], str]:
            asked = root / 'asked'
            asked.write_text('')
            env = planted_environment(**{tier.DECLARATION: send.dispatched('src/main/cli/mcp/reproduce.json'), 'CORPUS_YOGA_DEV_GATE': str(root / cache),
                                         'ASKED': str(asked), 'LINEAGE': lineage, 'COMMITTED': str(REPO_ROOT / 'rsc' / 'reference' / 'mcp' / lineage / 'schema.json'), 'OFFLINE': offline, 'PLACED': placed, 'PATH': f'{root / "bin"}:{os.environ["PATH"]}'})
            env.pop('CORPUS_YOGA_NO_SEND', None)
            env.update({'LOCK': lock, 'INSTALLED': installed})
            env.update({'CORPUS_YOGA_NO_SEND': '1'} if refused else {})
            done = subprocess.run([str(script)], capture_output=True, text=True, cwd=REPO_ROOT, env=env, timeout=120)
            return done.returncode, asked.read_text().splitlines(), done.stdout + done.stderr
        first, warm = reproduced('held'), reproduced('held')
        cut, after = reproduced('cut', offline='1'), reproduced('cut')
        barred = reproduced('barred', refused=True)
        # a build for each platform is optional, and the one for this platform is what the tool runs by; what only
        # another platform's build needs is rightly absent
        builds = {f'node_modules/tool-{cpu}': {'optional': True, 'os': ['linux'], 'cpu': [cpu], **({'dependencies': {'shim': '1'}} if cpu == 'wasm32' else {})} for cpu in ('arm64', 'x64', 'wasm32')}
        lock = json.dumps({'packages': {'': {'devDependencies': {'tool': '1'}}, 'node_modules/shim': {'optional': True},
                                        'node_modules/tool': {'optionalDependencies': {f'tool-{cpu}': '1' for cpu in ('arm64', 'x64', 'wasm32')}}, **builds}})
        lacking = reproduced('whole', lock=lock, installed='tool')
        kept = list((root / 'whole/cache/mcp/reproduce/packages').glob('*/*'))
        refetched, settled = (reproduced('whole', lock=lock, installed='tool tool-arm64') for _ in range(2))
        for build in (root / 'whole/cache/mcp/reproduce/packages').glob('*/*/node_modules/tool-arm64'):
            build.rmdir()       # as an earlier run may have kept it
        mended = reproduced('whole', lock=lock, installed='tool tool-arm64')
        for held in (root / 'whole/cache/mcp/reproduce/packages').glob('*/*/package-lock.json'):
            held.write_text('no json')
        untold_of = [reproduced('whole', lock=lock, installed='tool tool-arm64'), reproduced('unread', lock='no json')]
        # another run places the same packages, under the node and the lock file they are of, while this one fetches them
        packages = root / 'raced/cache/mcp/reproduce/packages/24.2.0' / hashlib.sha256(b'{"locked": 1}\n').hexdigest()
        raced = reproduced('raced', placed=str(packages))
        beneath = sorted(p.relative_to(root / 'raced').as_posix() for p in (root / 'raced/cache/mcp/reproduce/packages').glob('*/*/*'))
        read = getattr(loaded('mcp_noun', REPO_ROOT / 'src/main/mcp/mcp.py'), 'reproduction', None)
        told, untold = (read(root / 'held/cache/mcp/reproduce'), read(root / 'none')) if read else (None, None)
    fetches = ['git fetch', 'docker pull', 'npm ci']
    once = first[:2] == (0, fetches) and warm[:2] == (0, [])
    run('mcp: the reproduction fetches each pinned input once, and sends nothing once it holds them', once,
        None if once else f'the first run exited {first[0]} asking {first[1]}, the second {warm[0]} asking {warm[1]}', check='mcp.reproduction_fetches_once')
    said = (cut[0] == send.REFUSED_STATUS and 'did not run' in cut[2] and 'could not be fetched' in cut[2] and after[:2] == (0, fetches)
            and barred[:2] == (send.REFUSED_STATUS, []) and 'its fetch was refused' in barred[2])
    run('mcp: a reproduction that cannot fetch an input says it did not run, and whether the fetch failed or was refused, and the next fetches it', said,
        None if said else f'with no network it exited {cut[0]} saying {cut[2].strip().splitlines()[-1:]}, and the run after exited {after[0]} asking {after[1]}; refused it exited {barred[0]} saying {barred[2].strip().splitlines()[-1:]}',
        check='mcp.reproduction_says_it_did_not_run')
    only_whole = (lacking[0] == send.REFUSED_STATUS and 'NOT DONE - not run: tool-arm64 was not installed; the next run fetches again' in lacking[2] and not kept
                  and refetched[:2] == (0, ['npm ci']) and settled[:2] == (0, []) and mended[:2] == (0, ['npm ci']))
    run('mcp: the packages are kept only where none this platform needs is missing, and a set that lacks one is fetched again', only_whole,
        None if only_whole else f'lacking one it exited {lacking[0]} saying {lacking[2].strip().splitlines()[-1:]} and kept {len(kept)} set(s); the runs after asked {refetched[:2]} and '
        f'{settled[:2]}, and over a held set that lacks one {mended[:2]}', check='mcp.reproduction_keeps_only_whole_packages')
    could_not = all(status == 1 and 'NOT DONE - nothing was compared: which packages are missing could not be read' in said for status, _asked, said in untold_of)
    run('mcp: where the reproduction cannot tell which packages are missing, it says so and compares nothing', could_not,
        None if could_not else f'over held packages, then over fetched ones, it exited {[(status, said.strip().splitlines()[-1:]) for status, _asked, said in untold_of]}',
        check='mcp.reproduction_says_it_could_not_tell')
    whole = raced[0] == 0 and beneath == [(packages / 'node_modules').relative_to(root / 'raced').as_posix()]
    run('mcp: where two reproductions fetch one input at once, the first placed stands and nothing is left inside it', whole,
        None if whole else f'it exited {raced[0]}, and packages holds {beneath}', check='mcp.reproduction_keeps_the_first_placed')
    says = (told is not None and untold is not None and told.node.startswith('24.2.0, ') and told.image == 'node:24.2.0, by its digest node@sha256:abc' and 'not fetched' not in told.packages
            and all('not fetched yet' in said for said in (untold.node, untold.image, untold.packages)))
    run("mcp: its status says which node, image and packages the reproduction uses, or that none is fetched yet", says,
        None if says else 'src/main/mcp/mcp.py has no reproduction(held)' if not read else f'held reads {told}; unfetched reads {untold}',
        check='mcp.status_says_what_reproduces')


@check(tier='schema', on=['rsc/reference', 'rsc/schema/mcp', 'src/main/mcp', 'src/main/reference', 'src/main/cli/reference', 'src/main/derivation.schema.json'], says=(
    'mcp.derivation_declared',
    'mcp.newer_schema_is_said',
    'mcp.upstream_as_fetched_is_judged',
    'reference.says_what_follows',
    'reference.status_reads_its_fetch',
))
def check_upstream_chain(run) -> None:
    """The mcp derivation is declared in one file, src/main/mcp/derivation.json - the lineage it
    reads, the parser it needs, the family and cache it writes, its witness and its arbiter
    (issues/1053) - and the family stands at the lineage's address, its latest changelog section
    naming the upstream commit (issues/1055). Upstream reaches a room by `corpus-yoga reference
    fetch`, into fetch/reference; the reference's status reads that record and sends nothing,
    naming each drifted file's pin upstream beside the pin held, a commit or an ETag, each with its
    hash (issues/1299),
    and the mcp status judges upstream's schema.json as fetched against the committed version
    (issues/1054). The fixtures are synthetic: a project and a fetch record under a temporary root."""
    import tempfile
    import jsonschema
    declared_at, schema_at = REPO_ROOT / 'src/main/mcp/derivation.json', REPO_ROOT / 'src/main/derivation.schema.json'
    why = None
    if not declared_at.is_file() or not schema_at.is_file():
        why = f'{"src/main/mcp/derivation.json" if not declared_at.is_file() else "src/main/derivation.schema.json"} is absent'
    else:
        declared = json.loads(declared_at.read_text())
        errors = sorted(jsonschema.Draft4Validator(json.loads(schema_at.read_text())).iter_errors(declared), key=lambda e: list(e.path))
        lineage = declared.get('lineage', '')
        def at(path: str) -> Path:
            return REPO_ROOT / path.replace('<lineage>', lineage)
        family = at(declared.get('writes', [''])[0])
        latest = factoring.latest_version(family) if family.is_dir() else None
        section = ''
        if latest is not None:
            text = (family / 'CHANGELOG.md').read_text()
            section = text.split(f'## {latest.stem}', 1)[-1].split('\n## ', 1)[0] if f'## {latest.stem}' in text else ''
        why = (f'#/{"/".join(str(x) for x in errors[0].path)}: {errors[0].message[:160]}' if errors
               else f'{declared["reads"]} is no file at lineage {lineage}' if not at(declared['reads']).is_file()
               else f'{declared["witness"]} is no file at lineage {lineage}' if not at(declared['witness']).is_file()
               else f'{family.relative_to(REPO_ROOT)} holds no version' if latest is None
               else f'the derivation writes {factoring.FAMILY_DIR.relative_to(REPO_ROOT)}, where the declaration says {family.relative_to(REPO_ROOT)}' if factoring.FAMILY_DIR != family
               else f'the derivation reads {factoring.schema_ts().relative_to(REPO_ROOT)}, where the declaration says {at(declared["reads"]).relative_to(REPO_ROOT)}' if factoring.schema_ts() != at(declared['reads'])
               else f'the changelog section of {latest.stem} does not name the upstream commit {factoring.provenance()["commit"]}' if factoring.provenance()['commit'] not in section
               else None)
    run('mcp: the derivation is declared in src/main/mcp/derivation.json, and reads, writes and is recorded as it declares', why is None, why,
        check='mcp.derivation_declared')

    reference = loaded('reference_noun', REPO_ROOT / 'src/main/reference/reference.py')
    read = getattr(reference, 'drift', None)
    verbs = sorted(d.stem for d in (REPO_ROOT / 'src/main/cli/reference').glob('*.json') if d.stem != 'reference')
    sends = json.loads((REPO_ROOT / 'src/main/cli/reference/reference.json').read_text()).get('sends')
    with tempfile.TemporaryDirectory() as tmp:
        project, fetched = Path(tmp) / 'held' / 'p', Path(tmp) / 'fetch' / 'p'
        project.mkdir(parents=True)
        fetched.mkdir(parents=True)
        header = '"lineage","file","url","pin","sha256"\n'
        held_at, moved_to = '271ecc9accafdd9b83a3c869fa67c22953b2af80', '2bbace557bbf2cb5d03d6f9b48905415cd7607b0'
        (project / 'provenance.csv').write_text(header + f'"2026-01-01","schema.json","u","{held_at}","ef70b61f99b6aa"\n"draft-04","schema","u","etag 7ce4bb1942375cf57495","aaaa"\n')
        unfetched = read(project, fetched) if callable(read) else 'no drift(project, fetched)'
        (fetched / 'fetched.csv').write_text(header + f'"2026-01-01","schema.json","u","{moved_to}","2e3a8972df21bb"\n'
                                             + f'"2026-02-02","schema.json","u","{moved_to}","cccc"\n"draft-04","schema","u","etag 9ab4bb1942375cf57495","bbbb"\n')
        found = read(project, fetched) if callable(read) else None
    same = (callable(read) and unfetched is None and found == {
                '2026-01-01/schema.json': 'drifted - upstream at commit 2bbace55 (sha256 2e3a8972df21), provenance.csv pins commit 271ecc9a (sha256 ef70b61f99b6)',
                '2026-02-02/schema.json': 'missing here',
                'draft-04/schema': 'drifted - upstream at etag 9ab4bb194237 (sha256 bbbb), provenance.csv pins etag 7ce4bb194237 (sha256 aaaa)'}
            and verbs == ['fetch'] and not sends)
    run("reference: its status reads what the last fetch recorded against provenance.csv, and sends nothing; fetch is its one verb", same,
        None if same else 'src/main/reference/reference.py has no drift(project, fetched)' if not callable(read)
        else f'unfetched reads {unfetched!r}; fetched reads {found!r}; the verbs are {verbs}; the status declares sends {sorted(sends or {})}',
        check='reference.status_reads_its_fetch')

    mcp = loaded('mcp_noun', REPO_ROOT / 'src/main/mcp/mcp.py')
    judge = getattr(mcp, 'as_fetched', None)
    target = factoring.latest_version(factoring.FAMILY_DIR)
    judged, absent = None, None
    if callable(judge) and target is not None:
        have, (_path, witness) = json.loads(target.read_text()), factoring.snapshot()
        moved = json.loads(json.dumps(witness))
        holder = next(key for key in ('definitions', '$defs') if key in moved)
        name = sorted(moved[holder])[0]
        moved[holder][name] = {'type': 'string', 'description': 'changed upstream'}
        with tempfile.TemporaryDirectory() as tmp:
            agreeing, differing = Path(tmp) / 'agreeing.json', Path(tmp) / 'differing.json'
            agreeing.write_text(json.dumps(witness))
            differing.write_text(json.dumps(moved))
            try:
                judged = (judge(have, agreeing), judge(have, differing))
            except extraction.ParserAbsent as refused:   # the judgment parses schema.ts; grammar.parser_current names the same absence
                absent = str(refused)
    # each says what upstream did, whether the house schema is still right, and that a PR follows (issues/1408)
    worded = [str(getattr(judged[0], 'reading', '')), str(getattr(judged[1], 'FAIL', ''))] if judged is not None else ['', '']
    held = 'reworded' in worded[0] and 'still right' in worded[0] and 'no longer match' in worded[1] and all('a PR brings' in said for said in worded)
    run("mcp: upstream's schema.json as fetched is judged against the committed version - reworded and ours still right, or changed and ours no longer matching - and says that a PR follows", held,
        None if held else absent if absent else 'src/main/mcp/mcp.py has no as_fetched(have, path)' if not callable(judge) else f'judged {judged!r}'[:300],
        check='mcp.upstream_as_fetched_is_judged')
    newer = getattr(mcp, 'newer_schema', None)
    with tempfile.TemporaryDirectory() as tmp:
        recorded = Path(tmp)
        unfetched = newer(recorded) if newer else None
        (recorded / 'fetched.csv').write_text(f'"lineage","file"\n"{factoring.LINEAGE}","schema.json"\n')
        same_date = newer(recorded) if newer else None
        (recorded / 'fetched.csv').write_text(f'"lineage","file"\n"{factoring.LINEAGE}","schema.json"\n"9999-01-01","schema.json"\n')
        later = newer(recorded) if newer else None
    said = later is not None and unfetched is None and same_date is None and '9999-01-01' in later.reading and 'a PR brings' in later.reading
    run('mcp: a schema upstream has published under a later date is said, with that a PR follows', said,
        None if said else 'src/main/mcp/mcp.py has no newer_schema(recorded)' if not newer else f'unfetched {unfetched!r}, the same date {same_date!r}, a later one {later!r}',
        check='mcp.newer_schema_is_said')

    import contextlib
    import io
    from unittest import mock
    with tempfile.TemporaryDirectory() as tmp:
        root, fetch = Path(tmp) / 'held', Path(tmp) / 'fetch'
        for name, now_upstream, declared in (('behind', 'bb', '{}'), ('level', 'aa', '{}'), ('older', 'bb', '{"held_back": "a reason"}'), ('unread', None, '{}')):
            (root / name).mkdir(parents=True)
            (root / name / 'reference.json').write_text(declared)
            (root / name / 'provenance.csv').write_text(header + '"one","schema","u","etag 1","aa"\n')
            if now_upstream is not None:
                (fetch / name).mkdir(parents=True)
                (fetch / name / 'fetched.csv').write_text(header + f'"one","schema","u","etag 2","{now_upstream}"\n')
        printed = io.StringIO()
        with mock.patch.object(reference, 'ROOT', root), mock.patch.object(reference, 'FETCH', fetch), contextlib.redirect_stdout(printed):
            reference.status()
    said = facts.load(printed.getvalue())
    status = said if isinstance(said, dict) else {}
    lifted = str(status.get('now'))
    whole = (status.get('reference') == 'behind behind upstream; level level with upstream; older older on purpose; unread not fetched yet'
             and 'behind is behind upstream' in lifted and 'a PR brings' in lifted and 'a reason' in str(status.get('older')) and 'older' not in lifted)
    run('reference: its status says which projects are behind upstream, and that a PR follows, and which are older on purpose, and why', whole,
        None if whole else f'it ends on {status.get("reference")!r}, and its now says {lifted[:200]}', check='reference.says_what_follows')
