"""
metamodel.py — per-schema definition catalogues, candidates for rsc/metamodel/metamodel.json.
Output: cache/metamodel/derive/catalogue/<family's address under rsc/schema>/v{N}.json for each
versioned schema, keyed as rsc/metamodel/metamodel.json keys a family (issues/672), so two providers'
families of one name are two catalogues. rsc/metamodel/metamodel.json is hand-curated from these.

`metamodel` is a NOUN: the catalogues. A bare invocation shows their current state and
writes nothing (so there is no `status` verb — the bare noun IS the status). Only
the `derive` verb writes: it brings cache/metamodel/derive into agreement with the schemas, and
re-running is silence (L1).

Usage:
    corpus-yoga metamodel         # status: which catalogues exist under cache/metamodel/derive/catalogue/
    corpus-yoga metamodel derive    # (re-)generate every catalogue to agree with the schemas, and
                              # remove each one no schema version derives
"""

import re
from dataclasses import dataclass
from pathlib import Path

from catalogue import generate
from curation import (JOIN_PATH_COLUMNS, documented, rejected, edge_queue,
                            orphan_entries, coverage_gaps, unrecorded_collisions,
                            shared_name_candidates, identity_violations, emptiness_violations, existence_violations, agreement_violations,
                            worksheet_rows, accept_shared_name, reject_shared_name)
import tier  # the tiers, one home (issues/702)
import corpus
import facts  # the one printer of a status's facts (issues/753)
import spell
from declared_parser import command_parser

REPO = tier.REPO

REPO_ROOT  = tier.REPO
SCHEMA_DIR = REPO_ROOT / 'rsc' / 'schema'
OUT_DIR    = tier.verb_cache('metamodel', 'derive')


def _sorted_versions(schema_dir: Path) -> list[Path]:
    return sorted(
        schema_dir.glob('v*.json'),
        key=lambda f: [int(x) for x in re.findall(r'\d+', f.stem)]
    )


CATALOGUE_DIR = OUT_DIR / 'catalogue'


def _catalogues() -> list[tuple[str, Path, Path]]:
    """(family name, schema-version file, its catalogue) for every versioned schema — the
    inventory that `derive` writes and `status` reports, so the two can never disagree.
    The catalogue sits at the family's address under rsc/schema (issues/672)."""
    out = []
    for schema_dir in sorted({v.parent for v in SCHEMA_DIR.rglob('v*.json')}):
        for version in _sorted_versions(schema_dir):
            out.append((schema_dir.name, version,
                        CATALOGUE_DIR / schema_dir.relative_to(SCHEMA_DIR) / version.name))
    return out


def _underived() -> list[Path]:
    """Every file under the catalogue tree that no schema version derives: a version a
    mint renamed away, a family that moved or retired."""
    derived = {target for _, _, target in _catalogues()}
    return sorted(f for f in CATALOGUE_DIR.rglob('*') if f.is_file() and f not in derived)


@dataclass
class Undisposed:
    """A shared type the curation owes a disposal: what stands of it, and the file that holds
    the disposal - a curation no verb makes."""
    standing: str
    decided_in: list[str]


@dataclass
class Table:
    """The disposal loop of rsc/metamodel/metamodel.json, in numbers, then each item it owes."""
    documented: int
    rejected: int
    obligated: int = facts.named('obligated by join and undisposed')
    documented_but_ungrounded: int = 0
    documented_incompletely: int = 0
    gates: str | None = None
    undisposed: dict[str, Undisposed] | str = 'none'   # each by the type's name
    ungrounded: dict[str, Undisposed] | str = 'none'
    incomplete: dict[str, Undisposed] | str = 'none'


@dataclass
class Join:
    """The standing of rsc/metamodel/join.csv: the shared names' disposal, each row that no
    longer holds, and whether the claims the corpus decides were checked against one."""
    collisions: facts.Finding | None
    shared_names: str | None
    rows: dict[str, facts.Finding]
    corpus_edges: str | facts.Unsettled

    def facts(self) -> dict:
        found = self.collisions
        return {'FAIL': found.FAIL if found is not None else None, 'act': found.act if found is not None else None,
                'shared names': self.shared_names, **self.rows, 'emptiness and existence edges': self.corpus_edges}


