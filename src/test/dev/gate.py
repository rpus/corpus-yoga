"""
gate.py - the dev gate's shared vocabulary (issues/1023): the repository's layout, the
helpers its checks share, and `check`, the one declaration of a check - its tier, the
names it reports and the paths it reads, beside its function in its subject's module
under src/test/dev/check/. The runner, src/test/dev/run.py, derives its sections, its
replay subjects and its expected names from these declarations.
"""
import csv
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cache_io  # the declared cache/ IO registry (check_cache_io)
import cli  # the CLI table machinery (check_cli_surface)
import slot  # how many programs run at once
import beyond
import tier  # the act's stamp, one reading (issues/912)
from latest import latest_file  # the one reading of the latest
from member import members  # the one reading of membership by placement

# The gate compares rendered BYTES - argparse help against the generated
# parser, run output against committed expectations - and color is context,
# not content: python 3.14 colorizes argparse help by stream and environment,
# so an interactive run's in-process render diverged from the captured
# subprocess's (cli.verb_help_answered, 9/16 red on a checkout, 2026-08-13).
# The whole run pins color off, for itself and every child it spawns.
os.environ['PYTHON_COLORS'] = '0'
os.environ['NO_COLOR'] = '1'
os.environ.pop('FORCE_COLOR', None)
# Same law for width: argparse wraps help to the terminal, and a tty-attached
# run (the pre-commit hook) would render the in-process expectation at the
# terminal's width while the captured subprocess renders at the 80 fallback.
os.environ['COLUMNS'] = '80'

# ── Repo layout ───────────────────────────────────────────────────────────────
REPO_ROOT = tier.REPO
INPUT                    = REPO_ROOT / 'data' / 'input'
CACHE                    = REPO_ROOT / 'cache'
RSC                      = REPO_ROOT / 'rsc'
SRC                      = REPO_ROOT / 'src'
RSC_SCHEMA               = RSC / 'schema'
RSC_METAMODEL            = RSC / 'metamodel'
SRC_TEST_DIAGNOSTICS     = SRC / 'test' / 'dev' / 'diagnostics'
SRC_TEST_REPAIRS         = SRC / 'test' / 'dev' / 'repairs'

# The per-check report is an ARTIFACT beside the act's record (issues/708), IMMUTABLE (issues/370):
# one stamped, colon-free file per run under the verb directory, <stamp>.report, never
# rewritten; a same-second twin gains a numeric suffix instead of overwriting. The record
# itself, <stamp>.log, is the launcher's tee of the whole verb, and the stamp is the
# launcher's where it ran the verb, so the pair share it. The committed surface names
# only the stable directory — a stamp is machine-varying and may not enter it (L2).
_REPORT_STAMP = tier.stamp_of('test run')
REPORT = REPO_ROOT / 'logs' / 'test' / 'run' / f'{_REPORT_STAMP}.report'
_twin = 2
while REPORT.exists():
    REPORT = REPORT.with_name(f'{_REPORT_STAMP}-{_twin}.report')
    _twin += 1
REPORT_REL = str(REPORT.relative_to(REPO_ROOT))
CLI                      = SRC / 'main' / 'cli'
# What a sentence does instead of the marks the printer cannot leave plain: the one remedy
# both the declarations' prose check (pull/797) and the wording check (issues/909) print, so that an
# edit made to pass them keeps the sentence's anchor.
PLAIN_PHRASE_REMEDY = ('a pair is a fact of its own beneath, or the phrase says it without the colon; an em dash is written '
                         "' - '; a hash is YAML's comment, a URL's fragment and a shell's, so an anchor is written as the forge's "
                         'path segment, issues/N or pull/N, and is never dropped')

# ── Pipeline model ────────────────────────────────────────────────────────────

PIPELINE_ROOT = SRC / 'main'   # where each pipeline's directory stands

@dataclass
class Pipeline:
    name:             str
    schemas:          list[str]
    input:            Path
    input_glob:       str
    extra_input_glob: str
    providers:        list[str]
    diagnostic_skip:  dict[str, frozenset[str]]

    @property
    def changelog(self) -> Path:
        # The FIRST schema is the one whose CHANGELOG anchors the format history.
        return RSC_SCHEMA / self.name / self.schemas[0] / 'CHANGELOG.md'

    @property
    def fix_item_cmd(self) -> str:
        # Per-item remedy command; takes the pipeline's TOP-LEVEL data/input/ entry (see _fix_item_cmd).
        return f'corpus-yoga pipeline run {self.name}'


