"""section.py <check> <gate run> <file> <slots: the pipe's two ends> - one check of the dev gate, in a process and a data directory
of its own (issues/1416), its contribution written to <file>.

The checks run at once, so what one changes must be nothing another can see: a process holds the
settings and the modules a check replaces for a moment, and a directory of the check's own, beneath the
run's, holds its data, cache, logs, tmp and stage. Only run.py, which starts them, writes what the run keeps."""
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from gate import DID_NOT_RUN, Declared, declared_checks
import slot
import tier


def laid_out(root: Path) -> Path:
    """`root` laid out as the checkout is (issues/1163), both inputs empty and read-only, so that
    nothing is staged into it and no check reads what the room's acts produced."""
    for part in ('data/input', 'data/output', 'cache', 'tmp', 'stage/data/input'):
        (root / part).mkdir(parents=True, exist_ok=True)
    for part in ('data/input', 'stage/data/input'):
        (root / part).chmod(0o555)
    return root


def contribution(declared: Declared, report: str, cited: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """What a check gives the run, as data: each result, the check each is an invocation of, the laws
    cited, its lines, its time, and the rows it returned, if any."""
    results: list[tuple[str, bool, Any]] = []
    types: list[str | None] = []
    laws: dict[str, list[str]] = {}
    lines = io.StringIO()

    def run(label, passed, detail=None, law=None, check=None):
        # `law` cites the law this fact enforces - a CLI grammar law from
        # src/main/cli/README.md (G<n>) or a corpus law from rsc/CALCULUS.md (L<n>),
        # space-separated when a check enforces more than one. Recorded, not printed: the law
        # checks read the citations to hold the documents and the checks to each other.
        results.append((label, bool(passed), detail))
        # `check` is the check's TYPE - the thing a reader means by "a check". The label is
        # one INVOCATION of it, over one schema, command or conversation, and the committed
        # expectation is the set of types, not a count of lines.
        types.append(check)
        for name in (law.split() if law else []):
            laws.setdefault(name, []).append(label)
        print(f'  {"✓" if passed else "✗"} {label}' + (f'\n      {detail}' if not passed and detail else ''), file=lines)

    screen, sys.stdout = sys.stdout, lines
    os.environ[tier.GATE_CHECK] = f'{report}/{declared.name}'   # an act the check runs is logged beneath it (issues/1030)
    began = time.monotonic()
    try:
        returned = declared.fn(run) if cited is None else declared.fn(run, cited)
    finally:
        os.environ.pop(tier.GATE_CHECK, None)
        sys.stdout = screen
    return {'results': results, 'types': types, 'laws': laws, 'chunk': lines.getvalue(), 'ms': (time.monotonic() - began) * 1000,
            'did_not_run': declared.name in DID_NOT_RUN, 'rows': returned if isinstance(returned, list) else None}


def unfinished(name: str, why: str) -> dict[str, Any]:
    """The contribution of a check that ended without giving one: a failure under its name."""
    label = f'{name}: gives its results'
    return {'results': [(label, False, why)], 'types': [None], 'laws': {}, 'chunk': f'  ✗ {label}\n      {why}\n', 'ms': 0.0, 'did_not_run': True, 'rows': None}


def each(names: list[str], report: str) -> dict[str, dict[str, Any]]:
    """The contribution of each named check, by its name, the checks started in the order given: each as
    soon as a slot is free."""
    pipe = slot.opened()
    waiting = list(reversed(names))
    made: dict[str, dict[str, Any]] = {}
    running: set[str] = set()

    def one(name: str, scratch: str) -> dict[str, Any]:
        given = Path(scratch) / f'{name}.json'
        environment = dict(os.environ)
        if tier.DEV_GATE is not None:
            environment['CORPUS_YOGA_DEV_GATE'] = str(laid_out(Path(tempfile.mkdtemp(prefix=f'{name}.', dir=tier.DEV_GATE))))
        ended = subprocess.run([sys.executable, __file__, name, report, str(given), *map(str, pipe)], env=environment, pass_fds=pipe,
                               stderr=subprocess.PIPE, text=True, errors='replace')
        sys.stderr.write(ended.stderr)
        if ended.returncode == 0 and given.is_file():
            return json.loads(given.read_text())
        return unfinished(name, f'its process ended with {ended.returncode}: {(ended.stderr.strip().splitlines() or ["it said nothing"])[-1][:300]}')

    def worker(scratch: str) -> None:
        while waiting:
            taken = slot.take(pipe)
            if not taken and running:     # with nothing running, no slot can come back: one was lost with a process that was killed
                continue
            try:
                name = waiting.pop()
            except IndexError:
                name = None
            if name is not None:
                running.add(name)
                try:
                    made[name] = one(name, scratch)
                except Exception as error:   # noqa: BLE001 - whatever stopped it is that check's failure
                    made[name] = unfinished(name, f'{type(error).__name__}: {error}')
                finally:
                    running.discard(name)
            if taken:
                slot.give(pipe)

    try:
        with tempfile.TemporaryDirectory(prefix='corpus-yoga-gate-') as scratch:
            workers = [threading.Thread(target=worker, args=(scratch,)) for _ in range(min(slot.COUNT, len(names)))]
            for thread in workers:
                thread.start()
            for thread in workers:
                thread.join()
    finally:
        for end in pipe:
            os.close(end)
    return made


def main() -> None:
    name, report, given, *ends = sys.argv[1:]
    del sys.argv[1:]                      # the check's own argv is none
    slot.ends = (int(ends[0]), int(ends[1]))
    declared = next(d for d in declared_checks() if d.name == name)
    Path(given).write_text(json.dumps(contribution(declared, report)))


if __name__ == '__main__':
    main()
