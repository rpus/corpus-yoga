"""maintainer.py - what this machine and the corpus call the person who runs corpus-yoga: the name,
the login and the email addresses, read when asked and written nowhere (issues/1424). What a
reader says of one is its kind, never its value.

    name    the account's full name, as `id -F` gives it, and the name of the latest export's account
    login   the account's login, and git's user.name
    email   git's user.email, and the address of the latest export's account
"""
import json
import os
import pwd
import re
import subprocess
from pathlib import Path
import tier

EXPORTS = tier.DATA / 'input' / 'claude' / 'chat' / 'bulk-export'
EXPORTED_AT = re.compile(r'(\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2})')


def full_name() -> str:
    """The account's full name: the field `id -F` prints, which every unix holds."""
    return pwd.getpwuid(os.getuid()).pw_gecos.split(',')[0].strip()


def _git(key: str) -> str:
    return subprocess.run(['git', 'config', key], cwd=tier.REPO, capture_output=True, text=True).stdout.strip()


def _exported() -> dict:
    """The latest bulk export's account, latest by the time in its name; empty where none is held."""
    dated = {path: found[1] for path in EXPORTS.glob('*/users.json') if (found := EXPORTED_AT.search(path.parent.name))}
    if not dated:
        return {}
    users = json.loads(max(dated, key=dated.__getitem__).read_text())
    return users[0] if isinstance(users, list) and users and isinstance(users[0], dict) else {}


def called() -> dict:
    """What the person is called here: {'names': [...], 'login': ..., 'emails': [...]}, each empty where unread."""
    account = _exported()
    return {'names': [name for name in (full_name(), account.get('full_name') or '') if name],
            'login': ' '.join(filter(None, (pwd.getpwuid(os.getuid()).pw_name, _git('user.name')))),
            'emails': [address for address in (_git('user.email'), account.get('email_address') or '') if address]}


def unread(names: list[str], login: str, emails: list[str]) -> list[str]:
    """The kinds that nothing here says."""
    return [kind for kind, held in (('name', names), ('login', login), ('email', emails)) if not held]


def words(names: list[str], login: str, emails: list[str]) -> frozenset[str]:
    """Each word of the names, the logins, and the part of an address before its @, folded."""
    local = [address.split('@')[0] for address in emails]
    return frozenset(word.lower() for text in (*names, login, *local) for word in re.findall(r"[^\W\d_]+", text) if len(word) > 1)
