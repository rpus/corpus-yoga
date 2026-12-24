"""
corpus.py - the corpus's units: what a unit is, where a staged one stands to the held one
of its address, whether the pipelines have found it valid, and its promotion into shared
storage (issues/687). The home rsc/CALCULUS.md's roadmap names for the Mergeable protocol; this is
its first face, promotion, and the four older comparisons it names stand as they are.

THE STAGE - the room's stage is one root, stage/ (src/main/tier.py, issues/702,
issues/1171): stage/data/input is what the captures write, at the address each unit will have under data/input;
stage/data/output, stage/cache and stage/logs are what the last rehearsal's run derived - its
preview and its validation, laid out as the checkout's (issues/1163) - replaced whole by the next
run; and stage/rehearsal.json is the rehearsal record, one
file, what the last rehearsal saw and judged (src/main/rehearsal.py, issues/815). A capture writes the
stage's input and reads nothing (L10). `corpus-yoga pipeline run --stage-rehearsal`
(src/main/cli/pipeline/rehearse.sh) is the checkout's own code run with
CORPUS_YOGA_REHEARSAL=<stamp>, the one name the contract resolves to the stage as its root, so
it judges the staged units alone and writes the stage's derived tiers and the record alone.

UNIT - what a pipeline's declaration selects (src/main/<pipeline>/pipeline.json):
under the declared input of each provider, every match of input_glob or extra_input_glob,
cut to subject_depth, is one unit - a directory with everything under it, or a file with
its declared companion (<stem> standing for the file's stem: claude's workspace <stem>/
beside <stem>.jsonl). Where a store declares a record, a file within each unit recording
what its capture was to fetch, the unit is complete when it holds every member the record
lists, and one without the record reads complete: the bulk export <X> is data-<X>/, its
manifest.json within it, in the stage and the store alike (issues/1204). Promotion copies
the members, the record with them. One selection names the stage's units, the
audit's subjects (src/main/validation_audit.py) and the datum's cache address,
cache/pipeline/run/<the store's input>/<subject> - the unit's input address (issues/1192) - the subject being the name of the datum the steps
read. A file no declaration selects is a unit of its own, measured by its bytes and
validated by nothing.

RELATION - the five relations of src/main/append_only.py, derived once from an order:
ABSENT where nothing is held; IDENTICAL where the measures are equal; EXTENDS where the
held measure precedes the staged one; AHEAD where the staged precedes the held; DIVERGED
where neither does. A kind of unit supplies its measure and the order it is compared in,
the declaration's `measure` naming a row of MEASURE; a new kind adds a row and nothing
else:

    prefix          the bytes of each selected file, each by prefix
    message-uuids   the set of message uuids of <unit>/<unit>.json, by inclusion
    turn-extent     (human turns, total turns) of the unit's markdown, componentwise
    mirror          a mirror of a single-writer source: identical, else the staged
                    replaces the held - every state follows every other
    whole           held whole or not at all: identical, else diverged
    latest          one datum each later unit supersedes by its name's order, whatever
                    either holds: the newest stands; at one address, identical, else diverged

VERDICT - the pipelines are the one validator, and a rehearsal is where they judge the
stage: each datum's verdict is what the validation step wrote under the stage's cache
at the unit's cache address (src/main/validation_verdict.py, issues/701), at the family's latest
version, and the rehearsal record holds it with the digests of every unit the run began
over. Every verb reads the record, so the last rehearsal is the judgement of every unit.
Against it a unit is unseen (absent from the record), changed since (its digests are not
the record's), seen without verdict, or judged; and it is promotable when every family
judged it green - its datum digest one of the staged unit's own files (or, for a
converted datum, the recorded digest of its source one of them), and its schema digest
that of origin/main's version of the family, so that a form only a branch's schema admits
waits for the merge that licenses it. A unit no pipeline
selects, or whose pipeline declares no family for its provider, is promoted on its
relation alone and says so.

PROMOTE - each capturing noun has the verb: what `corpus-yoga browser capture` staged,
`corpus-yoga browser promote` promotes, over the same extent words (--provider <p> |
--all, --id <prefix>); agent, export, forge and indexing likewise. A noun's units are the staged
units under the roots its capture declares it writes (src/main/cli/<noun>/capture.json's
w rows under stage/data/input). Every staged unit gets its verdict; the relation refuses
only where the held copy would lose something (AHEAD, DIVERGED). Promotion is a copy,
never a move: the unit's members are written over the held ones by address, byte-equal
being silence, and the stage is never written by promote - the captures own it, and
`corpus-yoga stage clean` is its one janitor, removing the units the store holds
byte-equal. A promoted unit's verdict stays in the record and the stage's cache, and the plain
run judges the promoted datum again from the same bytes - two hands on cache would
break L6 as effects.writers_disjoint holds it. Each noun's bare status,
bare `corpus-yoga pipeline` and bare `corpus-yoga stage` report the stage.
"""
import argparse
import functools
import hashlib
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable
from append_only import Relation
from markdown_projection import turn_extent
import cache_io
import facts  # the one printer of a status's facts (issues/740)
import provider as registry  # the provider registry, one home of a provider's id shape (issues/994)
import spell
import rehearsal  # the rehearsal record, one home (issues/815)
import schema_walk
import tier  # the tiers, one home (issues/702)

REPO = tier.REPO

STAGED = tier.STAGE_INPUT                 # what the captures write
MEMBERS_CSV = REPO / 'rsc' / 'naming' / 'export_archive_members.csv'   # what a bulk export's deposit holds, per archive category (issues/721)
HELD = tier.DATA / 'input'
PIPELINE_ROOT = REPO / 'src' / 'main'
CLI_ROOT = REPO / 'src' / 'main' / 'cli'
NOUNS = ('browser', 'agent', 'export', 'forge', 'indexing')      # the capturing nouns, each with promote


# -- unit ----------------------------------------------------------------------------------

@dataclass
class Unit:
    address: Path                 # relative to the input root (data/input or stage/data/input)
    members: list[Path]           # the paths that make it: its directory, or its file and companion
    files: list[Path]             # every file under the members
    selected: list[Path]          # the files the glob selected - what the measure reads
    measure: str                  # a row of MEASURE
    pipeline: str | None          # the pipeline whose declaration selected it, or None
    provider: str | None
    subject: tuple[str, ...] = field(default_factory=tuple)   # its cache address under the pipeline's root[/provider]
    missing: list[str] = field(default_factory=list)          # what is absent of it, by name: an empty directory's payload, or what its record lists and it lacks
    kind: str = 'file'            # what its selection's declaration calls it; what no pipeline selects is a file
    selection: str = ''           # the selection as a path under the input root: the store's input with its glob; '' where none selects it
    families: tuple[str, ...] = ()   # the families the declaration names to judge its kind (issues/1018); () where none does
    identity: tuple[str, ...] = ()   # the subject's last parts that name its datum wherever it is held (issues/1311)

    @property
    def path(self) -> Path:
        """Where the pipeline's datum lies, relative to the input root: the unit's own address."""
        return self.address

    @property
    def store(self) -> Path:
        """The input of the store that selected it, relative to the input root: its address
        less its subject, which names it within the store."""
        return Path(*self.address.parts[:len(self.address.parts) - len(self.subject)])

    @property
    def cache(self) -> Path | None:
        """The datum's address under the stage's cache, where the last run wrote its
        validation: what the rehearsal record reduces from."""
        if self.pipeline is None:
            return None
        return tier.STAGE_CACHE / 'pipeline' / 'run' / self.store / Path(*self.subject)


def pipelines() -> dict[str, dict]:
    return {d.name: json.loads((d / 'pipeline.json').read_text())
            for d in sorted(PIPELINE_ROOT.iterdir()) if (d / 'pipeline.json').is_file()}


def resolve(template: str, provider: str | None, store: dict) -> str:
    """A store's input: its own where it declares one, else the declared template with
    <provider> the provider's and <qualifier> the store's."""
    if 'input' in store:
        return store['input']
    if provider is None:
        return template
    return template.replace('<provider>', provider).replace('<qualifier>', store.get('qualifier', ''))


@dataclass(frozen=True)
class Glob:
    """One selection a store declares: what it matches, what a unit it selects is, and the
    families that judge it (issues/1018)."""
    pattern: str                  # the glob under the store's input; a trailing / selects directories
    measure: str                  # a row of MEASURE
    kind: str                     # what the declaration calls a unit it selects
    families: tuple[str, ...]     # the pipeline's families that judge a unit it selects; () where none does


@dataclass(frozen=True)
class Store:
    """One store a pipeline reads, as its declaration states it (issues/751): every reader of a
    row reads these fields, held to them by the dev gate's type check."""
    pipeline: str
    provider: str | None
    input: Path                   # relative to data/input
    globs: tuple[Glob, ...]       # the pipeline's selection first, then its second where it declares one
    companion: str                # what stands beside a selected file, by <stem>; '' where nothing does
    record: str                   # the file within each unit recording what its capture was to fetch; '' where none is kept
    depth: int                    # the path parts a unit's subject is cut to
    identity: int                 # the subject's last parts that name its datum wherever it is held

    @property
    def judged(self) -> bool:
        """Whether a family judges any kind of its unit: a run writes output for such a store alone."""
        return any(g.families for g in self.globs)


def stores(declared: dict[str, dict] | None = None) -> list[Store]:
    """One row per store a pipeline reads - one, or each a provider's capture writes where the
    input carries <provider>, the template's first - then each it deposits what it read into (issues/1350)."""
    out = []
    for name, facts in (declared if declared is not None else pipelines()).items():
        forms = ([(provider, f) for provider, kept in sorted(facts['provider'].items()) for f in kept] if 'provider' in facts
                 else [(None, facts)]) + [(None, f) for f in facts.get('deposit', [])]
        for provider, f in forms:
            out.append(Store(
                pipeline=name, provider=provider,
                input=Path(resolve(facts['input'], provider, f).removeprefix('data/input/')),
                globs=tuple(Glob(g, m, k, tuple(j)) for g, m, k, j in ((f['input_glob'], f['measure'], f['unit'], f['families']),
                                                                      (f['extra_input_glob'], f['extra_measure'], f['extra_unit'], f['extra_families'])) if g),
                companion=f['companion'], record=f['record'], depth=f['subject_depth'], identity=f['identity_depth']))
    return out


def store_input(pipeline: str, provider: str | None = None) -> Path:
    """The declared input of a pipeline's store, the provider's first where it names one, relative to the input tree."""
    return next(s.input for s in stores() if s.pipeline == pipeline and s.provider == provider)


