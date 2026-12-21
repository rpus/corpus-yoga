"""
sandbox.py - the container a chat's calls are rerun in (issues/1318), as rsc/sandbox/sandbox.json
declares it: no network, every capability dropped, the chat's uploads its one mount, read-only.

The image is named by its content - the tag the digest of what the build reads, the Dockerfile
and each skill's files as rsc/reference/skills holds them - so a changed Dockerfile or skills pin
names an image no room has built until it builds it, and an edit to anything else names the same.

Usage:
    corpus-yoga sandbox         # status: whether a docker daemon answers, and whether the image is built
    corpus-yoga sandbox build   # build the image of rsc/sandbox's current content
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from declared_parser import command_parser
import facts
import rerun
import send
import spell
import tier

SANDBOX = tier.REPO / 'rsc' / 'sandbox'
SKILLS = tier.REPO / 'rsc' / 'reference' / 'skills'   # the Dockerfile's `skills` build context


def inputs() -> dict[str, Path]:
    """Each file the skills build context holds, by its path there: each held skill's files, its
    changelog left out - the repository's record, never the sandbox's."""
    return {path.relative_to(SKILLS).as_posix(): path for lineage in sorted(d for d in SKILLS.iterdir() if d.is_dir())
            for path in sorted(lineage.rglob('*')) if path.is_file() and path.name != 'CHANGELOG.md'}


def tag() -> str:
    """The image's name and tag: the tag the digest of what the build reads - the Dockerfile and
    the skills build context."""
    digest = hashlib.sha256()
    for name, path in [('Dockerfile', SANDBOX / 'Dockerfile'), *sorted(inputs().items())]:
        digest.update(name.encode() + b'\0' + path.read_bytes() + b'\0')
    return f'{rerun.declared()["image"]}:{digest.hexdigest()[:12]}'


def started(uploads: Path, declaration: dict | None = None, image: str | None = None) -> list[str]:
    """The docker command that starts one chat's sandbox, its uploads mounted read-only."""
    sandbox = declaration if declaration is not None else rerun.declared()
    return ['docker', 'run', '--detach', '--rm', '--platform', sandbox['platform'], '--network', sandbox['network'],
            *sandbox['isolation'], '--memory', sandbox['memory'], '--pids-limit', str(sandbox['processes']),
            '--volume', f'{uploads}:{sandbox["uploads"]}:ro', image or tag(), 'sleep', 'infinity']


def built(context: Path, declaration: dict | None = None) -> list[str]:
    """What the image-build send is given: the platform, the tag, the skills build context staged
    at `context`, and rsc/sandbox/ - whose Dockerfile alone the build reads."""
    sandbox = declaration if declaration is not None else rerun.declared()
    return ['--platform', sandbox['platform'], '--tag', tag(), '--build-context', f'skills={context}', str(SANDBOX)]