def _load_pipeline(directory: Path) -> Pipeline:
    facts = json.loads((directory / 'pipeline.json').read_text())
    return Pipeline(
        name             = directory.name,
        schemas          = facts['schemas'],
        input            = REPO_ROOT / facts['input'],
        input_glob       = facts.get('input_glob', ''),
        extra_input_glob = facts.get('extra_input_glob', ''),
        providers        = sorted(facts.get('provider', {})),
        diagnostic_skip  = {family: frozenset(skips) for family, skips in facts['diagnostic_skip'].items()},
    )


# Membership is declaration (issues/1047): a pipeline is a directory under src/main holding
# a pipeline.json, named for the noun whose input it reads, and its facts are that file - the
# same listing `corpus-yoga pipeline` serves, so the gate's list and the CLI's cannot drift apart.
PIPELINES: dict[str, Pipeline] = {
    d.name: _load_pipeline(d)
    for d in members(PIPELINE_ROOT) if (d / 'pipeline.json').is_file()
}



def things_of(acts_on: dict) -> dict:
    """What an offer acts on, by the name of each thing or path alone: a group of names each name,
    counted 1, any other group its count, without the place its key ends on (issues/1242)."""
    out: dict = {}
    for group, what in acts_on.items():
        out.update(dict.fromkeys(what, 1) if isinstance(what, list) else {re.sub(r' \([^()]*\)$', '', group): what})
    return out


def acts_by_thing(now) -> dict:
    """A now:'s acts, each over things_of what it acts on."""
    return {modality: {line: {would: things_of(acts_on) for would, acts_on in does.items()} for line, does in acts.items()}
            for modality, acts in now.items()} if isinstance(now, dict) else now


def over(path: str, count: int) -> Any:
    """A path and its count as what an act is built over: the group of it, where src/main/facts.py has groups."""
    import facts
    group = getattr(facts, 'on_path', None)
    return group(path, count) if group else {path: count}


def _leaf(subject: str) -> str:
    """Check-label form of a subject: the leaf (uuid/name) only. Depth-2 subjects are
    '<project-slug> / <uuid>' internally (the slug is needed to reconstruct paths), but
    labels use just the uuid — uniform with the depth-1 pipelines, and the committed
    run.log then carries no machine-derived slugs (they embed the username)."""
    return subject.split(' / ')[-1]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _call(script, *args):
    result = subprocess.run(
        [sys.executable, str(script)] + list(args),
        capture_output=True, text=True
    )
    output = (result.stdout + result.stderr).strip()
    return result.returncode == 0, output


def _call_many(jobs):
    """[(script, arg)] -> [(passed, output)] in JOB ORDER, run concurrently.

    Each diagnostic is a separate interpreter start (~30ms), and the suite makes ~1400 of
    them: that WAS the runtime — 44s wall at 95% of one core, while nine sat idle. The
    children are independent by construction (each reads one schema and writes nothing), so
    the only thing serialising them was the loop.

    Order is restored before anything is reported, so the committed log is unchanged and the
    parallelism is invisible in the artifact. run() is still called from one thread, in
    sequence — a report assembled in completion order would differ run to run, which is
    exactly what the committed log must not do (L2)."""
    return slot.each(lambda j: _call(j[0], str(j[1])), jobs)


def _walk_pointer(doc: object, pointer: str) -> bool:
    node: Any = doc
    for tok in pointer.lstrip('/').split('/'):
        tok = tok.replace('~1', '/').replace('~0', '~')
        try:
            if isinstance(node, dict):
                node = node[tok]
            elif isinstance(node, list):
                node = node[int(tok)]
            else:
                return False
        except (KeyError, IndexError, ValueError):
            return False
    return True


def _diag_detail(output):
    lines = output.splitlines()
    if len(lines) > 1:
        return '\n    '.join(lines[1:])
    return lines[0] if lines else None


