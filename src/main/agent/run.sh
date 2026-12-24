#!/usr/bin/env bash
# Convert and validate code session transcripts, from each provider's sessions in the store.
#
# The pipeline sources data/input/<provider>/code/machine-transport — the repo-owned,
# medium-carried stores (<machine>/<project>/<session>) — for every provider that has a
# mechanism directory beside this script and a row in rsc/provider/providers.csv (issues/635),
# and NEVER touches a harness-owned live store, which its provider expires at will.
# `corpus-yoga agent capture --all` is the capture step that populates the stores; run it
# early and often. A provider's mechanism is three files under <provider>/:
# list_sessions.sh, session_to_json.sh and project_conversation.py.
#
# Usage:
#   src/main/agent/run.sh --item  <path>   # one project: data/input/<provider>/code/machine-transport/<machine>/<project>
#   src/main/agent/run.sh --input <path>   # the stores: data/input/<provider>/code/machine-transport, <provider> literal or named
#   src/main/agent/run.sh --input <path> --collate   # the cache against the stores, then the corpus over every session
#   src/main/agent/run.sh --plan   # print the ordered step list; run nothing
#
# The step lists below (run_one, machine_housekeeping, project_housekeeping, corpus) are the
# ONE authority on order: --plan prints exactly the lists that execute (see
# src/main/steps.sh).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/tier.sh
source "$REPO_DIR/src/main/tier.sh"

# shellcheck source=src/main/steps.sh
source "$REPO_DIR/src/main/steps.sh"

parse_args() {
  code_project=""
  code_projects=""
  plan="0"
  collate="0"
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --item)  code_project="$2";  shift 2 ;;
      --input) code_projects="$2"; shift 2 ;;
      --plan)          plan="1";           shift   ;;
      --collate)       collate="1";        shift   ;;
      --help|-h) awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
      *)
        echo "Unknown argument: $1"
        echo "Usage: $0 --item <path> | --input <path> | --plan"
        echo "Pass --help for more information."; exit 1 ;;
    esac
  done
  if [[ "$plan" == "0" && -z "$code_project" && -z "$code_projects" ]]; then
    echo "Usage: $0 --item <path/to/machine/project-directory>"
    echo "       $0 --input <path/to/store-root>"
    echo
    echo "  project-directory: a machine's project under the store, e.g.:"
    echo "    data/input/<provider>/code/machine-transport/<machine>/\$(pwd | tr '/' '-')"
    echo "Pass --help for more information."
    exit 1
  fi
}

# The providers this pipeline serves: a mechanism directory here AND a row of the registry.
# The registry is the venv python's to read (issues/478); the pipeline runs after the mint.
providers() {
  local declared p
  declared="$("$REPO_DIR/src/run_python_script.sh" -c 'import sys; import provider; print("\n".join(provider.provider_names()))')"
  for p in $declared; do
    [[ -x "$SCRIPT_DIR/$p/list_sessions.sh" ]] && echo "$p"
  done
  return 0
}

# The provider a store path belongs to: the segment before /code/machine-transport,
# under whichever root the store is read from - data/input, or the overlay (issues/687).
provider_of() {
  local head="${1%%/code/machine-transport*}"
  echo "${head##*/}"
}

# store_cache <provider>: the provider's store root as its declaration states it, re-rooted under
# cache/pipeline/run (issues/1192) - every session's cache beneath it at the session's own address
store_cache() {
  cache_of "$(resolve_input "$(tier_path "$(jq -r .input "$SCRIPT_DIR/pipeline.json")")" "$SCRIPT_DIR/pipeline.json" "$1")"
}

prune_departed() {
  # No blanket wipe: the validation logs under cache/ ARE the memoisation (an
  # unchanged session revalidates against nothing), and jsonl_to_json keeps
  # session.json's mtime when content is unchanged for the same reason. cache
  # derivations die with their datum in the store — and the store is repo-owned, so
  # a departure there was a deliberate disposal, never harness expiry.
  local project_dir="$1" machine="$2" name="$3" provider="$4" held source
  held="$("$SCRIPT_DIR/$provider/list_sessions.sh" "$project_dir" 2>/dev/null | while IFS= read -r source; do basename "${source%.jsonl}"; done)"
  for existing in "$(store_cache "$provider")/$machine/$name"/*/; do
    [[ -d "$existing" ]] || continue
    local sess; sess="$(basename "${existing%/}")"
    grep -qx -- "$sess" <<< "$held" || rm -rf "${existing:?}"
  done
}

prune_departed_projects() {
  # A cache project dir whose store project is gone dies whole; a cache dir under the
  # provider that is not a machine in its store (a removed machine) dies too — every
  # cache path mirrors a store path or goes.
  local store_root="$1" provider="$2"
  for machine_dir in "$(store_cache "$provider")"/*/; do
    [[ -d "$machine_dir" ]] || continue
    local machine; machine="$(basename "${machine_dir%/}")"
    if [[ ! -d "${store_root%/}/$machine" ]]; then
      rm -rf "${machine_dir:?}"
      continue
    fi
    for proj_dir in "$machine_dir"*/; do
      [[ -d "$proj_dir" ]] || continue
      local proj; proj="$(basename "${proj_dir%/}")"
      [[ -d "${store_root%/}/$machine/$proj" ]] || rm -rf "${proj_dir:?}"
    done
  done
}

