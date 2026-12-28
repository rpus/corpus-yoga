"""
chat_number.py - the one number each exported claude.ai chat has, and the name made from it (issues/1432).

A bulk export is one list of every chat, so an export issues the numbers and nothing else does: a
capture takes one chat at a time, and two rooms can capture at once. Each export that holds a chat with
no number gives rise to one record, which outlives it:

    data/input/claude/chat/chat-number/<export snapshot time, ISO-8601 UTC>.json
        {"export": <its directory's name>, "epoch": <whether this is the first numbering>,
         "issued": [{"number": <n>, "uuid": <the chat's>, "title": <its title there>}, ...]}

The first numbering, the epoch, takes the export's chats as ordered() does, from 1: those with content by
creation, then those with none. Every later one takes its new chats by creation, from LATER, so that a
number says on which side of the epoch its chat was numbered; the numbers between are never issued. A
record is never rewritten: corpus-yoga export promote refuses one that gives a chat or a number the store
already holds otherwise, and stage() reads the store and the stage before it issues.
"""
import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import accumulate  # the stamp a deposit is named by
import facts
import tier
from markdown_projection import ordered, slug
from vintage import export_time  # the one export-ordering authority

ADDRESS = 'claude/chat/chat-number'   # beneath an input tree, data/input or the stage's
SUFFIX = '.json'
LATER = 1001
UNNUMBERED = 'unnumbered'


@dataclass(frozen=True)
class Issued:
    number: int
    uuid: str
    title: str


def store() -> Path:
    return tier.DATA / 'input' / ADDRESS


def staged() -> Path:
    return tier.STAGE_INPUT / ADDRESS


def issued_in(record: Path) -> list[Issued]:
    return [Issued(each['number'], each['uuid'], each['title']) for each in json.loads(record.read_text())['issued']]


def issued(*stores: Path) -> list[Issued]:
    """Every number the stores' records issue, in the order of the records."""
    return [each for record in accumulate.deposits_in(*stores, suffix=SUFFIX) for each in issued_in(record)]


def numbers() -> dict[str, int]:
    """Each numbered chat's number, by its uuid."""
    return {each.uuid: each.number for each in issued(store())}


def name(uuid: str, title: str, numbered: dict[str, int]) -> str:
    """A chat's one name under data/output: its number in four digits, its title and its uuid's first
    eight characters; `unnumbered` in the number's place until an export holds it."""
    number = numbered.get(uuid)
    return f'{UNNUMBERED if number is None else f"{number:04d}"}-{slug(title)}-{uuid[:8]}'


def chats_of(export: Path) -> list[dict]:
    path = export / 'conversations.json'
    held = json.loads(path.read_text()) if path.is_file() else []
    return [chat for chat in held if isinstance(chat, dict) and chat.get('uuid')] if isinstance(held, list) else []


def unnumbered(exports: Iterable[Path], *stores: Path) -> set[str]:
    """Each chat the exports hold that no record in the stores numbers."""
    known = {each.uuid for each in issued(*stores)}
    return {chat['uuid'] for export in exports for chat in chats_of(export)} - known


def issue(chats: list[dict], known: list[Issued]) -> list[Issued]:
    """The numbers an export's chats are given, where `known` are those already issued."""
    if not known:
        return [Issued(number, chat['uuid'], chat.get('name') or '') for number, (_, _, chat) in enumerate(ordered(chats), 1)]
    numbered = {each.uuid for each in known}
    new = sorted((chat for chat in chats if chat['uuid'] not in numbered), key=lambda chat: (chat['created_at'], chat['uuid']))
    first = max(LATER, max(each.number for each in known) + 1)
    return [Issued(number, chat['uuid'], chat.get('name') or '') for number, chat in enumerate(new, first)]


def stage(exports: Iterable[Path]) -> tuple[Counter, list[str]]:
    """Stage the numbers of each export's chats that have none, the exports in the order of their
    snapshots: how many records were staged and how many exports needed none, and each conflict's
    address - a record of that snapshot standing already, which none may rewrite."""
    fell: Counter = Counter()
    conflicts: list[str] = []
    for taken, export in sorted((taken, export) for export in exports if (taken := export_time(export.name)) is not None):
        known = issued(store(), staged())
        new = issue(chats_of(export), known)
        if not new:
            fell['unchanged'] += 1
            continue
        file = f'{taken.strftime(accumulate.current_stamp_format())}{SUFFIX}'
        if any((place / file).exists() for place in (store(), staged())):
            conflicts.append(file)
            print(f'  ✗ CONFLICT {file}: ' + facts.phrase('a record of that snapshot stands already, and {n} chat(s) of {export} have no number - investigate', n=len(new), export=export.name))
            continue
        staged().mkdir(parents=True, exist_ok=True)
        (staged() / file).write_text(json.dumps({'export': export.name, 'epoch': not known, 'issued': [vars(each) for each in new]}, ensure_ascii=False, indent=1) + '\n')
        fell['deposited'] += 1
    return fell, conflicts


def faults(records: list[tuple[bool, Issued]]) -> list[str]:
    """What is wrong among issued numbers, each beside whether its record is the epoch: a number or a chat
    issued twice, and a number outside its record's range."""
    by_number, by_chat = (Counter(getattr(each, of) for _, each in records) for of in ('number', 'uuid'))
    last = max((each.number for epoch, each in records if epoch), default=0)
    return ([facts.phrase('{number} is given {n} times', number=f'{number:04d}', n=n) for number, n in sorted(by_number.items()) if n > 1]
            + [facts.phrase('chat {uuid} has {n} numbers', uuid=uuid, n=n) for uuid, n in sorted(by_chat.items()) if n > 1]
            + [facts.phrase('{number} is in neither range', number=f'{each.number:04d}') for epoch, each in records
               if each.number < 1 or (not epoch and (each.number < LATER or each.number <= last))])


def held_faults() -> list[str]:
    return faults([(json.loads(record.read_text())['epoch'], each) for record in accumulate.deposits_in(store(), suffix=SUFFIX) for each in issued_in(record)])


def value(root: Path, unit) -> frozenset | None:
    """The numbers a record issues, the measure by which a promote relates it: the held side of a record the
    store has not is what the store's other records issue otherwise - None where they contradict nothing."""
    record = root / unit.path
    if record.is_file():
        return frozenset((each.number, each.uuid) for each in issued_in(record))
    beside = tier.STAGE_INPUT / unit.path
    mine = issued_in(beside) if beside.is_file() else []
    by_number, chats = {each.number for each in mine}, {each.uuid for each in mine}
    return frozenset((each.number, each.uuid) for each in issued(root / ADDRESS) if each.number in by_number or each.uuid in chats) or None
