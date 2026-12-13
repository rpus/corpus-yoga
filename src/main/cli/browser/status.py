"""
status.py - bare `corpus-yoga browser`: the capture audit's offline pass, then each account as
last fetched against the captures, and the claude account's artifacts as last fetched (corpus-yoga
browser fetch records both), then the stage's units
of the browser's captures, as one shape (issues/759). Reads; writes nothing, sends nothing.
"""
import sys
from dataclasses import dataclass
from pathlib import Path
import tier  # the tiers, one home (issues/702)
import corpus
import facts
import audit as capture_audit
import account  # this file's sibling
from library import migration_note

REPO = tier.REPO


@dataclass
class Status(capture_audit.Audit):
    """The audit's standing, each account as last fetched against the captures, the claude
    account's artifacts and, by name, each one Claude Code published that no capture brings
    level - the spot bare corpus-yoga status grafts - then the staged units the browser captured,
    each by its facts."""
    claude_account: account.Account | account.Unfetched | None = None
    claude_artifacts: account.Artifacts | account.Unfetched | None = None
    uncaptured: account.Uncaptured | None = None
    gemini_account: account.Account | account.Unfetched | None = None
    staged: dict[str, corpus.Staged] | None = None


def main() -> int:
    migration_note()
    shape, found = capture_audit.audit(tier.DATA / 'input', tier.DATA / 'output' / 'markdown' / 'claude' / 'chat' / 'conversations')
    accounts = {provider: account.account(provider, account.record(provider)) for provider in ('claude', 'gemini')}
    report = corpus.report_facts('browser')
    artifacts = account.artifacts(account.artifact_record())
    facts.say_standing(Status(shape.claude, shape.gemini, claude_account=accounts['claude'],
                              claude_artifacts=artifacts, uncaptured=account.uncaptured(artifacts),
                              gemini_account=accounts['gemini'], staged=report.staged))
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
