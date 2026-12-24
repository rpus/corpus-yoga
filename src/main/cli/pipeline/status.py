"""
status.py - bare `corpus-yoga pipeline`: each pipeline by its declaration and the steps its
plan names, read as rows on stdin from pipeline.sh (`pipeline <name>`, tab-separated), then the stage's every unit by its facts, as one shape (issues/759, issues/800).
Reads; writes nothing.
"""
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
import chat_number
import chat_record
import corpus
import deposit
import facts
import frontier
import memories
import spell
import summaries
import validation_audit  # the audit reads what a run is owed for (issues/1005)
import tier  # the repository root, which corpus-yoga hands every run (issues/1173)

REPO = tier.REPO

CHATS, CONVERSATIONS = 'data/input/claude/chat', 'data/output/markdown/claude/chat/conversations'

PIPELINE_ROOT = REPO / 'src' / 'main'


@dataclass
class Pipeline:
    """A pipeline as its declaration (src/main/<name>/pipeline.json) says it, and
    the steps its own plan names, in order."""
    input: str
    providers: list[str] | None
    unit: str | dict[str, str] | None
    measure: str | dict[str, str] | None
    schemas: list[str]
    steps: list[str]
    act: facts.Would | None = None     # the run, for what it is owed one (issues/1005)


@dataclass
class Status:
    pipelines: dict[str, Pipeline]
    staged: dict[str, corpus.Staged]
    collate: facts.Would | str | None = None   # the collate, where no run is owed and it would act (issues/1188), or what it waits on
    now: dict | str = facts.phrase('none - nothing to do')   # every act the body names, gathered (issues/1028)


def owed_runs() -> dict[str, facts.Would]:
    """The run each pipeline is owed, by its name, with what it would process by selection
    (issues/1005): the inputs with no output and those whose output was built from other
    bytes, read by the audit."""
    out: dict[str, facts.Would] = {}
    for name, declared in frontier.pipelines():
        owed = validation_audit.owed_by_selection(name, declared)
        if owed:
            out[name] = facts.Would(spell.line('pipeline', 'run', name), facts.on_paths(owed))
    return out


def owed_collate(owed: dict[str, facts.Would]) -> facts.Would | str | None:
    """The collate, where one is owed: no pipeline is owed a run, since the collate refuses while
    one is (issues/1183), and some unit's run output is not what the last collate read, by selection,
    or a file the collate places is not as the last one left it, by where it places it (issues/1330),
    or a memory or summary file is not what the collate's rendering of the deposits writes (issues/1322), or a held chat
    has no conversation (issues/1352). Where data/output holds a deposit the store lacks, the renderings refuse, so what
    the collate waits on is said in its place; so too while an exported chat has no number to be named by (issues/1432)."""
    if owed:
        return None
    due: dict[str, int] = {}
    for name, declared in frontier.pipelines():
        for key, count in validation_audit.owed_collate_by_selection(name, declared).items():
            due[key] = due.get(key, 0) + count
        due.update(validation_audit.misplaced(name, declared))
    store, markdown = memories.stores()
    if (unrendered := memories.unrendered(store, markdown)):
        due[markdown.relative_to(tier.DATA_ROOT).as_posix()] = unrendered
    if (unrendered := summaries.unrendered()):
        due[summaries.output().relative_to(tier.DATA_ROOT).as_posix()] = unrendered
    if (unplaced := chat_record.unplaced(tier.path(CHATS) / 'API-capture', tier.path(CHATS) / 'bulk-export', tier.path(CONVERSATIONS))):
        due[CONVERSATIONS] = max(due.get(CONVERSATIONS, 0), unplaced)   # a chat's missing file is counted by both readings
    if due and (waiting := chat_number.unnumbered(chat_record.batches(tier.path(CHATS) / 'bulk-export'), chat_number.issued(chat_number.store()))):
        return facts.phrase('waits - {n} exported chat(s) have no number, which {act} stages and {promote} stores', n=len(waiting), act=spell.line('export', 'deposit'), promote=spell.line('export', 'promote'))
    if due and (waiting := deposit.unmigrated()):
        return facts.phrase('waits - data/output holds {n} deposit(s) that no store holds, which {act} moves there', n=len(waiting), act=spell.line('migration', 'apply'))
    return facts.Would(spell.line('pipeline', 'collate'), facts.on_paths(due)) if due else None


def steps_of(name: str) -> list[str]:
    """The steps the pipeline's plans name (`run.sh --plan`, then `run.sh --plan --collate`, the one
    authority on their order)."""
    plan = ''.join(subprocess.run([str(PIPELINE_ROOT / name / 'run.sh'), '--plan', *mode], capture_output=True, text=True, cwd=REPO).stdout
                   for mode in ([], ['--collate']))
    steps: list[str] = []
    for line in plan.splitlines():
        if line.startswith('  ') and not line.rstrip().endswith(':'):
            words = line.split()
            word = ' '.join(words[:3]) if words[0] == 'corpus-yoga' else words[0]   # a step that is a corpus-yoga verb keeps its verb
            if word not in steps:
                steps.append(word)
    return steps


def one_or_each(by_store: dict[str, str]):
    """A fact every store shares, said once; otherwise each store's, by its input."""
    return next(iter(by_store.values())) if len(set(by_store.values())) == 1 else by_store


def pipeline(name: str) -> Pipeline:
    declared = json.loads((PIPELINE_ROOT / name / 'pipeline.json').read_text())
    providers = declared.get('provider')
    if providers:
        stores = {s.input.as_posix(): s.globs[0] for s in corpus.stores({name: declared})}   # each store by its input, the template's and each a provider declares beyond it
        unit = one_or_each({store: g.kind for store, g in stores.items()})
        measure = one_or_each({store: g.measure for store, g in stores.items()})
    else:
        unit, measure = declared.get('unit'), declared.get('measure')
    return Pipeline(declared['input'], list(providers) if providers else None, unit or None, measure or None,
                    declared['schemas'], steps_of(name))


def main() -> int:
    rows = [row.split('\t') for row in sys.stdin.read().splitlines() if row.count('\t') == 1]
    pipelines = {name: pipeline(name) for kind, name in rows if kind == 'pipeline'}
    report = corpus.report_facts(None)
    owed = owed_runs()
    for name, run in owed.items():
        if name in pipelines:
            pipelines[name].act = run
    out = Status(pipelines, report.staged, owed_collate(owed))
    out.now = facts.now_of(out) or facts.phrase('none - nothing to do')
    facts.say(out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
