#!/usr/bin/env bash
# Validate and render every provider's browser captures - claude's API captures, gemini's DOM
# captures - each on its own, and judge each version of each claude.ai Doc and each page claude's
# capture keeps;
# with --collate, place the renderings in the markdown corpus, whose names are each
# conversation's place among them all, and each Doc version in its minting chat's folder under data/output/claude.
#
# Usage:
#   src/main/browser/run.sh
#   src/main/browser/run.sh --input 'data/input/<provider>/chat/<qualifier>-capture'
#   src/main/browser/run.sh --item  data/input/claude/chat/API-capture/<uuid>
#   src/main/browser/run.sh --item  data/input/claude/chat/exported-doc/<uuid>/<version>
#   src/main/browser/run.sh --item  data/input/claude/code/published-page/<uuid>/<live>
#   src/main/browser/run.sh --item  data/input/claude/<chat|code>/<species>/<uuid>/<file>
#   src/main/browser/run.sh --collate [--input <root>]
#   src/main/browser/run.sh --plan   # print the ordered step list; run nothing
#
# The step lists below (run_corpus, collate_corpus) are the ONE authority on order: --plan
# prints exactly the lists that execute (see src/main/steps.sh).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/tier.sh
source "$REPO_DIR/src/main/tier.sh"

# shellcheck source=src/main/steps.sh
source "$REPO_DIR/src/main/steps.sh"

parse_args() {
  capture_dir=""
  # The default input root is the DECLARED one: pipeline.json is the one committed
  # authority for this path — read, never restated. It is a template, <provider> and
  # <qualifier> resolved per provider by resolve_input.
  input_root="$(tier_path "$(jq -r .input "$SCRIPT_DIR/pipeline.json")")"
  plan="0"
  collate="0"
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --item)  capture_dir="$2";  shift 2 ;;
      --input) if [[ $# -gt 1 && "${2-}" != --* ]]; then input_root="$2"; shift 2; else shift; fi ;;
      --plan)             plan="1"; shift ;;
      --collate)          collate="1"; shift ;;
      --help|-h) awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
      *)
        halt "$1 is no argument $0 takes: [--input <path>] [--collate] | --item <path> | --plan; --help says more" ;;
    esac
  done
}

# reading, built: what each unit holds as the run begins, and - only once every step after it is
# done - that as what the unit's output was built from, so the status offers the run again when a
# file is added, removed or changed, and after a run that stopped (issues/1321). The argument is
# the one item, where the run is of one.
reading() {
  map step reading "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validation_audit.py" --reading browser "$@"
}

built() {
  map step built "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validation_audit.py" --built browser "$@"
}

run_one() {
  local input_dir="${1%/}"
  map step validate "$SCRIPT_DIR/claude/validate.sh" --capture "$input_dir"
  map step render "$REPO_DIR/src/run_python_script.sh" "$SCRIPT_DIR/claude/render.py" --capture "$input_dir"
}

# one version of one Doc, or of one page: its validate step alone, as the corpus mode runs it
run_one_doc() {
  map step validate_doc "$SCRIPT_DIR/claude/validate_artifact.sh" --unit version --version "${1%/}"
}

run_one_page() {
  map step validate_page "$SCRIPT_DIR/claude/validate_artifact.sh" --unit live --version "${1%/}"
}

# the stores whose units are files a capture fetched, one per species (issues/1300): each row whose glob selects files
file_units() {
  jq -r '.provider.claude[] | select(.input_glob == "*/*") | .unit' "$SCRIPT_DIR/pipeline.json"
}

file_root() {
  tier_path "$(store_input "$SCRIPT_DIR/pipeline.json" claude "$1")"
}

# each file a capture fetched, against the family of its species, which restricts nothing
run_files() {
  local unit root has
  for unit in $(file_units); do
    root="$(file_root "$unit")"
    [[ "${plan:-0}" == "1" ]] && root="<$unit-root>"
    has=0
    compgen -G "$root/*/*" > /dev/null && has=1
    map step_if "$has" "where claude's $unit files stand" "validate_${unit//-/_}" "$SCRIPT_DIR/claude/validate_artifact.sh" --unit "$unit" --input "$root"
  done
}

