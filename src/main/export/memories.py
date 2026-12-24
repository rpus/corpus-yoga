"""
memories.py — accumulate every distinct chat-memory state into the
durable library, and project the accumulated timeline to markdown.

Bulk exports are the ONLY log of chat memories, and the memory document is a
mutable rolling summary — rewritten, and lossy, between exports. Conversations
accumulate by uuid (identity stable, ordinals drift); memory snapshots are
versions of ONE document, so here snapshot time IS the identity — the dual
keying (cf. library.py):

    data/output/memories/<batch snapshot time, ISO-8601 UTC>.json   (verbatim memories.json)

Per pipeline collate, every batch's archived memory state (cache/pipeline/run/claude/chat/bulk-export/<batch>/memories/,
written by archive_components.py) is deposited under its batch timestamp unless
the nearest earlier deposit already carries identical content — so an unchanged
memory costs nothing, a rewrite is preserved forever, and a reverted-then-back
document redeposits honestly. Deposits are never modified or removed; they
outlive their batches, which is the point: once a batch's memory state is
deposited, the batch's memories-divergence no longer blocks its deletion
(the export's measure, atoms.py, stays unprejudiced — the deposit report
here is the licence, not a carve-out there).

The projection renders every deposit to data/output/markdown/claude/chat/memories/<stamp>.md (this
stage owns that subtree). The memory content is already markdown inside the
JSON string, so this is an unwrap, not a transformation — the served corpus
gains a diffable timeline of what claude.ai believed about the user at each
export.

Usage (a step of the export collate's tail, src/main/export/run.sh's run_tail, after the per-batch steps):
    src/run_python_script.sh src/main/export/memories.py \
      [--memories-output data/output/memories] \
      [--markdown data/output/markdown/claude/chat/memories]
"""
import csv
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from vintage import export_time
from accumulate import accumulate  # the one deposit rule (issues/22)
import facts  # the one printer of a status's facts (issues/753)
from markdown_projection import deposit as deposit_files
from declared_parser import command_parser
import corpus
import tier  # the repository root, which corpus-yoga hands every run (issues/1173)

REPO_ROOT = tier.REPO
# renamed on import: this file's own deposit() puts memory STATES into the
# library; the shared one puts rendered FILES into a directory (pull/426)

REPO = tier.REPO


def stamp_vintages() -> list[dict]:
    """Deposit-filename formats AS DATA: rsc/naming/memory_deposit_vintages.csv
    (id, status, pattern, strptime, note). The 'current' row's strptime is the
    one authority for writing stamps; legacy rows are recognised and normalised."""
    with open(REPO / 'rsc' / 'naming' / 'memory_deposit_vintages.csv') as f:
        return list(csv.DictReader(f))


def current_stamp_fmt() -> str:
    return next(v['strptime'] for v in stamp_vintages() if v['status'] == 'current')


def normalise_stamps(lib_dir: Path) -> int:
    """Heal legacy-vintage deposit filenames to the current format (no migrations,
    only normalisations — running this on a current store is silence). The
    snapshot time IS the identity, preserved exactly under reformatting; a rename
    collision with identical content drops the duplicate file, a differing one is
    a loud CONFLICT left in place."""
    vintages = stamp_vintages()
    fmt = current_stamp_fmt()
    conflicts = 0
    for f in sorted(lib_dir.glob('*.json')) if lib_dir.is_dir() else []:
        v = next((v for v in vintages if re.match(v['pattern'], f.stem)), None)
        if v is None or v['status'] == 'current':
            continue
        t = datetime.strptime(f.stem, v['strptime']).replace(tzinfo=timezone.utc)
        dest = f.with_name(t.strftime(fmt) + '.json')
        if dest.exists():
            if dest.read_text() == f.read_text():
                f.unlink()
                print(f'  {f.name}: ' + facts.phrase('duplicate of {name} - dropped', name=dest.name))
            else:
                conflicts += 1
                print('  ✗ CONFLICT: ' + facts.phrase('{a} and {b} differ - both left in place', a=f.name, b=dest.name))
        else:
            f.rename(dest)
            print('  ' + facts.phrase('{file} ({vintage}) renamed to {dest}', file=f.name, vintage=v['id'], dest=dest.name))
    return conflicts


def memory_states(gen_root):
    """[(stamp, batch name, verbatim text)] for every batch with an archived memory,
    in snapshot-time order."""
    fmt = current_stamp_fmt()
    states = []
    for d in sorted(gen_root.glob('data-*')):
        f = d / 'memories' / 'memories.json'
        t = export_time(d.name)
        if not f.exists() or t is None:
            continue
        stamp = t.astimezone(timezone.utc).strftime(fmt)
        states.append((stamp, d.name, f.read_text()))
    return sorted(states)


def deposit(states, lib_dir):
    """Deposit each state under its stamp unless the nearest earlier deposit is
    identical, via the shared CALCULUS accumulate rule (accumulate.py). Existing
    deposits are immutable; a same-stamp content mismatch is a CONFLICT, reported
    loudly and left alone. normalise_stamps first heals legacy filenames so the
    stamp comparison sees one vintage."""
    lib_dir.mkdir(parents=True, exist_ok=True)
    conflicts = normalise_stamps(lib_dir)
    for stamp, batch, text in states:
        result = accumulate(lib_dir, stamp, text, suffix='.json')
        if result == 'conflict':
            conflicts += 1
            status = '✗ CONFLICT: ' + facts.phrase('deposit exists with different content - investigate')
        elif result == 'deposited':
            status = '✓ ' + facts.phrase('deposited (new)')
        else:
            status = facts.phrase('unchanged - no new deposit')
        print(f'  {batch}: memory state {stamp} {status}')
    deposits = sorted(lib_dir.glob('*.json'))
    print('data/output/memories: ' + facts.phrase('{n} deposit(s)', n=len(deposits)))
    return deposits, conflicts


