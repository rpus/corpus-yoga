"""redaction.py - the values that name the person who runs corpus-yoga, and the text with each
written as a placeholder naming its kind (issues/1358).

Each value is read where it stands when asked - the login `whoami` gives, $HOME, the account's
full name `id -F` gives and each word of it, and the latest bulk export's users.json under
data/input, its email and its full name - and compared case-insensitively, whole where a letter
or digit would otherwise run on. A value is written into no file, log, command line or message:
what this module reports of one is its kind and where it stands.

Usage:
    python redaction.py <tree> [<under>]   # each value a push of <tree> over <under> would hold:
                                           # one row per value - file, kind, position; exit 1 if any
    python redaction.py - <text            # each value the text on stdin holds, its file named -
"""
import json
import os
import pwd
import re
import sys
from pathlib import Path

import tier

EXPORTS = tier.DATA / 'input' / 'claude' / 'chat' / 'bulk-export'
EXPORTED_AT = re.compile(r'(\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2})$')


def account() -> dict:
    """The latest bulk export's account - its email and full name - or nothing where none is held;
    the latest by the time its name ends in, never a clock of the file's."""
    dated = {path: found.group(1) for path in EXPORTS.glob('*/users.json') if (found := EXPORTED_AT.search(path.parent.name))}
    exports = sorted(dated, key=dated.__getitem__)
    try:
        users = json.loads(exports[-1].read_text()) if exports else []
    except (OSError, ValueError):
        return {}
    return users[0] if isinstance(users, list) and users and isinstance(users[0], dict) else {}


def values() -> list[tuple[str, str]]:
    """Each value that names the person, with its kind, in the order they are written: the longer
    forms - the home path, the email, a full name - before the login and the words that stand
    within them."""
    entry = pwd.getpwuid(os.geteuid())
    held = account()
    names = [name for name in (entry.pw_gecos.split(',')[0], held.get('full_name')) if isinstance(name, str) and name.strip()]
    found = [('home', os.environ.get('HOME') or entry.pw_dir), ('email', held.get('email_address'))]
    found += [('name', name) for name in names]
    found += [('login', entry.pw_name)]
    found += [('name', word) for name in names for word in name.split() if len(word) > 1]
    seen, ordered = set(), []
    for kind, value in found:
        if isinstance(value, str) and value.strip() and value.lower() not in seen:
            seen.add(value.lower())
            ordered.append((kind, value.strip()))
    return ordered


def pattern(value: str) -> re.Pattern:
    """The value wherever it stands, case ignored, and not where a letter or digit runs on from it."""
    return re.compile(r'(?<![A-Za-z0-9])' + re.escape(value) + r'(?![A-Za-z0-9])', re.IGNORECASE)


def redact(text: str, held: list[tuple[str, str]] | None = None) -> str:
    """The text with each value written as its kind's placeholder - [home], [email], [name], [login]."""
    for kind, value in values() if held is None else held:
        text = pattern(value).sub(f'[{kind}]', text)
    return text


def positions(text: str, held: list[tuple[str, str]]) -> list[tuple[str, int, int]]:
    """Where each value stands in the text: its kind, line and column, each from 1."""
    found = []
    for kind, value in held:
        for match in pattern(value).finditer(text):
            line = text.count('\n', 0, match.start()) + 1
            found.append((kind, line, match.start() - (text.rfind('\n', 0, match.start()) + 1) + 1))
    return sorted(found, key=lambda item: (item[1], item[2]))


def pushed(tree: Path, under: Path | None) -> dict[str, Path]:
    """What a copy of the tree over the clone would leave: each file of the tree, and each of the
    clone's that the tree does not overwrite, by its path within them; the clone's .git aside."""
    files = {}
    for root in (under, tree):
        if root is None or not root.is_dir():
            continue
        for path in sorted(root.rglob('*')):
            relative = path.relative_to(root).as_posix()
            if path.is_file() and not relative.startswith('.git/') and relative != '.git':
                files[relative] = path
    return files


def main() -> int:
    if len(sys.argv) not in (2, 3):
        sys.exit(f'usage: {sys.argv[0]} <tree> [<under>]')
    held = values()
    rows = []
    texts = ({'-': sys.stdin.buffer.read()} if sys.argv[1:] == ['-'] else
             {relative: path.read_bytes() for relative, path in sorted(pushed(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) == 3 else None).items())})
    for relative, data in texts.items():
        text = data.decode('utf-8', errors='replace')
        rows += [(relative, kind, f'line {line}, column {column}') for kind, line, column in positions(text, held)]
    for row in rows:
        print('\t'.join(row))
    return 1 if rows else 0


if __name__ == '__main__':
    sys.exit(main())