# each file a capture fetched, copied into its conversation's folder under its store's address under
# data/output (issues/1348) - run where nothing is held too, so that a copy no held file gives goes
place_files() {
  local unit root
  for unit in $(file_units); do
    root="$(file_root "$unit")"
    [[ "${plan:-0}" == "1" ]] && root="<$unit-root>"
    reduce step "place_${unit//-/_}" "$REPO_DIR/src/run_python_script.sh" "$SCRIPT_DIR/claude/place_artifact.py" --unit "$unit" --input "$root"
  done
}

# each provider's steps run where that provider's captures stand (issues/965): a room
# holding gemini's alone, or claude's alone, runs the one and skips the other
held() {
  has_api=0 has_dom=0 has_doc=0 has_page=0
  [[ -n "$1" ]] && compgen -G "$1/*/" > /dev/null && has_api=1
  [[ -d "$2" ]] && has_dom=1
  [[ -n "${3-}" ]] && compgen -G "$3/*/*/" > /dev/null && has_doc=1
  [[ -n "${4-}" ]] && compgen -G "$4/*/*/" > /dev/null && has_page=1
  return 0
}

run_corpus() {
  local root="${1%/}" dom_root="${2%/}" doc_root="${3%/}" page_root="${4%/}" has_api has_dom has_doc has_page
  held "$root" "$dom_root" "$doc_root" "$page_root"
  reading
  # validate: announces itself once and folds the all-current captures into one
  # summary line, so a 95-capture steady state is one line
  map step_if "$has_api" "where claude's API captures stand" validate "$SCRIPT_DIR/claude/validate.sh" --api-capture "$root"
  # gemini: each scrape lifted and judged against the markdownConversation family
  map step_if "$has_dom" "where gemini's DOM captures stand" validate_gemini "$SCRIPT_DIR/gemini/validate.sh" --dom-capture "$dom_root"
  # each Doc version: its read answer, and its export against the drawings it keeps (issues/1277)
  map step_if "$has_doc" "where claude's Doc versions stand" validate_doc "$SCRIPT_DIR/claude/validate_artifact.sh" --unit version --input "$doc_root"
  # each page version: the open request's answer (issues/1265)
  map step_if "$has_page" "where claude's page versions stand" validate_page "$SCRIPT_DIR/claude/validate_artifact.sh" --unit live --input "$page_root"
  run_files
  # render: each conversation's markdown at its own cache address, which the collate names
  # and places (issues/1195)
  map step_if "$has_api" "where claude's API captures stand" render "$REPO_DIR/src/run_python_script.sh" \
    "$SCRIPT_DIR/claude/render.py" --api-capture "$root"
  map step_if "$has_dom" "where gemini's DOM captures stand" render_gemini "$REPO_DIR/src/run_python_script.sh" \
    "$SCRIPT_DIR/gemini/render.py" --dom-capture "$dom_root"
  built
}

collate_corpus() {
  local root="${1%/}" dom_root="${2%/}" doc_root="${3%/}" page_root="${4%/}" has_api has_dom has_doc has_page
  held "$root" "$dom_root" "$doc_root" "$page_root"
  # current: nothing is placed older than its input - every unit's run output was made from
  # the input as it stands, or the collate stops here, naming what the run is owed (issues/1183)
  reduce step current "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validation_audit.py" --owed browser
  # project_markdown: the run's renderings, each named for its place among them all and
  # dressed with what the whole corpus says of it - each held chat's, an export's where no capture
  # holds it (issues/1352)
  local has_chat="$has_api"
  if compgen -G "$DATA_DIR/input/claude/chat/bulk-export/*/conversations.json" > /dev/null; then has_chat=1; fi
  reduce step_if "$has_chat" "where claude's API captures or bulk exports stand" project_markdown "$REPO_DIR/src/run_python_script.sh" \
    "$REPO_DIR/src/main/project_markdown.py" --api-capture "$root"
  # gemini: each rendered scrape placed in the presentation tree beside claude's projections
  # (data/output/markdown/{claude,gemini}); a slug collision gets the conversation id prefixed.
  reduce step_if "$has_dom" "where gemini's DOM captures stand" gemini_project_markdown "$REPO_DIR/src/run_python_script.sh" \
    "$SCRIPT_DIR/gemini/project_markdown.py" --dom-capture "$dom_root"
  # place_doc: each Doc version copied into the folder of the chat that minted it, named
  # from the projections just placed (issues/1283)
  reduce step_if "$has_doc" "where claude's Doc versions stand" place_doc "$REPO_DIR/src/run_python_script.sh" \
    "$SCRIPT_DIR/claude/place_artifact.py" --unit version --input "$doc_root"
  # place_page: each page version copied into the folder of the session that published it (issues/1265)
  reduce step_if "$has_page" "where claude's page versions stand" place_page "$REPO_DIR/src/run_python_script.sh" \
    "$SCRIPT_DIR/claude/place_artifact.py" --unit live --input "$page_root"
  place_files
  # audit: capture-health report against the fresh projections — findings
  # inform, never gate: severity attaches to the RECORD, and the record was already
  # schema-validated by the run
  # record: what this collate read, so the status offers the next only once the run's output moves (issues/1188)
  reduce step record "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validation_audit.py" --collated browser
  reduce step_ok audit     "$REPO_DIR/src/run_python_script.sh" "$SCRIPT_DIR/audit.py"
}

