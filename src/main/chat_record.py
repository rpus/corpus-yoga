"""
chat_record.py - which record a held claude.ai chat is read from (issues/1352): its API capture where
one is held, else that of the newest bulk export holding it. Every output made from a chat's record
chooses it here - the conversation the collate places, the revisions the library replays, and the
calls the rebuild reruns.
"""
import functools
import json
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import TypeVar

import chat_number
from markdown_projection import conv_id
from vintage import export_time  # the one export-ordering authority

Record = TypeVar('Record')


def choose(captured: Iterable[tuple[str, Record]], exported: Iterable[Iterable[tuple[str, Record]]]) -> dict[str, Record]:
    """Each chat's record by its uuid: the capture's, else the first of the exports', newest first, that holds it."""
    out: dict[str, Record] = {}
    for source in (captured, *exported):
        for uuid, record in source:
            out.setdefault(uuid, record)
    return out


def batches(exports: Path) -> list[Path]:
    """Each bulk export held, newest first by the instant its name gives."""
    floor = datetime.min.replace(tzinfo=timezone.utc)
    held = [path.parent for path in exports.glob('*/conversations.json')] if exports.is_dir() else []
    return sorted(held, key=lambda batch: (export_time(batch.name) or floor, batch.name), reverse=True)


@functools.lru_cache(maxsize=8)
def _exported(path: Path, size: int, modified: int) -> tuple[tuple[str, dict], ...]:
    """An export's conversations by uuid, parsed once while the file stands as it is."""
    return tuple((conversation['uuid'], conversation) for conversation in json.loads(path.read_text())
                 if isinstance(conversation, dict) and conversation.get('uuid'))


def exported(batch: Path) -> tuple[tuple[str, dict], ...]:
    path = batch / 'conversations.json'
    stands = path.stat()
    return _exported(path, stands.st_size, stands.st_mtime_ns)


def captured(captures: Path) -> list[tuple[str, dict]]:
    """Each API capture's record by its chat's uuid."""
    found = [json.loads(path.read_text()) for path in sorted(captures.glob('*/*.json'))] if captures.is_dir() else []
    return [(record['uuid'], record) for record in found if isinstance(record, dict) and record.get('uuid')]


def records(captures: Path, exports: Path) -> dict[str, dict]:
    """Each held chat's record, by its uuid."""
    return choose(captured(captures), map(exported, batches(exports)))


def unplaced(captures: Path, exports: Path, conversations: Path) -> int:
    """How many held chats have no conversation, under the name they now have, in the folder the collate places them in."""
    numbered = chat_number.numbers()
    placed = {(conv_id(path.read_text()), path.stem) for path in conversations.glob('*.md')} if conversations.is_dir() else set()
    return len({(uuid, chat_number.name(uuid, record.get('name') or '', numbered)) for uuid, record in records(captures, exports).items()} - placed)


def record(uuid: str, captures: Path, exports: Path) -> dict | None:
    """One chat's record; None where nothing held is a record of it."""
    return choose(captured_one(uuid, captures), ([(own, held) for own, held in exported(batch) if own == uuid] for batch in batches(exports))).get(uuid)


def address(uuid: str, captures: Path, exports: Path) -> tuple[Path, str] | None:
    """Where the record of one chat that record() gives stands: its file, and the JSON pointer to it
    there - the whole of a capture's, one entry of an export's; None where nothing held is a record of it."""
    if captured_one(uuid, captures):
        return captures / uuid / f'{uuid}.json', ''
    for batch in batches(exports):
        path = batch / 'conversations.json'
        for n, conversation in enumerate(json.loads(path.read_text())):
            if isinstance(conversation, dict) and conversation.get('uuid') == uuid:
                return path, f'/{n}'
    return None


def captured_one(uuid: str, captures: Path) -> list[tuple[str, dict]]:
    path = captures / uuid / f'{uuid}.json'
    held = json.loads(path.read_text()) if path.is_file() else None
    return [(uuid, held)] if isinstance(held, dict) else []
