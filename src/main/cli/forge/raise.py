"""raise.py (corpus-yoga forge raise) - a PR or an issue, raised by the forge (issues/884, issues/887).

pr: the title is the first issue's title, verbatim (issues/479); the why section is one aim line
per issue, in src/main/cli/forge/aim.py's grammar; every open blocker of an aimed issue is
aimed at too (issues/482), judged here as the merge judges it. issue: the title is the should,
held to src/main/cli/forge/should.py's grammar; the as-at anchor is derived from the
forge's main; each relation is wired through the blocked_by API as the issue is raised and
read back; a superseded issue is closed, its relations transferred and its ledger note
posted, in the one act. Both faces stamp the Signature from the triad the commit hook
uses (src/main/provider.py), and take the drafter's sections from the body file, which
carries nothing the forge writes. The body as sent is kept beside the act's record, under
logs/forge/raise/<stamp>.md (issues/1069).
"""
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from forge import aim  # the aim's one grammar
from forge import should  # the issue's one grammar
import facts
import provider  # the Signature triad, derived once
import tier
from declared_parser import verb_parser
import send  # every gh call below is a send the declaration names (issues/1022)

REPO = tier.REPO

PARTS = ('### intent', '### extent')   # a PR's what, in this order

RECORD = tier.LOGS_ROOT / 'forge' / 'raise'
FOOTER = ('Generated with', 'Co-Authored-By')
KINDS = ('pr', 'issue')


class Refused(Exception):
    """Why the raise does not happen, said in the effect line."""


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
            raise Refused(f'the body carries {word!r}, which no raised body may')
    return text.strip('\n')


def kind(number: int) -> str:
    """Which of the forge's two kinds holds the number, 'issues' or 'pull': one sequence,
    two kinds, and a PR aims at, is blocked by, blocks or supersedes issues alone (issues/923)."""
    return send.run('quote', 'read', f'repos/{{owner}}/{{repo}}/issues/{number}', '--jq', 'if .pull_request then "pull" else "issues" end')


def issue(number: int) -> tuple[str, str]:
    state, title = send.run('quote', 'issue', str(number), '--json', 'state,title',
                            '--jq', '[.state, .title] | @tsv').split('\t', 1)
    return state, title


def edges(number: int, direction: str) -> list[int]:
    """The issue's blocked_by edges in one direction: 'blocked_by', what it waits on;
    'blocking', what waits on it."""
    rows = send.run('quote', 'dependencies', f'repos/{{owner}}/{{repo}}/issues/{number}/dependencies/{direction}',
                    '--jq', '.[] | [.number, .state] | @tsv')
    return [int(row.split('\t')[0]) for row in rows.splitlines() if row]


def open_blockers(number: int) -> list[int]:
    rows = send.run('quote', 'dependencies', f'repos/{{owner}}/{{repo}}/issues/{number}/dependencies/blocked_by',
                    '--jq', '.[] | select(.state == "open") | .number')
    return [int(row) for row in rows.split() if row]


def node_id(number: int) -> str:
    return send.run('quote', 'read', f'repos/{{owner}}/{{repo}}/issues/{number}', '--jq', '.id')


def wire(blocked: int, blocker: int) -> None:
    """blocked waits on blocker: one blocked_by edge, the forge's one relation."""
    send.run('quote', 'wire', f'repos/{{owner}}/{{repo}}/issues/{blocked}/dependencies/blocked_by',
             '-F', f'issue_id={node_id(blocker)}')


def default_branch() -> str:
    return send.run('quote', 'default-branch')


def record(stamp: str, body: str) -> Path:
    RECORD.mkdir(parents=True, exist_ok=True)
    path = RECORD / f'{stamp}.md'
    path.write_text(body)
    return path


def stamped(triad: str) -> str:
    """The attribution line a raised body opens with, from the triad."""
    return f'Signature: {triad}'


def number_of(url: str) -> int:
    return int(url.rstrip('/').rsplit('/', 1)[-1])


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


