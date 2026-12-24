"""
status.py - bare `corpus-yoga export`: the exports held and staged, each by its manifest within it,
then the numbers they gave the chats (issues/1432) and the stage's units of the export's captures, as one shape (issues/759). Reads; writes nothing.
"""
import sys
from dataclasses import dataclass
from pathlib import Path
import chat_number
import chat_record
import corpus
import facts
import spell
import tier  # the repository root, which corpus-yoga hands every run (issues/1173)

REPO = tier.REPO


@dataclass
class Exports:
    """What an export is, then the ones held and the ones staged."""
    form: str = facts.named('an export <X>', default=facts.phrase("data-<X>/, its capture's manifest.json within it, staged and held alike"))
    held: dict[str, corpus.Deposit] | None = None
    staged: dict[str, corpus.Deposit] | None = None


@dataclass
class Numbers:
    """The claude.ai chats' numbers: how many are issued, the first numbering's snapshot, and what comes next."""
    issued: int
    epoch: str | None
    next: str
    wrong: dict[str, facts.Finding] | None = None
    held_by_nothing: dict[str, facts.Finding] | None = facts.named('chats that nothing held contains any longer', default=None)
    act: facts.Would | None = None


def numbers() -> Numbers | None:
    """The numbers as they stand, with the deposit where a chat of an export held or staged has none, or
    where the store contradicts a staged record."""
    chats = tier.DATA / 'input' / 'claude' / 'chat'
    held, staged = chats / 'bulk-export', tier.STAGE_INPUT / 'claude' / 'chat' / 'bulk-export'
    exports = [*chat_record.batches(held), *chat_record.batches(staged)]
    given, owed = chat_number.issued(chat_number.store()), chat_number.unnumbered(exports, chat_number.standing())
    refused = len(chat_number.refused())
    counts = {'data/input/claude/chat/bulk-export/data-*/conversations.json': len(owed), 'stage/data/input/claude/chat/chat-number/*.json': refused}
    if not given and not exports:
        return None
    contained = set(chat_record.records(chats / 'API-capture', held)) | {chat['uuid'] for export in chat_record.batches(staged) for chat in chat_number.chats_of(export)} if given else set()
    lost = {f'{each.number:04d} {each.title}'.strip(): facts.Finding(facts.phrase('no capture or export held contains it')) for each in given if each.uuid not in contained}
    first = chat_number.epoch()
    return Numbers(len(given), first.stem if first else None, f'{max([chat_number.LATER - 1, *(each.number for each in given)]) + 1:04d}' if given else '0001',
                   {fault: facts.Finding(facts.phrase('the numbers contradict each other')) for fault in chat_number.held_faults()} or None, lost or None,
                   facts.Would(spell.line('export', 'deposit'), facts.on_paths({what: n for what, n in counts.items() if n})) if owed or refused else None)


@dataclass
class Status:
    export: Exports | str
    staged: dict[str, corpus.Staged]
    numbers: Numbers | None = None


def main() -> int:
    deposits = corpus.deposits_facts('export')
    report = corpus.report_facts('export')
    if not deposits.held and not deposits.staged:
        facts.say_standing(Status(facts.phrase('nothing held or staged'), report.staged, numbers()))
        return 0
    facts.say_standing(Status(Exports(held=deposits.held, staged=deposits.staged), report.staged, numbers()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
