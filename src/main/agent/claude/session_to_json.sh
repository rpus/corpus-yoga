#!/usr/bin/env bash
# Convert a JSON Lines file to a JSON array and create a human-readable symlink.
#
# Usage:
#   src/main/agent/claude/session_to_json.sh <input.jsonl> <output.json>

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/report.sh
source "$REPO_DIR/src/main/report.sh"   # halt - why this stopped, for the act that runs it

parse_args() {
  if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
    awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0"; exit 0
  fi
  if [[ $# -ne 2 ]]; then
    halt "$0 takes <input.jsonl> <output.json>; --help says more"
  fi
}

main() {
  parse_args "$@"
  echo "${SCRIPT_DIR#"$REPO_DIR/"}/$(basename "$0")"
  local jsonl="$1" json_out="$2"

  "$REPO_DIR/src/run_python_script.sh" "$SCRIPT_DIR/jsonl_to_json.py" "$jsonl" "$json_out"
  # the source this datum was converted from, digested beside it (issues/687: a verdict on
  # session.json is tied to the log it was taken over)
  shasum -a 256 "$jsonl" | cut -d' ' -f1 > "$(dirname "$json_out")/source.sha256"

  # a copy of another room's session (issues/1373): what it was copied from, beside the datum, so
  # that the projection begins where the copy leaves its source
  local copied="${jsonl%.jsonl}/copied-from.json" beside
  beside="$(dirname "$json_out")/copied-from.json"
  if [[ -f "$copied" ]]; then cp "$copied" "$beside"; else rm -f "$beside"; fi

  local title_file="$json_out.title"
  if [[ -f "$title_file" ]]; then
    local raw_title; raw_title="$(cat "$title_file")"
    if [[ -n "$raw_title" ]]; then
      local slug; slug="$(echo "$raw_title" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '-' | sed 's/-*$//')"
      ln -sfn "$(basename "$json_out")" "$(dirname "$json_out")/${slug}.json"
    fi
  fi
}

main "$@"
