"""comment.py (corpus-yoga forge comment) - a comment posted on the thread of an issue or a PR,
its Signature stamped by the forge (issues/1466).
"""
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from forge import post
import facts
import provider  # the Signature triad, derived once
import tier
from declared_parser import verb_parser
import send  # every gh call below is a send the declaration names (issues/1022)

RECORD = tier.LOGS_ROOT / 'forge' / 'comment'


def main(argv: list[str]) -> int:
    args = verb_parser('forge', 'comment').parse_args(argv)
    os.chdir(tier.REPO)  # gh resolves {owner}/{repo} from the checkout's remote
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H%M%SZ')
    try:
        number = int(args.number)
        text = post.drafted(Path(args.body))
        if not text.strip():
            raise post.Refused('the body file is empty')
        unchecked = post.calls_no_one({'the body file': text})
        if (unsigned := provider.unsigned()) is not None:
            raise post.Refused(unsigned)
        signature = provider.signature()
        if signature.count('/') != 2:
            raise post.Refused(f'the Signature triad is not derivable here: {signature}; the session names no provider the registry declares')
        post.check_anchors(text)
        kind = post.kind(number)
        sent = post.record(RECORD, stamp, f'{post.stamped(signature)}\n\n{text}\n')
        url = send.run('quote', 'comment', f'repos/{{owner}}/{{repo}}/issues/{number}/comments', '-F', f'body=@{sent}', '--jq', '.html_url')
    except (post.Refused, send.SendRefused, ValueError) as why:
        facts.report(None, facts.act('forge', 'comment') + f': NOT DONE - {why}')
        return 1
    except subprocess.CalledProcessError:
        facts.report(None, facts.act('forge', 'comment') + ': NOT DONE - a gh call failed; the NOT-done line above names it')
        return 1
    facts.report({'did comment on': {f'{kind}/{number}': url, **unchecked}}, facts.act('forge', 'comment') + f': DONE - did comment on {kind}/{number}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