def curation_report() -> tuple[Table, Join]:
    """Both disposal loops, in numbers (issues/19; curation.py): the step
    that used to read 'update metamodel.json if needed' now reports whether it IS
    needed. Loop 1 is leisurely (name collisions awaiting a join edge or a
    shrug — no gate pressure); loop 2 blocks (shared-type edges obligate
    metamodel.json, gated per type by `corpus-yoga test run`'s check_metamodel_obligations)."""
    queue = edge_queue()
    orphans = orphan_entries()
    gaps = coverage_gaps()
    table = Table(
        len(documented()), len(rejected()), len(queue), len(orphans), len(gaps),
        gates=facts.phrase('corpus-yoga test run holds each as check_metamodel_obligations') if queue or orphans or gaps else None,
        undisposed={'/'.join(sorted(names)): Undisposed(
            facts.phrase('join row(s) {rows}', rows=', '.join(map(str, rows))),
            ['rsc/metamodel/metamodel.json', 'rsc/metamodel/rejected.txt'])
            for names, rows in sorted(queue.items(), key=lambda kv: sorted(kv[0]))} or 'none',
        ungrounded={name: Undisposed(facts.phrase('documented with no grounding join edge'),
                                     ['rsc/metamodel/join.csv', 'rsc/metamodel/metamodel.json']) for name in orphans} or 'none',
        incomplete={name: Undisposed(facts.phrase('occurrences omit data famil(y/ies) its edge asserts - {families}', families=', '.join(fams)),
                                     ['rsc/metamodel/metamodel.json']) for name, fams in sorted(gaps.items())} or 'none')
    shared = unrecorded_collisions()
    collisions = None
    if shared:
        collisions = facts.Finding(
            facts.phrase('{n} definition name(s) appear in two or more schema families with no row recording whether the definitions are one shared type or mere namesakes', n=len(shared)),
            facts.Would(spell.line('metamodel', 'list-candidates'), {'shared names': len(shared)}))
    rows: dict[str, facts.Finding] = {}
    for line, kind, cells in identity_violations():
        rows[f'row {line} ({kind})'] = facts.Finding(
            facts.phrase('no longer holds at latest - {cells}', cells=cells),
            facts.Would(spell.line('metamodel', 'list-candidates'), {f'row {line}': 1}))
    corpus_roots = (tier.DATA / 'input' / 'claude' / 'chat' / 'API-capture',
                    corpus.store_cache('export'))
    if any(r.is_dir() for r in corpus_roots):
        for line, kind, cell, datum in emptiness_violations(REPO_ROOT):
            rows[f'row {line} ({kind})'] = facts.Finding(
                facts.phrase('falsified by the corpus - {cell} carries a value in {datum}', cell=cell, datum=datum),
                facts.Would(spell.line('metamodel', 'list-candidates'), {f'row {line}': 1}))
        for line, kind, cell, datum in existence_violations(REPO_ROOT):
            rows[f'row {line} ({kind})'] = facts.Finding(
                facts.phrase('falsified by the corpus - the field of {cell} stands at the same place in {datum} and in the bulk export', cell=cell, datum=datum),
                facts.Would(spell.line('metamodel', 'list-candidates'), {f'row {line}': 1}))
        for line, kind, cell, datum, held in agreement_violations(REPO_ROOT):
            rows[f'row {line} ({kind})'] = facts.Finding(
                facts.phrase('falsified by the corpus - {cell} differs between {held} and the bulk export at {datum}', cell=cell, datum=datum, held=held),
                facts.Would(spell.line('metamodel', 'list-candidates'), {f'row {line}': 1}))
        checked = facts.phrase('checked against the corpus')
    else:
        checked = facts.Unsettled(facts.phrase('unchecked - no API-capture or export corpus in this room'), 'metamodel')
    return table, Join(collisions, None if shared else facts.phrase('every cross-family shared name disposed'), rows, checked)