def store_cache(pipeline: str, provider: str | None = None) -> Path:
    """The cache root of a pipeline's store, the provider's first where it names one."""
    return store_cache_of(store_input(pipeline, provider))


def store_cache_of(store: Path) -> Path:
    """A store's cache root: its input, relative to the input tree, re-rooted under cache/pipeline/run
    (issues/1192), every unit's run output beneath it at the unit's own address."""
    return tier.cache_of(tier.DATA / 'input' / store)


def _files_under(root: Path, path: Path) -> list[Path]:
    if path.is_file():
        return [path.relative_to(root)]
    return [f.relative_to(root) for f in sorted(path.rglob('*')) if f.is_file() and f.name != '.DS_Store']


def _deposit_missing(manifest: Path, payload: Path) -> list[str]:
    """A bulk export's completeness, on sight (issues/721): the manifest lists the archives its
    capture was to fetch, rsc/naming/export_archive_members.csv what each one's deposit
    holds, and the payload holds those members or it does not. The members owed and absent,
    by name; empty for a complete export."""
    import csv
    try:
        categories = [f['category'] for f in json.loads(manifest.read_text()).get('data_files', [])]
    except (OSError, ValueError, TypeError, KeyError):
        return ['(the manifest is unreadable)']
    with MEMBERS_CSV.open(newline='') as f:
        deposits = {}
        for row in csv.DictReader(f):
            deposits.setdefault(row['category'], []).append(row['deposit'])
    return [member for c in categories for member in deposits.get(c, [f'({c}: no row in {MEMBERS_CSV.name})'])
            if not (payload / member).exists()]


def select(root: Path, store: Store) -> list[Unit]:
    """The units one store's declaration selects under root."""
    base = root / store.input
    if not base.is_dir():
        return []
    units: dict[Path, Unit] = {}
    for selection in store.globs:
        pattern, measure, kind = selection.pattern, selection.measure, selection.kind
        glob, dirs_only = pattern.rstrip('/'), pattern.endswith('/')
        for item in sorted(base.glob(glob)):
            if item.is_dir() != dirs_only:
                continue
            rel = item.relative_to(base)
            depth = store.depth
            subject = tier.datum_address(rel).parts[:depth]
            unit_path = base.joinpath(*rel.parts[:depth]) if (len(rel.parts) > depth or item.is_dir()) else item
            address = unit_path.relative_to(root)
            unit = units.get(address)
            if unit is None:
                members = [address]
                if store.companion and unit_path.is_file():
                    companion = unit_path.parent / store.companion.replace('<stem>', unit_path.stem).rstrip('/')
                    if companion.exists():
                        members.append(companion.relative_to(root))
                files = [f for m in members for f in _files_under(root, root / m)]
                # a directory the selection names with no file under it has no payload (issues/988):
                # incomplete, the janitor's, never a rehearsal's input - a capture interrupted
                # before it fetched leaves exactly this
                missing = [f'its {kind}'] if dirs_only and not files else []    # what the selection names it: a capture, an export
                if not missing and dirs_only and store.record and (unit_path / store.record).is_file():
                    missing = _deposit_missing(unit_path / store.record, unit_path)   # complete, or the members its record says are owed
                unit = Unit(address, members, files, [], measure, store.pipeline, store.provider, subject, kind=kind,
                            selection=f'{store.input.as_posix()}/{pattern}', missing=missing, families=selection.families,
                            identity=subject[-store.identity:])
                units[address] = unit
            unit.selected.append(item.relative_to(root))
    return list(units.values())


def units(root: Path) -> list[Unit]:
    """Every unit under root: what the declarations select, then every file they do not."""
    out: list[Unit] = []
    covered: set[Path] = set()
    if not root.is_dir():
        return out
    for store in stores():
        for unit in select(root, store):
            out.append(unit)
            covered.update(unit.files)
    roots = captured_roots() if root == STAGED else None
    for rel in _files_under(root, root):
        if rel not in covered and (roots is None or any(rel.is_relative_to(r) for r in roots)):
            out.append(Unit(rel, [rel], [rel], [rel], 'prefix', None, None))
    return sorted(out, key=lambda u: u.address)


# -- relation ------------------------------------------------------------------------------

def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _bytes_of(root: Path, unit: Unit):
    """{file name: bytes} of the selected files present under root."""
    present = {rel.name: (root / rel).read_bytes() for rel in unit.selected if (root / rel).is_file()}
    return present or None


def _uuids_of(root: Path, unit: Unit):
    conv = root / unit.path / f'{unit.path.name}.json'
    if not conv.is_file():
        return None
    try:
        return {m['uuid'] for m in json.loads(conv.read_text()).get('chat_messages', []) if m.get('uuid')}
    except ValueError:
        return None


def _extent_of(root: Path, unit: Unit):
    mds = sorted((root / unit.path).glob('*.md')) if (root / unit.path).is_dir() else []
    return max((turn_extent(m.read_text()) for m in mds), default=None)


def _tree_of(root: Path, unit: Unit):
    path = root / unit.path
    if not path.exists():
        return None
    return {f.relative_to(path).as_posix() if path.is_dir() else f.name: _digest((root / f if not f.is_absolute() else f).read_bytes())
            for f in [root / rel for rel in _files_under(root, path)]}


def _leq_prefix(a, b) -> bool:
    return all(k in b and b[k].startswith(v) for k, v in a.items())


def _leq_subset(a, b) -> bool:
    return a <= b


def _leq_pair(a, b) -> bool:
    return a[0] <= b[0] and a[1] <= b[1]


def _leq_any(a, b) -> bool:
    return True


def _leq_equal(a, b) -> bool:
    return a == b


def _named_tree_of(root: Path, unit: Unit):
    tree = _tree_of(root, unit)
    return None if tree is None else (unit.path.name, tree)


def _leq_name(a, b) -> bool:
    return a == b or a[0] < b[0]


def _words_bytes(staged, held, unit: Unit) -> str:
    names = ', '.join(sorted(staged))
    return facts.phrase('{held} -> {staged} bytes of {names}', held=sum(len(v) for v in (held or {}).values()),
                          staged=sum(len(v) for v in staged.values()), names=names)


def _words_count(noun: str) -> Callable:
    return lambda staged, held, unit: facts.phrase('{held} -> {staged} {noun}', held=len(held or ()), staged=len(staged), noun=noun)


def _words_extent(staged, held, unit: Unit) -> str:
    say = lambda m: facts.phrase('{turns} human turns of {of}', turns=m[0], of=m[1])
    return facts.phrase('{held} -> {staged}', held=say(held) if held else facts.phrase('nothing'), staged=say(staged))


def _words_mirror(staged, held, unit: Unit) -> str:
    removed = len(set(held or {}) - set(staged))
    return facts.phrase('{held} -> {staged} file(s) mirrored, {removed} removed', held=len(held or ()), staged=len(staged), removed=removed)


def _words_whole(staged, held, unit: Unit) -> str:
    return facts.phrase('held whole or not at all')


def _words_latest(staged, held, unit: Unit) -> str:
    return facts.phrase('{held} -> {staged}', held=held[0] if held else facts.phrase('nothing'), staged=staged[0])


def _export_atoms():
    """The bulk export's measure, src/main/export/atoms.py, loaded where it lives (issues/743)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('chat_export_atoms', PIPELINE_ROOT / 'export' / 'atoms.py')
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _atoms_of(root: Path, unit: Unit):
    return _export_atoms().value(root, unit)


def _leq_atoms(a, b) -> bool:
    return _export_atoms().leq(a, b)


def _words_atoms(staged, held, unit: Unit) -> str:
    return _export_atoms().words(staged, held, unit)


def _numbering_of(root: Path, unit: Unit):
    import chat_number   # which imports markdown_projection, a reader of this module's stores
    return chat_number.value(root, unit)


def _words_numbering(staged, held, unit: Unit) -> str:
    if held and staged != held:
        return facts.phrase('{n} number(s), where the store gives {taken} of those numbers or chats otherwise', n=len(staged), taken=len(held))
    return facts.phrase('{n} number(s)', n=len(staged))


# measure name: (value under a root, the order, the words) - a new kind of unit adds a row
MEASURE: dict[str, tuple[Callable, Callable, Callable]] = {
    'prefix':        (_bytes_of,  _leq_prefix, _words_bytes),
    'message-uuids': (_uuids_of,  _leq_subset, _words_count('message(s)')),
    'turn-extent':   (_extent_of, _leq_pair,   _words_extent),
    'mirror':        (_tree_of,   _leq_any,    _words_mirror),
    'whole':         (_tree_of,   _leq_equal,  _words_whole),
    'atoms':         (_atoms_of,  _leq_atoms,  _words_atoms),
    'numbering':     (_numbering_of, _leq_equal, _words_numbering),
    'latest':        (_named_tree_of, _leq_name, _words_latest),
}
ACROSS_THE_KIND = {'atoms', 'latest'}   # measures whose units are compared with every other of their kind, not with the same-named alone
SUPERSEDING = {'latest'}   # measures under which the newest unit of the kind supersedes every other, whatever either holds


def derive(staged, held, leq: Callable) -> Relation:
    """The one derivation of the five relations from an order."""
    if held is None:
        return Relation.ABSENT
    if staged == held:
        return Relation.IDENTICAL
    if leq(held, staged):
        return Relation.EXTENDS
    if leq(staged, held):
        return Relation.AHEAD
    return Relation.DIVERGED


def relation(unit: Unit) -> tuple[Relation, str]:
    """Where the staged unit stands to the held one, and the measure's own words."""
    value, leq, words = MEASURE[unit.measure]
    staged = value(STAGED, unit)
    if staged is None:
        return Relation.DIVERGED, f'the staged unit holds nothing its measure ({unit.measure}) reads'
    held = value(HELD, unit)
    return derive(staged, held, leq), words(staged, held, unit)


# -- verdict -------------------------------------------------------------------------------

SCHEMA_ROOT = 'rsc/schema'   # <pipeline>/<family as the pipeline declares it>/<version>.json


def family_dir(pipeline: str, family: str) -> str:
    return f'{SCHEMA_ROOT}/{pipeline}/{family}'


@functools.cache
def _main_addresses() -> dict[str, str]:
    """Each family directory of this checkout that origin/main holds at another address, by
    git's rename detection between origin/main and HEAD: {here: there}."""
    out = subprocess.run(['git', '-C', str(REPO), 'diff', '-M', '--name-status', '--diff-filter=R', 'origin/main', 'HEAD', '--', SCHEMA_ROOT],
                         capture_output=True, text=True).stdout
    moved: dict[str, str] = {}
    for line in out.splitlines():
        parts = line.split('\t')
        if len(parts) == 3:
            moved.setdefault(parts[2].rsplit('/', 1)[0], parts[1].rsplit('/', 1)[0])
    return moved


