"""The validation-output judgments, spoken by the data gate (issues/535, issues/557): every
datum validates at each of its families' latest versions, its matrix.md agrees with
those logs, and every input entry has validation output. The latest version is the
schema; older versions are the CHANGELOG's history and are judged by nothing. One home - the dev gate held a
copy of these as its data tier and the two could disagree; now the commit gate
vets a commit's content and this verb vets the corpus, as `corpus-yoga pipeline
audit` and as the corpus tail's step. A violated property is a FAIL: atom,
counted by the run's stage table; the exit is 1 iff any FAIL was stated.
"""
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
import tier  # the tiers, one home (issues/702)
from validation_matrix import rows_from_records
import cache_io
import frontier
import corpus  # the one selection of units (issues/687)
import spell
from markdown_projection import FACTS, RENDERED, RENDERINGS

REPO = tier.REPO

SCHEMA_ROOT = REPO / 'rsc' / 'schema'


def parse_matrix_file(path: Path) -> dict[tuple[str, str, str], str]:
    """(schema, item, version) -> checkmark/cross/question parsed from a datum's matrix.md table."""
    rows: dict[tuple[str, str, str], str] = {}
    for line in path.read_text().splitlines():
        if not line.startswith('|'):
            continue
        cells = [c.strip() for c in line.strip('|').split('|')]
        if len(cells) < 4:
            continue
        m = re.search(r'v\d+', cells[2])
        if not m or cells[3] not in ('✓', '✗', '?'):
            continue
        rows[(cells[0].strip('`'), cells[1].strip('`'), m.group())] = cells[3]
    return rows


def leaf(subject: str) -> str:
    """The subject's leaf (uuid/name) - labels never carry machine-derived slugs."""
    return subject.split(' / ')[-1]


def datum_dirs(cache_root: Path, depth: int) -> list[Path]:
    """Each datum directory under the cache root (the dirs holding a validation/ subdir)."""
    glob = '/'.join(['*'] * depth) + '/validation'
    return sorted(v.parent for v in cache_root.glob(glob) if v.is_dir())


def input_subjects(store: corpus.Store, root: Path | None = None) -> list:
    """Each input entry of a store as its cache subject - the units src/main/corpus.py
    selects for it under data/input (issues/687): a bare name at depth 1, where a datum is a
    directory, else the tuple of path parts the subject is cut to. An incomplete unit is
    passed over by the rehearsal and owes no output (issues/996)."""
    root = tier.DATA / 'input' if root is None else root
    units = [u for u in corpus.select(root, store) if not u.missing]
    if store.depth == 1:
        return sorted(u.subject[0] for u in units if (root / u.path).is_dir())
    return sorted({u.subject for u in units})


def _recorded(cache_dir: Path) -> str | None:
    """The digest an output records of what it was built from - source.sha256 beside it: one
    digest for a file, the listing of a directory's files with theirs - or None."""
    source = cache_dir / 'source.sha256'
    return source.read_text().strip() if source.is_file() else None


def _present(root: Path, unit: corpus.Unit) -> set[str]:
    """What the input is now, in every form an output may have recorded it: each selected
    file's digest, a directory's listing of its files with theirs, and that listing's digest."""
    import hashlib
    out: set[str] = set()
    for rel in unit.files:                # every file under the unit: a directory unit selects its directory
        if (root / rel).is_file():
            out.add(hashlib.sha256((root / rel).read_bytes()).hexdigest())
    top = root / unit.path
    if top.is_dir():
        lines = ''.join(f'{f.relative_to(top).as_posix()} {hashlib.sha256(f.read_bytes()).hexdigest()}\n'
                        for f in sorted(p for p in top.rglob('*') if p.is_file() and p.name != '.DS_Store'))
        out.add(lines.strip()); out.add(hashlib.sha256(lines.encode()).hexdigest())
    return out