def _sorted_versions(schema_dir: Path) -> list[Path]:
    """Return all v*.json in schema_dir sorted by version number ascending."""
    return sorted(
        schema_dir.glob('v*.json'),
        key=lambda f: [int(x) for x in re.findall(r'\d+', f.stem)]
    )




def _check_csv_pointers(csv_path: Path, columns: tuple, base_for: dict, fails: list) -> None:
    """Validate JSON Pointer fragments in a join CSV. base_for maps column name → base dir.
    A cell may name a .json file directly, or a versioned FAMILY DIR — the de-versioned
    grammar — in which case the pointer resolves against the family's LATEST version,
    so a mint that renames or removes a referenced definition fails here (the review
    prompt), and a mint that keeps it costs the join table nothing."""
    with csv_path.open() as fh:
        for i, row in enumerate(csv.DictReader(fh), 2):
            for col in columns:
                ref = row[col].strip()
                if not ref:
                    continue
                file_part, _, pointer = ref.partition('#')
                f = (base_for.get(col, RSC_SCHEMA) / file_part).resolve()
                if not f.exists():
                    fails.append(f'row {i} {col}: file not found: {file_part}')
                    continue
                if f.is_dir():
                    latest = latest_file(f)
                    if not latest:
                        fails.append(f'row {i} {col}: no v*.json or lineage under: {file_part}')
                        continue
                    f = latest
                if pointer and f.suffix == '.json':
                    try:
                        doc = json.loads(f.read_text())
                    except json.JSONDecodeError:
                        fails.append(f'row {i} {col}: invalid JSON: {file_part}')
                        continue
                    if not _walk_pointer(doc, pointer):
                        fails.append(f'row {i} {col}: bad pointer: {ref}')


