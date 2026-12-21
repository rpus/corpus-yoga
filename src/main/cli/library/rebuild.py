"""
rebuild.py - each revision of a text file Claude wrote in a chat, rebuilt from the conversation's
held record (issues/1273).

The record holds every tool call Claude made, on every branch: the whole text of each create_file,
the old and new text of each str_replace, each bash_tool command, each view and its result, and
each tool result that hands a file over. The sandbox the calls ran in is one machine whatever
branch a message is on, so every call is replayed in the order it was made - its start_timestamp,
else its message's created_at - and a file handed over is rebuilt as the text its path held when
it was. A bash_tool command is read as the shell reads it - its quoting, its operators, its
comments, and each heredoc's body set aside - and followed where it writes a file by a heredoc
given to cat or tee, written or appended by its redirect, or copies one by cp or moves one by mv -
a directory by -r, each file a wildcard matches in its directory, several sources into a directory;
any other write to a path - sed -i, a redirect of a program's output, a program that names the path,
unless it is one known only to read - leaves its text unknown until a whole text is written to it
again, as does every path the replay knows that a command it cannot read names. present_files
copies each file it is given to the path its result hands over. Each view result is
evidence: a line it shows that the replayed text does not hold leaves the text unknown, as does an
edit claude.ai answered as done whose old text the replay finds other than once - the record
misses a call.
"""
import fnmatch
import posixpath
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import PurePosixPath

from declared_parser import verb_parser
import facts
import spell

HOME = '/home/claude'
HEREDOC = re.compile(r"""(?<!<)<<(?!<)-?[ \t]*(['"]?)(\w+)\1([^\n]*)\n(.*?)^[ \t]*\2[ \t]*(?:\n|\Z)""", re.S | re.M)
BODY = '\x00heredoc'
REDIRECTS = {'>': False, '>|': False, '&>': False, '>>': True, '&>>': True}
SEPARATOR = set(';&|\n')
PUNCTUATION = set(';&|<>()\n')
SED_IN_PLACE = re.compile(r'-[nrsuzE]*i')
PYTHON = re.compile(r'python[\d.]*$')
INTERPRETER = re.compile(r'(?:python[\d.]*|bash|sh|zsh|dash|node|perl|ruby|Rscript)$')
PYTHON_WRITES = re.compile(r"""open\([^\n]*?,\s*(?:mode\s*=\s*)?['"][rbt]*[wax+]|\.write\(|\.write_(?:text|bytes)\(|\.writelines\(|shutil\.|"""
                           r"""os\.(?:rename|replace|remove|unlink|truncate)\(|\.(?:unlink|rename|touch|truncate)\(|\.save\(|savefig\(|\.to_(?:csv|excel|json|parquet)\(""")
READS = frozenset({'cat', 'head', 'tail', 'grep', 'egrep', 'fgrep', 'rg', 'ls', 'wc', 'diff', 'cmp', 'file', 'stat',
                   'md5sum', 'sha256sum', 'shasum', 'less', 'more', 'echo', 'printf', 'sort', 'uniq', 'cut', 'tr',
                   'jq', 'test', '[', 'cd', 'pwd', 'which', 'chmod', 'mkdir', 'nl', 'od', 'xxd', 'hexdump', 'true',
                   'pdflatex', 'xelatex', 'lualatex', 'latex', 'bibtex', 'biber', 'makeindex'})
VIEWED = re.compile(r'^\s*(\d+)\t(.*)$')


@dataclass(frozen=True)
class Rebuilt:
    """One revision handed over: its text where the replay rebuilds it, else why it cannot."""
    path: str
    text: str | None
    why: str | None


def absolute(path: str, working: str = HOME) -> str:
    """A path a command names, as the sandbox resolves it from the working directory."""
    return posixpath.normpath(path if path.startswith('/') else f'{working}/{path}')


def said(block: dict) -> str:
    """The text a tool result says."""
    content = block.get('content')
    if isinstance(content, str):
        return content
    return ''.join(item.get('text', '') for item in content or [] if isinstance(item, dict))


def handed(block: dict) -> list[tuple[str, str | None]]:
    """Each file a tool result hands over, by path and the file's uuid."""
    out = [(item['file_path'], item.get('uuid')) for item in block.get('content') or []
           if isinstance(item, dict) and item.get('type') == 'local_resource' and item.get('file_path')]
    return out + [(delivered['path'], delivered.get('file_uuid')) for delivered in block.get('file_deliveries') or [] if delivered.get('path')]