def check_pr(args, text: str) -> None:
    """What the pr face refuses before any send."""
    if not args.issue:
        raise Refused('no issue named; a PR aims to complete at least one')
    if not args.head:
        raise Refused('--head names the branch a PR is raised from')
    if args.title or args.blocked_by or args.blocks or args.supersedes:
        raise Refused('--title, --blocked-by, --blocks and --supersedes are the issue face\'s; a PR takes its issues and --head')
    bare = aim.bare(text)
    if aim.PHRASE in bare:
        raise Refused(f'the body says {aim.PHRASE}; the forge writes the aim lines')
    if '## why' in bare:
        raise Refused("the body carries '## why', which the forge writes")
    if closing := aim.closing(text):
        raise Refused(f'the body carries {", ".join(map(repr, closing))}, which GitHub would close on; the merge alone may')
    check_what(text)


def check_issue(args, text: str) -> None:
    """What the issue face refuses before any send."""
    if args.issue or args.head:
        raise Refused('issues and --head are the pr face\'s; an issue takes --title and its relations')
    if not args.title:
        raise Refused('--title states the should an issue is raised for')
    should.check_title(args.title)
    should.check_body(text)


def check_anchors(text: str) -> None:
    """Issues and pull requests share one sequence, so a bare hash names neither kind: each
    anchor says its kind, and the kind it says is the one the forge holds the number as."""
    anchors = aim.anchors(text)
    if bare := sorted({number for word, number in anchors if word is None}):
        raise Refused(f'the body names {", ".join(f"#{n}" for n in bare)} without its kind; write issue #N or pull #N')
    held = {number: 'pull' if kind(number) == 'pull' else 'issue' for number in sorted({number for _word, number in anchors})}
    if wrong := sorted({(word, number) for word, number in anchors if word != held[number]}):
        raise Refused('the body misnames ' + ', '.join(f'{word} #{n}, which is {held[n]} #{n}' for word, n in wrong))


def raise_pr(args, triad: str, text: str, stamp: str) -> tuple[dict, str]:
    numbers = [int(n) for n in args.issue]
    titles: dict[int, str] = {}
    for number in numbers:
        if kind(number) == 'pull':
            raise Refused(f'pull/{number} is a pull request; a PR aims to complete issues, and a closing reference to a PR closes nothing')
        state, title = issue(number)
        if state != 'OPEN':
            raise Refused(f'issues/{number} is {state}; a PR aims only at an open issue')
        titles[number] = title
    for number in numbers:
        for blocker in open_blockers(number):
            if blocker not in numbers:
                raise Refused(f'issues/{number} is blocked by open issues/{blocker}, which this PR does not aim to complete (issues/482)')
    base = default_branch()
    why = '## why\n\n' + '\n'.join(aim.line(number, titles[number]) for number in numbers)
    sent = record(stamp, f'{stamped(triad)}\n\n{why}\n\n{text}\n')
    url = send.run('quote', 'create-pr', '--base', base, '--head', args.head,
                   '--title', titles[numbers[0]], '--body-file', str(sent))
    pr = number_of(url)
    outcomes = {'did raise': {f'pull/{pr}': url, 'head': args.head, 'base': base, 'title copies': f'issues/{numbers[0]}',
                              'aims to complete': {f'issues/{n}': titles[n] for n in numbers},
                              'body': str(sent.relative_to(REPO))}}
    return outcomes, facts.act('forge', 'raise') + f': DONE - did raise pull/{pr} at {args.head} for ' + ', '.join(f'issues/{n}' for n in numbers)


