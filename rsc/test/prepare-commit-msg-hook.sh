#!/usr/bin/env bash
# The accepted prepare-commit-msg hook. `corpus-yoga test install-hook` copies this file verbatim, and
# `corpus-yoga status` byte-compares the installed hook against it.
#
# --show-toplevel, never this file's location: the COMMITTING tree stamps, so a commit made in a
# worktree runs the worktree's own src/main/stamp_signature.sh (issues/1216). A stamp that cannot
# run exits non-zero, and git then refuses the commit.
exec "$(git rev-parse --show-toplevel)/src/main/stamp_signature.sh" "$@"
