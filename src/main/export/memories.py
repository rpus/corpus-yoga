"""
memories.py - keep every distinct chat-memory state, and render the kept timeline
to markdown.

Bulk exports are the ONLY log of chat memories, and the memory document is a
mutable rolling summary - rewritten, and lossy, between exports. Conversations
accumulate by uuid (identity stable, ordinals drift); memory snapshots are
versions of ONE document, so here snapshot time IS the identity - the dual
keying (cf. library.py):

    data/input/claude/chat/memory-state/<export snapshot time, ISO-8601 UTC>.json   (verbatim memories.json)

corpus-yoga export deposit, and corpus-yoga export capture once it has fetched an export, stage the
memory state of each export the store or the stage holds, under its export's time, unless the
nearest earlier deposit already carries identical content (accumulate.py) - so an unchanged memory
costs nothing, a rewrite is preserved forever, and a reverted-then-back document deposits honestly.
corpus-yoga export promote takes the state into the store beside the export (issues/1350). A deposit outlives its export, which is the point: once an export's
memory state is held, that state no longer keeps the export (atoms.py).

render writes each held deposit's markdown to data/output/markdown/claude/chat/memories/<stamp>.md
and owns that directory. The memory content is already markdown inside the JSON string, so this
is an unwrap, not a transformation - the served corpus gains a diffable timeline of what claude.ai
believed about the user at each export. It is a step of the export collate's tail
(src/main/export/run.sh's run_tail).

Usage (bare = status; render writes):
    src/run_python_script.sh src/main/export/memories.py [render] [--bulk-export <dir>] [--memory-state <dir>] [--markdown <dir>]
"""
import json
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import accumulate  # the one deposit rule (issues/22)
import facts  # the one printer of a status's facts (issues/753)
import spell  # the one speller of a command line
import tier  # the repository root, which corpus-yoga hands every run (issues/1173)
from declared_parser import command_parser
from markdown_projection import deposit as deposit_files

REPO = tier.REPO
SUFFIX = '.json'
FORMER = 'data/output/memories'   # where rsc/migration/1350.sh finds the states an earlier collate deposited


def exports_in(*roots: Path) -> list[Path]:
    """Every bulk export under the roots."""
    return [d for root in roots if root.is_dir() for d in sorted(root.glob('data-*')) if d.is_dir()]


def states_of(export: Path) -> list[tuple[str, str]]:
    """The export's one memory state, verbatim, at the top of the store; none where it holds none."""
    f = export / 'memories.json'
    return [('', f.read_text())] if f.is_file() else []


def staged_beside(held: Path) -> Path:
    """Where a deposit into the store at `held` is staged: the same address under the stage's input."""
    return tier.STAGE_INPUT / held.relative_to(tier.DATA / 'input')


def store() -> Path:
    """The memory deposit store, where the declaration places it."""
    return tier.path(command_parser('memories').parse_args([]).memory_state)


def unheld(held: Path) -> list[Path]:
    """Each state standing at the former address that the store does not hold under its stamp."""
    return [f for f in accumulate.deposits_in(tier.path(FORMER), suffix=SUFFIX)
            if not (held / f.name).is_file() or (held / f.name).read_text() != f.read_text()]


def stage(exports: list[Path]) -> tuple[Counter, list[str]]:
    """Stage each export's memory state that neither the store nor the stage holds: how many fell
    each way, and each conflict's address, named here and left in place."""
    held = store()
    fell, conflicts = accumulate.stage(exports, states_of, held=held, staged=staged_beside(held), suffix=SUFFIX)
    for address in conflicts:
        print(f'  ✗ CONFLICT {address}: ' + facts.phrase('a deposit of that stamp holds other content - investigate'))
    return fell, conflicts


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
    return store(), tier.path(command_parser('memories').parse_args([]).markdown)


@dataclass
class Memories:
    deposits: int
    store: str = facts.named('in')
    staged: int = 0
    act: facts.Would | None = None     # the deposit, where an export holds a state no deposit does


@dataclass
class Status:
    memories: Memories


def undeposited(exports: list[Path], held: Path, staged: Path) -> Counter[str]:
    """How many exports hold a memory state that no deposit, held or staged, does, by the path the
    exports of each tier are counted under (issues/1326)."""
    kept = {f.read_text() for store in (held, staged) for f in store.glob(f'*{SUFFIX}')}
    return Counter(f'{_shown(export.parent)}/data-*/' for export in exports for _folder, text in states_of(export) if text not in kept)


def status(exports: list[Path], held: Path, staged: Path) -> int:
    """The bare-noun default: show current state, write nothing. The deposit is offered where it would act."""
    import deposit   # which imports this module
    owed = undeposited(exports, held, staged) if not deposit.unmigrated() else None
    facts.say_standing(Status(Memories(len(list(held.glob(f'*{SUFFIX}'))), _shown(held), len(list(staged.glob(f'*{SUFFIX}'))),
                                       facts.Would(spell.line('export', 'deposit'), facts.on_paths(owed)) if owed else None)))
    return 0


def _shown(path: Path) -> str:
    return (path.relative_to(REPO) if path.is_relative_to(REPO) else path).as_posix()


def render_all(held: Path, markdown: Path) -> int:
    """The collate's step: the held deposits' markdown timeline. Free, local, idempotent (L1). While a
    state stands at the former address that the store does not hold, nothing is written: its markdown
    would be pruned."""
    if (left := unheld(held)):
        facts.report(None, facts.act('memories', 'render') + ': NOT DONE - '
                     + facts.phrase('nothing written; {n} state(s) no store holds, which {act} moves there', n=len(left), act=spell.line('migration', 'apply')))
        return 1
    deposits = accumulate.deposits_in(held, suffix=SUFFIX)
    render(deposits, markdown)
    facts.report(None, facts.act('memories', 'render') + ': DONE - ' + facts.phrase('{n} deposit(s) rendered', n=len(deposits)))
    return 0


def main():
    args = command_parser('memories').parse_args()  # whole surface declared (issues/476, issues/477)
    held = tier.path(args.memory_state)
    if args.verb == 'render':
        return render_all(held, tier.path(args.markdown))
    exports, staged = exports_in(tier.path(args.bulk_export), staged_beside(tier.path(args.bulk_export))), staged_beside(held)
    return status(exports, held, staged)


if __name__ == '__main__':
    sys.exit(main())