machine_housekeeping() {
  reduce step prune_departed_gen prune_departed_projects "$1" "$2"
}

project_housekeeping() {
  reduce step prune_departed_sessions prune_departed "$1" "$2" "$3" "$4"
}

# reading, built: what each unit holds as the run begins, and - only once every step after it is
# done - that as what the unit's output was built from, so the status offers the run again when a
# file is added, removed or changed, and after a run that stopped (issues/1321). The argument is
# the one item, where the run is of one.
reading() {
  map step reading "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validation_audit.py" --reading agent "$@"
}

built() {
  map step built "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validation_audit.py" --built agent "$@"
}

run_one() {
  # Conversion only: validation is enumerated store-wide and dispatched
  # per datum-version pair (issues/395), then rolled up per datum.
  local source="$1" machine="$2" project_name="$3" provider="$4"
  local session; session="$(basename "${source%.jsonl}")"
  local out_dir; out_dir="$(store_cache "$provider")/$machine/$project_name/$session"
  map step ensure_session_dir   mkdir -p "$out_dir"
  map step session_to_json      "$SCRIPT_DIR/$provider/session_to_json.sh" "$source" "$out_dir/session.json" || return 1
  map step project_conversation "$REPO_DIR/src/run_python_script.sh" "$SCRIPT_DIR/$provider/project_conversation.py" "$out_dir"
  # render: the session's corpus markdown beside it, which the collate places (issues/1197)
  map step render               "$REPO_DIR/src/run_python_script.sh" "$SCRIPT_DIR/render.py" "$out_dir"
}

# ── Dispatch workers (issues/395): one task each, machine/project derived from the
# task itself — a worker learns nothing from scope, so any worker can take any
# task. Output buffers per task; dispatch_emit restores enumeration order. ──

# One session conversion. The task is the session's store path
# (<store>/<machine>/<project>/<session>, a file or a directory as its provider
# writes one); provider, machine and project derive.
convert_one_session() {
  local source="$1" project_dir machine name provider
  project_dir="$(dirname "$source")"
  machine="$(basename "$(dirname "$project_dir")")"
  name="$(basename "$project_dir")"
  provider="$(provider_of "$source")"
  echo "$provider/$machine/$name/$(basename "${source%.jsonl}")"
  run_one "$source" "$machine" "$name" "$provider"
}

# One datum-version pair. The task line is validate_versions.py --pair's argv,
# tab-separated, as validate.sh --enumerate printed it. Quiet: a current log
# is a task already done (pull/369); the roll-up states every verdict.
validate_one_pair() {
  local input schema log_dir label
  IFS="$(printf '\t')" read -r input schema log_dir label <<TASK
$1
TASK
  map step validate_pair "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validate_versions.py" \
    --pair "$input" "$schema" "$log_dir" "$label"
}

# One family roll-up: the dir face of validate.sh over pair logs that are all
# current, so it relays verdicts (pull/363) and renders the matrix. The task is
# "session<TAB><provider><TAB><dir>".
rollup_one() {
  local kind provider dir
  IFS="$(printf '\t')" read -r kind provider dir <<TASK
$1
TASK
  case "$kind" in
    session) map step validate "$SCRIPT_DIR/validate.sh" --provider "$provider" --session "$dir" ;;
  esac
}

corpus() {
  # current: nothing is placed older than its input - every unit's run output was made from
  # the input as it stands, or the collate stops here, naming what the run is owed (issues/1183)
  reduce step current "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validation_audit.py" --owed agent
  reduce step render_corpus "$REPO_DIR/src/run_python_script.sh" "$SCRIPT_DIR/render_corpus.py"
  # record: what this collate read, so the status offers the next only once the run's output moves (issues/1188)
  reduce step record "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/validation_audit.py" --collated agent
  # the Signatures on main against the store's sessions (issues/631)
  reduce step_ok agent "$REPO_DIR/src/run_python_script.sh" \
    "$REPO_DIR/src/main/cli/agent/agent.py" list-drafters
}

