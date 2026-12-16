"""
rebuild.py - each revision of a text file Claude wrote in a chat, rebuilt from the conversation's
held record (issues/1273).

The record holds every tool call Claude made, on every branch: the whole text of each create_file,
the old and new text of each str_replace, each bash_tool command, each view and its result, and
each tool result that hands a file over. The sandbox the calls ran in is one machine whatever
branch a message is on, so every call is replayed in the order it was made - its start_timestamp,
else its message's created_at - and a file handed over is rebuilt as the text its path held when
it was. A bash_tool command is followed where it writes a file by a heredoc (cat > path << 'END'),
copies one by cp or moves one by mv - a directory by -r, each file a wildcard matches in its
directory, several sources into a directory; any other write to a path - sed -i, a redirect, a
program's output - leaves its text unknown until a whole text is written to it again. present_files
copies each file it is given to the path its result hands over. Each view result is
evidence: a line it shows that the replayed text does not hold leaves the text unknown, as does an
edit claude.ai answered as done whose old text the replay finds other than once - the record
misses a call.
"""
import fnmatch
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import PurePosixPath

from declared_parser import verb_parser
import facts

HOME = '/home/claude'
OUTPUTS = '/mnt/user-data/outputs'
HEREDOC = re.compile(r"""cat\s*>\s*(\S+)\s*<<-?\s*['"]?(\w+)['"]?\n(.*?)\n\2(?:\n|$)""", re.S)
WRITES = re.compile(r'(?:>>?\s*|sed\s+-i\S*\s+(?:\S+\s+)*?|tee\s+(?:-a\s+)?)(\S+)')
VIEWED = re.compile(r'^\s*(\d+)\t(.*)$')


@dataclass(frozen=True)
class Rebuilt:
    """One revision handed over: its text where the replay rebuilds it, else why it cannot."""
    path: str
    text: str | None
    why: str | None


def absolute(path: str) -> str:
    """A path a command names, as the sandbox resolves it from Claude's working directory."""
    return str(PurePosixPath(path if path.startswith('/') else f'{HOME}/{path}'))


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


def command(sandbox: Sandbox, line: str) -> None:
    """One bash_tool command, replayed where it writes a file."""
    heredocs = list(HEREDOC.finditer(line))
    rest = HEREDOC.sub('\n', line)
    for heredoc in heredocs:
        sandbox.write(absolute(heredoc.group(1)), heredoc.group(3) + '\n')
    for clause in re.split(r'\n|&&|;|\|\|', rest):
        if copied(sandbox, clause):
            continue
        for written in WRITES.finditer(clause):
            path = absolute(written.group(1))
            if path in sandbox.text or path in sandbox.unknown:
                sandbox.lose(path, facts.phrase('a command the replay cannot follow writes it'))


def copied(sandbox: Sandbox, clause: str) -> bool:
    """One clause replayed where it is a cp or an mv - every source a wildcard matches in its
    directory, a directory by -r, into a directory where the target is one or several sources are
    given; whether it was one."""
    try:
        words = shlex.split(clause, comments=True)
    except ValueError:
        return False
    starts = [n for n, word in enumerate(words) if word in ('cp', 'mv') and (n == 0 or words[n - 1].endswith('|') or words[n - 1] == 'sudo')]
    if not starts:
        return False
    verb, given = words[starts[0]], words[starts[0] + 1:]
    flags = [word for word in given if word.startswith('-')]
    operands = [word for word in given if not word.startswith('-')]
    if len(operands) < 2:
        return False
    recursive = any(set(flag.lstrip('-')) & set('rRa') for flag in flags if not flag.startswith('--')) or '--recursive' in flags
    *patterns, named = operands
    target = absolute(named.rstrip('/') or '/')
    sources = [found for pattern in patterns for found in expanded(sandbox, absolute(pattern))]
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


def rebuilt(conversation: dict) -> dict[str, Rebuilt]:
    """Each file the conversation's record hands over, by the file's uuid, as the replay rebuilds it."""
    return replay(conversation)[1]


def written(conversation: dict) -> frozenset[str]:
    """Each path a call the conversation's record holds writes, as the sandbox resolves it."""
    sandbox = replay(conversation)[0]
    return frozenset(sandbox.text) | frozenset(sandbox.unknown)


def replay(conversation: dict) -> tuple[Sandbox, dict[str, Rebuilt]]:
    """Every call the conversation's record holds, replayed in the order it was made: the sandbox it
    leaves, and each file handed over, by the file's uuid, as its path held when it was."""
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

    sandbox, out = Sandbox(), {}
    for _, _, block in sorted(events, key=when):
        if block.get('type') == 'tool_use':
            continue
        use = calls.get(block.get('tool_use_id') or '', {})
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
    return sandbox, out


def main() -> int:
    """corpus-yoga browser rebuild: each refused revision the held record rebuilds, written."""
    verb_parser('browser', 'rebuild').parse_args()
    import library
    import publish
    import revision
    written = library.rebuild_all() + publish.rebuild(*publish.here()) + revision.rebuild(*revision.here())
    made = [path for path in written if path.parent.name == library.REBUILT]
    named = [path for path in written if path.parent.name == library.UNCAPTURABLE]
    said = facts.phrase('rebuilt {n} revision(s) in {conversations} conversation(s)', n=len(made), conversations=len({path.parent.parent for path in made}))
    if named:
        said += '; ' + facts.phrase('named {n} the record cannot rebuild in {folder}', n=len(named), folder=f'{library.UNCAPTURABLE}/')
    facts.report(None, facts.act('browser', 'rebuild') + ': DONE - ' + said)
    return 0


if __name__ == '__main__':
    sys.exit(main())
