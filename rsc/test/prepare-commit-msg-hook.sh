#!/usr/bin/env bash
# The accepted prepare-commit-msg hook. `corpus-yoga test install-hook` copies this file verbatim, and
# `corpus-yoga status` byte-compares the installed hook against it.
#
# --show-toplevel, never this file's location: the COMMITTING tree stamps, so a commit made in a
# worktree runs the worktree's own src/main/stamp_signature.sh (issues/1216). A tree that holds no
# stamp is refused, naming the rebase that gives it one; bash runs the stamp, so a tree that holds it
# is stamped whatever its mode (issues/1220); a stamp that cannot run exits non-zero, and git then
# refuses the commit.
stamp="$(git rev-parse --show-toplevel)/src/main/stamp_signature.sh"
[[ -f "$stamp" ]] || {
  echo "prepare-commit-msg: NOT DONE - this tree holds no src/main/stamp_signature.sh to stamp the commit's Signature; the commit is refused - rebase the branch onto origin/main, with corpus-yoga forge rebase <pr> where it is a PR's (issues/1216)" >&2
  exit 1
}
exec bash "$stamp" "$@"
