"""
mcp.py - the house factoring of the MCP schema, rsc/schema/mcp/<lineage>/mcpMessage,
generated from upstream's schema.ts alone (issues/598): read through the parser generated
from the house TypeScript grammar (issues/597) by generation.py into the flat shape of
every declaration, composed over the extends clauses and tagged by the categories
extraction.py reads (issues/581, issues/595); upstream's schema.json beside it is the witness
every definition must flatten to, never a source.

`mcp` is a NOUN: the derived schema. A bare invocation shows its state and writes
nothing (the bare noun IS the status). Only `derive` writes: the two extracted
tables and the two faces under cache/mcp/derive/ (the readable faces of the
derivation's inputs and of its output - the consumer and producer schemas of
face.py, issues/605) and the
family's version file - and it MINTS (issues/583): when the derivation differs from the
latest version file in any way, it prints the diff, writes the next version and
removes the current one, by plain file operations (git sees a rename by
similarity, as it would after git mv). A version of this family means one thing:
the derivation's output changed. The changelog section stays a hand act, owed at
the commit gate by schema.changelog_narrative. Re-running is silence (L1). The witness that the derivation preserved meaning is the dev gate's
(mcp.factoring_agrees); the currency of the committed file is its too
(mcp.factoring_current).

Usage:
    corpus-yoga mcp              # status: is rsc/schema/mcp/<lineage>/mcpMessage current with the snapshot?
    corpus-yoga mcp derive         # (re-)derive rsc/schema/mcp/<lineage>/mcpMessage/v*.json: the diff, then the
                                 # next version minted when anything differs - idempotent
    corpus-yoga mcp reproduce    # is the snapshot's schema.json what upstream's generator makes of its
                                 # schema.ts? - src/main/mcp/reproduce.sh, whose header states the run
"""

import csv
import difflib
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
import facts  # the one printer of a status's facts (issues/753)
import spell
import tier  # the tiers, one home (issues/702)
from declared_parser import command_parser
import factoring  # (sibling module)
import face  # (sibling module)
from extraction import GRAMMAR_PARSER

REPO = tier.REPO



def _target() -> Path:
    latest = factoring.latest_version(factoring.FAMILY_DIR)
    return latest if latest else factoring.FAMILY_DIR / 'v1.json'


def _successor(version: Path) -> Path:
    n = int(re.findall(r'\d+', version.stem)[-1])
    return version.with_name(f'v{n + 1}.json')


def _diff(have: str, wanted: str, have_name: str, wanted_name: str) -> str:
    return ''.join(difflib.unified_diff(have.splitlines(keepends=True), wanted.splitlines(keepends=True),
                                        fromfile=have_name, tofile=wanted_name))


def _tables_current(declared: dict) -> bool:
    """Whether cache/mcp/derive/ holds the tables as extracted now."""
    import tempfile
    with tempfile.TemporaryDirectory() as scratch:
        saved = factoring.CACHE_DIR, factoring.COMPOSITION, factoring.CATEGORIES
        try:
            factoring.CACHE_DIR = Path(scratch)
            factoring.COMPOSITION = factoring.CACHE_DIR / 'composition.csv'
            factoring.CATEGORIES = factoring.CACHE_DIR / 'category.csv'
            fresh = {p.name: p.read_text() for p in factoring.written_tables(declared, factoring.categories())}
        finally:
            factoring.CACHE_DIR, factoring.COMPOSITION, factoring.CATEGORIES = saved
    return all((factoring.CACHE_DIR / name).is_file() and (factoring.CACHE_DIR / name).read_text() == text
               for name, text in fresh.items())


@dataclass
class Generated:
    interfaces: int
    aliases: int
    constants: int


@dataclass
class SchemaTs:
    """What the grammar generated from schema.ts, and the tables faced from it."""
    generated: Generated
    extends_rows: int
    definitions: int
    category_tags: int
    declarations: int
    tables: str
    act: facts.Would | None = None


@dataclass
class Ruling:
    """One ruling the factoring records."""
    ruling: str
    why: str | None = None
    declared_in: str | None = None


@dataclass
class Family:
    """The family's file against its derivation."""
    derivation: str
    sources: list[str] = facts.named('with')
    definitions: int = 0
    snapshot: str = ''
    disagreements: list[str] | None = None
    faces: str = ''
    layers: dict[str, int] | None = None
    differs_by: str | None = None
    upstream_as_fetched: facts.Unsettled | facts.Finding | None = None   # what upstream has changed since the copy was taken, as the last fetch recorded it (issues/1054, issues/1408)
    newer_schema: facts.Unsettled | None = None   # a later lineage upstream has published
    act: facts.Would | None = None


