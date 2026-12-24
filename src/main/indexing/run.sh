#!/usr/bin/env bash
# Run the indexing pipeline against one or all paid captures.
#
# Usage:
#   src/main/indexing/run.sh --item  data/input/indexing/API-capture/<stamp>
#   src/main/indexing/run.sh --input data/input/indexing/API-capture
#   src/main/indexing/run.sh --input data/input/indexing/API-capture --collate
#   src/main/indexing/run.sh --plan   # print the ordered step list; run nothing
#
# Each capture is validated on its own; --collate places the latest capture held as the capture
# in use. The step lists below (run_one, collate_head, run_tail) are the ONE authority on order:
# --plan prints exactly the lists that execute (see src/main/steps.sh).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/tier.sh
source "$REPO_DIR/src/main/tier.sh"

# shellcheck source=src/main/steps.sh
source "$REPO_DIR/src/main/steps.sh"

parse_args() {
  capture=""
  captures=""
  plan="0"
  collate="0"
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --item)              capture="$2";          shift 2 ;;
      --input)             captures="$2";         shift 2 ;;
      --plan)              plan="1";              shift   ;;
      --collate)           collate="1";           shift   ;;
      --help|-h) awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
      *)
        echo "Unknown argument: $1"
        echo "Usage: $0 --item <path> | --input <path> | --plan"
        echo "Pass --help for more information."; exit 1 ;;
    esac
  done
  if [[ "$plan" == "0" && -z "$capture" && -z "$captures" ]]; then
    echo "Usage: $0 --item <path/to/one-capture>"
    echo "       $0 --input <path/to/API-capture>"
    echo
    echo "Options:"
    echo "  --plan   print the ordered step list; run nothing"
    echo "Pass --help for more information."
    exit 1
  fi
}

# reading, built: what each unit holds as the run begins, and - only once every step after it is
# done - that as what the unit's output was built from, so the status offers the run again when a
# file is added, removed or changed, and after a run that stopped (issues/1321). The argument is
# the one item, where the run is of one.
reading() {
  map step reading "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validation_audit.py" --reading indexing "$@"
}

built() {
  map step built "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validation_audit.py" --built indexing "$@"
}

run_one() {
  local capture="${1%/}"
  map step validate "$SCRIPT_DIR/validate.sh" --capture "$capture"
}

# collate_head: once, before the capture in use is placed.
collate_head() {
  # current: nothing is placed older than its input - every capture's run output was made from
  # the input as it stands, or the collate stops here, naming what the run is owed (issues/1183)
  reduce step current "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validation_audit.py" --owed indexing
}

# run_tail: once, over every capture held.
run_tail() {
  # place: the latest capture held becomes the capture in use, data/output/indexing/inferred-*.json,
  # which corpus-yoga indexing build and corpus-yoga site build read (issues/1356)
  reduce step place "$REPO_DIR/src/run_python_script.sh" "$SCRIPT_DIR/place_capture.py"
  # record: what this collate read, so the status offers the next only once the run's output moves (issues/1188)
  reduce step record "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validation_audit.py" --collated indexing
}

print_plan() {
  if [[ "$collate" == "0" ]]; then
    echo "indexing steps — per capture (data/input/indexing/API-capture/*/ in name order):"
    reading
    run_one '<capture>'
    built
    return
  fi
  echo "indexing steps — collate mode (--collate), first, once:"
  collate_head
  echo "then once, over every capture:"
  run_tail
}

main() {
  parse_args "$@"
  if [[ "$plan" == "1" ]]; then print_plan; exit 0; fi
  echo "${SCRIPT_DIR#"$REPO_DIR/"}/$(basename "$0")"

  if [[ -n "$capture" ]]; then
    capture="$(cd "$capture" && pwd)"
    reading "$capture"
    run_one "$capture"
    built "$capture"
    return 0
  fi
  if [[ ! -d "$captures" ]]; then
    echo "no paid captures in $captures (corpus-yoga indexing capture takes one)"
    exit 0
  fi
  if [[ "$collate" == "1" ]]; then
    collate_head
    run_tail
    return 0
  fi
  local d
  reading
  for d in "$(cd "$captures" && pwd)"/*/; do
    [[ -d "$d" ]] || continue
    run_one "$d"
  done
  built
}

main "$@"
