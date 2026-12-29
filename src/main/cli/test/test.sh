#!/usr/bin/env bash
# test.sh (corpus-yoga test) — the checks over this repo, and the hook that runs them.
#
# Usage:
#   corpus-yoga test              # status: which checks exist, and whether the hook is installed
#   corpus-yoga test run [--fix] [--fresh]  # the three-tier suite (--fresh ignores the section cache)
#   corpus-yoga test xref         # rebuild the cross-reference table, write it, and report
#   corpus-yoga test prepare <pr|branch|commit> --in <dir> [--data]  # a worktree ready for any test, with a copy of this checkout's data where asked
#   corpus-yoga test install-hook # install the pre-commit and prepare-commit-msg hooks
#
# The slot after `test` holds WHICH check, not a verb: `run` is the whole suite, `xref`
# is one of them. That is why `corpus-yoga xref check` retired — `check` meant "reports, writes
# nothing" elsewhere and "rebuild the table and write it" here, one word for opposite
# effects on the tree (issues/49); what is duplicated is the store's reading since issues/744.

set -euo pipefail

REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/cli/parse_argv.sh
source "$REPO_DIR/src/main/cli/parse_argv.sh"
# shellcheck source=src/main/report.sh
source "$REPO_DIR/src/main/report.sh"   # effect - what an act reports after its lines (issues/876)
# shellcheck source=src/main/enact.sh
source "$REPO_DIR/src/main/enact.sh"
# shellcheck source=src/main/send.sh
source "$REPO_DIR/src/main/send.sh"
# shellcheck source=src/main/worktree.sh
source "$REPO_DIR/src/main/worktree.sh"

# BOTH hooks this repo owns, because installing one without the other has no reason:
# they are the same machinery (src/test/), on the same event, and `corpus-yoga status`
# nags for both. Naming which to install would put a flag on an axis the command already
# is (G21), and the answer would always be "both".
#
# Each is a COPY of its file in rsc/test/, which is the one authority on what that
# installed hook must be: install writes it, the status compares against it (and the gate,
# for pre-commit). A copy that drifts is caught by that comparison rather than trusted —
# the objection to copies is silent drift, and nothing here is silent. Each copy runs what
# the COMMITTING tree holds, so a commit made in a worktree runs the worktree's code.
#
# Both, always: they are the same machinery on the same event, and installing one without
# the other has no reason (G21 — naming which would flag an axis the command already is).
install_hook() {
  local git_dir
  git_dir="$(git -C "$REPO_DIR" rev-parse --git-path hooks)" || refuse test install-hook "$(phrase "not a git checkout")"
  mkdir -p "$git_dir"

  # UNLINK first: every clone installed before this carries a symlink here, and `cp`
  # FOLLOWS a symlink — copying onto it would write through the link and destroy the file
  # it points at, on exactly the machines that are upgrading.
  local hook
  for hook in pre-commit prepare-commit-msg; do
    rm -f "$git_dir/$hook"
    cp "$REPO_DIR/rsc/test/$hook-hook.sh" "$git_dir/$hook"
    chmod +x "$git_dir/$hook"
    echo "hook: $(phrase "the {hook} hook at {path} is a copy of rsc/test/{hook}-hook.sh" hook="$hook" path="$git_dir/$hook")"
  done
  effect "$(act test install-hook): DONE - $(phrase "every commit now runs corpus-yoga test run and is stamped with its Signature")"
}