class Sandbox:
    """Each path's text as the replay knows it: the text, or why it is unknown."""

    def __init__(self) -> None:
        self.text: dict[str, str] = {}
        self.unknown: dict[str, str] = {}
        self.working = HOME

    def write(self, path: str, text: str) -> None:
        self.text[path] = text
        self.unknown.pop(path, None)

    def lose(self, path: str, why: str) -> None:
        self.text.pop(path, None)
        self.unknown[path] = why

    def copy(self, source: str, target: str) -> None:
        if source in self.text:
            self.write(target, self.text[source])
        else:
            self.lose(target, self.unknown.get(source, facts.phrase('no call the record holds writes its text')))

    def paths(self) -> set[str]:
        """Every path the replay has seen written."""
        return set(self.text) | set(self.unknown)

    def directory(self, path: str) -> bool:
        """Whether a path the replay has seen written stands beneath `path`."""
        return any(known.startswith(path + '/') for known in self.paths())

    def at(self, path: str) -> Rebuilt:
        if path in self.text:
            return Rebuilt(path, self.text[path], None)
        return Rebuilt(path, None, self.unknown.get(path, facts.phrase('no call the record holds writes its text')))


def separated(text: str) -> str:
    """A command as the shell splits its lines: a backslash before a newline outside single quotes
    joins the two lines, a comment runs to its line's end, and a newline outside quotes ends a
    clause, marked by a ; after it since shlex takes a comment's newline with the comment."""
    out, quote, at = '', '', 0
    while at < len(text):
        char = text[at]
        if char == '\\' and quote != "'" and text[at + 1:at + 2] == '\n':
            at += 2
            continue
        if char == '\\' and quote != "'":
            out += text[at:at + 2]
            at += 2
            continue
        if char == '#' and not quote and (not out or out[-1] in ' \t\n;&|()'):
            end = text.find('\n', at)
            end = len(text) if end < 0 else end
            out += text[at:end]
            at = end
            continue
        if char in '\'"' and quote in ('', char):
            quote = '' if quote else char
        out += char + (';' if char == '\n' and not quote else '')
        at += 1
    return out


def command(sandbox: Sandbox, line: str) -> None:
    """One bash_tool command, replayed where it writes a file."""
    bodies: list[str] = []

    def set_aside(heredoc: re.Match) -> str:
        bodies.append(heredoc.group(4))
        return f' {BODY}{len(bodies) - 1} {heredoc.group(3)}\n'

    text = HEREDOC.sub(set_aside, line)
    try:
        lexer = shlex.shlex(separated(text), posix=True, punctuation_chars=';&|<>()\n')
        lexer.whitespace, lexer.whitespace_split, lexer.commenters = ' \t\r', True, '#'
        words = [piece for word in lexer for piece in (re.findall(r'[<>]\(|[()]|[^()]+', word) if set(word) <= PUNCTUATION else [word])]
    except ValueError:
        unread(sandbox, text)
        return
    clause: list[str] = []
    sandbox.working, outer, substituted = HOME, [], 0
    for at, word in enumerate(words + [';']):
        if word in ('<(', '>(') or word == ')' and substituted:
            substituted += 1 if word != ')' else -1
            clause.append(word)
        elif set(word) <= SEPARATOR or word in ('(', ')'):
            if clause:
                clause = clause[1:] if clause[0] == 'sudo' else clause
                if clause[0] in ('cd', 'pushd', 'popd'):
                    target = clause[1] if len(clause) > 1 and clause[0] != 'popd' else None
                    if target is None and clause[0] != 'cd' or target is not None and (target == '-' or any(c in target for c in '$`')):
                        unread(sandbox, ' '.join(words[at:]) + ''.join(bodies))
                        return
                    target = HOME if target is None else HOME + target[1:] if target.startswith('~') else target
                    sandbox.working = absolute(target, sandbox.working)
                elif not (fed(sandbox, clause, bodies) or copied(sandbox, clause) or edited(sandbox, clause)):
                    for path in writes(clause) + ran(sandbox, clause, bodies):
                        sandbox.lose(absolute(path, sandbox.working), facts.phrase('a command the replay cannot follow writes it'))
            clause = []
            if word == '(':
                outer.append(sandbox.working)
            elif word == ')' and outer:
                sandbox.working = outer.pop()
        else:
            clause.append(word)


def unread(sandbox: Sandbox, text: str) -> None:
    """A command the replay cannot read, or the rest of one from where it cannot: each path it
    names given up."""
    for path in sorted(sandbox.paths()):
        if path in text or path.removeprefix(HOME + '/') in text:
            sandbox.lose(path, facts.phrase('a command the replay cannot read names it'))


