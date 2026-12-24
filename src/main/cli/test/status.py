"""
status.py - bare `corpus-yoga test`: the checks and their committed expectation, and the two
hooks `corpus-yoga test install-hook` installs, each as it stands (issues/759, issues/778). Reads; writes
nothing.
"""
import sys
from dataclasses import dataclass
from pathlib import Path
import os
import re
import subprocess
import facts
import spell
import tier  # the repository root, which corpus-yoga hands every run (issues/1173)

REPO = tier.REPO


@dataclass
class Checks:
    sections: str = facts.named('src/test/dev/check')
    report: str = 'rsc/test/run.log'
    xrefs: str = 'rsc/test/xref.csv'


@dataclass
class Hook:
    """One of the two hooks `corpus-yoga test install-hook` installs: whether it stands as
    installed, and the install where it does not. The home of the hooks' state (issues/778): the
    machine report and the forge say what this says."""
    installed: str
    act: facts.Would | None = None

    @property
    def sound(self) -> bool:
        return self.installed.startswith('yes')


@dataclass
class Test:
    checks: Checks
    commit: Hook = facts.named('pre-commit hook')       # the commit gate: a copy of rsc/test/pre-commit-hook.sh
    signature: Hook = facts.named('signature hook')     # the Signature's stamp: a copy of rsc/test/prepare-commit-msg-hook.sh


@dataclass
class Status:
    test: Test


INSTALL = spell.line('test', 'install-hook')


def _hook_path(name: str) -> Path | None:
    """Where git reads the named hook for this checkout; None where this is no git clone."""
    asked = subprocess.run(['git', '-C', str(REPO), 'rev-parse', '--git-path', f'hooks/{name}'], capture_output=True, text=True)
    if asked.returncode != 0 or not asked.stdout.strip():
        return None
    hook = Path(asked.stdout.strip())
    return hook if hook.is_absolute() else REPO / hook


def commit_hook() -> Hook:
    """The pre-commit hook, installed as a copy: a symlink is not it - a rename dangles one
    and git then skips it in silence."""
    hook = _hook_path('pre-commit')
    if hook is None:
        return Hook(facts.phrase('no - not a git clone, so no hook to install'))
    if hook.is_symlink():
        return Hook(facts.phrase('as a symlink to {target} - a rename dangles it and git then skips it in silence', target=os.readlink(hook)),
                    facts.Would(INSTALL, facts.on('git hooks', facts.HERE, ['.git/hooks/pre-commit'])))
    if hook.is_file() and hook.read_bytes() == (REPO / 'rsc' / 'test' / 'pre-commit-hook.sh').read_bytes():
        return Hook(facts.phrase('yes - a copy of rsc/test/pre-commit-hook.sh, which runs corpus-yoga test run'))
    if hook.exists():
        return Hook(facts.phrase('no - another pre-commit hook stands in its place'), facts.Would(INSTALL, facts.on('git hooks', facts.HERE, ['.git/hooks/pre-commit'])))
    return Hook(facts.phrase('no - nothing vets a commit'), facts.Would(INSTALL, facts.on('git hooks', facts.HERE, ['.git/hooks/pre-commit'])))


def signature_hook() -> Hook:
    """The prepare-commit-msg hook, installed as a copy: a symlink runs whichever version of
    rsc/test/prepare-commit-msg-hook.sh the checkout holds, so it changes when the checkout
    does, where the copy does not."""
    hook = _hook_path('prepare-commit-msg')
    if hook is None:
        return Hook(facts.phrase('no - not a git clone, so no hook to install'))
    if hook.is_symlink():
        return Hook(facts.phrase('as a symlink to {target} - it runs whichever version of that file the checkout holds, so the hook changes when the checkout does; a copy does not', target=os.readlink(hook)),
                    facts.Would(INSTALL, facts.on('git hooks', facts.HERE, ['.git/hooks/prepare-commit-msg'])))
    if hook.is_file() and hook.read_bytes() == (REPO / 'rsc' / 'test' / 'prepare-commit-msg-hook.sh').read_bytes():
        return Hook(facts.phrase("yes - a copy of rsc/test/prepare-commit-msg-hook.sh, which runs the committing tree's src/main/stamp_signature.sh"))
    if hook.exists():
        return Hook(facts.phrase('no - another prepare-commit-msg hook stands in its place'), facts.Would(INSTALL, facts.on('git hooks', facts.HERE, ['.git/hooks/prepare-commit-msg'])))
    return Hook(facts.phrase('no - a commit goes unstamped by its Signature'), facts.Would(INSTALL, facts.on('git hooks', facts.HERE, ['.git/hooks/prepare-commit-msg'])))


def main() -> int:
    sections = sum(len(re.findall(r'^def check_', path.read_text(), re.M)) for path in (REPO / 'src' / 'test' / 'dev' / 'check').glob('*.py'))
    facts.say_standing(Status(Test(Checks(facts.phrase('{n} check sections', n=sections)), commit_hook(), signature_hook())))
    return 0


if __name__ == '__main__':
    sys.exit(main())
