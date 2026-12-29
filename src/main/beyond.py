"""
beyond.py - what an act would change that a worktree holds none of its own of, read from the act's
declaration (issues/1439): each path it writes or consumes, by rsc/layout.csv's `outside`, and each
program its x and its sends run, by rsc/machine/tool.csv's `disturbs`. Such an act is neither run
nor offered in a worktree, nor in a tree that holds no repository.
"""
import csv
import functools
import importlib
import re

import tier


def program_of(entry: str) -> str | None:
    """The program an entry of x, or a send's runs, names: its first word, past env and its -u, where
    that word is a bare command name."""
    words = entry.split()
    while words and words[0] == 'env':
        words = words[1:]
        while words and words[0].startswith('-'):
            words = words[2:] if words[0] == '-u' else words[1:]
    return words[0] if words and re.fullmatch(r'[a-z][a-z0-9-]*', words[0]) else None


@functools.cache
def _disturbed() -> dict[str, str]:
    """What each program disturbs of what is in use on the machine, where it disturbs anything."""
    with (tier.REPO / 'rsc' / 'machine' / 'tool.csv').open(newline='') as table:
        return {row['program']: row['disturbs'] for row in csv.DictReader(table) if row['disturbs'] != 'nothing'}


@functools.cache
def _outside(path: str) -> str:
    """What stands at a path in place of the worktree's own, as its row of rsc/layout.csv says; empty where it has its own."""
    row = importlib.import_module('layout.layout').row_of(path)
    return row.outside if row else ''


def changed(declared: dict) -> list[str]:
    """What the act of a declaration changes that a worktree holds none of its own of, each once."""
    paths = [path for path in (*declared.get('w', []), *declared.get('consumes', [])) if _outside(path)]
    programs = [program_of(entry) for entry in (*declared.get('x', []), *(send['runs'] for send in declared.get('sends', {}).values()))]
    return list(dict.fromkeys([*paths, *(_disturbed()[program] for program in programs if program in _disturbed())]))


def refused(declared: dict) -> list[str]:
    """What `changed` names, where this tree is no clone; nothing in a clone."""
    return [] if tier.is_clone(tier.REPO) else changed(declared)
