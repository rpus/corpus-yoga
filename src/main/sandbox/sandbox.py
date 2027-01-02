"""
sandbox.py - the container a chat's calls are rerun in (issues/1318), as rsc/sandbox/sandbox.json
declares it: no network, every capability dropped, the chat's uploads its one mount, read-only.

The image is named by its content - the tag the digest of what the build reads, each file of
rsc/sandbox but its declaration and README (BUILT) and each skill's files as rsc/reference/skills
holds them - so a changed build file or skills pin names an image no room has built until it
builds it, and an edit to anything else names the same.

Usage:
    corpus-yoga sandbox         # status: whether a docker daemon answers, and whether the image is built
    corpus-yoga sandbox build   # build the image of rsc/sandbox's current content
    corpus-yoga sandbox prune   # remove each image of the sandbox's name that another content built

An image built from content since changed is an orphan: bare `sandbox` names each, never removes
one; `sandbox prune` removes them.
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
UNBUILT = ('sandbox.json', 'README.md')   # the files of rsc/sandbox the image build does not read
SKILLS = tier.REPO / 'rsc' / 'reference' / 'skills'   # the Dockerfile's `skills` build context


def inputs() -> dict[str, Path]:
    """Each file the skills build context holds, by its path there: each held skill's files, its
    changelog left out - the repository's record, never the sandbox's."""
    return {path.relative_to(SKILLS).as_posix(): path for lineage in sorted(d for d in SKILLS.iterdir() if d.is_dir())
            for path in sorted(lineage.rglob('*')) if path.is_file() and path.name != 'CHANGELOG.md'}


def built_files() -> list[tuple[str, Path]]:
    """Each file of rsc/sandbox the image build reads, by its name: every one but UNBUILT."""
    return [(path.name, path) for path in sorted(SANDBOX.iterdir()) if path.is_file() and path.name not in UNBUILT]


def tag() -> str:
    """The image's name and tag: the tag the digest of what the build reads - rsc/sandbox's build
    files and the skills build context."""
    digest = hashlib.sha256()
    for name, path in [*built_files(), *sorted(inputs().items())]:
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
    at `context`, and rsc/sandbox/ - whose build files the build reads."""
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
        self.began = 0   # by the real clock: no file of an earlier time was made or staged for this rerun

    def __enter__(self) -> Docker:
        self.container = subprocess.run(started(self.uploads, self.sandbox, self.image), capture_output=True, text=True, check=True).stdout.strip()
        staged = self._exec(['sh', '-c', 'date +%s; find "$1" -printf "%Ts\\n"', 'sh', self.sandbox['uploads']])
        self.began = min(int(each) for each in staged.stdout.split())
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
        """The command with each folder listed in the order of its names and each python set in one
        order, and at its call's own time where the record holds it: SOURCE_DATE_EPOCH for the tools
        that read it, and the clock itself held there for those that ask it - the monotonic clock left
        running, so a sleep or a timer still ends - and each file it makes or changes read as of that
        time."""
        environment = {'PYTHONHASHSEED': '0', 'LD_PRELOAD': self.sandbox['listing']}
        if epoch is not None:
            environment |= {'SOURCE_DATE_EPOCH': str(epoch), 'LD_PRELOAD': f"{self.sandbox['listing']} {self.sandbox['file_time']} {self.sandbox['clock']}",
                            'FILE_TIME_BEGAN': str(self.began), 'FILE_TIME_NOW': str(epoch),
                            'DONT_FAKE_MONOTONIC': '1', 'FAKETIME': time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(epoch))}
        try:
            got = self._exec([self.sandbox['shell'], '-c', command], None, environment, merged)
        except subprocess.TimeoutExpired:
            return rerun.Answer(None, b'', b'')
        return rerun.Answer(got.returncode, got.stdout, got.stderr or b'')

    def dated(self, epoch: int | None) -> None:
        """Each file and folder the rerun has stamped with the real clock takes a call's time, as its own."""
        if epoch is None:
            return
        pruned = ' '.join(f'-path {path} -prune -o' for path in self.sandbox['unwatched'])
        self._exec(['sh', '-c', f"find {' '.join(self.sandbox['watched'])} -xdev {pruned} -newermt @{self.began} -print0 2>/dev/null"
                                f' | xargs -0 -r touch --no-dereference --date=@{epoch}'])

    def tree(self) -> dict[str, str]:
        pruned = ' '.join(f'-path {path} -prune -o' for path in self.sandbox['unwatched'])
        got = self._exec(['sh', '-c', f'find {" ".join(self.sandbox["watched"])} -xdev {pruned} -type f -print0 2>/dev/null | xargs -0 -r sha256sum'])
        out = {}
        for line in got.stdout.decode(errors='surrogateescape').splitlines():
            digest, _, path = line.partition('  ')
            out[path] = digest
        return out

    def written(self) -> dict[str, str]:
        """When each file of the tree was last written, as the kernel's status-change time says it: no
        command sets that one, where `cp -p` and `touch` set the modification time."""
        pruned = ' '.join(f'-path {path} -prune -o' for path in self.sandbox['unwatched'])
        got = self._exec(['sh', '-c', f"find {' '.join(self.sandbox['watched'])} -xdev {pruned} -type f -printf '%C@ %p\\n' 2>/dev/null"])
        return {path: at for at, _, path in (line.partition(' ') for line in got.stdout.decode(errors='surrogateescape').splitlines())}