def raise_issue(args, triad: str, text: str, stamp: str) -> tuple[dict, str]:
    blocked_by = [int(n) for n in args.blocked_by or []]
    blocks = [int(n) for n in args.blocks or []]
    supersedes = int(args.supersedes) if args.supersedes else None
    for number in blocked_by + blocks + ([supersedes] if supersedes else []):
        if kind(number) == 'pull':
            raise Refused(f'pull/{number} is a pull request; a relation is wired to an issue, and --supersedes closes one')
        state, _ = issue(number)
        if state != 'OPEN':
            raise Refused(f'issues/{number} is {state}; a relation is wired to an open issue')
    branch = default_branch()
    sha, subject = send.run('quote', 'read', f'repos/{{owner}}/{{repo}}/commits/{branch}',
                            '--jq', '[.sha, (.commit.message | split("\\n")[0])] | @tsv').split('\t', 1)
    date = stamp[:10]
    machine = provider.machine()
    body = should.compose(stamped(triad), text, should.as_at(sha, subject, machine, date), supersedes)
    sent = record(stamp, body)
    url = send.run('quote', 'create-issue', '--title', args.title, '--body-file', str(sent))
    number = number_of(url)
    if supersedes:
        blocked_by = blocked_by + [n for n in edges(supersedes, 'blocked_by') if n not in blocked_by and n != number]
        blocks = blocks + [n for n in edges(supersedes, 'blocking') if n not in blocks and n != number]
    for blocker in blocked_by:
        wire(number, blocker)
    for blocked in blocks:
        wire(blocked, number)
    if supersedes:
        note = (f'{stamped(triad)}\n\nSuperseded by #{number} on the maintainer\'s word, {machine}, {date}, '
                f'at {branch} @ {sha[:7]}; its relations are transferred to #{number}.')
        send.run('quote', 'close', str(supersedes), '--reason', 'not planned', '--comment', note)
    read_blocked_by = edges(number, 'blocked_by')
    read_blocks = edges(number, 'blocking')
    outcomes = {'did raise': {f'issues/{number}': url, 'title': args.title, 'as at': should.as_at(sha, subject, machine, date),
                              'blocked by': [f'issues/{n}' for n in read_blocked_by] or 'none',
                              'blocks': [f'issues/{n}' for n in read_blocks] or 'none',
                              **({'did supersede': f'issues/{supersedes}'} if supersedes else {}),
                              'body': str(sent.relative_to(REPO))}}
    wired = sorted(set(blocked_by) ^ set(read_blocked_by)) + sorted(set(blocks) ^ set(read_blocks))
    if wired:
        return outcomes, facts.act('forge', 'raise') + f': NOT DONE - did raise issues/{number}, but the forge reads edges other than those wired, ' + ', '.join(f'issues/{n}' for n in wired)
    return outcomes, (facts.act('forge', 'raise') + f': DONE - did raise issues/{number}; blocked by {len(read_blocked_by)}, blocking {len(read_blocks)}'
                          + (f'; did supersede issues/{supersedes}' if supersedes else ''))


def main(argv: list[str]) -> int:
    args = verb_parser('forge', 'raise').parse_args(argv)
    os.chdir(REPO)  # gh resolves {owner}/{repo} from the checkout's remote
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H%M%SZ')
    try:
        if args.kind not in KINDS:
            raise Refused(f'the kind is pr or issue, not {args.kind!r}')
        text = drafted(Path(args.body))
        (check_pr if args.kind == 'pr' else check_issue)(args, text)
        if (unsigned := provider.unsigned()) is not None:
            raise Refused(unsigned)
        check_anchors(text)
        signature = provider.signature()
        if signature.count('/') != 2:
            raise Refused(f'the Signature triad is not derivable here: {signature}; the session names no provider the registry declares')
        face = raise_pr if args.kind == 'pr' else raise_issue
        outcomes, effect = face(args, signature, text, stamp)
    except (Refused, send.SendRefused, ValueError) as why:
        facts.report(None, facts.act('forge', 'raise') + f': NOT DONE - {why}')
        return 1
    except subprocess.CalledProcessError:
        facts.report(None, facts.act('forge', 'raise') + ': NOT DONE - a gh call failed; the NOT-done line above names it')
        return 1
    facts.report(outcomes, effect)
    return 0 if effect.startswith(facts.act('forge', 'raise') + ': DONE') else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