# prepare <pr|branch|commit> --in <dir> [--data]: a worktree ready for any test, or nothing (issues/1443).
# The folder is this act's to remove from the moment it is known to be absent until the act is done.
prepare() {
  local tree="" folder="" data=0 parent named ref oid said owed
  while (( $# )); do
    case "$1" in
      --in)   folder="$2"; shift 2 ;;
      --in=*) folder="${1#--in=}"; shift ;;
      --data) data=1; shift ;;
      *)      tree="$1"; shift ;;
    esac
  done
  [[ ! -e "$folder" && ! -L "$folder" ]] || refuse test prepare "$(phrase "{folder} stands already" folder="$folder")"
  parent="$(cd "$(dirname "$folder")" 2>/dev/null && pwd -P)" || refuse test prepare "$(phrase "the folder {folder} would stand in is absent" folder="$folder")"
  folder="$parent/$(basename "$folder")"
  [[ "$folder/" != "$(cd "$REPO_DIR" && pwd -P)/"* ]] || refuse test prepare "$(phrase "{folder} is within this checkout" folder="$folder")"

  if [[ "$tree" =~ ^[0-9a-f]{7,40}$ ]] && oid="$(git -C "$REPO_DIR" rev-parse --verify --quiet "$tree^{commit}")"; then
    named="${oid:0:8}"
  else
    if [[ "$tree" =~ ^[0-9]+$ ]]; then ref="refs/pull/$tree/head" named="pull/$tree"
    else named="${tree#origin/}" ref="refs/heads/${tree#origin/}"; fi
    oid="$(cd "$REPO_DIR" && send quote tip "$ref")" || refuse test prepare "$(phrase "the forge was not read; the lines above say why")"
    oid="${oid%%[[:space:]]*}"
    [[ -n "$oid" ]] || refuse test prepare "$(phrase "the forge holds no {named}" named="$named")"
    git -C "$REPO_DIR" cat-file -e "$oid^{commit}" 2>/dev/null || (cd "$REPO_DIR" && send enact commit "$oid") \
      || refuse test prepare "$(phrase "the commit {named} stands at was not fetched; the lines above say why" named="$named")"
    named="$named at ${oid:0:8}"
  fi

  PREPARING="$folder"
  trap '[[ -z "$PREPARING" ]] || close_worktree "$PREPARING"' EXIT
  open_worktree "$folder" "$oid" || refuse test prepare "$(phrase "no worktree was made; the lines above say why")"
  if (( data )); then "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/copy_data.py" "$folder"; fi   # it says why where it refuses, and errexit ends the act
  make_parsers labour "$folder" || refuse test prepare "$(phrase "the parsers of {named} were not generated; the lines above say why" named="$named")"
  PREPARING=""
  if (( data )); then
    # the copy's own code judges what it is owed: another commit may owe what this checkout does not
    # and names it in the last line, since the launcher prints this checkout's own status just above that
    said="$(cd "$folder" && ./corpus-yoga pipeline </dev/null)" || said=""
    owed="$(sed -nE 's/^collate: /corpus-yoga pipeline collate, which /p; s/^    (corpus-yoga .*):$/\1/p' <<< "$said" | paste -sd, - | sed 's/,corpus-yoga/, corpus-yoga/g')"
    if [[ -n "$owed" ]]; then
      effect "$(act test prepare): DONE - $(phrase "{folder} holds {named}, its parsers and a copy of this checkout's data, but is not ready for every test - its pipeline is owed {owed}" folder="$folder" named="$named" owed="$owed")"
    elif grep -q '^now: none' <<< "$said"; then
      effect "$(act test prepare): DONE - $(phrase "{folder} holds {named}, its parsers and a copy of this checkout's data, and its pipeline is owed nothing; any test may run there" folder="$folder" named="$named")"
    else
      effect "$(act test prepare): DONE - $(phrase "{folder} holds {named}, its parsers and a copy of this checkout's data, but is not ready for every test - what its pipeline is owed could not be read" folder="$folder" named="$named")"
    fi
  else
    effect "$(act test prepare): DONE - $(phrase "{folder} holds {named} and its parsers; any test that needs no data may run there" folder="$folder" named="$named")"
  fi
}

case "${1-}" in
  '')           exec "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/test/status.py" ;;
  run)          shift; parse_argv test run "$@"; exec "$REPO_DIR/src/test/dev/run.sh" "$@" ;;
  xref)         shift; parse_argv test xref "$@"
                # the test tier's python imports nothing of main's, so the act's tail is said here (issues/876)
                if "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/test/dev/xref.py" "$@"; then
                  effect "$(act test xref): DONE - $(phrase "rsc/test/xref.csv rewritten; its summary line stands above")"
                else
                  refuse test xref "$(phrase "the cross-reference table was not rewritten; the lines above name why")"
                fi ;;
  prepare)      shift; parse_argv test prepare "$@"; prepare "$@" ;;
  install-hook) shift; parse_argv test install-hook "$@"; install_hook "$@" ;;
  --help|-h)    awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
  *) parse_argv test "$1" ;;
esac