def redirected(clause: list[str]) -> tuple[list[str], list[tuple[str, bool]]]:
    """A clause's words less its redirects, and each path a redirect writes - whether it appends.
    A descriptor's number before a redirect is the redirect's, never an operand."""
    words: list[str] = []
    targets: list[tuple[str, bool]] = []
    skip = False
    for n, word in enumerate(clause):
        if skip:
            skip = False
        elif word in REDIRECTS and n + 1 < len(clause):
            if words and words[-1].isdigit():
                words.pop()
            if not clause[n + 1].startswith('/dev/'):
                targets.append((clause[n + 1], REDIRECTS[word]))
            skip = True
        elif word in ('<', '>&', '<&') and n + 1 < len(clause):
            if words and words[-1].isdigit():
                words.pop()
            skip = True
        else:
            words.append(word)
    return words, targets


def fed(sandbox: Sandbox, clause: list[str], bodies: list[str]) -> bool:
    """One clause replayed where it is a heredoc given to cat with one redirect, or to tee with one
    file - written, or appended where the redirect or -a appends; whether it was one."""
    words, targets = redirected(clause)
    given = [word for word in words if word.startswith(BODY)]
    if len(given) != 1:
        return False
    body = bodies[int(given[0][len(BODY):])]
    rest = [word for word in words if word not in given]
    if rest == ['cat'] and len(targets) == 1:
        path, appends = targets[0]
    elif rest[:1] == ['tee'] and not targets:
        appends = '-a' in rest or '--append' in rest
        files = [word for word in rest[1:] if not word.startswith('-')]
        if len(files) != 1:
            return False
        path = files[0]
    else:
        return False
    path = absolute(path, sandbox.working)
    if not appends:
        sandbox.write(path, body)
    elif path in sandbox.text:
        sandbox.write(path, sandbox.text[path] + body)
    else:
        sandbox.lose(path, facts.phrase('a command the replay cannot follow writes it'))
    return True


def ran(sandbox: Sandbox, clause: list[str], bodies: list[str]) -> list[str]:
    """Each path the replay knows that a clause names - by its words, by a heredoc's body, or by the
    text of a script file the replay holds that the clause runs - where its program is none known
    only to read, and is no python whose script, given as a heredoc, by -c or as a file whose text
    the replay holds, holds no write; a script file a clause runs is its program, never a path it
    writes."""
    words, _ = redirected(clause)
    if not words or words[0] in READS or words[0] in ('sed', 'tee', 'cp', 'mv'):
        return []
    working = sandbox.working
    inline = [bodies[int(word[len(BODY):])] for word in words if word.startswith(BODY)]
    operands = [word for word in words[1:] if not word.startswith('-') and not word.startswith(BODY)]
    if INTERPRETER.match(PurePosixPath(words[0]).name):
        program = absolute(operands[0], working) if operands and not inline and '-c' not in words else None
    else:
        program = absolute(words[0], working) if '/' in words[0] else None
    held = sandbox.text.get(program, '') if program is not None else ''
    if PYTHON.match(PurePosixPath(words[0]).name):
        script = (inline[0] if inline else words[words.index('-c') + 1] if '-c' in words[:-1]
                  else held if program in sandbox.text else None)
        if script is not None and not PYTHON_WRITES.search(script):
            return []
    words = [word for word in words if program is None or absolute(word, working) != program]
    named = {absolute(word, working) for word in words if not word.startswith(BODY)}
    given = ''.join(inline) + ' '.join(words) + held

    def mentioned(path: str) -> bool:
        return path in given or path.startswith(working + '/') and path[len(working) + 1:] in given
    return sorted(path for path in sandbox.paths() if path != program and (path in named or mentioned(path)))


def writes(clause: list[str]) -> list[str]:
    """Each path a clause writes that the replay does not follow: each redirect's, each file sed
    -i edits, each file tee writes."""
    words, targets = redirected(clause)
    written = [path for path, _ in targets]
    verb, given = (words[0], words[1:]) if words else ('', [])
    if verb == 'tee':
        written += [word for word in given if not word.startswith('-') and not word.startswith(BODY)]
    elif verb == 'sed' and any(SED_IN_PLACE.match(word) or word.startswith('--in-place') for word in given):
        operands, scripted, skip = [], False, False
        for word in given:
            if skip:
                skip = False
            elif word in ('-e', '--expression', '-f', '--file'):
                scripted = skip = True
            elif word.startswith(('-e', '-f', '--expression=', '--file=')):
                scripted = True
            elif not word.startswith('-'):
                operands.append(word)
        written += operands if scripted else operands[1:]
    return written


