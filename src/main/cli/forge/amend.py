"""amend.py (corpus-yoga forge amend) - the standing body of an issue or a PR, written again from
the drafter's sections (issues/1359). What the forge wrote when it was raised is kept as it
stands: the Signature, a PR's aim lines, an issue's as-at anchor and its supersession line.
"""
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from forge import post
from forge import should  # the issue's one grammar
import facts
import tier
from declared_parser import verb_parser
import send  # every gh call below is a send the declaration names (issues/1022)

RECORD = tier.LOGS_ROOT / 'forge' / 'amend'
_SIGNATURE = re.compile(r'Signature: \S+(?=\n|$)')
_AS_AT = re.compile(r'^### as at\n+(.*?)\n+(?=^##)', re.M | re.S)
_SUPERSEDES = re.compile(r'^- Supersedes #(\d+)\.\s*\Z', re.M)


def amended(kind: str, standing: str, text: str) -> str:
    """The body as it would stand: the drafter's sections in place of the last, and what the
    forge wrote kept."""
    standing = standing.replace('\r\n', '\n')
    signature = _SIGNATURE.match(standing)
    if not signature:
        raise post.Refused('the standing body opens with no Signature, so what the forge wrote of it cannot be told from what was drafted')
    if kind == 'pull':
        post.check_pr_text(text)
        why, found, _ = standing.partition('\n## what')
        if not found or not text.startswith('## what'):
            raise post.Refused(f'{"the standing body" if not found else "the body file"} holds no `## what` to amend from')
        return f'{why}\n{text}\n'
    should.check_body(text)
    anchor = _AS_AT.search(standing)
    if not anchor:
        raise post.Refused('the standing body holds no `### as at`, which an issue is anchored by')
    superseded = _SUPERSEDES.search(standing)
    return should.compose(signature.group(0), text, anchor.group(1), int(superseded.group(1)) if superseded else None)


def main(argv: list[str]) -> int:
    args = verb_parser('forge', 'amend').parse_args(argv)
    os.chdir(tier.REPO)  # gh resolves {owner}/{repo} from the checkout's remote
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H%M%SZ')
    try:
        number = int(args.number)
        text = post.drafted(Path(args.body))
        post.names_no_one({'the body file': text})
        kind = post.kind(number)
        standing = send.run('quote', 'read', f'repos/{{owner}}/{{repo}}/issues/{number}', '--jq', '.body // ""')
        body = amended(kind, standing, text)
        post.names_no_one({'the body as it would stand': body})
        sent = post.record(RECORD, stamp, body)
        send.run('quote', 'amend', f'repos/{{owner}}/{{repo}}/issues/{number}', '-F', f'body=@{sent}', '--jq', '.html_url')
    except (post.Refused, send.SendRefused, ValueError) as why:
        facts.report(None, facts.act('forge', 'amend') + f': NOT DONE - {why}')
        return 1
    except subprocess.CalledProcessError:
        facts.report(None, facts.act('forge', 'amend') + ': NOT DONE - a gh call failed; the NOT-done line above names it')
        return 1
    facts.report({'did amend': {f'{kind}/{number}': sent.relative_to(tier.REPO).as_posix() if sent.is_relative_to(tier.REPO) else str(sent)}},
                 facts.act('forge', 'amend') + f': DONE - did amend {kind}/{number}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
