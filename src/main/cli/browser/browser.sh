#!/usr/bin/env bash
# Capture conversations from browser-reachable providers into the room's input,
# stage/data/input/<provider>/chat/{API,DOM}-capture/, via Safari (open and logged in), and
# promote what was captured into data/input/ - the same extent words for both, a bare
# call of either refused (issues/641). Scope is two independent restrictions, intersected;
# neither adds: a provider has the mechanisms it has (claude API; gemini DOM).
#
# Usage:
#   corpus-yoga browser                                      # free, local: are the captures any good?
#   corpus-yoga browser capture --all                        # everything each account holds, held already or not
#   corpus-yoga browser capture --provider gemini            # what is uncaptured of one provider (--mechanism API|DOM restricts too)
#   corpus-yoga browser capture --provider claude --id <id>  # one conversation
#   corpus-yoga browser capture --provider claude --id <id> --files  # the files its held record names and nothing holds
#   corpus-yoga browser capture --provider claude --artifact <id>  # one artifact Claude Code published, or one Doc
#   corpus-yoga browser promote --all | --provider <p> [--id <id>]   # what capture staged, into data/input
#   corpus-yoga browser rebuild                              # each revision claude.ai refused a capture
#                                                            # that the held record rebuilds, under data/output/claude
#
#   A claude capture COMPLETES each conversation's record (issues/422): the JSON, and the file
#   assets it names, staged into the store of each one's kind under stage/data/input/claude/chat
#   when absent.
#   --id requires --provider (an id's shape cannot say whose it is); restrictions
#   intersecting to nothing are reported, never defaulted around.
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
    *) echo "Usage: corpus-yoga browser capture (--provider claude|gemini | --all) [--mechanism API|DOM] [--id <id>]  (corpus-yoga browser -h for details)" >&2; exit 1 ;;
  esac
  local provider="" mechanism="" id="" artifact="" all="" files=""
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --all) all="1"; shift ;;
      --files) files="1"; shift ;;
      --provider)
        case "${2-}" in
          claude|gemini) provider="$2"; shift 2 ;;
          *) echo "error: --provider takes claude | gemini (got: ${2-})" >&2; exit 1 ;;
        esac ;;
      --mechanism)
        case "${2-}" in
          API|DOM) mechanism="$2"; shift 2 ;;
          *) echo "error: --mechanism takes API | DOM (got: ${2-})" >&2; exit 1 ;;
        esac ;;
      --id)
        case "${2-}" in
          ''|--*) echo "error: --id takes a conversation id (got: ${2-})" >&2; exit 1 ;;
          *) id="$2"; shift 2 ;;
        esac ;;
      --artifact)
        case "${2-}" in
          ''|--*) echo "error: --artifact takes the id of what Claude Code published, or of a Doc (got: ${2-})" >&2; exit 1 ;;
          *) artifact="$2"; shift 2 ;;
        esac ;;
      --help|-h) awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
      *) echo "Unknown argument: $1"; echo "Usage: corpus-yoga browser capture (--provider claude|gemini | --all) [--mechanism API|DOM] [--id <id>]"; echo "Pass corpus-yoga browser -h for more information."; exit 1 ;;
    esac
  done
  # The extent is named, never inferred (issues/641): --all, or one provider, or one of its
  # conversations - the same three words corpus-yoga browser promote takes.
  if [[ -z "$provider" && -z "$all" ]]; then
    echo "error: corpus-yoga browser capture names its extent: --all, --provider claude|gemini, or --provider claude|gemini --id <id>" >&2
    exit 1
  fi

  # An id belongs to exactly one provider, and its SHAPE cannot say which: a claude chat
  # uuid and a code-session uuid are both 36 chars. So --id is meaningless without
  # --provider, and asking is better than guessing wrong and capturing into the wrong tree.
  if [[ -n "$id" && -z "$provider" ]]; then
    echo "error: --id names one conversation, and an id's shape does not say whose — pass --provider claude|gemini with it" >&2
    exit 1
  fi
  if [[ -n "$files" && ( "$provider" != "claude" || -z "$id" ) ]]; then
    echo "error: --files fetches the files one held claude conversation names - pass --provider claude --id <id> with it" >&2
    exit 1
  fi
  if [[ -n "$artifact" && ( "$provider" != "claude" || -n "$id" ) ]]; then
    echo "error: --artifact names an artifact of the claude.ai listing - pass --provider claude with it, and no --id" >&2
    exit 1
  fi

  echo "${SCRIPT_DIR#"$REPO_DIR/"}/$(basename "$0")"

  # The extent, read off the one declaration: which providers, by which mechanisms.
  # Two restrictions can intersect to nothing, and that is an answer — reported with
  # what does exist, never silently substituted with a default.
  local scope
  scope="$("$REPO_DIR/src/run_python_script.sh" "$SCRIPT_DIR/capture.py" --scope \
    ${provider:+--provider "$provider"} ${mechanism:+--mechanism "$mechanism"})"
  if [[ -z "$scope" ]]; then
    echo "error: --provider $provider --mechanism $mechanism selects nothing to capture; what exists:" >&2
    "$REPO_DIR/src/run_python_script.sh" "$SCRIPT_DIR/capture.py" --scope >&2
    exit 1
  fi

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
  # Capture each provider the restrictions leave in scope, regardless of another
  # failing, then surface a non-zero exit if any did. The scope comes from
  # capture.py's declaration, so this loop holds no second copy of which
  # provider has which mechanism — the pair a restriction leaves empty simply does
  # not appear here.
  local rc=0 i=0
  for p in ${providers[@]+"${providers[@]}"}; do
    mechs="${provider_mechs[$i]}"
    echo "$p: capturing by ${mechs//+/ and }"
    "$SCRIPT_DIR/capture.sh" --progress "${logs[$i]}" --provider "$p" ${mechanism:+--mechanism "$mechanism"} \
      ${id:+--id "$id"} ${artifact:+--artifact "$artifact"} ${all:+--every} ${files:+--files} || rc=$?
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
