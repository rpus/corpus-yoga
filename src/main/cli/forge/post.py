"""post.py - what every post to the forge has in common: the drafted file's reading, the
Signature's line, the record of what was sent, and the refusal of a post that names the person
who runs the forge (issues/1359). corpus-yoga forge raise, amend and comment post through it.
"""
import re
from pathlib import Path
from forge import aim  # bare(), the one stripping of mentions
import redaction
import send  # every gh call below is a send the declaration names (issues/1022)

FOOTER = ('Generated with', 'Co-Authored-By')


class Refused(Exception):
    """Why the post does not happen, said in the effect line."""


def drafted(path: Path) -> str:
    """The body file's text, refused where it carries an attribution or a footer: the
    Signature is the forge's to stamp, and no body carries a harness footer."""
    if not path.is_file():
        raise Refused(f'{path} is no file')
    text = path.read_text()
    bare = aim.bare(text)
    if re.search(r'^Signature:', bare, re.M):
        raise Refused('the body carries a Signature line; the forge stamps it')
    for word in FOOTER:
        if word in bare:
            raise Refused(f'the body carries {word!r}, which no post may')
    return text.strip('\n')


def check_pr_text(text: str) -> None:
    """A PR's drafted sections carry nothing the forge writes."""
    bare = aim.bare(text)
    if aim.PHRASE in bare:
        raise Refused(f'the body says {aim.PHRASE}; the forge writes the aim lines')
    for word in ('## why', f'{aim.CLOSES} #'):
        if word in bare:
            raise Refused(f'the body carries {word!r}, which the forge writes or the merge alone may')


def names_no_one(fields: dict[str, str]) -> None:
    """Refuse a post where a field of it holds a value that names the person, said by the field,
    the kind and the position, never by the value."""
    held = redaction.values()
    found = [f'{field} holds the {kind} at line {line}, column {column}' for field, text in fields.items()
             for kind, line, column in redaction.positions(text, held)]
    if found:
        raise Refused('; '.join(found) + ' - a post names no one who runs the forge (issues/1359)')


def kind(number: int) -> str:
    """Which of the forge's two kinds holds the number, 'issues' or 'pull': one sequence,
    two kinds, and a PR aims at, is blocked by, blocks or supersedes issues alone (issues/923)."""
    return send.run('quote', 'read', f'repos/{{owner}}/{{repo}}/issues/{number}', '--jq', 'if .pull_request then "pull" else "issues" end')


def record(folder: Path, stamp: str, body: str) -> Path:
    """The body as sent, kept beside the act's record (issues/1069)."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{stamp}.md'
    path.write_text(body)
    return path


def stamped(triad: str) -> str:
    """The attribution line a post opens with, from the triad."""
    return f'Signature: {triad}'