def field(value) -> list[str]:
    """A deposit's field as markdown lines: a string as itself; memory files, each under a heading
    of its path and the time it was updated, its content as the deposit holds it; any other value
    as JSON in a fence."""
    if isinstance(value, str):
        return [value.rstrip(), '']
    if isinstance(value, list) and value and all(isinstance(f, dict) and {'path', 'content'} <= f.keys() for f in value):
        lines = []
        for f in value:
            lines += [f"### {f['path']}" + (f" - updated {f['updated_at']}" if f.get('updated_at') else ''), '', str(f['content']).rstrip(), '']
        return lines
    return ['```json', json.dumps(value, indent=2, ensure_ascii=False), '```', '']


def rendered(deposits) -> dict[str, str]:
    """Each deposit's markdown, by the name it is written under, <stamp>.md. Sections appear only
    where the format forces them (several accounts, several memory fields)."""
    files = {}
    for f in deposits:
        data = json.loads(f.read_text())
        # both eras deposit one account's object: the pre-manifest snapshots wrapped it
        # in a single-element array, the manifest era ships it bare - one rule reads both
        accounts = data if isinstance(data, list) else [data]
        out = [f'# Claude memory — {f.stem}', '']
        for a in accounts:
            if len(accounts) > 1:
                out += [f'## account {a.get("account_uuid", "?")[:8]}', '']
            fields = {k: v for k, v in a.items() if k != 'account_uuid'}
            for name, value in sorted(fields.items()):
                if len(fields) > 1:
                    out += [f'## {name}', '']
                out += field(value)
        files[f'{f.stem}.md'] = '\n'.join(out).rstrip() + '\n'
    return files


def render(deposits, out_dir):
    """Write each deposit's markdown into out_dir. Reconciles rather than wiping (folder.reconcile):
    a deposit's markdown never changes once written, so a re-run rewrites nothing - silence on
    disk, no iCloud churn."""
    deposit_files(out_dir, rendered(deposits), f'{len(deposits)} memory snapshot(s)',
                  because='its deposit is gone')


def unrendered(store: Path, markdown: Path) -> int:
    """How many files the rendering would write or remove in markdown: each deposit in store whose
    markdown is absent or holds other text, and each markdown file no deposit gives."""
    files = rendered(sorted(store.glob('*.json'))) if store.is_dir() else {}
    standing = {p.name: p for p in markdown.glob('*.md')} if markdown.is_dir() else {}
    return (sum(1 for name, text in files.items() if name not in standing or standing[name].read_text() != text)
            + sum(1 for name in standing if name not in files))


def stores() -> tuple[Path, Path]:
    """The deposit store and the markdown the rendering writes, where the declaration places them."""
    args = command_parser('memories').parse_args([])
    return tier.DATA_ROOT / args.memories_output, tier.DATA_ROOT / args.markdown


@dataclass
class Memories:
    deposits: int
    store: str = facts.named('in')
    memory_states_in_the_cache: int = 0
    unread: facts.Unsettled | None = None


@dataclass
class Status:
    memories: Memories


def status(memories_output: Path) -> int:
    """The bare-noun default: show current state, write nothing. Reports how many
    deposits the store already holds and how many memory states sit in the cache
    awaiting a deposit."""
    n = len(list(memories_output.glob('*.json'))) if memories_output.is_dir() else 0
    states = memory_states(corpus.store_cache('export'))
    owed = corpus.run_owed('export')
    store = memories_output.relative_to(REPO) if memories_output.is_relative_to(REPO) else memories_output
    facts.say_standing(Status(Memories(n, store.as_posix(), len(states),
                                        unread=facts.Unsettled(owed, 'memories') if owed else None)))
    return 0


def deposit_all(memories_output: Path, markdown: Path) -> int:
    """The verb: deposit every distinct chat-memory state verbatim into the durable
    store (content-deduplicated against the nearest earlier deposit; deposits are
    immutable and outlive their batches), then render the diffable markdown timeline.
    Free, local, idempotent (L1) — the only path here that writes. An export whose run is owed
    stops it: its memory would be passed over without a word (issues/1338)."""
    if owed := corpus.run_owed('export'):
        facts.report(None, facts.act('memories', 'deposit') + ': NOT DONE - ' + owed)
        return 1
    cache = corpus.store_cache('export')
    states = memory_states(cache)
    if not states:
        facts.report(None, facts.act('memories', 'deposit') + ': DONE - ' + facts.phrase('no archived memory states under {cache}; nothing to accumulate',
                                                                      cache=cache.relative_to(REPO) if cache.is_relative_to(REPO) else cache))
        return 0
    deposits, conflicts = deposit(states, memories_output)
    render(deposits, markdown)
    facts.report(None, facts.act('memories', 'deposit') + f': {"NOT DONE" if conflicts else "DONE"} - ' + facts.phrase('{n} deposit(s)', n=len(deposits))
                 + ('; ' + facts.phrase('{n} CONFLICT(S), each left in place', n=conflicts) if conflicts else ''))
    return 1 if conflicts else 0


def main():
    args = command_parser('memories').parse_args()  # whole surface declared (issues/476, issues/477)
    if args.verb == 'deposit':
        return deposit_all(Path(args.memories_output), Path(args.markdown))
    # bare → status (read-only)
    return status(Path(args.memories_output))


if __name__ == '__main__':
    sys.exit(main())
