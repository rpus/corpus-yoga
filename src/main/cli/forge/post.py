"""post.py - what every post to the forge has in common: the reading of the drafted file, the
Signature's line, the record of what was sent, and the refusal of prose that calls the maintainer
by name (issues/1466). corpus-yoga forge raise, amend and comment post through it; corpus-yoga
forge merge and the prepare-commit-msg hook ask it of a text already written:

    post.py <text    prints where the text calls the maintainer by name, a place per line, exit 1
                     where there is any; exit 3 where nothing here says the name; never the name
"""
import re
import sys
from pathlib import Path
from forge import aim  # the aim's one grammar
import maintainer
import send  # every gh call below is a send the declaration names (issues/1022)
import word_freq_literal

FOOTER = ('Generated with', 'Co-Authored-By')
PARTS = ('### intent', '### extent')   # a PR's what, in this order
UNREAD = 3   # the exit status of a text that could not be checked
_FENCED = re.compile(r'^[ \t>]*(`{3,}|~{3,}).*?^[ \t>]*\1', re.M | re.S)
_SPAN = re.compile(r'(?<!`)(`+)(?!`)(?:(?!\n[ \t]*\n).)*?(?<!`)\1(?!`)', re.S)
_SIGNED = re.compile(r'^Signature: .*$', re.M)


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


def _blank(found: re.Match[str]) -> str:
    return re.sub(r'[^\n]', ' ', found[0])


def named(text: str) -> list[tuple[int, int]] | None:
    """Each line and column at which the text's prose calls the maintainer by a word of their name,
    or None where nothing here says the name. A fence, a span in backticks, a path, an address and
    the login are data, and hold no such place."""
    called = maintainer.called()
    words = maintainer.words(called['names'], '', [])
    if not words:
        return None
    for data in (_FENCED, _SPAN, _SIGNED):
        text = data.sub(_blank, text)
    text = word_freq_literal.RUN.sub(lambda run: _blank(run) if word_freq_literal.names_a_place(run[0]) else run[0], text)
    for login in called['login'].split():
        if login.lower() not in words:
            text = re.sub(rf'(?<![\w-]){re.escape(login)}(?![\w-])', _blank, text, flags=re.I)
    name = re.compile(rf'(?<![^\W_])(?<!\w\.)(?:{"|".join(map(re.escape, sorted(words)))})(?![^\W_]|\.\w)', re.I)
    return [(number, found.start() + 1) for number, line in enumerate(text.split('\n'), 1) for found in name.finditer(line)]


def calls_no_one(fields: dict[str, str]) -> dict[str, str]:
    """Refuse a post where a field's prose calls the maintainer by name, said by the field and the
    place, never by the name. What the report adds: nothing, or that the post was not checked."""
    places = {field: named(text) for field, text in fields.items()}
    if None in places.values():
        return {'not checked for': "the maintainer's name, which nothing here says"}
    found = [f'{field} at line {line}, column {column}' for field, held in places.items() for line, column in held or []]
    if found:
        raise Refused(f"the maintainer is called by name in {'; in '.join(found)} - write it again without the name, or in backticks where it is data")
    return {}


def kind(number: int) -> str:
    """Which of the forge's two kinds holds the number, 'issues' or 'pull': one sequence,
    two kinds, and a PR aims at, is blocked by, blocks or supersedes issues alone (issues/923)."""
    return send.run('quote', 'read', f'repos/{{owner}}/{{repo}}/issues/{number}', '--jq', 'if .pull_request then "pull" else "issues" end')


def check_what(text: str) -> None:
    """A PR's what says its intent, then its extent (issues/1451): each heading outside a fenced block,
    in that order, with something beneath it that is no comment."""
    held: dict[str, list[str]] = {}
    section = part = ''
    fenced = False
    for line in re.sub(r'<!--.*?-->', '', text, flags=re.S).splitlines():
        fence = line.lstrip().startswith('```')
        if not fenced and line.startswith('## '):
            section, part = line.strip(), ''
        elif not fenced and section == '## what' and line.startswith('### '):
            part = line.strip()
            held.setdefault(part, [])
        elif part and line.strip() and not fence:
            held[part].append(line)
        fenced ^= fence
    if lacking := [part for part in PARTS if not held.get(part)]:
        raise Refused(f"the body's '## what' lacks {' and '.join(lacking)}, or says nothing beneath it")
    if [part for part in held if part in PARTS] != list(PARTS):
        raise Refused("the body's '## what' says its extent before its intent")


def check_sections(text: str) -> None:
    """A PR's sections as drafted carry nothing the forge writes, and close nothing."""
    bare = aim.bare(text)
    if aim.PHRASE in bare:
        raise Refused(f'the body says {aim.PHRASE}; the forge writes the aim lines')
    if '## why' in bare:
        raise Refused("the body carries '## why', which the forge writes")
    if closing := aim.closing(text):
        raise Refused(f'the body carries {", ".join(map(repr, closing))}, which GitHub would close on; the merge alone may')
    check_what(text)


def check_anchors(text: str) -> None:
    """Issues and pull requests share one sequence, so a bare hash names neither kind: each
    anchor says its kind, and the kind it says is the one the forge holds the number as."""
    anchors = aim.anchors(text)
    if bare := sorted({number for word, number in anchors if word is None}):
        raise Refused(f'the body names {", ".join(f"#{n}" for n in bare)} without its kind; write issue #N or pull #N')
    held = {number: 'pull' if kind(number) == 'pull' else 'issue' for number in sorted({number for _word, number in anchors})}
    if wrong := sorted({(word, number) for word, number in anchors if word != held[number]}):
        raise Refused('the body misnames ' + ', '.join(f'{word} #{n}, which is {held[n]} #{n}' for word, n in wrong))


def record(folder: Path, stamp: str, body: str) -> Path:
    """The body as sent, kept beside the act's record (issues/1069)."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{stamp}.md'
    path.write_text(body)
    return path


def stamped(triad: str) -> str:
    """The attribution line a post opens with, from the triad."""
    return f'Signature: {triad}'


def main() -> int:
    places = named(sys.stdin.read())
    if places is None:
        return UNREAD
    for line, column in places:
        print(f'line {line}, column {column}')
    return 1 if places else 0


if __name__ == '__main__':
    sys.exit(main())