RECORDED = tier.FETCH / 'reference' / factoring.SNAPSHOT_DIR.name   # what corpus-yoga reference fetch recorded


def as_fetched(have: dict, path: Path) -> facts.Unsettled | facts.Finding:
    """What upstream's change to its schema means for ours, the committed version judged against
    upstream's schema.json as the last fetch recorded it (issues/1054), as it is against the committed
    witness: where they agree, upstream changed wording alone; where they do not, a finding. A PR
    follows either way, and each says so (issues/1408)."""
    bad = factoring.disagreements(have, json.loads(path.read_text()), factoring.additions(), factoring.generated().constants)
    if not bad:
        return facts.Unsettled(facts.phrase('upstream has reworded its schema since our copy was taken - our schema is still right, and a PR brings the copy up to date'), 'mcp')
    return facts.Finding(facts.phrase('upstream has changed its schema since our copy was taken - {n} definition(s) of ours no longer match it, {first} the first, and a PR brings the copy and our schema up to date',
                                      n=len(bad), first=bad[0].split(':')[0]))


def newer_schema(recorded: Path) -> facts.Unsettled | None:
    """The latest lineage the last fetch found upstream publishing, where it is later than the one the
    derivation reads; None where it is not, or nothing was fetched."""
    if not (recorded / 'fetched.csv').is_file():
        return None
    with (recorded / 'fetched.csv').open(newline='') as fetched:
        latest = max((row['lineage'] for row in csv.DictReader(fetched)), default='')
    if latest <= factoring.LINEAGE:
        return None
    return facts.Unsettled(facts.phrase('upstream has published a newer schema, {latest} - ours is still right for {held}, and a PR brings the newer one in', latest=latest, held=factoring.LINEAGE), 'mcp')


@dataclass
class Reproduction:
    """What corpus-yoga mcp reproduce runs upstream's generator with, each as it is held."""
    upstream: str
    node: str
    image: str
    packages: str


REPRODUCE = tier.path('cache/mcp/reproduce')   # laid out by src/main/mcp/reproduce.sh, whose header states it


def reproduction(held: Path) -> Reproduction:
    """What the reproduction uses, read from what it holds under `held`: only upstream's own files say
    which node and which packages, so until they are fetched neither is known here."""
    unfetched = facts.phrase('not fetched yet - {reproduce} and {gate} fetch what is lacking', reproduce=spell.line('mcp', 'reproduce'), gate=spell.line('test', 'run'))
    pin = factoring.provenance()['commit']
    upstream = json.loads((factoring.SNAPSHOT_DIR / 'reference.json').read_text())['upstream']
    said = Reproduction(facts.phrase('{url} at {pin}', url=upstream, pin=pin), unfetched, unfetched, unfetched)
    files = held / 'upstream' / pin
    if files.is_dir():
        version = (files / '.nvmrc').read_text().strip().removeprefix('v')
        said.node = facts.phrase("{version}, the version upstream's .nvmrc names at that commit - run in docker, never this machine's own", version=version)
        image = held / 'image' / version
        if image.is_file():
            said.image = facts.phrase('{tag}, by its digest {digest}', tag=f'node:{version}', digest=image.read_text().strip())
        packages = held / 'packages' / version / hashlib.sha256((files / 'package-lock.json').read_bytes()).hexdigest()
        if packages.is_dir():
            said.packages = facts.phrase("as upstream's package-lock.json locks them at that commit")
    return said


@dataclass
class Status:
    ts_path: str
    ts: SchemaTs
    additions: dict[str, Ruling]  # each by the definition it is about, an addition with where in it
    overrides: dict[str, Ruling]
    uncarried: dict[str, Ruling]
    family_path: str
    reproduction: Reproduction
    family: Family | facts.Finding | None = None
    mcp: str | None = None        # the verdict

    def facts(self) -> dict:
        return {self.ts_path: self.ts, 'additions': self.additions, 'overrides': self.overrides,
                'uncarried': self.uncarried, self.family_path: self.family, 'reproduction': self.reproduction, 'mcp': self.mcp}


