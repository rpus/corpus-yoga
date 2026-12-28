"""
summaries.py - keep every distinct conversation summary, and render the kept readings beside
the conversations.

The summary is a per-snapshot oracle READING of a conversation (a nondeterministic
emission: the same transcript has been observed to re-read differently - No 99,
two exports ten hours apart, identical updated_at), carried by every bulk export
and every browser capture, and lossy between snapshots: the backend regenerates it
at will, exports supersede each other, captures refresh in place. Each distinct
reading is deposited once, so exports and captures may churn while no
reading is ever lost - and the export's measure (atoms.py) reads the deposits
as the summaries' unconditional licence.

    data/input/claude/chat/summary-reading/<conversation uuid>/<export snapshot time>.md   (the reading, verbatim)

corpus-yoga export capture stages each reading of the export it fetched, and corpus-yoga export
deposit those of each export held or staged, that the nearest earlier deposit of its conversation
does not carry (accumulate.py), so a re-stamped unchanged reading costs nothing
while a genuine return still records. corpus-yoga export promote takes the readings into the store beside the export (issues/1350).

render, a step of the export collate's tail, writes data/output/markdown/claude/chat/summaries/:
  <conversation-stem>/          # stem matches data/output/markdown/claude/chat/conversations/<stem>.md,
                                # so a folder follows its conversation when ordinals renumber
    index.md                    # the map: uuid, conversation link, one line per reading
    <export-ts>.md              # each held reading, named by the FIRST export exhibiting it
    browser-capture.md          # the live capture's reading, only while no held reading is it
Everything there is remade from data/input - L1: re-running is silence on disk. Where a reading
stands there that the store does not hold, the render names it and writes nothing.

Usage (bare = status; render writes):
    src/run_python_script.sh src/main/export/summaries.py [render] [--summary-reading <dir>] [--export-cache <dir>] \\
      [--api-capture <dir>] [--conversations-output <dir>] [--summaries-output <dir>]
"""
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import accumulate  # the one deposit rule (issues/22)
import facts  # the one printer of a status's facts (issues/753)
import spell  # the one speller of a command line
import tier  # the repository root, which corpus-yoga hands every run (issues/1173)
from declared_parser import command_parser
from markdown_projection import REPO, find_api_json
from memories import staged_beside

SUFFIX = '.md'
INDEX, CAPTURED = 'index.md', 'browser-capture.md'   # what a rendered folder holds beside its readings


def stems_by_uuid(conversations_output: Path):
    """{uuid: (stem, title)} from the projected conversation files' frontmatter —
    the current presentation names, so summary folders ride the same renumbering."""
    out = {}
    for f in sorted(conversations_output.glob('*.md')) if conversations_output.is_dir() else []:
        head = f.read_text()[:600]
        u = re.search(r'^uuid: ([0-9a-f-]{36})$', head, flags=re.M)
        t = re.search(r'^# (.+)$', head, flags=re.M)
        if u:
            out[u.group(1)] = (f.stem, t.group(1) if t else f.stem)
    return out


def readings_of(export: Path) -> list[tuple[str, str]]:
    """Each conversation's summary the export holds, by the conversation's uuid; an empty one is no reading."""
    f = export / 'conversations.json'
    data = json.loads(f.read_text()) if f.is_file() else []
    return [(c['uuid'], c['summary']) for c in (data if isinstance(data, list) else []) if c.get('uuid') and c.get('summary')]


def store() -> Path:
    """The summary deposit store, where the declaration places it."""
    return tier.path(command_parser('summaries').parse_args([]).summary_reading)


def output() -> Path:
    """Where the readings are rendered, where the declaration places it."""
    return tier.path(command_parser('summaries').parse_args([]).summaries_output)


def stage(exports: list[Path]) -> tuple[Counter, list[str]]:
    """Stage each export's readings that neither the store nor the stage holds: how many fell
    each way, and each conflict's address, named here and left in place."""
    held = store()
    fell, conflicts = accumulate.stage(exports, readings_of, held=held, staged=staged_beside(held), suffix=SUFFIX)
    for address in conflicts:
        print(f'  ✗ CONFLICT {address}: ' + facts.phrase('the deposit of that stamp differs from this reading - left untouched; investigate'))
    return fell, conflicts


def capture_summaries(captures_dir: Path):
    """{uuid: summary} from the live-capture corpus (empty summaries dropped)."""
    out = {}
    for d in sorted(p for p in captures_dir.iterdir() if p.is_dir()) if captures_dir.is_dir() else []:
        api = find_api_json(d)
        if api is not None and api.get('summary'):
            out[api['uuid']] = api['summary']
    return out


