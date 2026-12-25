"""
source.py - when each outside source was last fetched or captured (issues/1407). A verb that reads a
source whose changes the room cannot see declares, as `source`, the record its read leaves and the
key that dates it; the fact here is that date, or never. A fetch, recorded beneath fetch, is dated
by the day this room looked; a capture, deposited beneath data/input, by the moment its contents
were taken, which every room shares. It recommends nothing and judges no date too old.
"""
from __future__ import annotations
import itertools
import json
import shlex
from pathlib import Path
import facts
import spell
import tier  # the tiers, one home (issues/702)

STORES = (tier.DATA / 'input', tier.STAGE_INPUT)   # a deposit held or staged


def _date(record: Path, key: str | None) -> str | None:
    """The date the record gives its read: the value at `key`, or the record's own name where none is named."""
    try:
        said = record.name if key is None else str(json.loads(record.read_text())[key])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return said[:10]


def _read(pattern: str, key: str | None, fetch: Path, stores: tuple[Path, ...]) -> str:
    """When the source whose records stand at `pattern` was last fetched or captured: which, the root its records stand under says."""
    if pattern.startswith('fetch/'):
        word, roots, beneath = 'fetched', (fetch,), pattern.removeprefix('fetch/')
    else:
        word, roots, beneath = 'captured', stores, pattern.removeprefix('data/input/')
    dates = [date for root in roots for record in root.glob(beneath) if not record.name.startswith('.') and (date := _date(record, key))]
    if dates:
        return facts.phrase('{word} on {date}', word=word, date=max(dates))
    parts = Path(beneath).parts[:-1]
    folder = Path(*itertools.takewhile(lambda part: '*' not in part, parts))
    held = any(not item.name.startswith('.') for root in roots if (root / folder).is_dir() for item in (root / folder).iterdir())
    return facts.phrase('{word} at a date its record does not hold - the next one is dated', word=word) if held else facts.phrase('never')


def last_read(fetch: Path = tier.FETCH, stores: tuple[Path, ...] = STORES, cli: Path = spell.CLI) -> dict[str, str]:
    """Each command that reads such a source, as typed, with when it last did: one line for each
    value a required argument can take, and its placeholder where the value is the reader's."""
    out: dict[str, str] = {}
    for path in sorted(cli.glob('*/*.json')):
        declared = json.loads(path.read_text())
        source = declared.get('source') or {}
        if 'record' not in source:
            continue
        required = [arg for arg in declared['args'] if arg['cardinality'] == '1']
        for values in itertools.product(*([arg['type']] if arg['type'].startswith('<') else arg['type'].split('|') for arg in required)):
            given = {arg['name']: value for arg, value in zip(required, values)}
            pattern = source['record']
            for name, value in given.items():
                pattern = pattern.replace(f'<{name.lstrip("-")}>', value)
            line = spell.line(path.parent.name, path.stem, **given)
            for value in values:
                line = line.replace(shlex.quote(value), value)     # a placeholder is shown, never typed as it stands
            out[line] = _read(pattern, source.get('dated'), fetch, stores)
    return out