def derive() -> None:
    """The verb: bring cache/metamodel/derive into agreement with the schemas by (re-)generating
    every catalogue. Idempotent (L1) — the ONLY path here that writes."""
    written = removed = 0
    for name, schema, target in _catalogues():
        target.parent.mkdir(parents=True, exist_ok=True)
        text = generate(name, schema)
        if target.exists() and target.read_text() == text:
            continue   # content-keyed (issues/494): current means no write
        target.write_text(text)
        written += 1
        print(f'  ✓ {target.relative_to(REPO_ROOT)}')
    for stale in _underived():
        stale.unlink()
        removed += 1
        print(f'  removed {stale.relative_to(REPO_ROOT)} - no schema version derives it')
    for directory in sorted((d for d in CATALOGUE_DIR.rglob('*') if d.is_dir()), reverse=True):
        if not any(directory.iterdir()):
            directory.rmdir()
    render_collision_worksheet()
    # the findings are status's (bare corpus-yoga metamodel): a derive writes, and what an act
    # reports (issues/876, issues/896) is its effect line
    facts.report(None, facts.act('metamodel', 'derive') + ': DONE - ' + facts.phrase('{written} catalogue(s) written, {removed} removed', written=written, removed=removed))


def render_collision_worksheet() -> None:
    """The leisurely queue as a worksheet (machine proposes, human disposes):
    one pre-filled join row per undisposed SHARED NAME, the relationship
    cell blank except where structural equality makes 'identical' a mechanical
    proposal. Rendered by derive beside the catalogues it derives from."""
    import csv, io
    rows = shared_name_candidates()
    path = OUT_DIR / 'shared_name_candidates.csv'
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=['name', 'families',
                                             *JOIN_PATH_COLUMNS,
                                             'relationship', 'note'])
    writer.writeheader()
    writer.writerows(rows)
    if path.exists() and path.read_bytes() == buf.getvalue().encode():
        return   # content-keyed (issues/494): current means no write and nothing said
    path.write_bytes(buf.getvalue().encode())   # bytes: csv's CRLF must survive the compare
    proposed = sum(1 for r in rows if r['relationship'])
    print(f'  ✓ cache/metamodel/derive/shared_name_candidates.csv ({len(rows)} undisposed, '
          f'{proposed} with a machine proposal)')


@dataclass
class Catalogue:
    present: str                  # the catalogues the cache holds, of those the schema tree derives
    underived: str | None = None
    not_yet_projected: int | None = None


@dataclass
class Status:
    catalogue: Catalogue = facts.named('cache/metamodel/derive/catalogue')
    table: Table = facts.named('rsc/metamodel/metamodel.json')
    join: Join = facts.named('rsc/metamodel/join.csv')


def status() -> None:
    """The bare-noun default: show current state, write nothing. Reports which
    catalogues cache/metamodel/derive/ already holds and which a derive would still mint,
    offering no act: the catalogues are a reading aid for a schema mint, which an agent
    makes in its worktree (rsc/schema/WORKFLOW.md), then the metamodel.json disposal queue."""
    present, missing = [], []
    for _name, _schema, target in _catalogues():
        (present if target.exists() else missing).append(str(target.relative_to(CATALOGUE_DIR)))
    total = len(present) + len(missing)
    underived = _underived()
    # the count is the fact; 52 derivable filenames were the mumble - the
    # names are exactly the schema tree's, and derive mints them all
    table, join = curation_report()
    facts.say_standing(Status(
        Catalogue(f'{len(present)}/{total}',
                  underived=facts.phrase('{n} file(s) no schema version derives', n=len(underived)) if underived else None,
                  not_yet_projected=len(missing) or None),
        table, join))