def chats_with_a_reading(captures_dir: Path) -> set[str]:
    """Each chat the render makes a folder for: one with a held reading, or whose live capture has a summary."""
    return {d.name for d in _folders(store())} | set(capture_summaries(captures_dir))


def _write_if_changed(path: Path, text: str) -> bool:
    if path.exists() and path.read_text() == text:
        return False
    path.write_text(text)
    return True


def index_text(uuid, stem, title, deposit_names):
    """The folder's deterministic map — frontmatter carries the uuid (the rename
    key); the body links back to the conversation and lists every reading, all as
    named hyperlinks (clickable in any markdown renderer)."""
    lines = ['---', f'uuid: {uuid}', '---', '',
             f'# Summaries — {title}', '',
             f'Distinct readings of [the conversation](../../conversations/{stem}.md), '
             'each named by the snapshot that first exhibited it:', '']
    for n in deposit_names:
        label = ('browser capture (rolling)' if n == CAPTURED
                 else n[:-3] if n.endswith('.md') else n)
        lines.append(f'- [{label}]({n})')
    return '\n'.join(lines) + '\n'


def twins_of(folder: Path) -> list[Path]:
    """The folder's twin deposits: each byte-identical to its nearest earlier
    sibling - exactly what the shared accumulate rule would never write, so any
    such deposit is a defect in whatever wrote it. A genuine return is
    NOT a twin: its nearest earlier is the reading between."""
    out = []
    for p in accumulate.deposits_in(folder, suffix=SUFFIX):
        prior = accumulate.nearest_earlier_deposit(folder, stamp=p.stem, suffix=SUFFIX)
        if prior is not None and p.read_bytes() == prior.read_bytes():
            out.append(p)
    return out


def _folders(root: Path) -> list[Path]:
    return sorted(d for d in root.iterdir() if d.is_dir()) if root.is_dir() else []


def _twins(root: Path) -> facts.Finding | None:
    """The store's twins as a finding: a nonzero count is a new defect to investigate."""
    twins = sum(len(twins_of(d)) for d in _folders(root))
    return facts.Finding(
        facts.phrase('{n} twin deposit(s) in the summaries store - byte-identical to their nearest earlier sibling, which the deposit rule never writes', n=twins)) if twins else None


@dataclass
class Twins:
    twins: facts.Finding


@dataclass
class Summaries:
    conversations: int
    deposited_readings: int
    store: str = facts.named('in', default='')
    staged: int = 0


@dataclass
class Status:
    summaries: Summaries
    twins: facts.Finding | None = None


def _shown(path: Path) -> str:
    return (path.relative_to(REPO) if path.is_relative_to(REPO) else path).as_posix()


def status(held: Path, staged: Path) -> int:
    """The bare-noun default: show the store's current state, write nothing.
    Deliberately store-only (pure directory listing): what the deposit WOULD stage
    means parsing every export - that is corpus-yoga export deposit's job."""
    readings = [accumulate.deposits_in(d, suffix=SUFFIX) for d in _folders(held)]
    facts.say_standing(Status(Summaries(len(readings), sum(map(len, readings)), _shown(held),
                                        sum(len(accumulate.deposits_in(d, suffix=SUFFIX)) for d in _folders(staged))), _twins(held)))
    return 0


def _uuid_of(folder: Path) -> str | None:
    """The conversation a rendered folder's index names."""
    index = folder / INDEX
    found = re.search(r'^uuid: ([0-9a-f-]{36})$', index.read_text()[:300], flags=re.M) if index.is_file() else None
    return found.group(1) if found else None


def rendered(held: Path, captured: dict[str, str], stems: dict[str, tuple[str, str]], pieces: dict[str, str]) -> dict[str, dict[str, str]]:
    """{folder: {file: text}}, each conversation with a held reading or a captured summary."""
    out: dict[str, dict[str, str]] = {}
    readings = {d.name: {f.name: f.read_text() for f in accumulate.deposits_in(d, suffix=SUFFIX)} for d in _folders(held)}
    for u in sorted(set(readings) | set(captured)):
        stem, title = stems.get(u) or (pieces.get(u, u[:8]),) * 2
        files = dict(readings.get(u, {}))
        if u in captured and captured[u] not in files.values():
            files[CAPTURED] = captured[u]
        files[INDEX] = index_text(u, stem, title, sorted(files))
        out[stem] = files
    return out