def rerun_chat(record: dict, held: Path) -> tuple[dict[str, rerun.Rerun], dict[int, rerun.Undone], list[rerun.Call]]:
    """One chat's calls rerun, each time in a fresh sandbox (rerun.replayed), its uploads - held under `held` - staged in a
    folder of their own and mounted read-only; the folder goes when the last sandbox does."""
    import os
    import tempfile
    with tempfile.TemporaryDirectory(prefix='corpus-yoga-uploads-') as staged:
        os.chmod(staged, 0o755)
        rerun.uploads(record, held, Path(staged))
        return rerun.replayed(record, lambda: Docker(Path(staged)))


def vet_chat(record: dict, held: Path, suggested: list[rerun.Suggestion]) -> tuple[dict[str, rerun.Rerun], dict[str, rerun.Verdict], dict[int, rerun.Undone], list[rerun.Call]]:
    """One chat's calls rerun with the revisions the person suggests, each vetted in a fresh sandbox
    over the same uploads (rerun.vetted)."""
    import os
    import tempfile
    with tempfile.TemporaryDirectory(prefix='corpus-yoga-uploads-') as staged:
        os.chmod(staged, 0o755)
        rerun.uploads(record, held, Path(staged))
        return rerun.vetted(record, suggested, lambda: Docker(Path(staged)))


def held() -> list[str]:
    """Each image of the sandbox's name built here, as name:tag - an untagged one by its id, the
    one name docker removes it by; none where docker answers not."""
    try:
        got = subprocess.run(['docker', 'images', rerun.declared()['image'], '--format', '{{.Repository}}:{{.Tag}} {{.ID}}'],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    rows = [line.split(' ') for line in got.stdout.splitlines() if line] if got.returncode == 0 else []
    return sorted(identifier if named.endswith(':<none>') else named for named, identifier in rows)


def orphans(images: list[str], current: str) -> list[str]:
    """The images of the sandbox's name that another content built: every one but the current
    content's, an untagged one included."""
    return sorted(image for image in images if image != current)


@dataclass
class Status:
    docker: str
    image: str
    built: str
    sandbox: str                  # the verdict
    orphaned: list[str] | None = None
    act: facts.Would | facts.Acts | None = None


def status() -> int:
    """Whether a docker daemon answers here, and whether the image of rsc/sandbox's current
    content is built."""
    answering = answers()
    standing = answering and stands()
    orphaned = orphans(held(), tag()) if answering else []
    acts = [act for act in (None if standing or not answering else facts.Would(spell.line('sandbox', 'build'), {tag(): 1}),
                            facts.Would(spell.line('sandbox', 'prune'), {image: 1 for image in orphaned}) if orphaned else None) if act is not None]
    facts.say_standing(Status(facts.phrase('answers') if answering else facts.phrase('no docker daemon answers here'), tag(),
                              facts.phrase('built') if standing else facts.phrase('not built here'),
                              facts.phrase('the sandbox stands') if standing else
                              facts.phrase('no rerun - no docker daemon answers here') if not answering else facts.phrase('no rerun - the sandbox image is not built here'),
                              orphaned or None, acts[0] if len(acts) == 1 else facts.Acts(tuple(acts)) if acts else None))
    return 0


def prune() -> int:
    """Remove each image of the sandbox's name that another content built."""
    orphaned = orphans(held(), tag())
    for image in orphaned:
        got = subprocess.run(['docker', 'image', 'rm', image], capture_output=True, text=True)
        if got.returncode != 0:
            facts.report(None, facts.act('sandbox', 'prune') + f': NOT DONE - docker image rm {image} exited {got.returncode}')
            return 1
    facts.report(None, facts.act('sandbox', 'prune') + ': DONE - ' + facts.phrase('did remove {n} image(s) another content built', n=len(orphaned)))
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
        sys.exit(build() if args.verb == 'build' else prune() if args.verb == 'prune' else status())
    except send.SendRefused as refused:
        facts.report(None, facts.act('sandbox', 'build') + f': NOT DONE - {refused}')
        sys.exit(1)


if __name__ == '__main__':
    main()
