"""
provider.py - the provider registry (rsc/provider/providers.csv). A LIBRARY, not a
command: nothing here reports. `corpus-yoga status` is the voice that says what
this machine has of each provider.

One fact: providers(), the declared providers in registry order, each row as its
columns - provider, session_env_var, live_store, bot_author_pattern, note. A row states what was observed; an empty column is "not observed", and a
reader treats it as absent, never guesses.

The sibling of machine.py: a machine is an identity and so is a provider;
rsc/provider/README.md states the registry's one rule. STDLIB-ONLY,
like machine.py and cli.py: importable on a fresh clone before the venv exists. The
shell readers (the commit hook, the mount script, the machine report) take lines()
through src/run_python_script.sh, the venv's python (issues/478), so the csv grammar is
read in one place.
"""
import csv
import os
import re
import subprocess
from pathlib import Path
import tier  # the repository root, which corpus-yoga hands every run (issues/1173)

REPO = tier.REPO
REGISTRY = REPO / 'rsc' / 'provider' / 'providers.csv'
COLUMNS = ('provider', 'session_env_var', 'live_store', 'bot_author_pattern', 'note', 'conversation_id_shape')
SEPARATOR = '\x1f'   # the ASCII unit separator: not whitespace, so `IFS=$'\x1f' read -r` keeps an empty field


def providers() -> list[dict[str, str]]:
    """The declared providers, in registry order."""
    with REGISTRY.open(newline='') as f:
        return [r for r in csv.DictReader(f) if r['provider'].strip()]


def lines() -> str:
    """The rows for a shell reader: one row per line, the fields in COLUMNS order joined
    by SEPARATOR. The csv grammar is read here and nowhere else, so a field may hold a
    comma or a quote; a field holding the separator or a newline is refused, since the
    shell reader could not tell it from the row's shape."""
    rows = []
    for r in providers():
        fields = [r[c] for c in COLUMNS]
        bad = [c for c, f in zip(COLUMNS, fields) if SEPARATOR in f or '\n' in f]
        if bad:
            raise ValueError(f'{REGISTRY.relative_to(REPO)}: {r["provider"]}: {", ".join(bad)} holds a separator or a newline')
        rows.append(SEPARATOR.join(fields))
    return '\n'.join(rows)


def provider_names() -> list[str]:
    return [r['provider'] for r in providers()]


def provider(name: str) -> dict[str, str]:
    """One declared provider's row - refused when the registry does not declare it."""
    for r in providers():
        if r['provider'] == name:
            return r
    raise KeyError(f'{name!r} is not a declared provider - declare it in '
                   f'{REGISTRY.relative_to(REPO)}; declared: {", ".join(provider_names())}')


def conversation_id_shape(name: str) -> str:
    """The regular expression a provider's full conversation id matches, as its page URL
    carries it (issues/994): what a capture files a unit under, and what the stage asks of a
    unit's directory before it offers the capture again."""
    return provider(name)['conversation_id_shape']


def live_store(row: dict[str, str]) -> Path | None:
    """The harness's live session store on this machine, or None where the row
    observes none."""
    return Path(row['live_store']).expanduser() if row['live_store'] else None


BINDING = REPO / 'machine-name.txt'   # the machine's self-name: machine-local, uncommitted
UNBOUND = 'unbound'   # what machine() answers where no binding names one
NO_MACHINE = 'machine-name.txt binds no machine, and a Signature names the machine; corpus-yoga status says how to bind one'


def machine() -> str:
    """This machine's binding, held to the charset a machine label may carry - a stray
    newline, space or slash would corrupt a trailer - or 'unbound' where there is none."""
    try:
        name = re.sub(r'[^A-Za-z0-9_-]', '', BINDING.read_text())
    except OSError:
        name = ''
    if not name:
        # a worktree holds no binding of its own: it is on the machine of the checkout it
        # was added from, whose .git is git's common dir (issues/887)
        try:
            common = subprocess.run(['git', '-C', str(REPO), 'rev-parse', '--git-common-dir'],
                                    capture_output=True, text=True, check=True).stdout.strip()
            name = re.sub(r'[^A-Za-z0-9_-]', '', (Path(common).resolve().parent / BINDING.name).read_text())
        except (OSError, subprocess.CalledProcessError):
            name = ''
    return name or UNBOUND


def unsigned() -> str | None:
    """Why nothing may be signed here - no binding names the machine a Signature opens with
    (issues/1361) - or None where one does. A log may open with the name `unbound`; a commit
    message and a forge post never carry it."""
    return NO_MACHINE if machine() == UNBOUND else None


def signature() -> str:
    """The Signature triad (issues/704): `<machine>/<provider>/<session>` where the first row
    whose declared session variable this environment carries is the drafter, the session
    its first eight characters; `<machine>` alone otherwise. Attests only what the
    environment positively provides: absence of a session is not evidence of a human. The
    commit hook stamps this as the `Signature:` trailer and every verb's log opens with it,
    so the triad is derived here and restated nowhere."""
    name = machine()
    for r in providers():
        var = r['session_env_var']
        session = os.environ.get(var, '') if var else ''
        if session:
            provider_name = re.sub(r'[^A-Za-z0-9_-]', '', r['provider'])
            return f'{name}/{provider_name}/{session[:8]}'
    return name


SIGNATURE = re.compile(r'Signature: ([A-Za-z0-9_-]+)(?:/([A-Za-z0-9_-]+)/([A-Za-z0-9_-]{1,8}))?')


def read_signature(line: str) -> tuple[str, str | None, str | None] | None:
    """A line as the Signature signature() writes - (machine, provider, session), the last
    two None where it names the machine alone - or None where the line is no Signature:
    a placeholder quoted in a message, a line indented or commented, is prose."""
    m = SIGNATURE.fullmatch(line.rstrip())
    return (m.group(1), m.group(2), m.group(3)) if m else None


MOUNT_ROOT = REPO / 'ext' / 'mnt'                 # the live tier's root: the third root over the one address grammar (issues/853)
TRANSPORT = Path('code') / 'machine-transport'    # the channel and the capture a provider's live sessions have under every tier root


def address(row: dict[str, str]) -> Path | None:
    """The address this machine's live store has under every tier root - ext/mnt,
    stage/data/input and data/input alike (issues/853): <provider>/code/machine-transport/<machine>,
    the machine this room's binding; None where the row observes no live store."""
    return Path(row['provider']) / TRANSPORT / machine() if row['live_store'] else None


def mount(row: dict[str, str]) -> Path | None:
    """The by-reference mount of the live store: its address under ext/mnt (issues/636, issues/853),
    or None where the row observes no live store."""
    found = address(row)
    return MOUNT_ROOT / found if found is not None else None