def owed_units(store: corpus.Store, root: Path | None = None, cache_root: Path | None = None) -> dict[str, str]:
    """The inputs of a store a run is owed for (issues/1005), by subject: `unprocessed` where no
    output stands, `changed since its output` where the output records a digest the input no
    longer has. An incomplete unit is passed over (issues/996)."""
    root = tier.DATA / 'input' if root is None else root
    cache_root = corpus.store_cache_of(store.input) if cache_root is None else cache_root
    out: dict[str, str] = {}
    for unit in corpus.select(root, store):
        if unit.missing or (store.depth == 1 and not (root / unit.path).is_dir()):
            continue                      # passed over (issues/996), or no datum of the store's depth - as input_subjects counts
        subject = unit.subject[0] if store.depth == 1 else ' / '.join(unit.subject)
        cache_dir = cache_root / Path(*unit.subject)
        if not (cache_dir / 'validation').is_dir():
            out[subject] = 'unprocessed'
            continue
        recorded = _recorded(cache_dir)
        if recorded is not None and recorded not in _present(root, unit):
            out[subject] = 'changed since its output'
    return out


def owed_by_selection(name: str, facts: dict) -> dict[str, int]:
    """What a run of the pipeline would process, by the selection it declares (issues/1005): the
    count of inputs owed a run under each - the pipeline noun's standing."""
    counts: dict[str, int] = {}
    for source in sources(name, facts):
        owed = owed_units(source.store)
        if owed:
            key = f'{source.store.input.as_posix()}/{source.store.globs[0].pattern}'
            counts[key] = counts.get(key, 0) + len(owed)
    return counts


COLLATED = 'collated.json'   # at a store's cache root: each unit's token as the last collate read it (issues/1188)


VERDICT_KEYS = ('version', 'datum_sha256', 'schema_sha256', 'verdict')   # never `at`: a token derives from content, not a clock


def _token(cache_dir: Path) -> str | None:
    """A unit's run output as the collate reads it, as one digest: its facts and its renderings
    where the run renders it; where it renders nothing - a Doc version, which the collate places
    whole (issues/1283) - its verdicts, each family's version, datum, schema and verdict; None
    where the run has written neither."""
    import hashlib
    digest = hashlib.sha256()
    if (cache_dir / FACTS).is_file():
        files = [cache_dir / FACTS, cache_dir / RENDERED, *sorted((cache_dir / RENDERINGS).glob('*.md'))]
        for f in (f for f in files if f.is_file()):
            digest.update(f.relative_to(cache_dir).as_posix().encode() + b'\0' + f.read_bytes() + b'\0')
        return digest.hexdigest()
    verdicts = sorted((cache_dir / 'validation').glob('*/*.verdict.json'))
    if not verdicts:
        return None
    for f in verdicts:
        said = json.loads(f.read_text())
        digest.update(f.relative_to(cache_dir).as_posix().encode() + b'\0' + json.dumps([said.get(k) for k in VERDICT_KEYS]).encode() + b'\0')
    return digest.hexdigest()


def _tokens(source: 'Source') -> dict[str, str]:
    """{subject: token} over the units the store holds, by its selection."""
    out: dict[str, str] = {}
    for subject in input_subjects(source.store):
        parts = (subject,) if isinstance(subject, str) else subject
        token = _token(source.cache_root / Path(*parts))
        if token is not None:
            out[' / '.join(parts)] = token
    return out


def owed_collate_by_selection(name: str, facts: dict) -> dict[str, int]:
    """What a collate of the pipeline is owed, by the selection it declares (issues/1188): the count
    of units whose run output is not what the last collate read - rendered anew, arrived since, or
    departed - each store against the record its last collate wrote."""
    counts: dict[str, int] = {}
    for source in sources(name, facts):
        record = source.cache_root / COLLATED
        read = json.loads(record.read_text()) if record.is_file() else {}
        now = _tokens(source)
        owed = sum(1 for subject, token in now.items() if read.get(subject) != token) + sum(1 for subject in read if subject not in now)
        if owed:
            key = f'{source.store.input.as_posix()}/{source.store.globs[0].pattern}'
            counts[key] = counts.get(key, 0) + owed
    return counts


PLACED = tier.CACHE / 'pipeline' / 'collate'   # <pipeline>.json: each file under data/output its last collate left, with its digest (issues/1330)