def substitutions(script: str, extended: bool) -> list[tuple[re.Pattern, str, bool]] | None:
    """A sed script's s commands, each its pattern, its replacement as re.sub reads one, and
    whether it replaces every match - None where the script holds anything else."""
    out: list[tuple[re.Pattern, str, bool]] = []
    at = 0
    while True:
        while at < len(script) and script[at] in ' \t\n;':
            at += 1
        if at == len(script):
            return out
        if script[at] != 's' or at + 1 == len(script) or script[at + 1] in '\\\n ':
            return None
        delimiter, parts, at = script[at + 1], [], at + 2
        for _ in range(2):
            part = ''
            while at < len(script) and script[at] != delimiter:
                part += script[at:at + 2] if script[at] == '\\' else script[at]
                at += 2 if script[at] == '\\' else 1
            if at >= len(script):
                return None
            parts.append(part)
            at += 1
        flags = ''
        while at < len(script) and script[at] not in ';\n':
            flags += script[at]
            at += 1
        flags = flags.strip()
        if flags not in ('', 'g'):
            return None
        pattern = translated(parts[0], delimiter, extended)
        replacement = replaced(parts[1], delimiter)
        if pattern is None or replacement is None:
            return None
        try:
            out.append((re.compile(pattern), replacement, flags == 'g'))
        except re.error:
            return None


def translated(pattern: str, delimiter: str, extended: bool) -> str | None:
    """A sed pattern as Python's re reads it - basic, or extended by -E - None where it holds a
    construct the two read differently."""
    out, at = '', 0
    while at < len(pattern):
        char = pattern[at]
        if char == '\\':
            if at + 1 == len(pattern):
                return None
            following = pattern[at + 1]
            if following == delimiter or following in '.*[]^$\\/':
                out += re.escape(following)
            elif following in 'b<>':
                out += '\\b'
            elif following == 'n':
                out += '\n'
            elif following == 't':
                out += '\t'
            elif following.isdigit() and following != '0':
                out += '\\' + following
            elif not extended and following in '(){}|+?':
                out += following
            elif extended and following in '(){}|+?':
                out += re.escape(following)
            else:
                return None
            at += 2
        elif char == '[':
            end = pattern.find(']', at + (3 if pattern[at + 1:at + 2] == '^' else 2))
            if end < 0 or '[:' in pattern[at:end] or '\\' in pattern[at:end]:
                return None
            out += pattern[at:end + 1]
            at = end + 1
        elif char in '(){}|+?':
            out += char if extended else re.escape(char)
            at += 1
        else:
            out += char
            at += 1
    return out


def replaced(replacement: str, delimiter: str) -> str | None:
    """A sed replacement as re.sub reads one: & the whole match, \\1 to \\9 a group - None where it
    holds an escape the two read differently."""
    out, at = '', 0
    while at < len(replacement):
        char = replacement[at]
        if char == '\\':
            if at + 1 == len(replacement):
                return None
            following = replacement[at + 1]
            if following.isdigit():
                out += f'\\g<{following}>'
            elif following == 'n':
                out += '\n'
            elif following == 't':
                out += '\t'
            elif following == delimiter or following in '&\\/':
                out += '\\\\' if following == '\\' else following
            else:
                return None
            at += 2
        elif char == '&':
            out += '\\g<0>'
            at += 1
        else:
            out += char
            at += 1
    return out


def edited(sandbox: Sandbox, clause: list[str]) -> bool:
    """A sed -i whose script is only s commands, replayed: each line of each file it edits run
    through them in order, as sed runs it. False where the clause is any other, or edits a file
    whose text the replay does not hold."""
    words, targets = redirected(clause)
    if not words or words[0] != 'sed' or targets:
        return False
    scripts, files, in_place, extended, given = [], [], False, False, iter(words[1:])
    for word in given:
        if word in ('-e', '--expression'):
            scripts.append(next(given, ''))
        elif word.startswith('--expression='):
            scripts.append(word.split('=', 1)[1])
        elif word in ('-i', '--in-place'):
            in_place = True
        elif word in ('-E', '-r', '--regexp-extended'):
            extended = True
        elif word.startswith('-') and len(word) > 1 and set(word[1:]) <= set('Eir') and word.endswith('i'):
            in_place, extended = True, extended or bool(set(word[1:]) & set('Er'))
        elif word.startswith('-'):
            return False
        else:
            files.append(word)
    if not scripts and files:
        scripts.append(files.pop(0))
    commands = substitutions('\n'.join(scripts), extended) if in_place and scripts and files else None
    paths = [absolute(path, sandbox.working) for path in files]
    if commands is None or any(path not in sandbox.text for path in paths):
        return False
    for path in paths:
        lines = sandbox.text[path].split('\n')
        for n, line in enumerate(lines):
            for pattern, replacement, every in commands:
                line = pattern.sub(replacement, line, count=0 if every else 1)
            lines[n] = line
        sandbox.write(path, '\n'.join(lines))
    return True