@dataclass
class Underivable:
    """The family's file where it cannot be derived: why, and where the parser is what it lacks,
    the act that generates it (issues/1034)."""
    mcp: facts.Finding


def _underivable(target: Path, why) -> int:
    parser = GRAMMAR_PARSER.relative_to(REPO)
    facts.say_standing(Underivable(
        facts.Finding(facts.phrase('{target} NOT derivable - {parser} is absent', target=target.relative_to(REPO), parser=parser),
                      facts.Would(spell.line('grammar', 'generate'), facts.on('absent parsers', facts.HERE, [parser.as_posix()])))
        if not GRAMMAR_PARSER.is_dir() else
        facts.Finding(facts.phrase('{target} NOT derivable - {why}', target=target.relative_to(REPO), why=why))))
    return 1


def status() -> int:
    target = _target()
    rel = target.relative_to(REPO)
    snapshot_path, snap = factoring.snapshot()
    try:
        shapes, declared = factoring.inputs()
    except AssertionError as e:                 # the parser absent, or schema.ts refused
        return _underivable(target, e)
    try:
        wanted = factoring.rendered(factoring.factored(shapes, factoring.descriptions(), declared, factoring.provenance(), factoring.unreachable(),
                                                       factoring.categories(), factoring.layer_rule(), factoring.placements(factoring.provenance()['lineage']),
                                                       factoring.additions(), factoring.generated().constants))
    except AssertionError as e:
        return _underivable(target, e)
    ts = factoring.schema_ts().relative_to(REPO)
    cache = factoring.CACHE_DIR.relative_to(REPO)
    tagged = factoring.categories()
    gen = factoring.generated()
    # the facts (issues/753, issues/759): what the grammar generated from schema.ts and the tables
    # faced from it, each ruling the factoring records, then the family's file against its
    # derivation, the verdict last
    out = Status(
        ts.as_posix(),
        SchemaTs(Generated(len(gen.interfaces), len(gen.aliases), len(gen.constants)),
                 sum(len(b) for b in declared.values()), len(declared),
                 sum(1 for t in tagged.values() if t), len(tagged),
                 tables=facts.phrase('faced under {cache}', cache=cache) if _tables_current(declared) else facts.phrase('NOT faced under {cache}', cache=cache),
                 act=None if _tables_current(declared) else facts.Would(spell.line('mcp', 'derive'), facts.on('faced tables', facts.HERE, [cache.as_posix()]))),
        additions={f'{row["definition"]} at {row["pointer"]}': Ruling(
            facts.phrase('reads {house} here, {upstream} upstream', house=row['house'] or 'nothing', upstream=row['upstream'] or 'nothing'),
            why='rsc/schema/mcp/<lineage>/mcpMessage/CHANGELOG.md') for row in factoring.additions()},
        overrides={name: Ruling(facts.phrase('extends {base} in {ts} but narrows a property of it - stands flat, since allOf cannot narrow', base=base, ts=ts))
                   for name, base in factoring.overrides(shapes, declared)},
        uncarried={union: Ruling(facts.phrase('no message carries it, since {ts} declares no {request} - stands unreachable', ts=ts, request=request),
                                 declared_in=factoring.UNREACHABLE.relative_to(REPO).as_posix())
                   for union, request in factoring.uncarried_results(shapes)},
        family_path=rel.as_posix(),
        reproduction=reproduction(REPRODUCE))
    if not target.exists():
        out.family = facts.Finding(facts.phrase('{family} absent', family=rel), facts.Would(spell.line('mcp', 'derive'), facts.on('schema families', facts.HERE, [rel.as_posix()])))
        out.mcp = facts.phrase('{family} absent', family=rel)
        facts.say_standing(out)
        return 1
    have = target.read_text()
    bad = factoring.disagreements(json.loads(have), snap, factoring.additions(), factoring.generated().constants)
    current = have == wanted
    family = Family('current' if current else 'STALE',
                    [snapshot_path.relative_to(REPO).as_posix(), ts.as_posix()],
                    len(json.loads(have).get('definitions', {})),
                    facts.phrase('agrees') if not bad else facts.phrase('{n} disagreement(s)', n=len(bad)),
                    disagreements=bad[:5] or None,
                    faces=(facts.phrase('consumer and producer faced under {cache}', cache=cache) if face.current(json.loads(have))
                           else facts.phrase('consumer and producer NOT faced under {cache}', cache=cache)),
                    layers=dict(factoring.partition(json.loads(wanted))))
    if not face.current(json.loads(have)):
        family.act = facts.Would(spell.line('mcp', 'derive'), facts.on('faced tables', facts.HERE, [cache.as_posix()]))
    fetched = RECORDED / factoring.LINEAGE
    if any((fetched / name).is_file() and (fetched / name).read_bytes() != (snapshot_path.parent / name).read_bytes() for name in (factoring.WITNESS.name, factoring.schema_ts().name)):
        family.upstream_as_fetched = as_fetched(json.loads(have), fetched / factoring.WITNESS.name)
    family.newer_schema = newer_schema(RECORDED)
    if not current:
        changed = sum(1 for l in _diff(have, wanted, rel.name, 'derivation').splitlines()
                      if l[:1] in '+-' and not l.startswith(('+++', '---')))
        family.differs_by = facts.phrase('{n} line(s)', n=changed)
        family.act = facts.Would(spell.line('mcp', 'derive'), facts.on('schema families', facts.HERE, [rel.as_posix()]))
    out.family = family
    out.mcp = facts.phrase('{family} {standing}, {agreement} with the snapshot', family=rel, standing='current' if current else 'STALE', agreement='agreeing' if not bad else 'disagreeing')
    facts.say_standing(out)
    return 0 if current and not bad else 1