def _main_schema_digest(pipeline: str, family: str) -> tuple[str | None, str | None]:
    """The restriction digest of origin/main's latest version file of a family, found where
    origin/main holds it, and the version's name; None and None where origin/main holds no
    version of the family at all."""
    here = family_dir(pipeline, family)
    fam_dir = _main_addresses().get(here, here)
    ls = subprocess.run(['git', '-C', str(REPO), 'ls-tree', '--name-only', 'origin/main', fam_dir + '/'],
                        capture_output=True, text=True).stdout.split()
    versions = sorted((v for v in ls if v.rsplit('/', 1)[-1].startswith('v') and v.endswith('.json')),
                      key=lambda v: int(''.join(c for c in v.rsplit('/', 1)[-1] if c.isdigit()) or 0))
    if not versions:
        return None, None
    blob = subprocess.run(['git', '-C', str(REPO), 'show', f'origin/main:{versions[-1]}'], capture_output=True).stdout
    return schema_walk.restriction_digest(blob), versions[-1].rsplit('/', 1)[-1][:-5]


def _judged_digest(pipeline: str, family: str, version: str, schema_sha256: str) -> str | None:
    """The restriction digest of the version file a verdict was taken against, where this
    checkout holds those bytes; None where it holds other bytes at that address, or none."""
    path = REPO / family_dir(pipeline, family) / f'{version}.json'
    if not path.is_file():
        return None
    data = path.read_bytes()
    return schema_walk.restriction_digest(data) if _digest(data) == schema_sha256 else None


def own_digests(unit: Unit) -> set[str]:
    """What a verdict on this staged unit can name as its datum: each file's digest, and
    the digest of the unit's tree as run.sh records a converted directory's source."""
    own = {_digest((STAGED / rel).read_bytes()) for rel in unit.files}
    root = STAGED / unit.path
    if root.is_dir():
        lines = ''.join(f'{rel.relative_to(unit.path).as_posix()} {_digest((STAGED / rel).read_bytes())}\n'
                        for rel in unit.files if rel.is_relative_to(unit.path))
        own.add(_digest(lines.encode()))
    return own


class Judgement(Enum):
    VALID = 'valid'          # every family judged it, green, at origin/main's versions
    INVALID = 'invalid'      # a family gave its verdict against it
    UNLICENSED = 'unlicensed'   # judged valid at a version origin/main does not hold: valid here, unlicensed there, the mint's merge licensing the promotion (issues/867)
    UNSEEN = 'unseen'        # staged since the rehearsal began: absent from its record
    CHANGED = 'changed'      # seen by the rehearsal with other digests than it has now
    UNJUDGED = 'unjudged'    # no verdict stands on these bytes: the state before one, a rehearsal its next step
    SUPERSEDED = 'superseded'   # judged at a version origin/main has since replaced: a rehearsal re-judges it (issues/830)
    NONE = 'none'            # no family judges it: promoted on its relation alone


REASON_WIDTH = 120   # a validator's first line may dump the instance; the record keeps the whole output


def reason(first_line: str) -> str:
    """The validator's message as a status may say it: its 'Validation error' prefix dropped,
    no colon-space pair, and cut where it runs long - the record holds the whole output."""
    text = facts.plain_words(first_line.removeprefix('Validation error: '))
    return text if len(text) <= REASON_WIDTH else text[:REASON_WIDTH - 3] + '...'


@dataclass(frozen=True)
class Refusal:
    """A family's verdict against a unit: the pipeline, the family and version, the reason,
    and where the record holds them (issues/952) the fault's instance path, the rule it
    fails, the schema node and what the datum held there that the rule refused (issues/1141). Its address is the version file's path under
    rsc/schema, the one home the first three have."""
    pipeline: str
    family: str
    version: str
    reason: str
    where: str | None = None
    rule: str | None = None
    node: str | None = None
    holds: str | None = None

    def words(self) -> str:
        """The fault in one line: where it is, the rule it fails where it names one - a union's
        verdict names none (issues/894) - and what the datum held there wherever it is recorded
        (issues/1156); or the reason alone."""
        if not self.where:
            return self.reason
        said = f'{self.where} fails {self.rule}' if self.rule else self.where
        return f'{said}, holding {self.holds}' if self.holds else said

    def facts(self) -> str | dict[str, str]:
        """What the stage says of the refusal beneath the version file: the reason alone, or
        the fault's path, rule, what the datum held there and schema node where the record
        holds them."""
        if self.where is None:
            return self.reason
        return {'path': self.where, 'rule': self.rule or '', 'holds': self.holds or '', 'schema': self.node or ''}

    @property
    def at(self) -> str:
        return f'{self.family} {self.version}'

    @property
    def path(self) -> str:
        return f'{self.pipeline}/{self.family}/{self.version}.json'


def version_number(version: str) -> int:
    """The number of a version's name, vN; 0 where the name holds none."""
    return int(''.join(c for c in version if c.isdigit()) or 0)


def judges_of(unit: Unit) -> list[str]:
    """The families that judge the unit: the ones its pipeline's declaration names for its
    kind (issues/1018) - the same the validate step validates against and the rehearsal
    keys its verdicts by. Its measure says how it stands to the held unit, not who judges
    it: gemini's ordering file, a mirror, is judged by none, and promotes on its relation
    alone."""
    return list(unit.families)


def family_of(unit: Unit, leaf: str) -> str:
    """The family, as the pipeline declares it, whose validation wrote under the leaf
    directory of the unit's cache; the leaf itself where none is declared."""
    return next((s for s in judges_of(unit) if s.rsplit('/', 1)[-1] == leaf.split('/')[0]), leaf)


def verdict(unit: Unit, record: dict | str | None = None, own: set[str] | None = None,
            main_digest: Callable[[str, str], tuple[str | None, str | None]] | None = None,
            judged_digest: Callable[[str, str, str, str], str | None] | None = None
            ) -> tuple[Judgement, str, Refusal | None, tuple[Refusal, ...]]:
    """What the pipelines have found of the staged unit at origin/main's versions, read
    from the rehearsal record (src/main/rehearsal.py): the judgement, its words, and, where
    a family refused the unit, the refusal as data - the family, the version and the
    reason - from which the words derive; and every family whose version origin/main does not
    hold, where the unit is valid at each (issues/1277). The record, the unit's own digests and
    origin/main's schema digests are read where not given. A verdict is origin/main's where
    the version it was taken at and origin/main's latest admit alike - their restrictions
    equal, wherever origin/main holds the family - so a version reworded or moved in place
    keeps its verdicts."""
    if unit.pipeline is None:
        return Judgement.NONE, facts.phrase('no pipeline selects it - promoted on its relation alone'), None, ()
    judges = judges_of(unit)
    if not judges:
        return Judgement.NONE, facts.phrase("no family of {pipeline} validates the kind {kind} - promoted on its relation alone",
                                              pipeline=unit.pipeline, kind=unit.kind), None, ()
    record = rehearsal.read() if record is None else record
    if record is None:
        return Judgement.UNJUDGED, facts.phrase('no rehearsal'), None, ()
    if isinstance(record, str):
        return Judgement.UNJUDGED, record, None, ()
    stamp = record['stamp']
    seen = record['units'].get(unit.address.as_posix())
    if seen is None:
        return Judgement.UNSEEN, facts.phrase('unseen by rehearsal {stamp}', stamp=stamp), None, ()
    own = own_digests(unit) if own is None else own
    if set(seen['digests']) != own:
        return Judgement.CHANGED, facts.phrase('changed since rehearsal {stamp}', stamp=stamp), None, ()
    if not seen['verdicts']:
        return Judgement.UNJUDGED, facts.phrase('seen by rehearsal {stamp}, no verdict written',
                                                  stamp=stamp), None, ()
    converted = seen.get('source') in own
    main_digest = _main_schema_digest if main_digest is None else main_digest
    judged_digest = _judged_digest if judged_digest is None else judged_digest
    words = []
    unlicensed: list[Refusal] = []   # said only once every family is read: a later family's refusal decides first
    for family, one in sorted(seen['verdicts'].items()):
        version = one['version']
        licence = None
        if one['datum_sha256'] not in own and not converted:
            return Judgement.CHANGED, facts.phrase('the verdict at {family} is on other bytes than this staged unit',
                                                     family=family), None, ()
        digest, main_version = main_digest(unit.pipeline, family)
        judged = judged_digest(unit.pipeline, family, version, one['schema_sha256'])
        if judged is None:
            return Judgement.UNJUDGED, facts.phrase(
                'the verdict at {family} {version} is on a schema this checkout no longer holds - rehearse again',
                family=family, version=version), None, ()
        if digest is None or judged != digest:
            if main_version == version:
                return Judgement.UNJUDGED, facts.phrase(
                    'the verdict at {family} {version} is against a schema origin/main does not hold',
                    family=family, version=version), None, ()
            if digest is None and main_version is None:
                # a family this checkout declares and origin/main does not hold at all (issues/965): the
                # mint's merge licenses the promotion, as it does a version main does not hold
                licence = facts.phrase(
                    "a family of this checkout, which origin/main does not hold - the mint's merge licenses the promotion")
            elif digest is None or version_number(version) < version_number(main_version or ''):
                return Judgement.SUPERSEDED, facts.phrase(
                    'judged at {family} {version}; origin/main holds {main_version}',
                    family=family, version=version, main_version=main_version), None, ()
            else:
                licence = facts.phrase(
                    "a version of this checkout, which origin/main does not hold ({main_version} there) - the mint's merge licenses the promotion",
                    main_version=main_version)
        # the recorded verdict decides before the licence: a refusal at a version origin/main does
        # not hold is a refusal, never an unlicensed pass (issues/1233)
        if one['verdict'] != 'valid':
            refusal = Refusal(unit.pipeline, family, version, reason(one['reason']), one.get('path'), one.get('rule'), one.get('schema_path'),
                              one.get('holds'))
            return Judgement.INVALID, facts.phrase('invalid at {at} - {reason} - a version is owed, or the datum is ruled out (rsc/schema/WORKFLOW.md)',
                                                     at=refusal.at, reason=refusal.reason), refusal, ()
        if licence is not None:
            unlicensed.append(Refusal(unit.pipeline, family, version, licence))
        words.append(f'{family} {version}')
    if unlicensed:
        return Judgement.UNLICENSED, '; '.join(facts.phrase('valid at {at} - {reason}', at=each.at, reason=each.reason) for each in unlicensed), None, tuple(unlicensed)
    return Judgement.VALID, facts.phrase('validates at {families} (origin/main; rehearsal {stamp})', families=', '.join(words), stamp=stamp), None, ()


