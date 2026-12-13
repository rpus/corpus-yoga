"""
held.py - what the room holds of one thing an account lists - a chat, an artifact, a file Claude
handed over - read at each place a capture of it is held: each place by its path, mapped to what
was found there, and whether that brings the thing level with the account (issues/1267). Read by
bare `corpus-yoga browser` and bare `corpus-yoga library`, so that every thing not held is said in
one shape.
"""
from dataclasses import dataclass
from pathlib import Path
import facts
import tier  # the tiers, one home (issues/702)


def shown(path: Path, folder: bool = True) -> str:
    """A place as the reader types it: from the repository's root where it lies beneath it, a
    folder closed by its slash."""
    try:
        said = path.relative_to(tier.REPO).as_posix()
    except ValueError:
        said = path.as_posix()
    return f'{said}/' if folder else said


def nothing() -> str:
    """What is found at a place that holds no capture of the thing."""
    return facts.phrase('nothing')


@dataclass
class Standing:
    """What each place read holds of one thing, by the place's path; and whether that brings the
    thing level with the account - carried as data, never read back out of the words."""
    found: dict[str, str]
    level: bool

    def facts(self) -> dict[str, str]:
        return self.found
