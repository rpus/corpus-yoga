#!/usr/bin/env bash
# Validate each captured version of a claude.ai artifact - a Doc's (issues/1277), a page's
# (issues/1265) - and each file a capture fetched (issues/1300) against each family the browser
# pipeline's store of that unit declares: a version directory over its file of the family's name - a
# Doc's readResponse.json and exportMetadata.json, a page's openResponse.json - and a file over itself.
#
# Usage:
#   src/main/browser/claude/validate_artifact.sh --unit <unit> --version <path/to/uuid/version-directory-or-file>
#   src/main/browser/claude/validate_artifact.sh --unit <unit> --input <path/to/store-root>
#
# <unit> names the store, as src/main/browser/pipeline.json declares it: version (a Doc's), live (a
# page's), upload, presentation, download-refusal (a chat's files) and page-download-refusal (a page's).
#
# Corpus mode prints one summary line for the versions that are current (the steady-state
# majority); a version only gets its own lines when something was revalidated or failed.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/tier.sh
source "$REPO_DIR/src/main/tier.sh"
SCHEMA_ROOT="$REPO_DIR/rsc/schema/browser"
# shellcheck source=src/main/steps.sh
source "$REPO_DIR/src/main/steps.sh"   # dispatch/dispatch_done - next-free dispatch (issues/395)

validate_version() {
  local version_dir="${1%/}"
  local label; label="$(basename "$(dirname "$version_dir")") / $(basename "$version_dir")"
  local out_dir; out_dir="$(cache_of "$version_dir")"
  local rc=0
  local family
  local datum
  for family in "${families[@]}"; do
    datum="$version_dir/${family##*/}.json"
    [[ -f "$version_dir" ]] && datum="$version_dir"
    "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validate_versions.py" \
      "$datum" "$SCHEMA_ROOT/$family" "$out_dir/validation/${family##*/}" "$label" || rc=$?
  done
  return $rc
}

validate_corpus() {
  local root="$1"
  local total=0 current=0 failed=0 rc out
  local dirs=() d
  for d in "$root"/*/*; do
    [[ -e "$d" ]] || continue
    dirs+=("$d")
  done
  # the versions validate via next-free dispatch (issues/395), each one's output buffered and
  # read back in listing order - the dispatch is invisible in the artifact
  [[ ${#dirs[@]} -gt 0 ]] && dispatch validate_version "${dirs[@]}"
  local i=0
  while [[ "$i" -lt "${DISPATCH_N:-0}" ]]; do
    total=$((total + 1))
    out="$(cat "$DISPATCH_DIR/$i.out")"
    rc="$(cat "$DISPATCH_DIR/$i.rc" 2>/dev/null || echo 1)"
    # a version current at both families says so on every line, and folds into the summary
    if [[ $rc -eq 0 && -n "$out" && "$(printf '%s\n' "$out" | grep -vc '(current - skipped)$' || true)" -eq 0 ]]; then
      current=$((current + 1))
    else
      [[ -n "$out" ]] && printf '%s\n' "$out"
      if [[ $rc -ne 0 ]]; then failed=1; fi
    fi
    i=$((i + 1))
  done
  [[ ${#dirs[@]} -gt 0 ]] && dispatch_done
  if [[ $total -eq 0 ]]; then
    echo "  no versions in $root"
  elif [[ $current -gt 0 ]]; then
    echo "  $current/$total version(s) current - skipped"
  fi
  return $failed
}

parse_args() {
  version_dir=""
  input_root=""
  unit=""
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --unit)    unit="$2"; shift 2 ;;
      --version) version_dir="$2"; shift 2 ;;
      --input)   input_root="$2"; shift 2 ;;
      --help|-h) awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
      *)
        echo "Unknown argument: $1"
        echo "Usage: $0 --unit <unit> (--version <path> | --input <root>)"
        echo "Pass --help for more information."; exit 1 ;;
    esac
  done
  if [[ -z "$unit" || ( -z "$version_dir" && -z "$input_root" ) ]]; then
    echo "Usage: $0 --unit <unit> --version <path/to/uuid/version-directory>"
    echo "       $0 --unit <unit> --input <path/to/store-root>"
    echo "Pass --help for more information."
    exit 1
  fi
}

main() {
  parse_args "$@"
  echo "${SCRIPT_DIR#"$REPO_DIR/"}/$(basename "$0")"
  families=()
  local family
  while IFS= read -r family; do families+=("$family"); done \
    < <(jq -r --arg u "$unit" '.provider.claude[] | select(.unit == $u) | .families[]' "$SCRIPT_DIR/../pipeline.json")
  if [[ ${#families[@]} -eq 0 ]]; then
    echo "FAIL: src/main/browser/pipeline.json declares no store of claude's whose unit is $unit" >&2
    exit 1
  fi
  if [[ -f "$version_dir" ]]; then
    validate_version "$(cd "$(dirname "$version_dir")" && pwd)/$(basename "$version_dir")"
  elif [[ -n "$version_dir" ]]; then
    validate_version "$(cd "$version_dir" && pwd)"
  else
    validate_corpus "$(cd "$input_root" && pwd)"
  fi
}

main "$@"