# -- promote -------------------------------------------------------------------------------

def roots_of(noun: str) -> list[Path]:
    """The stage roots a noun's capture declares it writes, relative to stage/data/input."""
    decl = json.loads((CLI_ROOT / noun / 'capture.json').read_text())
    return [Path(w.removeprefix('stage/data/input/')) for w in decl.get('w', []) if w.startswith('stage/data/input/')]


def noun_of(unit: Unit) -> str | None:
    """The capturing noun whose promote verb reaches the unit, or None."""
    for noun in NOUNS:
        if any(unit.address.is_relative_to(root) for root in roots_of(noun)):
            return noun
    return None


def recapture_of(unit: Unit) -> str | None:
    """The capture that fetches an empty capture unit again (issues/988): the capturing noun's
    capture by id, for the provider and the id the directory is named by, where the noun's
    capture takes an id; None for a unit that is whole or that no capture by id reaches."""
    noun = noun_of(unit)
    if noun is None or not (unit.members and not unit.files) or unit.provider is None or not spell.takes(noun, 'capture', 'id'):
        return None
    if not re.fullmatch(registry.conversation_id_shape(unit.provider), unit.address.name):
        return None                       # named otherwise - by a typed prefix - no capture fills it (issues/994)
    return spell.line(noun, 'capture', provider=unit.provider, id=unit.address.name)


REMEDY = {
    Relation.AHEAD:    facts.phrase('the held unit holds more - a recapture replaces the staged copy'),
    Relation.DIVERGED: facts.phrase('each holds what the other lacks - the reader reconciles the two'),
}
REMEDY_OF_MEASURE = {
    ('numbering', Relation.DIVERGED): facts.phrase('the store gives its numbers or its chats otherwise - {deposit} numbers its chats again', deposit=spell.line('export', 'deposit')),
}


def remedy(unit: Unit, rel: Relation) -> str:
    """What a refusing relation says: its measure's own words where it has any."""
    return REMEDY_OF_MEASURE.get((unit.measure, rel), REMEDY.get(rel, ''))


@dataclass(frozen=True)
class Judged:
    """A staged unit as the survey reads it: where it stands to the held one, and its verdict."""
    unit: Unit
    relation: Relation
    detail: str                   # the measure's words for the relation
    judgement: Judgement
    words: str                    # the judgement's words
    refusal: Refusal | None = None   # a family's verdict against it, as data, where one refused it
    unlicensed: tuple[Refusal, ...] = ()   # each family it is valid at a version origin/main does not hold

    @property
    def state(self) -> str:
        """The one of STATES the unit is in."""
        return state(self.unit, self.relation, self.judgement)

    @property
    def promotable(self) -> bool:
        return promotable(self.relation, self.judgement) and not self.unit.missing


def survey(selected: list[Unit] | None = None) -> list[Judged]:
    """Each unit given, or everything staged, with its relation and its verdict. Every unit
    gets its verdict: an identical capture in a form the family refuses is invalid like any
    other, and a unit whose relation refuses it is still judged, so that the rehearsal's
    counts are of every unit."""
    rows = []
    for unit in (units(STAGED) if selected is None else selected):
        rel, detail = relation(unit)
        if unit.missing:
            if unit.members and not unit.files:          # a directory the selection names with nothing under it (issues/988)
                again = recapture_of(unit)
                rows.append(Judged(unit, rel, facts.phrase('nothing staged under it'), Judgement.UNJUDGED,
                                   facts.phrase('empty, missing {missing}; {capture} fetches it again, {janitor} removes it',
                                                missing=', '.join(unit.missing), capture=again, janitor=spell.line('stage', 'clean'))
                                   if again else
                                   facts.phrase('empty, missing {missing}; {janitor} removes it',
                                                missing=', '.join(unit.missing), janitor=spell.line('stage', 'clean'))))
                continue
            rows.append(Judged(unit, rel, facts.phrase('no {missing} staged', missing=', '.join(unit.missing)), Judgement.UNJUDGED,
                               facts.phrase(INCOMPLETE, n=len(unit.missing))))
            continue
        ok, words, refusal, unlicensed = verdict(unit)
        rows.append(Judged(unit, rel, detail, ok, words, refusal, unlicensed))
    return rows


REFUSING = (Relation.AHEAD, Relation.DIVERGED)   # the relations under which the held copy would lose something
INCOMPLETE = '{n} member(s) the record lists are not in the payload'


def incomplete() -> list[Unit]:
    """The staged units with nothing under them, or lacking what their record lists - never a
    rehearsal's input, always the janitor's (issues/721)."""
    return [u for u in units(STAGED) if u.missing] if STAGED.is_dir() else []


def whole() -> list[Unit]:
    """The staged units a rehearsal judges: every unit that is not incomplete (issues/996)."""
    return [u for u in units(STAGED) if not u.missing] if STAGED.is_dir() else []


@dataclass(frozen=True)
class PassedOver:
    """What a rehearsal passes over (issues/996): each incomplete unit, by its address, with what it misses."""
    units: dict[str, str]

    def facts(self) -> dict:
        return {'passed over': self.units}


def pass_over() -> int:
    """The stage's word before a rehearsal (issues/996): each incomplete unit said as passed over,
    with what it misses - the janitor's, never a pipeline's input - and the rehearsal goes on
    over the whole units. Always 0: an incomplete unit holds nothing of the rest."""
    bad = incomplete()
    if bad:
        facts.say(PassedOver({u.address.as_posix(): facts.phrase('missing {missing}', missing=', '.join(u.missing)) for u in bad}))
    return 0


STATES: tuple[str, ...] = ('promotable', 're-rendered', 'held already', 'invalid', 'unlicensed', 'would lose', 'incomplete', 'unjudged')
PROMOTED = ('promotable', 're-rendered', 'held already')   # the states the promote copies, or finds held, byte-equal
JUDGED = {Judgement.VALID: 'valid', Judgement.INVALID: 'invalid', Judgement.UNLICENSED: 'unlicensed'}   # a verdict the rehearsal gave
NOT_JUDGED = {Judgement.CHANGED: 'changed since', Judgement.UNSEEN: 'unseen',          # none stands: why, or no family at all,
              Judgement.SUPERSEDED: 'superseded', Judgement.UNJUDGED: 'seen without verdict',   # which promotes on the relation alone
              Judgement.NONE: 'no family'}


def state(unit: Unit, rel: Relation, judgement: Judgement) -> str:
    """The one of STATES a staged unit is in (issues/867): invalid where a family gave its verdict
    against it; would lose where its relation would cost the held copy something, which the
    promote, asked, refuses; unlicensed where it is valid at a version origin/main does not
    hold; unjudged before any verdict; re-rendered where its measure finds it identical to the held
    unit and its bytes differ (issues/1138) - the conversation has not moved, and the promote would
    replace the bytes that record it. A status asks for no act, so no state is refused."""
    if unit.missing:
        return 'incomplete'
    if judgement is Judgement.INVALID:
        return 'invalid'
    if rel in REFUSING:
        return 'would lose'
    if judgement is Judgement.UNLICENSED:
        return 'unlicensed'
    if judgement in (Judgement.UNSEEN, Judgement.CHANGED, Judgement.SUPERSEDED, Judgement.UNJUDGED):
        return 'unjudged'
    if redundant(unit):
        return 'held already'
    return 're-rendered' if rel is Relation.IDENTICAL else 'promotable'


def tally(rows: list[Judged]) -> dict[str, int]:
    counts: dict[str, int] = {s: 0 for s in STATES}
    for row in rows:
        counts[row.state] += 1
    return counts


def counted(counts: dict[str, int]) -> str:
    """The counts in words, every state named, so that a total's parts are the states the
    units are in."""
    return ', '.join(f'{counts[s]} {s}' for s in STATES)


def promotable(rel: Relation, ok: Judgement) -> bool:
    return rel not in REFUSING and ok in (Judgement.VALID, Judgement.NONE)


def held_unit(path: Path) -> Unit | None:
    """The held unit a file under data/input belongs to, by the declaration that selects it; None
    for a file elsewhere, or one no store selects."""
    held = HELD.resolve()
    try:
        rel = Path(path).resolve().relative_to(held)
    except ValueError:
        return None
    for store in stores():
        if not rel.is_relative_to(store.input):
            continue                      # only the store whose input holds the file is read
        for unit in select(held, store):
            if rel == unit.address or rel in unit.files:
                return unit
    return None


def superseded(held: Unit) -> str | None:
    """Where a held copy is superseded by a staged copy that passes (issues/1233), the staged
    copy's verdict in words; else None. A held item is valid when its held copy passes, or when
    the promote would replace that copy - the staged copy at its address, whole, in a relation
    that loses nothing of it - with one the rehearsal judged valid at this checkout's versions:
    valid at origin/main's, or unlicensed, valid at a version only this checkout holds, which the
    merge being gated licenses. The held copy's own verdict is not this one, and stands."""
    for store in stores():
        if (store.pipeline, store.provider) != (held.pipeline, held.provider) or not held.selection.startswith(f'{store.input.as_posix()}/'):
            continue                      # only the store that selected the held copy is read
        for staged in select(STAGED, store):
            if staged.address != held.address:
                continue
            rel = relation(staged)[0]
            if rel in REFUSING:
                return None
            judgement, words, _, _ = verdict(staged)
            return words if supersedes(staged, rel, judgement) else None
    return None


def supersedes(staged: Unit, rel: Relation, judgement: Judgement) -> bool:
    """Whether the staged copy supersedes the held copy at its address with one that passes
    (issues/1233): whole, in a relation that loses nothing of a held copy, and judged valid at this
    checkout's versions - at origin/main's, or unlicensed, at a version only this checkout holds."""
    return (not staged.missing and rel not in REFUSING and rel is not Relation.ABSENT
            and judgement in (Judgement.VALID, Judgement.UNLICENSED))


def superseded_held(rows: list[Judged]) -> dict[str, object]:
    """The held copies that fail their family's latest version and that a passing staged copy
    supersedes (issues/1233), by selection, by the version each fails, with how many - each held
    copy's own verdict, read from its record."""
    from validation_matrix import rows_from_records
    counts: dict[tuple[str, ...], int] = {}
    for row in rows:
        if row.unit.pipeline is None or not supersedes(row.unit, row.relation, row.judgement):
            continue
        datum = store_cache_of(row.unit.store) / Path(*row.unit.subject)
        for (family, _item, version), (symbol, _bytes) in sorted(rows_from_records(datum, REPO / SCHEMA_ROOT / row.unit.pipeline).items()):
            if symbol == '✗':
                path = (kind_of(row.unit, INPUT_HELD), facts.phrase('fails {family} {version}, superseded by its staged copy', family=family, version=version))
                counts[path] = counts.get(path, 0) + 1
    out: dict[str, object] = {}
    for path, n in sorted(counts.items()):
        nest(out, path, n)
    return out