def answers() -> bool:
    """Whether a docker daemon answers here."""
    try:
        return subprocess.run(['docker', 'info'], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def stands(image: str | None = None) -> bool:
    """Whether the image of rsc/sandbox/'s current content is built here."""
    try:
        return subprocess.run(['docker', 'image', 'inspect', image or tag()], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class Docker:
    """One chat's sandbox: a container started on entry and removed on exit."""

    def __init__(self, uploads: Path, declaration: dict | None = None, image: str | None = None) -> None:
        self.sandbox = declaration if declaration is not None else rerun.declared()
        self.uploads, self.image, self.container = uploads, image, ''

    def __enter__(self) -> Docker:
        self.container = subprocess.run(started(self.uploads, self.sandbox, self.image), capture_output=True, text=True, check=True).stdout.strip()
        return self

    def __exit__(self, *_) -> None:
        subprocess.run(['docker', 'rm', '--force', self.container], capture_output=True)

    def _exec(self, argv: list[str], stdin: bytes | None = None, environment: dict[str, str] | None = None,
              merged: bool = False) -> subprocess.CompletedProcess:
        named = [item for key, value in (environment or {}).items() for item in ('--env', f'{key}={value}')]
        return subprocess.run(['docker', 'exec', '--interactive', '--workdir', self.sandbox['home'], *named, self.container, *argv],
                              input=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT if merged else subprocess.PIPE,
                              timeout=self.sandbox['seconds'])

    def write(self, path: str, data: bytes) -> None:
        self._exec(['sh', '-c', 'mkdir -p "$(dirname "$1")" && cat > "$1"', 'sh', path], data)

    def read(self, path: str) -> bytes | None:
        got = self._exec(['sh', '-c', 'test -f "$1" && cat "$1"', 'sh', path])
        return got.stdout if got.returncode == 0 else None

    def copy(self, source: str, target: str) -> None:
        self._exec(['sh', '-c', 'mkdir -p "$(dirname "$2")" && cp "$1" "$2"', 'sh', source, target])

    def run(self, command: str, epoch: int | None, merged: bool) -> rerun.Answer:
        """The command at its call's own time: SOURCE_DATE_EPOCH for the tools that read it, and
        the clock itself held there for those that ask it - the monotonic clock left running, so
        a sleep or a timer still ends."""
        clock = {'SOURCE_DATE_EPOCH': str(epoch), 'LD_PRELOAD': self.sandbox['clock'], 'DONT_FAKE_MONOTONIC': '1',
                 'FAKETIME': time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(epoch))} if epoch is not None else None
        try:
            got = self._exec([self.sandbox['shell'], '-c', command], None, clock, merged)
        except subprocess.TimeoutExpired:
            return rerun.Answer(None, b'', b'')
        return rerun.Answer(got.returncode, got.stdout, got.stderr or b'')

    def tree(self) -> dict[str, str]:
        pruned = ' '.join(f'-path {path} -prune -o' for path in self.sandbox['unwatched'])
        got = self._exec(['sh', '-c', f'find {" ".join(self.sandbox["watched"])} -xdev {pruned} -type f -print0 2>/dev/null | xargs -0 -r sha256sum'])
        out = {}
        for line in got.stdout.decode(errors='surrogateescape').splitlines():
            digest, _, path = line.partition('  ')
            out[path] = digest
        return out


def rerun_chat(record: dict, held: Path) -> dict[str, rerun.Rerun]:
    """One chat's calls rerun in a fresh sandbox, its uploads - held under `held` - staged in a
    folder of their own and mounted read-only; the folder goes when the sandbox does."""
    import os
    import tempfile
    with tempfile.TemporaryDirectory(prefix='corpus-yoga-uploads-') as staged:
        os.chmod(staged, 0o755)
        rerun.uploads(record, held, Path(staged))
        with Docker(Path(staged)) as box:
            return rerun.rerun(record, box)[0]


@dataclass
class Status:
    docker: str
    image: str
    built: str
    sandbox: str                  # the verdict
    act: facts.Would | None = None


def status() -> int:
    """Whether a docker daemon answers here, and whether the image of rsc/sandbox's current
    content is built."""
    answering = answers()
    standing = answering and stands()
    facts.say_standing(Status(facts.phrase('answers') if answering else facts.phrase('no docker daemon answers here'), tag(),
                              facts.phrase('built') if standing else facts.phrase('not built here'),
                              facts.phrase('the sandbox stands') if standing else
                              facts.phrase('no rerun - no docker daemon answers here') if not answering else facts.phrase('no rerun - the sandbox image is not built here'),
                              None if standing or not answering else facts.Would(spell.line('sandbox', 'build'), {tag(): 1})))
    return 0


def build() -> int:
    """Build the image of what tag() digests, the skills build context staged in a folder of its
    own: exactly inputs(), copied."""
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory(prefix='corpus-yoga-skills-') as staged:
        for name, path in inputs().items():
            (Path(staged) / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, Path(staged) / name)
        got = send.process('image-build', *built(Path(staged)), timeout=None)
    if got.returncode != 0:
        facts.report(None, facts.act('sandbox', 'build') + f': NOT DONE - docker build exited {got.returncode}')
        return 1
    facts.report(None, facts.act('sandbox', 'build') + ': DONE - ' + facts.phrase('did build the sandbox image') + f' {tag()}')
    return 0


def main():
    args = command_parser('sandbox').parse_args()
    try:
        sys.exit(build() if args.verb == 'build' else status())
    except send.SendRefused as refused:
        facts.report(None, facts.act('sandbox', 'build') + f': NOT DONE - {refused}')
        sys.exit(1)


if __name__ == '__main__':
    main()