def derive() -> int:
    target = _target()
    snapshot_path, snap = factoring.snapshot()
    try:
        shapes, declared = factoring.inputs()
    except AssertionError as e:                 # the parser absent, or schema.ts refused
        print('mcp: ' + facts.phrase('{target} NOT derivable - {why}', target=target.relative_to(REPO), why=e))
        return 1
    if not _tables_current(declared):
        for path in factoring.written_tables(declared, factoring.categories()):
            print(f'  ✓ {path.relative_to(REPO)}')
    try:
        wanted = factoring.rendered(factoring.factored(shapes, factoring.descriptions(), declared, factoring.provenance(), factoring.unreachable(),
                                                       factoring.categories(), factoring.layer_rule(), factoring.placements(factoring.provenance()['lineage']),
                                                       factoring.additions(), factoring.generated().constants))
    except AssertionError as e:
        print('mcp: ' + facts.phrase('{target} NOT derivable - {why}', target=target.relative_to(REPO), why=e))
        return 1
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(wanted)
        print('  ✓ ' + facts.phrase('{family} ({n} definitions)', family=target.relative_to(REPO), n=len(json.loads(wanted)['definitions'])))
        for path in face.written(json.loads(wanted)):
            print(f'  ✓ {path.relative_to(REPO)}')
        return 0
    have = target.read_text()
    if have == wanted:
        if not face.current(json.loads(have)):
            for path in face.written(json.loads(have)):
                print(f'  ✓ {path.relative_to(REPO)}')
        return 0                      # current means no write and nothing said (L1)
    # The mint (issues/583): the diff, then the next version in place of this one. Two
    # file operations, no git - the commit is the user's act, and git reads the
    # rename by similarity as it would after git mv.
    minted = _successor(target)
    rel, minted_rel = target.relative_to(REPO), minted.relative_to(REPO)
    sys.stdout.write(_diff(have, wanted, str(rel), str(minted_rel)))
    minted.write_text(wanted)
    target.unlink()
    for path in face.written(json.loads(wanted)):
        print(f'  ✓ {path.relative_to(REPO)}')
    print('  ✓ ' + facts.phrase('{minted} minted in place of {family} ({n} definitions) - write its {section} section in {changelog} (the commit gate holds schema.changelog_narrative)',
                                  minted=minted_rel, family=rel, n=len(json.loads(wanted)['definitions']), section=minted.stem,
                                  changelog=f'{factoring.FAMILY_DIR.relative_to(REPO)}/CHANGELOG.md'))
    return 0


def main():
    parser = command_parser('mcp')  # generated from the declaration (issues/476)
    args = parser.parse_args()
    if args.verb == 'derive':
        code = derive()
        facts.report(None, facts.act('mcp', 'derive') + ': ' + ('DONE - ' + facts.phrase('the derivations are current') if code == 0
                                           else 'NOT DONE - ' + facts.phrase('a derivation failed; the line above names it')))
        sys.exit(code)
    if args.verb == 'reproduce':
        script = str(REPO / 'src/main/mcp/reproduce.sh')
        os.execv(script, [script])
    sys.exit(status())


if __name__ == '__main__':
    main()