def extent(noun: str, provider: str | None, everything: bool, unit_id: str | None) -> list[Unit]:
    """The staged units a noun's promote names: every unit under the noun's roots, or one
    provider's, or the units of that provider whose address carries the one id a prefix names - a
    chat's record and each file captured with it (issues/1300) - never a prefix without its
    provider, whose shape does not say whose unit it is."""
    if unit_id is not None and provider is None:
        facts.refuse(facts.act(noun, 'promote'), '--id names a unit within a provider - say which with --provider')
    roots = roots_of(noun)
    if provider is not None:
        mine = [r for r in roots if r.parts[0] == provider]
        if not mine:
            facts.refuse(facts.act(noun, 'promote'), f'{noun} captures nothing of {provider!r} - it captures: '
                     + ', '.join(sorted({r.parts[0] for r in roots})))
        roots = mine
    elif not everything and any(r.parts[0] in ('claude', 'gemini') for r in roots) and len({r.parts[0] for r in roots}) > 1:
        facts.refuse(facts.act(noun, 'promote'), f'corpus-yoga {noun} promote names its extent: --all, --provider <p>, or --provider <p> --id <prefix>')
    chosen = [u for u in units(STAGED) if any(u.address.is_relative_to(r) for r in roots)]
    if unit_id is None:
        return chosen
    hits = [u for u in chosen if any(part.startswith(unit_id) for part in u.address.parts[1:])]
    ids = sorted({part for u in hits for part in u.address.parts[1:] if part.startswith(unit_id)})
    if len(ids) != 1:
        names = ', '.join(ids) or 'nothing'
        facts.refuse(facts.act(noun, 'promote'), f'--id {unit_id!r} names {len(ids)} id(s) among the staged units of {provider}: {names} - '
                 f'--id names one; corpus-yoga {noun} lists them')
    return hits


def _tree_files(path: Path) -> dict[str, Path]:
    if path.is_file():
        return {'': path}
    if not path.is_dir():
        return {}
    return {f.relative_to(path).as_posix(): f for f in sorted(path.rglob('*')) if f.is_file() and f.name != '.DS_Store'}


MIRRORS = ('mirror',)   # the measures under which the staged replaces the held whole, every state following every other


def datum_files(unit: Unit) -> set[str] | None:
    """The files the unit's measure reads, relative to its path; None where the measure
    reads every file of the unit, so that none is surplus."""
    if unit.measure == 'message-uuids':
        return {f'{unit.path.name}.json'}
    return None


def redundant(unit: Unit) -> bool:
    """Whether the held unit holds every file of the staged one byte-identical - a unit
    already promoted, which only the stage's janitor removes. The held copy is read by the
    staged member's files alone (issues/832): a file beside them is the store's, not the
    stage's; under a mirror measure the two must match whole."""
    if not unit.members or unit.missing:
        return False
    for rel in unit.members:
        staged, held = _tree_files(STAGED / rel), _tree_files(HELD / rel)
        if not held or not staged.keys() <= held.keys():   # an empty staged member and an absent held one are not the same thing
            return False
        if unit.measure in MIRRORS and staged.keys() != held.keys():
            return False
        if any(staged[k].read_bytes() != held[k].read_bytes() for k in staged):
            return False
    return True


def _copy(unit: Unit) -> int:
    """Write the unit over the held one by address, member by member: a file whose bytes
    the store holds is left alone, a differing or missing file is written, and under a
    mirror measure a held file the member no longer has is removed - the member replaced
    whole, every state following every other. Under any other measure a held file outside
    the member is left: it is the store's to name and its janitor's to remove (issues/832). The
    stage is not written. Returns the files written or removed."""
    changed = 0
    for rel in unit.members:
        staged, held = _tree_files(STAGED / rel), _tree_files(HELD / rel)
        for key, src in staged.items():
            dst = (HELD / rel) if key == '' else (HELD / rel / key)
            if key in held and held[key].read_bytes() == src.read_bytes():
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.is_dir():
                shutil.rmtree(dst)
            shutil.copy2(src, dst)
            changed += 1
        if unit.measure in MIRRORS:
            for key, old in held.items():
                if key not in staged:
                    old.unlink()
                    changed += 1
    return changed


def surplus(root: Path) -> list[tuple[Unit, Path]]:
    """Every file inside a held unit that its measure does not read (issues/833): the unit, and
    the file's path relative to root. A room's own sync can put one there - iCloud's
    conflict copy beside a capture is the first case - and no capture wrote it."""
    out: list[tuple[Unit, Path]] = []
    for unit in units(root):
        reads = datum_files(unit)
        if reads is None or not (root / unit.path).is_dir():
            continue
        for rel in _files_under(root, root / unit.path):
            if rel.relative_to(unit.path).as_posix() not in reads:
                out.append((unit, rel))
    return out


PASSES = 3   # the Finder writes into a directory being emptied; a second pass is the whole remedy


def dispose(path: Path) -> str | None:
    """Remove the entry as it stands at the act - a janitor's one act. None when it is
    gone, else why it is not."""
    why = 'still present'
    for _ in range(PASSES):
        try:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            elif path.exists() or path.is_symlink():
                path.unlink()
        except OSError as e:
            why = (e.strerror or str(e)).lower()
        if not (path.exists() or path.is_symlink()):
            return None
    return why


def shadow(unit: Unit) -> Path | None:
    """The unit's derivation under the checkout's cache, at the address the pipeline writes
    it - what only the unit feeds, and goes with it (issues/744)."""
    if unit.pipeline is None:
        return None
    return tier.verb_cache('pipeline', 'run') / unit.store / Path(*unit.subject)


def orphaned_shadows() -> list[Path]:
    """Every directory under the cache at a held kind's depth that is no held unit's shadow:
    the derivation of a unit the store no longer holds, which would pass for one (issues/744)."""
    held = [u for u in units(HELD) if u.pipeline is not None]
    shadows = {shadow(u) for u in held}
    depths: dict[Path, int] = {}
    for u in held:
        depths[u.store] = len(u.subject)
    out: list[Path] = []
    for store, depth in sorted(depths.items()):
        root = tier.verb_cache('pipeline', 'run') / store
        if not root.is_dir():
            continue
        out += [d for d in sorted(root.glob('/'.join(['*'] * depth))) if d.is_dir() and d not in shadows]
    return out