def _standing(address: str) -> dict[str, str]:
    """Each file at or under an address of data/output, by its path from the checkout, with the digest of its content."""
    import hashlib
    at = tier.DATA_ROOT / address
    files = [at] if at.is_file() else sorted(at.rglob('*')) if at.is_dir() else []
    return {f.relative_to(tier.DATA_ROOT).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in files if f.is_file() and f.name != '.DS_Store'}


def misplaced(name: str, facts: dict) -> dict[str, int]:
    """By each folder the pipeline's collate writes, how many of its files are not as the last collate
    left them (issues/1330): absent, and, in a folder the collate makes hold exactly what it places,
    of other bytes or left by no collate. Where no collate has left a record, every file standing there is."""
    record = PLACED / f'{name}.json'
    left = json.loads(record.read_text()) if record.is_file() else {}
    out: dict[str, int] = {}
    for address in [*facts['places'], *facts['deposits']]:
        now = _standing(address)
        was = {path: digest for path, digest in left.items() if path == address or path.startswith(f'{address}/')}
        moved = sum(1 for path in was if path not in now)
        if address in facts['places']:
            moved += sum(1 for path, digest in now.items() if was.get(path) != digest)
        if moved:
            out[address] = moved
    return out


def record_collated(name: str, facts: dict) -> None:
    """The collate's step after those that place and deposit: each store's units' tokens, as this collate
    read them, at its cache root, and each file it left under data/output."""
    for source in sources(name, facts):
        read, record = _tokens(source), source.cache_root / COLLATED
        if read:
            source.cache_root.mkdir(parents=True, exist_ok=True)
            record.write_text(json.dumps(read, indent=1, sort_keys=True) + '\n')
        else:                             # a store holding nothing keeps no record: an empty one would count as none does
            record.unlink(missing_ok=True)
    left = {path: digest for address in [*facts['places'], *facts['deposits']] for path, digest in _standing(address).items()}
    PLACED.mkdir(parents=True, exist_ok=True)
    (PLACED / f'{name}.json').write_text(json.dumps(left, indent=1, sort_keys=True) + '\n')
    print(f'{name}: the collate\'s reading, and what it left, recorded')


@dataclass(frozen=True)
class Source:
    """One store a pipeline reads, with where its validation output lies."""
    label: str                    # the pipeline, with the provider where the declared input carries one
    store: corpus.Store
    cache_root: Path              # the store's cache root: its input address under cache/pipeline/run (issues/1192)


def sources(name: str, facts: dict) -> list[Source]:
    """Each store a pipeline reads: one, or each a provider's capture writes where the declared
    input carries <provider> (issues/635) - each store's cache at its own input address under
    cache/pipeline/run (issues/1192). The stores are src/main/corpus.py's rows over the same declaration (issues/687)."""
    stores = corpus.stores({name: facts})
    alone = {s.provider for s in stores if sum(t.provider == s.provider for t in stores) == 1}   # a provider of one store is named by the provider alone
    return [Source(name if s.provider is None else f'{name}/{s.provider}' if s.provider in alone else f'{name}/{s.input.as_posix()}',
                   s, corpus.store_cache_of(s.input)) for s in stores]


def audit(name: str, facts: dict) -> int:
    """Every store the pipeline reads, judged alike; returns the number of FAIL atoms."""
    return sum(audit_source(name, source) for source in sources(name, facts))


