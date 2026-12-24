"""What a run started in another tree is handed (issues/1232): a tree is a planted repository, a
scratch clone or a worktree other than the starter's own. Its shell face is src/main/another_tree.sh."""
import os
from pathlib import Path


def environment(tree: Path | str, **extra: str) -> dict[str, str]:
    """The starter's environment with the tree as CORPUS_YOGA_ROOT and no GIT_* variable: under a
    git hook GIT_DIR and GIT_INDEX_FILE name the repository being committed, and a git started in
    another tree with them writes there."""
    kept = {name: value for name, value in os.environ.items() if not name.startswith('GIT_')}
    return {**kept, 'CORPUS_YOGA_ROOT': str(tree), **extra}
