"""slot.py - the dev gate's slots: as many as the machine has cores, shared by every check it runs at
once and every program those checks start at once (issues/1416).

A slot is one byte in a pipe that every process of a gate run holds: taken by reading it, given back
by writing it. A check runs in one slot, and does more at once only in slots that are free, so that
a check which finds none free does its work one job at a time in its own, and nothing waits on a
slot that only it could give back."""
import os
import select
from collections import deque
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

Job = TypeVar('Job')
Result = TypeVar('Result')

COUNT = os.cpu_count() or 4
WAIT = 0.05                               # seconds a taker waits before it looks again whether its work is done

ends: tuple[int, int] | None = None       # the pipe's two ends, in a process of a gate run


def opened(count: int = COUNT) -> tuple[int, int]:
    """A pipe of `count` free slots: its reading end and its writing end."""
    reading, writing = os.pipe()
    os.set_blocking(reading, False)       # two takers can both see the last slot, and the slower must not hang on it
    os.write(writing, b'.' * count)
    return reading, writing


def take(pipe: tuple[int, int]) -> bool:
    """Whether a slot was taken within WAIT."""
    if not select.select([pipe[0]], [], [], WAIT)[0]:
        return False
    try:
        return bool(os.read(pipe[0], 1))
    except BlockingIOError:
        return False


def give(pipe: tuple[int, int]) -> None:
    os.write(pipe[1], b'.')


def each(act: Callable[[Job], Result], jobs: Iterable[Job]) -> list[Result]:
    """`act` of each job, in the jobs' order: in the caller's own slot, and at once in as many more
    as are free. Outside a gate run, as many at once as there would be slots."""
    listed = list(jobs)
    if ends is None:
        with ThreadPoolExecutor(max_workers=COUNT) as pool:
            return list(pool.map(act, listed))
    pipe = ends
    waiting = deque(enumerate(listed))
    done: dict[int, Result] = {}

    def next_job() -> bool:
        try:
            at, job = waiting.popleft()
        except IndexError:
            return False
        done[at] = act(job)
        return True

    def in_a_free_slot() -> None:
        while waiting:
            if take(pipe):
                try:
                    next_job()
                finally:
                    give(pipe)

    with ThreadPoolExecutor(max_workers=max(1, min(len(listed), COUNT))) as pool:
        more = [pool.submit(in_a_free_slot) for _ in listed[1:COUNT]]
        while next_job():
            pass
        for helper in more:
            helper.result()
    return [done[at] for at in range(len(listed))]
