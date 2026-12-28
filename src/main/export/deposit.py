"""
deposit.py - `corpus-yoga export deposit`: what an export alone records, staged as inputs of their
own (issues/1350): its memory state and its conversations' summary readings, each where no deposit
held or staged is it, and a number for each of its chats that has none (issues/1432). The verb and the
capture, once it has fetched an export, run the one deposit(), over every export held and staged. Neither stages any while data/output holds a deposit the store lacks: the
rule seeks the nearest earlier deposit in the store and the stage, so it would stage again what
rsc/migration/1350.sh is still to move.
"""
import sys
from pathlib import Path

import chat_number
import facts
import memories
import spell
import summaries
import tier
from memories import exports_in, staged_beside


def unmigrated() -> list[Path]:
    """Each deposit data/output holds that the store lacks."""
    return [*memories.unheld(memories.store()), *summaries.unheld(summaries.output(), summaries.store())]


def deposit() -> tuple[int, int, str | None]:
    """Stage the deposits of every export held and staged, each kind's count said on a line: how many were staged, how many
    are in conflict, and, where none may be staged yet, why."""
    if (waiting := unmigrated()):
        return 0, 0, facts.phrase('no deposit staged; data/output holds {n} that no store holds, which {act} moves there - then {deposit}',
                                  n=len(waiting), act=spell.line('migration', 'apply'), deposit=spell.line('export', 'deposit'))
    held = tier.path('data/input/claude/chat/bulk-export')
    exports = exports_in(held, staged_beside(held))
    staged = refused = 0
    for kind, module in (('memory states', memories), ('summary readings', summaries), ('chat numberings', chat_number)):
        fell, conflicts = module.stage(exports)
        staged += fell['deposited']
        refused += len(conflicts)
        print(f'  {kind}: ' + facts.phrase('{staged} staged, {held} held or staged already', staged=fell['deposited'], held=fell['unchanged']))
    return staged, refused, None


def main() -> int:
    staged, refused, waits = deposit()
    if waits is not None:
        facts.report(None, facts.act('export', 'deposit') + f': NOT DONE - {waits}')
        return 1
    facts.report(None, facts.act('export', 'deposit') + f': {"NOT DONE" if refused else "DONE"} - ' + facts.phrase('{n} deposit(s) staged', n=staged)
                 + ('; ' + facts.phrase('{n} deposit(s) in conflict, each left in place', n=refused) if refused else ''))
    return 1 if refused else 0


if __name__ == '__main__':
    sys.exit(main())