print_plan() {
  if [[ "$collate" == "1" ]]; then
    echo "browser steps — collate mode (--collate):"
    collate_corpus '<captures-root>' '<scrapes-root>' '<docs-root>' '<pages-root>'
    return
  fi
  echo "browser steps — corpus mode (default):"
  run_corpus '<captures-root>' '<scrapes-root>' '<docs-root>' '<pages-root>'
  echo "single-capture mode (--item <dir>): the reading, validate, render and built steps only; for a Doc's version, its validate_doc step; for a page's, its validate_page step; for a file a capture fetched, its species' validate step"
}

main() {
  parse_args "$@"
  if [[ "$plan" == "1" ]]; then print_plan; exit 0; fi
  echo "${SCRIPT_DIR#"$REPO_DIR/"}/$(basename "$0")"

  local doc_root page_root
  doc_root="$(tier_path "$(store_input "$SCRIPT_DIR/pipeline.json" claude version)")"
  page_root="$(tier_path "$(store_input "$SCRIPT_DIR/pipeline.json" claude live)")"
  if [[ -n "$capture_dir" ]]; then
    if [[ -f "$capture_dir" ]]; then
      capture_dir="$(cd "$(dirname "$capture_dir")" && pwd)/$(basename "$capture_dir")"
    else
      capture_dir="$(cd "$capture_dir" && pwd)"
    fi
    reading "$capture_dir"
    if [[ -d "$doc_root" && "$capture_dir" == "$(cd "$doc_root" && pwd)"/* ]]; then
      run_one_doc "$capture_dir"
    elif [[ -d "$page_root" && "$capture_dir" == "$(cd "$page_root" && pwd)"/* ]]; then
      run_one_page "$capture_dir"
    else
      local unit root
      for unit in $(file_units); do
        root="$(file_root "$unit")"
        if [[ -d "$root" && "$capture_dir" == "$(cd "$root" && pwd)"/* ]]; then
          map step "validate_${unit//-/_}" "$SCRIPT_DIR/claude/validate_artifact.sh" --unit "$unit" --version "$capture_dir"
          built "$capture_dir"
          return
        fi
      done
      run_one "$capture_dir"
    fi
    built "$capture_dir"
  else
    # Each provider's store is the template made its own.
    local api_root dom_root
    api_root="$(resolve_input "$input_root" "$SCRIPT_DIR/pipeline.json" claude)"
    dom_root="$(resolve_input "$input_root" "$SCRIPT_DIR/pipeline.json" gemini)"
    local root=''
    if [[ -d "$api_root" ]]; then
      root="$(cd "$api_root" && pwd)"
      compgen -G "$root/*/" > /dev/null || echo "no captures in $root"
    else
      echo "no captures in $api_root (populate via: corpus-yoga browser capture --provider claude)"
    fi
    if [[ "$collate" == "1" ]]; then
      collate_corpus "$root" "$dom_root" "$doc_root" "$page_root"
    else
      run_corpus "$root" "$dom_root" "$doc_root" "$page_root"
    fi
  fi
}

main "$@"
