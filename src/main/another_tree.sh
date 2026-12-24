# shellcheck shell=bash
# another_tree.sh - what a run started in another tree is handed (issues/1232): a tree is a scratch
# clone or a worktree other than the starter's own. Sourced, never run; its Python face is
# src/main/another_tree.py.

# in_tree <tree> <command...>: the command, a function of this shell's included, run from the tree
# with it as CORPUS_YOGA_ROOT and no GIT_* variable: under a git hook GIT_DIR and GIT_INDEX_FILE
# name the repository being committed, and a git started in another tree with them writes there.
in_tree() {
  (
    cd "$1" || exit 1
    shift
    unset "${!GIT_@}"
    export CORPUS_YOGA_ROOT="$PWD"
    "$@"
  )
}