def gated_configuration() -> bytes | None:
    """The bytes of the gated repository's shared git configuration - the config file of its common
    directory, which every worktree of it reads - or None where no repository stands. Read with the
    gate's own environment, so that under the commit hook it is the repository being committed."""
    found = subprocess.run(['git', '-C', str(REPO_ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'],
                           capture_output=True, text=True)
    path = Path(found.stdout.strip()) / 'config'
    return path.read_bytes() if found.returncode == 0 and path.is_file() else None


CONFIGURATION_AT_START = gated_configuration()   # read as the gate loads, before any check runs (issues/1227)


# ── Checks ────────────────────────────────────────────────────────────────────

# A status a check reads in this process names what a clone is offered, whichever tree the gate runs
# in; what a worktree is refused is checked over planted trees, each in a process of its own.
beyond.refused = lambda declared: []


def planted_environment(**extra: str) -> dict[str, str]:
    """The environment git runs under in a repository a check plants, or in what a check runs
    outside the repository being committed (issues/1150): no GIT_* variable of the invoking
    process - under the commit hook GIT_DIR and GIT_INDEX_FILE name the repository being committed,
    and a planted clone's git inheriting them writes into it - a planted identity, and no global
    or system git config, so no hook path or setting of the room reaches the clone. The gate's
    own git, over the repository it gates, keeps them: under `git commit -a` the index being
    committed is the one GIT_INDEX_FILE names."""
    environment = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    environment.update({'GIT_AUTHOR_NAME': 'gate', 'GIT_AUTHOR_EMAIL': 'gate@localhost', 'GIT_COMMITTER_NAME': 'gate',
                        'GIT_COMMITTER_EMAIL': 'gate@localhost', 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1'})
    environment.update(extra)
    return environment


def planted_clone(scratch: Path) -> Path:
    """A clone's tree at a scratch directory - the launcher, the code and the declarations, with no
    corpus - for what a worktree, which the gate may run in, is neither run nor offered (issues/1439)."""
    import shutil
    clone = scratch.resolve() / 'clone'
    shutil.copytree(SRC, clone / 'src', ignore=shutil.ignore_patterns('__pycache__', 'gen'))
    for name in ('corpus-yoga', 'pyrightconfig.json', '.gitignore'):
        shutil.copy(REPO_ROOT / name, clone / name)
    (clone / 'rsc').symlink_to(REPO_ROOT / 'rsc')
    for words in (('init', '-q', '-b', 'main'), ('commit', '-q', '--allow-empty', '-m', 'planted')):
        subprocess.run(['git', '-C', str(clone), *words], check=True, capture_output=True, env=planted_environment())
    return clone


def _machine_anchor() -> str:
    """The provenance line every machine-facing log opens with (issues/365): the Signature
    triad the commit hook stamps - the machine this checkout is bound to (or 'unbound':
    a worktree carries no binding), the provider and session that ran it where the
    environment declares one (issues/704) - the commit the tree stood at, and clean/dirty
    with the count."""
    from provider import signature
    def _git(*args):
        proc = subprocess.run(['git', '-C', str(REPO_ROOT), *args],
                              capture_output=True, text=True)
        return proc.stdout.strip()
    branch = _git('branch', '--show-current') or '(detached)'
    sha = _git('rev-parse', '--short', 'HEAD') or '(no git)'
    dirty_n = len([l for l in _git('status', '--porcelain').splitlines() if l])
    dirty = 'clean' if dirty_n == 0 else f'dirty ({dirty_n})'
    return f'{signature()} · {branch} @ {sha}, {dirty}'


def _schema_families() -> dict:
    """Every versioned schema family ON DISK ({address under rsc/schema: dir}) — the
    scope for all schema-tier per-family checks, found by walking for a directory that
    holds a v*.json, at any depth. Not derived from the pipelines' schemas lists:
    a family can exist outside any pipeline (markdownConversation is validated
    in-memory at projection time) and must still be checked."""
    return {d.relative_to(RSC_SCHEMA).as_posix(): d
            for d in sorted({v.parent for v in RSC_SCHEMA.rglob('v*.json')})}


def _cache_io_resolves(entry: str, commands: set[str]) -> bool:
    """A cache_io written_by/read_by entry resolves iff it is an `external:*` reader
    (exempt), a CANONICAL `corpus-yoga` invocation — `corpus-yoga <command> [<verb>]`, both
    resolved against the declaration tree — or a path (its first token) that
    exists in the repo. Two rules from the pull/109 review: the verb is checked
    (a cell naming `indexing candidates` read as clean after the verb became
    `list-candidates`), and `./corpus-yoga` is REJECTED, not tolerated — the cell is a
    name (one referent, one name, G14); the runnable `./` form is presentation,
    derived at execution (L5). Tolerating both spellings is how
    the old cells dodged the command branch and resolved as the launcher file's
    path. Tokens after the verb (a pipeline name, a flag) are arguments, not
    resolution targets."""
    if entry.startswith('external:'):
        return True
    words = entry.split()
    if not words:
        return False
    if words[0].lstrip('./') == 'corpus-yoga':
        if words[0] != 'corpus-yoga' or len(words) < 2 or words[1] not in commands:
            return False
        verb = words[2] if len(words) > 2 and not words[2].startswith('-') else None
        return verb is None or verb in cli.subcommands_of(words[1])
    return (REPO_ROOT / words[0].lstrip('./')).exists()


def _deref(node, root, _seen=None):
    """Follow $ref chains ('#/definitions/X') within one schema document."""
    seen = _seen or set()
    while isinstance(node, dict) and '$ref' in node and node['$ref'] not in seen:
        seen.add(node['$ref'])
        target: Any = root
        for tok in node['$ref'].lstrip('#/').split('/'):
            target = target.get(tok) if isinstance(target, dict) else None
        if target is None:
            return node
        node = target
    return node


def _admits_instance_pointer(schema, pointer: str) -> bool:
    """Does the schema's structure admit this INSTANCE pointer ('#/0/account/uuid')?
    An integer token steps into items, a key token into properties or
    additionalProperties; $ref is followed and oneOf/anyOf/allOf branches are
    searched — any branch admitting the remainder admits it."""
    def admits(node, tokens) -> bool:
        node = _deref(node, schema)
        if not tokens:
            return True
        if not isinstance(node, dict):
            return False
        t, rest = tokens[0], tokens[1:]
        if t.isdigit():
            items = node.get('items')
            if isinstance(items, dict) and admits(items, rest):
                return True
            if isinstance(items, list) and int(t) < len(items) and admits(items[int(t)], rest):
                return True
        else:
            props = node.get('properties', {})
            if t in props and admits(props[t], rest):
                return True
            extra = node.get('additionalProperties')
            if isinstance(extra, dict) and admits(extra, rest):
                return True
        return any(admits(b, tokens)
                   for comb in ('oneOf', 'anyOf', 'allOf') for b in node.get(comb, []))
    return admits(schema, pointer.lstrip('#/').split('/'))


def _read_committed_xref(path: Path) -> list[list]:
    """Rows in build_table()'s shape, read back from an already-committed
    rsc/test/xref.csv. Used only when check_xref replayed from the section cache
    (TREE unchanged, so the file is already at its fixpoint) and so never built a
    fresh table for render to write — the committed file IS this artifact's cache,
    so nothing needs duplicating into sections.json to serve render on a replay."""
    if not path.exists():
        return []
    with path.open(newline='') as fh:
        rows = list(csv.reader(fh))
    return rows[1:] if rows else []   # drop header



# ── Declarations ──────────────────────────────────────────────────────────────

DIAGNOSTIC_NAMES = tuple(p.stem for p in sorted(SRC_TEST_DIAGNOSTICS.glob('*.py')))   # each diagnostic reports under its own name
GATE_FILES = frozenset({SRC / 'test' / 'dev' / 'run.py', SRC / 'test' / 'dev' / 'gate.py',
                        SRC / 'test' / 'dev' / 'section.py', SRC / 'test' / 'dev' / 'slot.py',
                        *(SRC / 'test' / 'dev' / 'check').glob('*.py')})   # the gate's own sources, which hold its fixtures


@dataclass(frozen=True)
class Declared:
    """One check as its declaration states it: its function, its tier, the names it reports, the
    paths it reads ('TREE' for every file; None where it never replays), and whether it reads
    what every other check has cited, and so runs after them all."""
    fn: Any
    tier: str
    says: tuple[str, ...]
    on: Any = None
    after_all: bool = False

    @property
    def name(self) -> str:
        return self.fn.__name__


CHECKS: list[Declared] = []


def declared_checks() -> list[Declared]:
    """Every check, in its module's order: each module beneath check/ declares its own as it loads."""
    import importlib
    import pkgutil
    family = importlib.import_module('check')
    for name in sorted(module.name for module in pkgutil.iter_modules(family.__path__)):
        importlib.import_module(f'check.{name}')
    return CHECKS


DID_NOT_RUN: set[str] = set()   # each check whose subject this run could not reach, by name


def declared_files(path: str) -> list[Path]:
    """The files one declared path of a check names: a file itself, every file beneath a directory,
    or each file a glob matches."""
    root = REPO_ROOT / path
    found = [root] if root.is_file() else root.rglob('*') if root.is_dir() else REPO_ROOT.glob(path) if '*' in path else []
    return sorted(f for f in found if f.is_file() and '__pycache__' not in f.parts)


def did_not_run(name: str, why: str) -> None:
    """The check could not run here - a fetch failed, a daemon is absent - and says so in the report. Its
    result is not remembered, so the next run asks again, whatever its declared paths read (issues/1298)."""
    DID_NOT_RUN.add(name)
    print(f'  did not run - {why}')


def write_check_logs(root: Path, chunks: dict[str, str]) -> None:
    """Each check's log under the gate run's directory (issues/1030): `<check>.log`, opening on the
    check's verdict - PASS or FAIL, then how many of its invocations passed of how many - and
    holding its lines as the report holds them."""
    root.mkdir(parents=True, exist_ok=True)
    for name, chunk in chunks.items():
        marks = [line.lstrip()[:1] for line in chunk.splitlines() if line.lstrip()[:1] in ('✓', '✗')]
        passed = marks.count('✓')
        verdict = 'PASS' if passed == len(marks) else 'FAIL'
        (root / f'{name}.log').write_text(f'{name}: {verdict} - {passed}/{len(marks)}\n'
                                           + '\n'.join(line for line in chunk.splitlines() if line.strip() and line.strip() != f'{name}: |') + '\n')


def check(*, tier: str, says: tuple[str, ...], on: Any = None, after_all: bool = False):
    """Declare the function beneath as a check: one declaration, beside the function, that the
    runner's sections, replay subjects and expected names derive from."""
    def declared(fn):
        CHECKS.append(Declared(fn, tier, tuple(says), on, after_all))
        return fn
    return declared