def remove(unit: Unit) -> None:
    """Take the unit out of the stage - the janitor's act (corpus-yoga stage clean), never
    promotion's."""
    for rel in unit.members:
        s = STAGED / rel
        if s.is_dir():
            shutil.rmtree(s)
        elif s.exists():
            s.unlink()
    for d in sorted((p for p in STAGED.rglob('*') if p.is_dir()), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()


def say(groups: dict[str, list[str]]) -> None:
    """A verdict shared by many units is said once, with its count, and the units listed
    beneath it by address and relation: a stage of 121 units held back for one reason reads
    as one reason and 121 addresses, and a unit that differs stands alone under its own."""
    for heading, lines in groups.items():
        print(f'  {heading}: {len(lines)} unit' + ('' if len(lines) == 1 else 's'))
        for line in lines:
            print(f'    {line}')


RELATION_NAME = {Relation.ABSENT: 'new', Relation.IDENTICAL: 'identical', Relation.EXTENDS: 'extends',
                 Relation.AHEAD: 'ahead', Relation.DIVERGED: 'diverged'}


def _unit_line(unit: Unit, rel: Relation, detail: str) -> str:
    return f'{unit.address}: {RELATION_NAME[rel]} ({detail})'


def _heading(unit: Unit, rel: Relation, ok: Judgement, words: str) -> str:
    """The heading a unit that is not promoted stands under: its state, then why. No
    heading prescribes a removal - an incomplete unit is the janitor's, named in its
    words (issues/721), and one that would lose the reader's to reconcile."""
    if rel in REFUSING and not unit.missing:
        return f'REFUSED - {rel.name.lower()}: {remedy(unit, rel)}'
    return f'{state(unit, rel, ok).upper()} - {words}'


def promote(noun: str, selected: list[Unit]) -> int:
    """Promote the units, their verdicts read from the rehearsal record: each promotable
    one copied over the held one by address, the rest named; the stage is never written.
    The lines are grouped by what they share, now: names what the room's state allows after
    the act (issues/801), and the verdict is the last line - a unit that would lose counted as refused, since the act
    was asked and declined it (issues/867). Exit 1 while anything asked for was left undone."""
    rows = survey(selected)
    if not rows:
        print(facts.act(noun, 'promote') + ': DONE - nothing staged')
        return 0
    groups: dict[str, list[str]] = {}
    written = unchanged = re_rendered = 0
    left: dict[str, int] = {s: 0 for s in STATES if s not in PROMOTED}
    for row in rows:
        line = _unit_line(row.unit, row.relation, row.detail)
        stood = row.state   # read before the copy: a re-rendered unit is byte-equal to the held one after it (issues/1157)
        if row.promotable:
            n = _copy(row.unit)
            if n:
                heading = 're-rendered, promoted' if stood == 're-rendered' else 'promoted'
                groups.setdefault(f'{heading} - {row.words}', []).append(f'{line} - {n} file' + ('' if n == 1 else 's') + ' written')
                written += 1
                re_rendered += stood == 're-rendered'
            else:
                groups.setdefault(f'held already, byte-equal - {row.words}', []).append(line)
                unchanged += 1
        else:
            groups.setdefault(_heading(row.unit, row.relation, row.judgement, row.words), []).append(line)
            left[stood] += 1
    say(groups)
    # one ask, one verdict, the last line: DONE only when nothing asked for was left undone
    undone = sum(left.values())
    facts.report(None, f'{noun} promote: {"NOT DONE" if undone else "DONE"} - promoted {written}, of them re-rendered {re_rendered}, held already {unchanged}, '
                 + ', '.join(f'{"refused" if s == "would lose" else s} {left[s]}' for s in left))
    return 1 if undone else 0


def size_of(p: Path) -> int:
    if p.is_file() or p.is_symlink():
        return p.lstat().st_size
    return sum(f.lstat().st_size for f in p.rglob('*') if f.is_file() or f.is_symlink())


def human(n: float) -> str:
    for unit in ('B', 'K', 'M', 'G'):
        if n < 1024:
            return f'{n:.0f}{unit}'
        n /= 1024
    return f'{n:.1f}T'


def orphans() -> list[Path]:
    """What sits under stage and is neither its data's input or output, its cache, its logs nor the
    record - laid out as the checkout is (issues/1163) - then what sits under its input where no
    capture declares it writes."""
    stage = tier.STAGE
    kept = ('data', 'cache', 'logs', tier.STAGE_REHEARSAL.name)
    top = [e for e in sorted(stage.iterdir()) if e.name not in kept] if stage.is_dir() else []
    data = stage / 'data'
    return top + ([e for e in sorted(data.iterdir()) if e not in (tier.STAGE_INPUT, tier.STAGE_OUTPUT)] if data.is_dir() else []) + unclaimed()


def captured_roots() -> list[Path]:
    """Every stage root a capture declares it writes, relative to stage/data/input."""
    return [root for noun in NOUNS for root in roots_of(noun)]


def unclaimed() -> list[Path]:
    """Each entry under the stage's input that no capture declares it writes, outermost: what a
    store's rename or a retired capture left, which no promote reaches and no capture replaces,
    so that it stands until the janitor removes it (issues/1277)."""
    roots = captured_roots()
    out: list[Path] = []

    def walk(directory: Path) -> None:
        for entry in sorted(directory.iterdir()):
            rel = entry.relative_to(STAGED)
            if entry.name == '.DS_Store' or any(rel.is_relative_to(r) for r in roots):
                continue
            if entry.is_dir() and any(r.is_relative_to(rel) for r in roots):
                walk(entry)
            else:
                out.append(entry)
    if STAGED.is_dir():
        walk(STAGED)
    return out


def spent(remaining: list['Unit']) -> bool:
    """Whether stage holds anything while no unit stays staged: its input, output, cache, logs and
    rehearsal record serve only the staged units, so with none they serve nothing (issues/1127)."""
    stage = tier.STAGE
    return not remaining and stage.is_dir() and any(stage.iterdir())


def dispose_spent() -> str | None:
    """Remove stage whole, as it stands at the act: refused where a unit was staged meanwhile."""
    if units(STAGED):
        return facts.phrase('a unit was staged meanwhile')
    return dispose(tier.STAGE)


@dataclass
class Orphan:
    size: str
    why: str
    act: facts.Would


@dataclass
class Rehearsal:
    """The rehearsal record as the stage says it: its anchor, and the staged units by what
    it found of them - judged, valid, invalid or unlicensed; not judged, and why."""
    stamp: str
    commit: str
    tree: str                     # clean, or dirty with the count
    signature: str
    exit: int
    extent: str                   # how many units the run began over
    judged: dict[str, int]
    not_judged: dict[str, int]


@dataclass
class StageTier:
    input: str                    # the staged input's size, or that it is absent
    output: str                   # the last run's output's size, or that it is absent
    cache: str                    # the last run's cache's size, or that it is absent
    orphans: dict[str, Orphan]    # by path
    record: Rehearsal | str = facts.named('rehearsal.json')   # the record, or why there is none


@dataclass
class Kind:
    """One kind of staged unit - one selection of a pipeline's declaration, keyed by its
    path under the input root (issues/736): how many are staged, and how many the rehearsal
    found valid, invalid, unlicensed, or has not judged, how many are incomplete, and how
    many no family judges - the stage's own facts, nothing of the store (issues/842)."""
    staged: int
    valid: int | None
    invalid: int | None
    unlicensed: int | None
    unjudged: int | None
    incomplete: int | None
    no_family: int | None

    @classmethod
    def of(cls, rows: list[Judged]) -> 'Kind':
        n = {name: 0 for name in ('valid', 'invalid', 'unlicensed', 'unjudged', 'incomplete', 'no family')}
        for row in rows:
            n[judged_as(row)] += 1
        return cls(len(rows), *(n[name] or None for name in ('valid', 'invalid', 'unlicensed', 'unjudged', 'incomplete', 'no family')))


def judged_as(row: Judged) -> str:
    """What the rehearsal found of the unit, as the stage counts it: valid, invalid,
    unlicensed, unjudged (unseen, changed since, superseded, or seen without verdict),
    incomplete, or no family."""
    if row.unit.missing:
        return 'incomplete'
    if row.judgement in JUDGED:
        return JUDGED[row.judgement]
    return 'no family' if row.judgement is Judgement.NONE else 'unjudged'


@dataclass
class StageStatus:
    """Bare corpus-yoga stage: the tier's state as a report, ending on what is invalid and
    why and what is unlicensed and why, as facts. It names no act (issues/851): the stage is a
    waiting tier between the live stores and the store, and the store's status, which
    reads both, says what to run next."""
    tmp_stage: StageTier | str = facts.named('stage')
    units: dict[str, Kind] | str | None = None       # by selection, a path from the repository root: the judgement's counts
    invalid: dict[str, object] | None = None         # by the version file that found it so, under rsc/schema, then the reason: how many
    unlicensed: dict[str, object] | None = None      # valid at a version origin/main does not hold: by that version file, then the reason: how many (issues/867)


def stage_orphans() -> dict[str, 'Orphan']:
    """Each orphan under stage by its path, with the act that removes it - or, where no unit
    is staged, stage itself, which the janitor removes whole (issues/1127)."""
    if spent(units(STAGED)):
        at = tier.STAGE.relative_to(REPO).as_posix() if tier.STAGE.is_relative_to(REPO) else str(tier.STAGE)
        return {at: Orphan(human(size_of(tier.STAGE)), facts.phrase('no unit is staged - its input, output, cache, logs and rehearsal record serve none'),
                           facts.Would(spell.line('stage', 'clean'), facts.on('spent stages', facts.HERE, [at])))}
    return {named(e): Orphan(human(size_of(e)), facts.phrase('nothing reads it'),
                             facts.Would(spell.line('stage', 'clean'), facts.on('orphans', facts.HERE, [named(e)])))
            for e in orphans()}


def named(entry: Path) -> str:
    """An entry under stage by its path in the checkout, or whole where the stage stands elsewhere."""
    return entry.relative_to(REPO).as_posix() if entry.is_relative_to(REPO) else str(entry)


def rehearsal_facts(record: dict, rows: list[Judged]) -> Rehearsal:
    """The record's anchor, and the whole units by what it found of them."""
    judged = {name: 0 for name in JUDGED.values()}
    not_judged = {name: 0 for name in NOT_JUDGED.values()}
    for row in rows:
        if row.unit.missing:
            continue                          # the janitor's, counted among the units
        if row.judgement in JUDGED:
            judged[JUDGED[row.judgement]] += 1
        else:
            not_judged[NOT_JUDGED[row.judgement]] += 1
    return Rehearsal(record['stamp'], record['commit'], 'clean' if not record['dirty'] else facts.phrase('dirty ({n})', n=record['dirty']),
                     record['signature'], record['exit'], facts.phrase('{n} unit(s)', n=len(record['units'])), judged, not_judged)


def stage_facts() -> StageStatus:
    """Bare corpus-yoga stage as facts (issues/741, issues/759, issues/822): the input's size, the output's and the cache's,
    each orphan with the janitor as its act, the rehearsal record's anchor with the units
    by what it found of them, the units by kind with each kind's counts, then what is
    invalid by the version file that found it so - its path, relative to rsc/schema,
    which the declaration's explanation names once - by the reason with how many carry it,
    then what is valid at a version origin/main does not hold, unlicensed there. What
    follows an invalid verdict and where its whole
    output is are constant, and the declaration's explanation says them; what the room's
    state allows now is the store's status's to say (issues/851)."""
    stage = tier.STAGE
    if not stage.is_dir():
        return StageStatus(facts.phrase('absent - nothing captured since the last clean, no rehearsal made'))
    rows = survey()
    record = rehearsal.read()
    out = StageStatus(StageTier(
        input=human(size_of(tier.STAGE_INPUT)) if tier.STAGE_INPUT.exists() else 'absent',
        output=human(size_of(tier.STAGE_OUTPUT)) if tier.STAGE_OUTPUT.exists() else 'absent',
        cache=human(size_of(tier.STAGE_CACHE)) if tier.STAGE_CACHE.exists() else 'absent',
        orphans=stage_orphans(),
        record=(rehearsal_facts(record, rows) if isinstance(record, dict)
                else facts.phrase('none - no rehearsal has run') if record is None else record)))
    kinds: dict[str, list[Judged]] = {}
    for row in rows:
        kinds.setdefault(kind_of(row.unit, INPUT_STAGED), []).append(row)
    out.units = {kind: Kind.of(of_kind) for kind, of_kind in sorted(kinds.items())} if rows else facts.phrase('none staged')
    out.invalid = invalid_by(rows) or None
    out.unlicensed = unlicensed_by(rows) or None
    return out


@dataclass
class Promotion:
    """One kind of staged unit as it stands to the store (issues/842): how many are staged, and
    how many are promotable, re-rendered - the held unit by its measure, in other bytes
    (issues/1138) - held already, would lose by their relation, unlicensed at a version
    origin/main does not hold, or pending the stage's judgement (issues/867)."""
    staged: int
    promotable: int | None
    re_rendered: int | None = field(metadata={'key': 're-rendered'})
    held_already: int | None = None
    would_lose: int | None = None
    unlicensed: int | None = None
    pending: int | None = None
    acts: facts.Acts | None = None   # the acts on this kind, in the workflow's order (issues/1028)

    @classmethod
    def of(cls, rows: list[Judged]) -> 'Promotion':
        counts = tally(rows)
        pending = counts['invalid'] + counts['unjudged'] + counts['incomplete']
        acts = acts_on_staged(rows)
        return cls(len(rows), counts['promotable'] or None, counts['re-rendered'] or None, counts['held already'] or None,
                   counts['would lose'] or None, counts['unlicensed'] or None, pending or None,
                   facts.Acts(tuple(acts)) if acts else None)


def judged_at(record: object, head: str) -> str | None:
    """The commit the record's verdicts were judged at, where it is not the checkout's
    (issues/1143); None where they agree or no record stands. A verdict is a function of the
    datum, the schema and the code that judged it, and the record pins the code by its commit."""
    if not isinstance(record, dict) or not isinstance(record.get('commit'), str) or not record['commit']:
        return None
    return None if head.startswith(record['commit']) else record['commit']


@functools.cache
def _head() -> str:
    return subprocess.run(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()


def acts_on_staged(rows: list[Judged], elsewhere: str | None | bool = True) -> list[facts.Would]:
    """The acts on staged units, in the workflow's order (issues/851, issues/1028): the
    rehearsal for what is not judged, counted by why (issues/1143), and for what was judged at
    another commit than the checkout's - elsewhere, read from the record unless given - counted
    by that commit, where a rehearsal is what the unit waits on: never one the store holds already,
    one the promote refuses whatever its verdict, nor an incomplete one (issues/1426); the capturing noun's promote for what is promotable or
    re-rendered, counted by which (issues/1138),
    corpus-yoga stage promote beside it where the noun is a pipeline's,
    the capture again for an incomplete unit named by a full id, and the stage's cleaner for
    what the store already holds and for each incomplete unit - each on the unit's kind."""
    if elsewhere is True:
        elsewhere = judged_at(rehearsal.read(), _head())
    acts: list[facts.Would] = []
    for row in rows:
        kind = kind_of(row.unit, INPUT_STAGED)
        if row.state == 'unjudged':
            acts.append(facts.Would(spell.line('pipeline', 'run', stage_rehearsal=True), facts.on_path(kind, {NOT_JUDGED[row.judgement]: 1})))
        elif elsewhere and row.judgement in JUDGED and row.state not in ('held already', 'would lose', 'incomplete'):
            acts.append(facts.Would(spell.line('pipeline', 'run', stage_rehearsal=True), facts.on_path(kind, {facts.phrase('judged at {commit}', commit=elsewhere): 1})))
        if row.state in ('promotable', 're-rendered') and (noun := noun_of(row.unit)) is not None:
            acts.append(facts.Would(spell.line(noun, 'promote', all=True) if spell.takes(noun, 'promote', 'all') else spell.line(noun, 'promote'), facts.on_path(kind, {row.state: 1})))
            if noun in pipelines():       # a pipeline's unit: the one command that promotes every pipeline's, beside its noun's (issues/1203)
                acts.append(facts.Would(spell.line('stage', 'promote'), facts.on_path(kind, {row.state: 1})))
        if row.state == 'incomplete' and (again := recapture_of(row.unit)):
            acts.append(facts.Would(again, facts.on_path(kind, 1)))
        if row.state in ('held already', 'incomplete'):
            acts.append(facts.Would(spell.line('stage', 'clean'), facts.on_path(kind, {JANITOR_KINDS['duplicate' if row.state == 'held already' else 'incomplete unit']: 1})))
    return acts


def promotion_facts(rows: list[Judged]) -> dict[str, Promotion]:
    """The stage against the store, by selection: what the store's status says of it."""
    kinds: dict[str, list[Judged]] = {}
    for row in rows:
        kinds.setdefault(kind_of(row.unit, INPUT_STAGED), []).append(row)
    return {kind: Promotion.of(of_kind) for kind, of_kind in sorted(kinds.items())}


def other_bytes(unit: Unit) -> list[str]:
    """The staged unit's files, by their path under its address, whose held copy is absent or
    holds other bytes."""
    out = []
    for rel in unit.members:
        staged, held = _tree_files(STAGED / rel), _tree_files(HELD / rel)
        for key in sorted(staged):
            if key not in held or staged[key].read_bytes() != held[key].read_bytes():
                path = rel / key if key else rel
                out.append(path.relative_to(unit.address).as_posix() if path != unit.address and path.is_relative_to(unit.address) else path.as_posix())
    return out


def re_rendered_by(rows: list[Judged]) -> dict[str, dict[str, str]]:
    """Each re-rendered unit, by selection, then by its address (issues/1138): its measure finds it
    the held unit, and these files hold other bytes, which the promote would write over the held."""
    out: dict[str, dict[str, str]] = {}
    for row in rows:
        if row.state == 're-rendered':
            out.setdefault(kind_of(row.unit, INPUT_STAGED), {})[row.unit.address.as_posix()] = facts.phrase(
                'the same by its {measure} ({detail}), other bytes in {files} - the promote replaces the held bytes',
                measure=row.unit.measure, detail=row.detail, files=', '.join(other_bytes(row.unit)))
    return out


def relation_would_lose(rows: list[Judged]) -> dict[str, object]:
    """Each relation under which the held copy would lose something, by selection, by the
    relation's words, with how many units carry it - what the promote, asked, refuses (issues/867)."""
    counts: dict[tuple[str, ...], int] = {}
    for row in rows:
        if row.state == 'would lose':
            path = (kind_of(row.unit, INPUT_STAGED), remedy(row.unit, row.relation))
            counts[path] = counts.get(path, 0) + 1
    out: dict[str, object] = {}
    for path, n in sorted(counts.items()):
        nest(out, path, n)
    return out


JANITOR_KINDS = {'orphan': 'orphans', 'duplicate': 'duplicates', 'incomplete unit': 'incomplete units', 'spent stage': 'spent stages'}   # each kind of entry the stage's janitor removes, and its plural


def nest(into: dict[str, object], path: tuple[str, ...], value: object) -> None:
    """Place the value under the keys, each a level: the facts shape for a key that is
    several facts."""
    node = into
    for key in path[:-1]:
        below = node.get(key)
        if not isinstance(below, dict):
            below = {}
            node[key] = below
        node = below
    node[path[-1]] = value


INPUT_HELD, INPUT_STAGED = 'data/input', 'stage/data/input'   # each tier's input tree, as rsc/layout.csv names it


def selection_of(pipeline: str, provider: str | None, kind: str) -> str | None:
    """The selection a pipeline declares for a provider's units of a kind, as its path under
    an input tree, which `kind_of` puts the tree before; None where none is declared."""
    for store in stores():
        if store.pipeline == pipeline and store.provider == provider:
            for glob in store.globs:
                if glob.kind == kind:
                    return f'{store.input.as_posix()}/{glob.pattern}'
    return None


def kind_of(unit: Unit, under: str) -> str:
    """What a count of the unit is a count of, as a path from the repository root (issues/1326): the
    input tree the unit stands in - INPUT_HELD or INPUT_STAGED - then the selection the pipeline's
    declaration selects it by, the store's input with the provider filled in and the glob after it; a
    unit no declaration selects is counted by its own address."""
    return f'{under}/{unit.selection or unit.address.as_posix()}'


def stage_status() -> int:
    """Bare corpus-yoga stage: the tier's state, read-only, as facts (issues/741). Every effective
    stage verb ends by relaying it."""
    facts.say_standing(stage_facts())
    return 0


def invalid_by(rows: list[Judged]) -> dict[str, object]:
    """Each family's verdict against the units once, with how many carry it: under the
    path of the version file that found them invalid, then the fault - where it is and the
    rule it fails, as the record holds them (issues/952), or the reason alone."""
    counts: dict[tuple[str, ...], int] = {}
    for row in rows:
        if row.state == 'invalid' and row.refusal is not None:
            path = (row.refusal.path, row.refusal.words())
            counts[path] = counts.get(path, 0) + 1
    out: dict[str, object] = {}
    for path, n in sorted(counts.items()):
        nest(out, path, n)
    return out


def unlicensed_by(rows: list[Judged]) -> dict[str, object]:
    """Each version of this checkout that origin/main does not hold, under which a unit was
    judged valid, once, by its version file's path, then the reason, with how many units
    carry it (issues/867)."""
    counts: dict[tuple[str, ...], int] = {}
    for row in rows:
        if row.judgement is not Judgement.UNLICENSED:
            continue
        for each in row.unlicensed:
            path = (each.path, each.reason)
            counts[path] = counts.get(path, 0) + 1
    out: dict[str, object] = {}
    for path, n in sorted(counts.items()):
        nest(out, path, n)
    return out


@dataclass(frozen=True)
class Duplicate:
    """A unit whose content another unit of its kind holds."""
    unit: Unit
    holder: Unit                  # the unit that holds it
    how: str                      # 'identical', the same at two addresses, 'contained', whole within the holder's, or 'superseded', older than the holder under a superseding measure
    by: str                       # the measure's words for the two


def _vintage(unit: Unit) -> float:
    """The unit's instant by its name's vintage, where its kind's names carry one - an export's
    (src/main/export/vintage.py, the one export-ordering authority); 0 where none does."""
    if unit.pipeline != 'export':
        return 0.0
    from vintage import export_time
    at = export_time(unit.path.name)
    return at.timestamp() if at is not None else 0.0


def held_twice(root: Path, live: frozenset[Path] = frozenset()) -> list[Duplicate]:
    """Every duplicate under root - a unit whose content another unit of its kind holds, the
    same at two addresses or whole within the other's by the kind's measure (issues/738, issues/743).
    Two units are compared where they share a kind and - unless the kind's measure relates
    every unit of the kind, as the export's atoms do - the datum their store declares they
    name, its identity_depth (issues/1311), by the measure their pipeline
    declares; a measure whose order relates everything - mirror's - holds only what is
    equal. Of identical units the holder is one a live store still writes, `live`, so that
    the copy a capture renews is the one kept; failing that the newest by its name's vintage,
    where the kind's names carry one - an export's, read by vintage.export_time, so that of two
    snapshots holding the same conversations the later stands (issues/1209); and failing that
    the one at the first address. A unit a fuller one contains is named with the fullest."""
    groups: dict[tuple, list[Unit]] = {}
    for unit in units(root):
        if unit.pipeline is not None:
            name = '' if unit.measure in ACROSS_THE_KIND else '/'.join(unit.identity)
            groups.setdefault((unit.pipeline, unit.provider, unit.kind, name), []).append(unit)
    out: list[Duplicate] = []
    for group in groups.values():
        if len(group) < 2:
            continue
        value, leq, words = MEASURE[group[0].measure]
        values = [(u, value(root, u)) for u in group]
        if group[0].measure in SUPERSEDING:
            present = [(u, v) for u, v in values if v is not None]
            if present:
                newest, theirs = max(present, key=lambda pair: pair[1][0])
                out += [Duplicate(unit, newest, 'superseded', words(theirs, mine, unit)) for unit, mine in present if unit is not newest]
            continue
        for unit, mine in values:
            if mine is None:
                continue
            containers = [o for o, theirs in values if o is not unit and theirs is not None and theirs != mine
                          and leq is not _leq_any and leq(mine, theirs)]
            equals = [o for o, theirs in values if o is not unit and theirs == mine]
            # among identical copies one is the holder: a live one, else the newest, else the first address
            keeper = min(equals + [unit], key=lambda o: (o.address not in live, -_vintage(o), o.address)) if equals else unit
            if containers:
                holder, how = max(containers, key=lambda o: size_of(root / o.path)), 'contained'
            elif equals and keeper is not unit:
                holder, how = keeper, 'identical'
            else:
                continue
            out.append(Duplicate(unit, holder, how, words(mine, next(v for o, v in values if o is holder), unit)))
    return sorted(out, key=lambda duplicate: duplicate.unit.address)


@dataclass
class Held:
    size: str
    files: int
    units: int


@dataclass
class Stray:
    size: str
    why: str


@dataclass
class Surplus:
    """A file inside a held unit that its measure does not read, which no capture wrote."""
    size: str
    beside: str                   # the file the measure reads
    act: facts.Would


HOW = {'identical': 'identical to', 'contained': 'contained by', 'superseded': 'superseded by'}   # a duplicate's relation to its holder, as the status names it


@dataclass
class HeldTwice:
    """A duplicate as the status states it: its kind and size, and the unit that holds it
    under how it does."""
    duplicate: Duplicate
    size: str
    holder_size: str

    def facts(self) -> dict:
        d = self.duplicate
        return {'kind': d.unit.kind, 'size': self.size,
                HOW[d.how]: d.holder.address,
                'holder size': self.holder_size, 'by': d.by,
                'act': facts.Would(spell.line('store', 'clean'), facts.on_path(kind_of(d.unit, INPUT_HELD), 1))}


@dataclass
class StoreStatus:
    """Bare corpus-yoga store: shared storage in the stage's terms, and the one status that
    names what to run next (issues/851)."""
    data_input: Held | str = facts.named('data/input')
    held: dict[str, int] | None = None        # the units by what each count is of
    stray: dict[str, Stray] | None = None     # by path: what no pipeline selects and no capturing noun writes
    surplus: dict[str, Surplus] | None = None   # by path: a file inside a held unit that its measure does not read (issues/833)
    orphaned_shadows: dict[str, Orphan] | None = None   # by path: a cache derivation of a unit the store no longer holds (issues/844)
    duplicates: dict[str, HeldTwice] | None = None   # by the duplicate's address
    live: dict | str | None = None            # the live stores this room mounts against the fuller of the staged and the held copy (src/main/live.py, issues/851)
    staged: dict[str, Promotion] | str | None = None   # the stage against the store, by selection (issues/842)
    re_rendered: dict[str, dict[str, str]] | None = field(default=None, metadata={'key': 're-rendered'})   # by selection, then address: the same by the measure, other bytes (issues/1138)
    stage_orphans: dict[str, 'Orphan'] | None = None   # by path: what under stage nothing reads, with the act that removes it
    would_lose: dict[str, object] | None = None   # by selection, by the relation's words: how many the held copy would lose by (issues/867)
    superseded: dict[str, object] | None = None   # by selection, by the version the held copy fails: how many a passing staged copy supersedes (issues/1233)
    now: dict | str | None = None   # the store's standing: every act its body names, gathered (issues/1028)


def store_facts(live: frozenset[Path] = frozenset()) -> tuple[StoreStatus, int, int]:
    """Bare corpus-yoga store, its first two readings as facts (issues/738, issues/741, issues/759): the units
    shared storage holds, by what each count is of, with anything no pipeline selects and
    no capturing noun writes; then every duplicate with the unit that holds it. Writes
    nothing. Returns (the facts, units held, duplicates)."""
    if not HELD.is_dir():
        return StoreStatus(facts.phrase('absent - this workspace holds no store')), 0, 0
    held = units(HELD)
    kinds: dict[str, int] = {}
    for unit in held:
        kind = kind_of(unit, INPUT_HELD)
        kinds[kind] = kinds.get(kind, 0) + 1
    stray: dict[str, Stray] = {}
    for unit in held:
        if unit.pipeline is None and noun_of(unit) is None:
            stray[unit.address.as_posix()] = Stray(human(size_of(HELD / unit.address)),
                                                   facts.phrase('no pipeline selects it and no capturing noun writes there'))
    twice = held_twice(HELD, live)
    extra = {rel.as_posix(): Surplus(human(size_of(HELD / rel)), f'{unit.path.name}.json',
                                     facts.Would(spell.line('store', 'clean'), facts.on_path(kind_of(unit, INPUT_HELD), 1)))
             for unit, rel in surplus(HELD)}
    return StoreStatus(
        Held(human(size_of(HELD)), sum(len(u.files) for u in held), len(held)),
        held=dict(sorted(kinds.items())), stray=stray, surplus=extra,
        orphaned_shadows={d.relative_to(REPO).as_posix(): Orphan(human(size_of(d)), facts.phrase('the store holds no unit it derives from'),
                                                                 facts.Would(spell.line('store', 'clean'), facts.on_path('/'.join(d.relative_to(REPO).as_posix().split('/')[:3]), 1)))
                          for d in orphaned_shadows()},
        duplicates={d.unit.address.as_posix(): HeldTwice(d, human(size_of(HELD / d.unit.path)), human(size_of(HELD / d.holder.path)))
                    for d in twice},
    ), len(held), len(twice)


@dataclass
class Deposit:
    """A unit of a store that keeps a record, as the status states it (issues/1204): a held one by
    whether its record stands within it; a staged one complete or incomplete, and what clears an
    incomplete one."""
    record: str | None = None     # held: the record within it, or why none is
    standing: str | None = None   # staged: complete, or incomplete with what it lacks
    act: facts.Would | None = None


@dataclass
class Deposits:
    held: dict[str, Deposit]      # by the unit's name
    staged: dict[str, Deposit]


def deposits_facts(noun: str) -> Deposits:
    """The noun's units of a store that keeps a record, as facts (issues/753, issues/759, issues/1204):
    the held ones, each with its record or why none stands; the staged ones, each complete or
    incomplete, naming what it lacks. Writes nothing."""
    roots = roots_of(noun)
    out = Deposits({}, {})
    for store in stores():
        if not store.record or not any(store.input.is_relative_to(r) for r in roots):
            continue
        for unit in select(HELD, store):
            out.held[unit.address.name] = Deposit(
                record=store.record if (HELD / unit.address / store.record).is_file()
                else facts.phrase('none - from before its capture kept one'))
        for unit in select(STAGED, store):
            if not unit.missing:
                out.staged[unit.address.name] = Deposit(standing=facts.phrase('complete'))
                continue
            out.staged[unit.address.name] = Deposit(standing=facts.phrase('incomplete - missing {missing}', missing=', '.join(unit.missing)),
                                                    act=facts.Would(spell.line('stage', 'clean'), facts.on(JANITOR_KINDS['incomplete unit'], facts.HERE, [f'{INPUT_STAGED}/{unit.address.as_posix()}'])))
    return out


@dataclass(frozen=True)
class Staged:
    """A staged unit as a status says it: what the rehearsal found of it, the verdict's
    words, and the rehearsal that saw it - the stage's facts, nothing of the store (issues/842)."""
    judged: str
    verdict: str | None = None
    invalid: dict[str, str | dict[str, str]] | None = None    # the version file that found it so, by its path under rsc/schema, and the fault - its path, rule and schema node, or the reason alone
    unlicensed: dict[str, str] | None = None    # valid at a version origin/main does not hold: that version file, by its path, and the reason
    rehearsal: str | None = None
    acts: facts.Acts | None = None        # the workflow's acts on it, where one does (issues/1028)


@dataclass
class StageReport:
    """The stage as a noun's bare status shows it: each unit under its address, with its
    facts and, where its state is a fault, the command that acts on it."""
    staged: dict[str, Staged]


def report_facts(noun: str | None) -> StageReport:
    """The stage as a noun's bare status shows it (its capture's units), or as bare
    `corpus-yoga pipeline` shows it (every unit), as facts (issues/753, issues/759, issues/800): each unit by
    its address with its facts beneath, and the step that acts on it next where one does -
    the rehearsal for an unjudged unit, the janitor for an incomplete one. Its relation to
    the held unit is the store's to say and the promote's to act on (issues/842). The counts are
    `corpus-yoga stage`'s to say. Writes nothing."""
    rows = survey([u for u in units(STAGED) if noun is None or noun_of(u) == noun])
    record = rehearsal.read()
    staged: dict[str, Staged] = {}
    for row in rows:
        refusal = row.refusal
        verdict = None if refusal is not None or row.unlicensed else (row.words or None)
        invalid = {refusal.path: refusal.facts()} if refusal is not None and row.judgement is Judgement.INVALID else None
        unlicensed = {each.path: each.reason for each in row.unlicensed} if row.judgement is Judgement.UNLICENSED and row.unlicensed else None
        found = judged_as(row)
        acts = acts_on_staged([row]) if found in ('unjudged', 'incomplete') else []
        address = row.unit.address.as_posix()
        staged[address] = Staged(found, verdict, invalid, unlicensed,
                                 record['stamp'] if isinstance(record, dict) and address in record['units'] else None,
                                 facts.Acts(tuple(acts)) if acts else None)
    return StageReport(staged)


def held_rows() -> list[tuple[str, str, str, int, str, str]]:
    """What each pipeline holds, a row per store and kind it declares: pipeline, provider,
    kind, the units held, the store's address, and the capturing noun that writes there.
    The store's own reading, for a reader in another language (issues/771)."""
    found = units(HELD) if HELD.is_dir() else []
    out = []
    for store in stores():
        noun = next((n for n in NOUNS if any(store.input.is_relative_to(r) for r in roots_of(n))), '')
        for selection in store.globs:
            count = sum(1 for u in found if (u.pipeline, u.provider, u.kind) == (store.pipeline, store.provider, selection.kind))
            out.append((store.pipeline, store.provider or store.input.parts[0], selection.kind, count,
                        f'data/input/{store.input.as_posix()}', noun))
    return out


def main(argv: list[str]) -> int:
    """`corpus.py promote <noun> [--provider <p> | --all] [--id <prefix>]` - a capturing
    noun's promote verb, its argv already validated against the noun's declaration;
    `corpus.py count` - the staged units, a number; `corpus.py held` - what each pipeline
    holds, tab-separated rows."""
    ap = argparse.ArgumentParser(add_help=False)
    sub = ap.add_subparsers(dest='act', required=True)
    pr = sub.add_parser('promote', add_help=False)
    pr.add_argument('noun', choices=NOUNS)
    pr.add_argument('--provider', default=None)
    pr.add_argument('--all', action='store_true')
    pr.add_argument('--id', default=None)
    sub.add_parser('count', add_help=False)
    sub.add_parser('held', add_help=False)
    args = ap.parse_args(argv)
    if args.act == 'promote':
        return promote(args.noun, extent(args.noun, args.provider, args.all, args.id))
    if args.act == 'held':
        for row in held_rows():
            print('\t'.join(str(cell) for cell in row))
        return 0
    print(len(units(STAGED)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