def copied(sandbox: Sandbox, clause: list[str]) -> bool:
    """One clause replayed where it is a cp or an mv - every source a wildcard matches in its
    directory, a directory by -r, into a directory where the target is one or several sources are
    given; whether it was one."""
    words, targets = redirected(clause)
    if not words or words[0] not in ('cp', 'mv') or targets:
        return False
    verb, given = words[0], words[1:]
    flags = [word for word in given if word.startswith('-')]
    operands = [word for word in given if not word.startswith('-')]
    if len(operands) < 2:
        return False
    recursive = any(set(flag.lstrip('-')) & set('rRa') for flag in flags if not flag.startswith('--')) or '--recursive' in flags
    *patterns, named = operands
    target = absolute(named.rstrip('/') or '/', sandbox.working)
    sources = [found for pattern in patterns for found in expanded(sandbox, absolute(pattern, sandbox.working))]
    into = named.endswith('/') or len(patterns) > 1 or sandbox.directory(target) or any(c in ''.join(patterns) for c in '*?[')
    for source in sources:
        landing = f'{target}/{PurePosixPath(source).name}' if into else target
        if sandbox.directory(source) and source not in sandbox.paths():
            if not recursive and verb == 'cp':
                continue
            for known in sorted(sandbox.paths()):
                if known.startswith(source + '/'):
                    sandbox.copy(known, landing + known[len(source):])
                    if verb == 'mv':
                        sandbox.lose(known, facts.phrase('a command the replay cannot follow writes it'))
        else:
            sandbox.copy(source, landing)
            if verb == 'mv':
                sandbox.lose(source, facts.phrase('a command the replay cannot follow writes it'))
    return True


def expanded(sandbox: Sandbox, pattern: str) -> list[str]:
    """The paths a source names: each the replay has seen written in the pattern's directory that a
    wildcard matches, or the source itself."""
    if not any(c in pattern for c in '*?['):
        return [pattern]
    depth = pattern.count('/')
    return sorted(known for known in sandbox.paths() if known.count('/') == depth and fnmatch.fnmatchcase(known, pattern))


def presented(sandbox: Sandbox, given: dict, block: dict) -> None:
    """A present_files result replayed: each file it was given copied to the path the result hands
    it over at, paired in order."""
    paths = [path for path in given.get('filepaths') or [] if isinstance(path, str)]
    handed_over = [path for path, _ in handed(block)]
    if len(paths) != len(handed_over):
        return
    for source, target in zip(paths, handed_over):
        if absolute(source) != absolute(target):
            sandbox.copy(absolute(source), absolute(target))


def viewed(sandbox: Sandbox, path: str, result: str) -> None:
    """A view result read against the replayed text: a line it shows that the text does not hold
    leaves the text unknown - past the text's last line, only the empty line after a final
    newline is held."""
    if path not in sandbox.text:
        return
    lines = sandbox.text[path].split('\n')
    for shown in filter(None, (VIEWED.match(line) for line in result.splitlines())):
        n, text = int(shown.group(1)), shown.group(2)
        if n > len(lines) or lines[n - 1] != text:
            sandbox.lose(path, facts.phrase('a view the record holds shows line {n} other than the replay', n=n))
            return


def ordered(conversation: dict) -> list[tuple[dict, dict]]:
    """Each tool result the record holds, with the call it answers, in the order the calls were
    made: the call's start_timestamp, else its message's created_at - one sandbox serves every
    branch."""
    calls: dict[str, dict] = {}
    events: list[tuple[str, int, dict]] = []
    for message in conversation.get('chat_messages') or []:
        for block in message.get('content') or []:
            if block.get('type') == 'tool_use':
                calls[block.get('id') or ''] = block
            if block.get('type') in ('tool_use', 'tool_result'):
                events.append((message.get('created_at') or '', len(events), block))

    def when(event: tuple[str, int, dict]) -> tuple[str, int, int]:
        at, seq, block = event
        use = block if block.get('type') == 'tool_use' else calls.get(block.get('tool_use_id') or '', {})
        return (use.get('start_timestamp') or at, 0 if block is use else 1, seq)

    return [(calls.get(block.get('tool_use_id') or '', {}), block) for _, _, block in sorted(events, key=when)
            if block.get('type') == 'tool_result']


