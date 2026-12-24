"""
credential.py - what a claude.ai answer loses before it is written to any file (issues/1264,
issues/1279): every field named for a token, and every URL's query, where a credential such as a
thumbnail's __frame_t travels. The fetch and each capture write an answer through `stripped`; run
over a file, it is the step rsc/migration/step.sh takes on a listing kept before that.

    credential.py <file.json> [--apply]     # prints how many the file holds; --apply rewrites it without them
"""
import json
import re
import sys
from pathlib import Path
from typing import Any

TOKEN = re.compile('token', re.I)
URL = re.compile('https?://', re.I)


def stripped(node: Any) -> Any:
    """The answer with every field named for a token removed, and every URL's query, at any depth."""
    if isinstance(node, dict):
        return {key: stripped(value) for key, value in node.items() if not TOKEN.search(key)}
    if isinstance(node, list):
        return [stripped(value) for value in node]
    if isinstance(node, str) and URL.match(node):
        return node.split('?', 1)[0]
    return node


def count(node: Any) -> int:
    """How many fields and queries `stripped` removes."""
    if isinstance(node, dict):
        return sum(1 if TOKEN.search(key) else count(value) for key, value in node.items())
    if isinstance(node, list):
        return sum(count(value) for value in node)
    return int(stripped(node) != node)


def main(argv: list[str]) -> int:
    kept = Path(argv[0])
    held = json.loads(kept.read_text())
    if '--apply' in argv[1:]:
        kept.write_text(json.dumps(stripped(held), indent=1, ensure_ascii=False) + '\n')
    print(count(held))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