def list_candidates() -> None:
    """The disposal queue with its three feeders (issues/470), each row naming its
    disposal: undisposed shared names (the worksheet, re-rendered fresh),
    falsified identity edges, and corpus-falsified emptiness and existence edges."""
    render_collision_worksheet()
    rows = shared_name_candidates()
    for row in rows:
        verdict = (facts.phrase('accept adopts {relationship}', relationship=repr(row['relationship'])) if row['relationship']
                   else facts.phrase('no machine proposal - judge the kind by hand'))
        print(f"  {row['name']} ({row['families']}) - {verdict}")
    print(facts.phrase('{n} undisposed shared name(s) - dispose each with corpus-yoga metamodel accept <name> or corpus-yoga metamodel reject <name> --reason <why> (--all disposes the queue as read)', n=len(rows)))
    for line, kind, cells in identity_violations():
        print('  falsified identity edge: ' + facts.phrase('row {line} ({kind}) - {cells} - re-judge the kind in rsc/metamodel/join.csv or restore the identity', line=line, kind=kind, cells=cells))
    corpus_roots = (tier.DATA / 'input' / 'claude' / 'chat' / 'API-capture',
                    corpus.store_cache('export'))
    if any(r.is_dir() for r in corpus_roots):
        for line, kind, cell, datum in emptiness_violations(REPO_ROOT):
            print('  falsified emptiness edge: ' + facts.phrase('row {line} ({kind}) - {cell} carries a value in {datum} - re-judge the kind in rsc/metamodel/join.csv', line=line, kind=kind, cell=cell, datum=datum))
        for line, kind, cell, datum in existence_violations(REPO_ROOT):
            print('  falsified existence edge: ' + facts.phrase('row {line} ({kind}) - the field of {cell} stands at the same place in {datum} and in the bulk export - re-judge the kind in rsc/metamodel/join.csv', line=line, kind=kind, cell=cell, datum=datum))
        for line, kind, cell, datum, held in agreement_violations(REPO_ROOT):
            print('  falsified agreement edge: ' + facts.phrase('row {line} ({kind}) - {cell} differs between {held} and the bulk export at {datum} - re-judge the kind in rsc/metamodel/join.csv', line=line, kind=kind, cell=cell, datum=datum, held=held))
    else:
        print('  emptiness, existence and agreement edges: ' + facts.phrase('unchecked - no API-capture or export corpus in this room'))


def _disposal_rows(parser, args):
    """The queue the disposal acts on: the worksheet as read, refused when it is
    absent or moved since rendering - re-render with corpus-yoga metamodel derive."""
    rows = worksheet_rows()
    if rows is None:
        parser.error(facts.phrase('the worksheet is absent or stale against the schemas - run corpus-yoga metamodel derive, read it, then dispose'))
        raise SystemExit(2)   # parser.error exits; stated for the type checker
    if args.all:
        return rows
    match = [r for r in rows if r['name'] == args.name]
    if not match:
        parser.error(facts.phrase('{name} is not in the queue - corpus-yoga metamodel list-candidates names it', name=args.name))
    return match


def main():
    parser = command_parser('metamodel')  # generated from the declaration (issues/476)
    args = parser.parse_args()
    if args.verb == 'derive':
        derive()
    elif args.verb == 'list-candidates':
        list_candidates()
    elif args.verb in ('accept', 'reject'):
        # exactly one of --all and a name: the flag disposes the queue as read,
        # the positional disposes one shared name (the indexing precedent)
        if args.all == bool(args.name):
            parser.error(facts.phrase('{verb} takes a <name> or --all, not both and not neither', verb=args.verb))
        from datetime import date
        today = date.today().isoformat()
        disposed = refused = 0
        for row in _disposal_rows(parser, args):
            if args.verb == 'accept':
                added, line = accept_shared_name(row, today)
            else:
                added, line = True, reject_shared_name(row, args.reason, today)
            print(line)
            disposed += added
            refused += not added
        render_collision_worksheet()
        facts.report(None, facts.act('metamodel', args.verb) + ': DONE - ' + facts.phrase('{n} shared name(s) {verb}ed, {refused} refused', n=disposed, verb=args.verb, refused=refused))
    else:
        # bare → status (read-only); only the verbs above write
        status()


if __name__ == '__main__':
    main()
