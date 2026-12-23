#!/usr/bin/env bash
# Validate one paid capture: each table it holds against its family, through the one
# single-pair face (issues/396), then one family roll-up per table.
#
# Usage:
#   src/main/indexing/validate.sh --capture <path/to/capture-directory>

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/tier.sh
source "$REPO_DIR/src/main/tier.sh"
SCHEMA_DIR="$REPO_DIR/rsc/schema/indexing"

# shellcheck source=src/main/steps.sh
source "$REPO_DIR/src/main/steps.sh"

# family_of <table file>: the family a table validates against - its file's name, less the
# inferred- prefix and the extension, in camel case (inferred-semantic-concepts.json is semanticConcepts)
family_of() {
  local stem
  stem="$(basename "${1%.json}")"
  stem="${stem#inferred-}"
  awk -F- '{ out = $1; for (i = 2; i <= NF; i++) out = out toupper(substr($i, 1, 1)) substr($i, 2); print out }' <<< "$stem"
}

validate_capture() {
  local capture="${1%/}"
  local validation_dir
  validation_dir="$(cache_of "$capture")/validation"
  mkdir -p "$validation_dir"
  local f family schema
  for f in "$capture"/*.json; do
    [[ -f "$f" ]] || continue
    family="$(family_of "$f")"
    [[ -d "$SCHEMA_DIR/$family" ]] || continue
    schema="$(latest_version_file "$SCHEMA_DIR/$family")"
    [[ -n "$schema" ]] || continue
    "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validate_versions.py" \
      --pair "$f" "$schema" "$validation_dir/$family" "$family"
    "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validate_versions.py" \
      "$f" "$SCHEMA_DIR/$family" "$validation_dir/$family" "$family"
  done
}

parse_args() {
  capture=""
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --capture) capture="$2"; shift 2 ;;
      --help|-h) awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
      *)
        echo "Unknown argument: $1"
        echo "Usage: $0 --capture <path>"
        echo "Pass --help for more information."; exit 1 ;;
    esac
  done
  if [[ -z "$capture" ]]; then
    echo "Usage: $0 --capture <path/to/capture-directory>"
    echo "Pass --help for more information."
    exit 1
  fi
}

main() {
  parse_args "$@"
  echo "${SCRIPT_DIR#"$REPO_DIR/"}/$(basename "$0")"
  validate_capture "$(cd "$capture" && pwd)"
}

main "$@"
