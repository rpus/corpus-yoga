#!/usr/bin/env bash
# Capture conversations from browser-reachable providers into the room's input,
# stage/data/input/<provider>/chat/{API,DOM}-capture/, via Safari (open and logged in), and
# promote what was captured into data/input/ - the same extent words for both, a bare
# call of either refused (issues/641). A provider is captured by the mechanisms it has
# (claude API; gemini DOM).
#
# Usage:
#   corpus-yoga browser                                      # free, local: are the captures any good?
#   corpus-yoga browser capture --all                        # every provider
#   corpus-yoga browser capture gemini                       # everything of one provider
#   corpus-yoga browser capture claude/chat/API-capture/<id> # one conversation, by its address
#   corpus-yoga browser capture claude/code/published-page/<id>   # one page Claude Code published
#   corpus-yoga browser promote --all | <address>            # what capture staged, into data/input
#   corpus-yoga browser rebuild                              # each revision claude.ai refused a capture
#                                                            # that the held record rebuilds, under data/output/claude
#
#   A claude capture COMPLETES each conversation's record (issues/422): the JSON, and the file
#   assets it names, staged into the store of each one's kind under stage/data/input/claude/chat
#   when absent.
#   A unit is named by its address, as corpus-yoga browser prints it (issues/1272).
#   CORPUS_YOGA_NO_SEND=1 refuses every outward call: a capture has no scratch form, so refusing
#   it is the only way to exercise these paths without reaching the account.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/tier.sh
source "$REPO_DIR/src/main/tier.sh"
# shellcheck source=src/main/cli/parse_argv.sh
source "$REPO_DIR/src/main/cli/parse_argv.sh"
# shellcheck source=src/main/report.sh
source "$REPO_DIR/src/main/report.sh"   # effect - what an act reports after its lines (issues/876)

main() {
  case "${1-}" in
    capture) shift; parse_argv browser capture "$@" ;;
    promote) shift; parse_argv browser promote "$@"; exec "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/corpus.py" promote browser "$@" ;;
    '') exec "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/browser/status.py" ;;   # bare noun → status (read-only), never a capture
    fetch) shift; parse_argv browser fetch "$@"; exec "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/browser/fetch.py" "$@" ;;
    rebuild) shift; parse_argv browser rebuild "$@"; exec "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/library/rebuild.py" "$@" ;;
    --help|-h) awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
    *) echo "Usage: corpus-yoga browser capture <address> | --all  (corpus-yoga browser -h for details)" >&2; exit 1 ;;
  esac
  # parse_argv has refused an argv the declaration does not express: what is left is --all or one address
  local address=""
  [[ "$1" == "--all" ]] || address="$1"

  echo "${SCRIPT_DIR#"$REPO_DIR/"}/$(basename "$0")"

  # The extent, read off the one declaration: which providers, by which mechanisms.
  local scope
  scope="$("$REPO_DIR/src/run_python_script.sh" "$SCRIPT_DIR/capture.py" --scope ${address:+--address "$address"})"

  # No audit preamble (issues/418): the capture-health audit is bare `corpus-yoga browser`'s
  # own output, on demand — re-running it before every capture duplicated what
  # the bare noun already answers, and its bulk (consistency QA of
  # already-captured data) is not about what this run will do. The capture's
  # bracket is its EXTENT — captured / never-captured — computed by
  # capture.py from the discovery the run performs anyway; what a capture would
  # bring in before it runs is bare `corpus-yoga browser`'s to say, read against the
  # account as `corpus-yoga browser fetch` last recorded it.
  #
  # The record is the launcher's tee of the whole verb (issues/708). Each provider's capture
  # narrative - one line per step, issues/413 - is an artifact beside it, named by the same
  # stamp: logs/browser/capture/<stamp>.<provider>.progress, handed down as
  # --progress for the capture to write; the terminal and the record keep the anchors.
  local stamp providers=() provider_mechs=() logs=() p mechs
  stamp="$(stamp_of browser capture)"
  while read -r p mechs; do
    [[ -n "$p" ]] || continue
    providers+=("$p")
    provider_mechs+=("$mechs")
    logs+=("$LOGS_DIR/browser/capture/$stamp.$p.progress")
    mkdir -p "$LOGS_DIR/browser/capture"
  done <<< "$scope"
  # Capture each provider in scope, regardless of another
  # failing, then surface a non-zero exit if any did. The scope comes from
  # capture.py's declaration, so this loop holds no second copy of which
  # provider has which mechanism.
  local rc=0 i=0
  for p in ${providers[@]+"${providers[@]}"}; do
    mechs="${provider_mechs[$i]}"
    echo "$p: capturing by ${mechs//+/ and }"
    "$SCRIPT_DIR/capture.sh" --progress "${logs[$i]}" --provider "$p" ${address:+--address "$address"} || rc=$?
    i=$((i + 1))
  done
  # what an act reports (issues/876, issues/896): the effect, the last line where no launcher asked for
  # it, carried in the record; the launcher replies with now:, the rehearsal that judges
  # what was staged
  if [[ "$rc" -eq 0 ]]; then
    effect "$(act browser capture): DONE - each provider's capture stands above"
  else
    effect "$(act browser capture): NOT DONE - a provider's capture above failed (exit $rc)"
  fi
  return $rc
}

main "$@"