def unheld(root: Path, held: Path) -> list[Path]:
    """Each reading standing in root that the store does not hold for its conversation, under its stamp. The index
    beside it is the only record of whose it is, so while one stands nothing in root may be written."""
    out: list[Path] = []
    for folder in _folders(root):
        uuid = _uuid_of(folder)
        for f in accumulate.deposits_in(folder, suffix=SUFFIX):
            kept = held / (uuid or '') / f.name
            if f.name not in (INDEX, CAPTURED) and not (uuid and kept.is_file() and kept.read_text() == f.read_text()):
                out.append(f)
    return out


def reconcile(root: Path, folders: dict[str, dict[str, str]]) -> tuple[int, int]:
    """Make root hold the folders and nothing else, where the store holds every reading in it:
    (files written, files removed)."""
    written = removed = 0
    for folder in _folders(root):
        for f in sorted(folder.glob(f'*{SUFFIX}')):
            if f.name not in folders.get(folder.name, {}):
                f.unlink()
                removed += 1
        if not any(folder.iterdir()):
            folder.rmdir()
    for name, files in folders.items():
        (root / name).mkdir(parents=True, exist_ok=True)
        written += sum(_write_if_changed(root / name / file, text) for file, text in files.items())
    return written, removed


def pieces_by_uuid(export_cache: Path) -> dict[str, str]:
    """{uuid: the name the newest export's run gave the conversation} - for one no projection names,
    by exact uuid: a conversation's text can cite another's."""
    out: dict[str, str] = {}
    for batch in sorted(export_cache.glob('data-*')):
        for f in sorted((batch / 'json').glob('*.json')):
            out[json.loads(f.read_text()).get('uuid')] = f.stem
    return out


def folders_of(held: Path, stems: dict[str, tuple[str, str]], args) -> dict[str, dict[str, str]]:
    """What the render makes data/output hold: every held reading beside its conversation, with the live capture's."""
    captured = capture_summaries(tier.path(args.api_capture))
    unnamed = {d.name for d in _folders(held)} | set(captured)
    return rendered(held, captured, stems, pieces_by_uuid(tier.path(args.export_cache)) if unnamed - set(stems) else {})


def unrendered() -> int:
    """How many files the render would write or remove; none where no conversation is projected, since it skips."""
    args = command_parser('summaries').parse_args([])
    stems = stems_by_uuid(tier.path(args.conversations_output))
    if not stems:
        return 0
    wanted = {(name, file): text for name, files in folders_of(store(), stems, args).items() for file, text in files.items()}
    standing = {(folder.name, f.name): f for folder in _folders(output()) for f in folder.glob(f'*{SUFFIX}')}
    return (sum(1 for at, text in wanted.items() if at not in standing or standing[at].read_text() != text)
            + sum(1 for at in standing if at not in wanted))


def render_all(held: Path, args) -> int:
    """The collate's step: every held reading beside its conversation, with the live capture's."""
    root, conversations = tier.path(args.summaries_output), tier.path(args.conversations_output)
    stems = stems_by_uuid(conversations)
    if not stems:
        # L8: absence is a signal - no projected corpus means an upstream failure or a corpus-less
        # clone, and folders are named by the projection
        facts.report(None, facts.act('summaries', 'render') + ': DONE - ' + facts.phrase('skipped; no projected conversations under {path}; the folders are named by the projection, which corpus-yoga pipeline collate browser makes',
                                                                       path=_shown(conversations)))
        return 0
    if (left := unheld(root, held)):
        for f in left:
            print(f'  ✗ {_shown(f)}: ' + facts.phrase('a reading {store} does not hold', store=_shown(held)))
        facts.report(None, facts.act('summaries', 'render') + ': NOT DONE - '
                     + facts.phrase('nothing written; {n} reading(s) no store holds, which {act} moves there', n=len(left), act=spell.line('migration', 'apply')))
        return 1
    written, removed = reconcile(root, folders_of(held, stems, args))
    if (twins := _twins(held)) is not None:
        facts.say(Twins(twins))
    facts.report(None, facts.act('summaries', 'render') + ': DONE - '
                 + facts.phrase('{written} file(s) written, {removed} removed, under {root}', written=written, removed=removed, root=_shown(root)))
    return 0


def main():
    args = command_parser('summaries').parse_args()  # whole surface declared (issues/476, issues/477)
    held = tier.path(args.summary_reading)
    if args.verb == 'render':
        return render_all(held, args)
    staged = staged_beside(held)
    return status(held, staged)


if __name__ == '__main__':
    sys.exit(main())   # main()'s return IS the exit code, so a CONFLICT fails the act (issues/22)
