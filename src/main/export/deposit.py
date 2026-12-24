"""
deposit.py - `corpus-yoga export deposit`: what an export alone records, staged as inputs of their
own (issues/1350): its memory state and its conversations' summary readings, each where no deposit
held or staged is it. The capture runs deposit() over the export it fetched; the verb, over every
export held and staged.
"""
import sys
from pathlib import Path

import facts
import memories
import summaries
import tier
from memories import exports_in, staged_beside


def deposit(exports: list[Path]) -> tuple[int, int]:
    """Stage the exports' deposits, each kind's count said on a line: how many were staged, and how many are in conflict."""
    staged = refused = 0
    for kind, module in (('memory states', memories), ('summary readings', summaries)):
        fell, conflicts = module.stage(exports)
        staged += fell['deposited']
        refused += len(conflicts)
        print(f'  {kind}: ' + facts.phrase('{staged} staged, {held} held or staged already', staged=fell['deposited'], held=fell['unchanged']))
    return staged, refused


def main() -> int:
    held = tier.path('data/input/claude/chat/bulk-export')
    staged, refused = deposit(exports_in(held, staged_beside(held)))
    facts.report(None, facts.act('export', 'deposit') + f': {"NOT DONE" if refused else "DONE"} - ' + facts.phrase('{n} deposit(s) staged', n=staged)
                 + ('; ' + facts.phrase('{n} deposit(s) in conflict, each left in place', n=refused) if refused else ''))
    return 1 if refused else 0


if __name__ == '__main__':
    sys.exit(main())