def rebuilt(conversation: dict) -> dict[str, Rebuilt]:
    """Each file the conversation's record hands over, by the file's uuid, as the replay rebuilds it."""
    sandbox, out = Sandbox(), {}
    for use, block in ordered(conversation):
        given = use.get('input') or {}
        if not block.get('is_error'):
            if use.get('name') == 'create_file' and given.get('path') is not None and given.get('file_text') is not None:
                sandbox.write(absolute(given['path']), given['file_text'])
            elif use.get('name') == 'str_replace' and given.get('path') is not None:
                path = absolute(given['path'])
                if path in sandbox.text:
                    found = sandbox.text[path].count(given.get('old_str', ''))
                    if found == 1:
                        sandbox.write(path, sandbox.text[path].replace(given['old_str'], given.get('new_str', '')))
                    else:
                        sandbox.lose(path, facts.phrase('an edit claude.ai answered as done finds its old text {n} times - the record misses a call', n=found))
            elif use.get('name') == 'bash_tool':
                command(sandbox, given.get('command', ''))
            elif use.get('name') == 'view' and given.get('path') is not None:
                viewed(sandbox, absolute(given['path']), said(block))
            elif use.get('name') == 'present_files':
                presented(sandbox, given, block)
        for path, uuid in handed(block):
            if uuid:
                out[uuid] = sandbox.at(absolute(path))
    return out


def main() -> int:
    """corpus-yoga browser rebuild: its folders remade whole from what data/input holds."""
    verb_parser('browser', 'rebuild').parse_args()
    import folder
    import library
    import publish
    import rerun
    import sandbox
    pages = publish.here()
    tree = library.rebuilds(pages=pages)
    library.write_rebuilds(tree)
    made = [path for path in tree if not path.name.endswith(library.ERROR)]
    named = [path for path in tree if path.name.endswith(library.ERROR)]
    said = facts.phrase('rebuilt {n} revision(s) in {conversations} conversation(s)', n=len(made), conversations=len({path.parent for path in made}))
    if named:
        said += '; ' + facts.phrase('named {n} the record cannot rebuild, each at its path with {suffix} appended', n=len(named), suffix=library.ERROR)
    if not sandbox.answers():
        said += '; ' + facts.phrase('no rerun - no docker daemon answers here')
    elif not sandbox.stands():
        said += '; ' + facts.phrase('no rerun - the sandbox image is not built here') + ' - ' + spell.line('sandbox', 'build')
    else:
        reruns, compared, read_inputs = library.chat_reruns(pages[1], sandbox.rerun_chat, image=sandbox.tag())
        root = library.rebuilt_root(library.OUTPUT, 'chat', library.RERUN)
        files = {path.relative_to(root).as_posix(): data for path, data in reruns.items()}
        held = {name: (root / name).read_bytes() for name in files if (root / name).is_file()}
        why = {name: rerun.difference(before, files[name], name) for name, before in held.items()}
        folder.reconcile(root, files, same=lambda name, before, data: rerun.difference(before, data, name) is None)
        library.RERUN_INPUTS.mkdir(parents=True, exist_ok=True)
        for uuid, digest in read_inputs.items():
            (library.RERUN_INPUTS / uuid).write_text(digest + '\n')
        said += '; ' + facts.phrase('rerun {n} revision(s) - against the reading, {compared}', n=len(reruns),
                                    compared=', '.join(f'{name} {n}' for name, n in compared.items()))
        if held:
            other = sorted(f'{name} ({differs})' for name, differs in why.items() if differs is not None)
            identical = sum(1 for name, before in held.items() if before == files[name])
            said += '; ' + facts.phrase('against what rerun/ held, {same} the same bytes, {within} the same up to the declared latitude, {other} other',
                                        same=identical, within=len(held) - identical - len(other), other=len(other))
            if other:
                said += ' - ' + ', '.join(other)
    facts.report(None, facts.act('browser', 'rebuild') + ': DONE - ' + said)
    return 0


if __name__ == '__main__':
    sys.exit(main())