# The whole run over the given store project dirs, in three dispatched phases
# (issues/395): conversions, then every datum-version pair, then the per-datum roll-ups.
# Enumeration is capacity-blind; enumeration order is listing order, and
# dispatch_emit restores it, so CORPUS_YOGA_JOBS=1 and =N emit identical bytes.
run_store() {
  local project_dirs=("$@")
  local project_dir machine name provider

  local jsonls=() jsonl
  for project_dir in "${project_dirs[@]}"; do
    machine="$(basename "$(dirname "${project_dir%/}")")"
    name="$(basename "${project_dir%/}")"
    provider="$(provider_of "$project_dir")"
    echo "$provider/$machine/$name"
    local found=0
    while IFS= read -r jsonl; do
      [[ -n "$jsonl" ]] || continue
      jsonls+=("$jsonl")
      found=1
    done < <("$SCRIPT_DIR/$provider/list_sessions.sh" "$project_dir")
    [[ "$found" == "1" ]] || echo "  (no sessions found)"
  done

  if [[ ${#jsonls[@]} -gt 0 ]]; then
    dispatch convert_one_session "${jsonls[@]}"
    dispatch_emit
  fi

  # Enumerate every datum-version pair (validate.sh owns the datum-to-family
  # mapping), then every roll-up, both in the conversions' order.
  local pairs=() rollups=() out_dir line session
  for jsonl in ${jsonls[@]+"${jsonls[@]}"}; do
    project_dir="$(dirname "$jsonl")"
    machine="$(basename "$(dirname "$project_dir")")"
    name="$(basename "$project_dir")"
    session="$(basename "${jsonl%.jsonl}")"
    provider="$(provider_of "$jsonl")"
    out_dir="$(store_cache "$provider")/$machine/$name/$session"
    while IFS= read -r line; do
      pairs+=("$line")
    done < <("$SCRIPT_DIR/validate.sh" --enumerate --provider "$provider" --session "$out_dir")
    rollups+=("$(printf 'session\t%s\t%s' "$provider" "$out_dir")")
  done

  if [[ ${#pairs[@]} -gt 0 ]]; then
    dispatch validate_one_pair "${pairs[@]}"
    dispatch_emit
  fi
  if [[ ${#rollups[@]} -gt 0 ]]; then
    dispatch rollup_one "${rollups[@]}"
    dispatch_emit
  fi
}

print_plan() {
  local provider mechanism
  if [[ "$collate" == "1" ]]; then
    echo "agent steps — collate mode (--collate), once per provider, against its store root:"
    machine_housekeeping '<store-root>' '<provider>'
    echo "then per machine/project directory:"
    project_housekeeping '<project-dir>' '<machine>' '<project>' '<provider>'
    echo "then once, after all projects:"
    corpus
    return
  fi
  echo "agent steps — first, once:"
  reading
  for mechanism in "$SCRIPT_DIR"/*/list_sessions.sh; do
    provider="$(basename "$(dirname "$mechanism")")"
    echo "agent steps — per $provider session, dispatched to the next free worker (issues/395):"
    run_one '<session>' '<machine>' '<project>' "$provider"
  done
  echo "then per datum-version pair across the run, dispatched likewise:"
  validate_one_pair "$(printf '<input>\t<schema-file>\t<log-dir>\t<label>')"
  echo "then per datum, the family roll-up, dispatched likewise:"
  rollup_one "$(printf 'session\t<provider>\t<session-dir>')"
  echo "then once, after every session:"
  built
}

main() {
  parse_args "$@"
  if [[ "$plan" == "1" ]]; then print_plan; exit 0; fi
  echo "${SCRIPT_DIR#"$REPO_DIR/"}/$(basename "$0")"

  if [[ -n "$code_project" ]]; then
    local project_dir
    project_dir="$(cd "$code_project" && pwd)"
    reading "$project_dir"
    run_store "$project_dir"
    built "$project_dir"
    return 0
  fi

  # Every served provider's store: <provider> in the path is each provider in turn, and
  # a path naming one provider is that provider's alone.
  local project_dirs=() machine_dir project_dir provider store store_root stores=0
  for provider in $(providers); do
    store="${code_projects//<provider>/$provider}"
    [[ "$(provider_of "$store")" == "$provider" ]] || continue
    if [[ ! -d "$store" ]]; then
      echo "no store at ${store#"$REPO_DIR/"} — will skip (populate it via: corpus-yoga agent capture --provider $provider)"
      continue
    fi
    stores=$((stores + 1))
    store_root="$(cd "$store" && pwd)"
    [[ "$collate" == "0" ]] || machine_housekeeping "$store_root" "$provider"
    for machine_dir in "$store_root"/*/; do
      [[ -d "$machine_dir" ]] || continue
      for project_dir in "${machine_dir%/}"/*/; do
        [[ -d "$project_dir" ]] || continue
        project_dirs+=("${project_dir%/}")
      done
    done
  done
  if [[ "$stores" == "0" ]]; then exit 0; fi
  if [[ "$collate" == "1" ]]; then
    for project_dir in ${project_dirs[@]+"${project_dirs[@]}"}; do
      project_housekeeping "$project_dir" "$(basename "$(dirname "$project_dir")")" "$(basename "$project_dir")" "$(provider_of "$project_dir")"
    done
    corpus
  elif [[ ${#project_dirs[@]} -gt 0 ]]; then
    reading
    run_store "${project_dirs[@]}"
    built
  fi
}

main "$@"
