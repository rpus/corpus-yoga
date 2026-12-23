"""
place_capture.py - the latest paid capture held, data/input/indexing/API-capture/<stamp>/, placed as
the capture in use, data/output/indexing/inferred-*.json, which corpus-yoga indexing build and
corpus-yoga site build read (issues/1356). A step of the indexing pipeline's collate.
"""
import sys
from dataclasses import dataclass

import facts
import indexing


@dataclass
class Placed:
    """The capture in use once placed, by its stamp, and what it changed against the tables it replaced."""
    in_use: str
    changed: dict[str, int] | str


def main() -> int:
    held = indexing.held_captures()
    if not held:
        facts.say(Placed(facts.phrase('none - no capture held'), facts.phrase('nothing changed')))
        return 0
    changed = indexing.place()
    facts.say(Placed(held[-1].name, {k: v for k, v in changed.items() if v} or facts.phrase('nothing changed')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