def audit_source(pipeline: str, source: Source) -> int:
    """One pipeline's judgments over one store; returns the number of FAIL atoms stated. The
    latest version is the schema (issues/557): every datum validates at each family's latest, its
    matrix agrees with that log, and every input entry has validation output."""
    name, cache_root, depth = source.label, source.cache_root, source.store.depth
    schema_parent = SCHEMA_ROOT / pipeline
    fails = 0
    if not cache_root.is_dir() or not any(cache_root.iterdir()):
        print(f'{name}: no validation output in this room - nothing to audit')
        return 0
    print(f'{name}: each {cache_root.relative_to(REPO)}/<datum> against its families\' latest versions')
    processed: set[str] = set()
    matrices = [0, 0]; inputs = [0, 0]; at_latest = [0, 0]; superseded = 0
    held: dict[tuple[str, ...], corpus.Unit] | None = None   # read only where a held copy fails
    for datum_dir in datum_dirs(cache_root, depth):
        subject = ' / '.join(datum_dir.relative_to(cache_root).parts)
        expected = rows_from_records(datum_dir, schema_parent)
        if not expected:
            continue   # logs without records (issues/701): no judgment here - the input reads unprocessed below
        processed.add(subject)
        matrices[1] += 1
        for (family, item, version), (symbol, _bytes) in expected.items():
            at_latest[1] += 1
            if symbol == '✓':
                at_latest[0] += 1
                continue
            where = f'{leaf(subject)}' + (f' / {item}' if item else '')
            if held is None:
                held = {u.subject: u for u in corpus.select(tier.DATA / 'input', source.store)}
            unit = held.get(datum_dir.relative_to(cache_root).parts)
            superseding = corpus.superseded(unit) if unit is not None else None
            if superseding is not None:
                # the held copy fails as its own; its item stands valid (issues/1233)
                print(f'{where}: {name}/{family} does not validate at latest {version} - superseded by its staged copy: {superseding}')
                superseded += 1
                continue
            print(f'FAIL: {where}: {name}/{family} does not validate at latest {version} - '
                  f'a version is owed, or the datum is ruled out (rsc/schema/WORKFLOW.md)')
            fails += 1
        mfile = datum_dir / 'matrix.md'
        if not mfile.exists():
            print(f'FAIL: {name}: matrix missing: {leaf(subject)} - {mfile.relative_to(REPO)}; '
                  f'to regenerate: {spell.line("pipeline", "render", pipeline)}')
            fails += 1
            continue
        if parse_matrix_file(mfile) != {k: sym for k, (sym, _) in expected.items()}:
            print(f'FAIL: {name}: matrix stale: {leaf(subject)} - matrix.md disagrees with its '
                  f'latest-version logs; to regenerate: {spell.line("pipeline", "render", pipeline)}')
            fails += 1
            continue
        matrices[0] += 1
    raw = input_subjects(source.store)
    owed = owed_units(source.store)
    for subject in sorted(raw if depth == 1 else [' / '.join(parts) for parts in raw]):
        inputs[1] += 1
        if subject not in processed:
            print(f'FAIL: {name}: input unprocessed: {leaf(subject)} - no validation output under '
                  f'{cache_root.relative_to(REPO)}/; {spell.line("pipeline", "run", pipeline)}')
            fails += 1
        elif owed.get(subject) == 'changed since its output':
            # the output records the digest it was built from, and the input no longer has it (issues/1005)
            print(f'FAIL: {name}: input changed since its output: {leaf(subject)} - the output under '
                  f'{cache_root.relative_to(REPO)}/ was built from other bytes; {spell.line("pipeline", "run", pipeline)}')
            fails += 1
        else:
            inputs[0] += 1
    print(f'{name}: matrices current {matrices[0]}/{matrices[1]} · '
          f'inputs processed {inputs[0]}/{inputs[1]} · '
          f'validates at latest {at_latest[0]}/{at_latest[1]}' + (f' · superseded by a passing staged copy {superseded}' if superseded else ''))
    return fails


def refuse_owed(name: str, facts: dict) -> int:
    """The collate's precondition (issues/1183): every unit's run output was made from the input as
    it stands, so the collate places nothing older than its input. Each unit owed a run is a FAIL,
    named with the run that clears it; returns their count."""
    owed = 0
    for source in sources(name, facts):
        for subject, reason in owed_units(source.store).items():
            print(f'FAIL: {source.label}: {subject}: {reason} - {spell.line("pipeline", "run", name)} processes it')
            owed += 1
    if not owed:
        print(f'{name}: every unit\'s run output is current')
    return owed


def main() -> int:
    if sys.argv[1:2] == ['--collated']:
        name = sys.argv[2]
        record_collated(name, dict(frontier.pipelines())[name])
        return 0
    if sys.argv[1:2] == ['--owed']:
        name = sys.argv[2]
        return 1 if refuse_owed(name, dict(frontier.pipelines())[name]) else 0
    only = sys.argv[1] if len(sys.argv) > 1 else None
    total = 0
    for name, facts in frontier.pipelines():
        if only and name != only:
            continue
        total += audit(name, facts)
    return 1 if total else 0


if __name__ == '__main__':
    sys.exit(main())
