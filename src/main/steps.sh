# shellcheck shell=bash
# steps.sh — the step vocabulary shared by the pipeline runners (sourced by bash,
# not executed — hence a shell directive rather than a shebang).
#
# A runner's body is a FLAT list of step calls — first-order style: no nesting,
# just named calls — and that ONE list is both the executor and the plan.
# With plan=1 (each runner's --plan flag) every step prints its name instead of
# running, so the printed plan can never drift from what executes. Conditional
# steps always appear in the plan, annotated with their condition — the plan
# shows the whole program, not the current flags. Each step prints its name
# plus its non-path arguments (verbs, flags): an argument is part of the
# program, and a plan that hides argv can lie at the verb level while telling
# the truth at the name level: a step whose script grows a verb becomes a
# different call under an unchanged name. Machine paths are still never printed, so plan
# output stays deterministic; --plan needs no inputs, writes nothing, exits 0.
#
#   step       <name> <cmd...>                    # unconditional
#   step_if    <guard> <note> <name> <cmd...>     # runs iff guard is "1"
#   step_ok    <name> <cmd...>                    # informational: never gates
#   step_if_ok <guard> <note> <name> <cmd...>     # both of the above
#   map    <any step call>                        # the step maps one unit: reads it, writes its outputs
#   reduce <any step call>                        # the step reduces over all units (issues/1191)
#   steps_verdict                                 # ends a body errexit does not stop:
#                                                 # non-zero iff a gating step was
#   resolve_input <path> <pipeline.json> <provider>  # <provider> and <qualifier> in a
#                                                    # declared input path made the provider's
#   store_input <pipeline.json> <provider> <unit>    # the input a provider's store declares
#                                                    # as its own, by what it calls a unit

# shellcheck source=src/main/tier.sh
source "${BASH_SOURCE[0]%/*}/tier.sh"   # scratch_dir, for the dispatcher (issues/906)

STEPS_REPO="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/report.sh
source "$STEPS_REPO/src/main/report.sh"   # halt - why a step stopped, for the act that runs it
# shellcheck source=src/main/send.sh
source "$STEPS_REPO/src/main/send.sh"   # send_dispatched - the declaration a step is handed

# the step's argv minus anything path-shaped: the verbs and flags that are part of the
# program, without the machine paths that would break plan determinism. Called with the
# arguments ONLY — never the command: a command that is not path-shaped survives the
# filter and lands in the plan as an argument of itself (`ensure_session_dir mkdir -p`,
# `prune_departed_gen prune_departed_projects`) (issues/45).
plan_args() {
  local arg out=''
  for arg in "$@"; do [[ "$arg" == */* ]] || out+=" $arg"; done
  echo "$out"
}

# The repo-relative file a step is implemented in — the third thing every plan line must
# name (issues/45). Every path here is repo-relative, so the plan stays deterministic: only
# ABSOLUTE paths were ever the risk, and dropping the argument threw away the location
# instead of stripping the machine part of it.
#
# Four shapes, none of them curated:
#   run_python_script.sh <script.py>  the wrapper is not the operation — the script is
#   a path                            the command IS the file
#   a shell function                  bash knows where it was defined (extdebug)
#   a builtin, inline                 the operation has no file of its own: the runner's
plan_impl() {
  local caller="$1" cmd="$2"; shift 2
  local arg
  if [[ "$cmd" == */run_python_script.sh ]]; then
    for arg in "$@"; do [[ "$arg" == *.py ]] && { cmd="$arg"; break; }; done
  fi
  if [[ "$cmd" == */* ]]; then
    echo "${cmd#"$STEPS_REPO/"}"
    return
  fi
  local loc
  loc="$(shopt -s extdebug; declare -F "$cmd" 2>/dev/null)" || loc=''
  if [[ -n "$loc" ]]; then
    loc="${loc##* }"
    echo "${loc#"$STEPS_REPO/"}"
    return
  fi
  echo "${caller#"$STEPS_REPO/"}"
}

# name · args · where it lives. A step that is also a corpus-yoga command is printed AS that
# command, which is how the line says it is typeable: no legend, no marker column —
# the reader types what they see.
plan_line() {
  local caller="$1" name="$2"; shift 2
  local cmd="$1"; shift
  local impl kind=''
  impl="$(plan_impl "$caller" "$cmd" "$@")"
  case "${STEP_KIND:-}" in
    map) kind=' (map - one unit)' ;;
    reduce) kind=' (reduce - all units)' ;;
  esac
  printf '  %-58s %s%s' "$(step_label "$name" "$@")" "$impl" "$kind"
}

# map <step call>, reduce <step call>: the call as it stands, its plan line saying whether the step
# maps one unit - reads it and writes its outputs - or reduces over all of them (issues/1191)
map() { STEP_KIND=map STEP_CALLER="${BASH_SOURCE[1]}" "$@"; }
reduce() { STEP_KIND=reduce STEP_CALLER="${BASH_SOURCE[1]}" "$@"; }

# the step as the plan names it: the name, as the corpus-yoga command where it is one,
# with its non-path arguments (issues/45)
step_label() {
  local name="$1"; shift
  local label="$name"
  if [[ -f "$STEPS_REPO/src/main/cli/$name/$name.json" ]] || [[ -f "$STEPS_REPO/src/main/cli/$name.json" ]]; then
    label="corpus-yoga $name"
  fi
  echo "$label$(plan_args "$@")"
}

# step_declaration <name> [args...]: the declaration a step is handed - where the step is a
# corpus-yoga command, as step_label names it, that verb's (its first non-path argument that
# names one) or the noun's, so that the sends its code runs are its own declaration's; else
# the runner's own (issues/1022, issues/1036).
step_declaration() {
  local name="$1" arg; shift
  if [[ ! -f "$STEPS_REPO/src/main/cli/$name/$name.json" ]]; then
    echo "${CORPUS_YOGA_DECLARATION:-}"
    return
  fi
  for arg in "$@"; do
    if [[ "$arg" != */* && -f "$STEPS_REPO/src/main/cli/$name/$arg.json" ]]; then
      send_dispatched "src/main/cli/$name/$arg.json"
      return
    fi
  done
  send_dispatched "src/main/cli/$name/$name.json"
}

# A gating step's non-zero exit stops a runner under errexit, and is recorded here for
# the runner errexit cannot stop - a function run in a pipeline, as the corpus tail is -
# so that steps_verdict returns it (issues/749).
STEPS_FAILED=''
step_gated() {
  local name="$1"; shift
  local status=0
  CORPUS_YOGA_DECLARATION="$(step_declaration "$name" "${@:2}")" "$@" || status=$?
  [[ "$status" -eq 0 ]] || STEPS_FAILED+="${STEPS_FAILED:+; }$(step_label "$name" "${@:2}") (status $status)"
  return "$status"
}

step() {
  local name="$1"; shift
  if [[ "${plan:-0}" == "1" ]]; then plan_line "${STEP_CALLER:-${BASH_SOURCE[1]}}" "$name" "$@"; echo; return 0; fi
  step_gated "$name" "$@"
}

step_if() {
  local guard="$1" note="$2" name="$3"; shift 3
  if [[ "${plan:-0}" == "1" ]]; then echo "$(plan_line "${STEP_CALLER:-${BASH_SOURCE[1]}}" "$name" "$@") (only $note)"; return 0; fi
  if [[ "$guard" != "1" ]]; then return 0; fi
  step_gated "$name" "$@"
}

# The last line of a runner body that errexit does not stop: states which gating steps
# exited non-zero, and returns non-zero iff one did - a step that dies there is read as
# the runner's failure, never as passed (issues/749).
steps_verdict() {
  [[ "${plan:-0}" == "1" ]] && return 0
  [[ -n "$STEPS_FAILED" ]] || return 0
  echo "step exited non-zero: $STEPS_FAILED"
  return 1
}

step_ok() {
  local name="$1"; shift
  if [[ "${plan:-0}" == "1" ]]; then echo "$(plan_line "${STEP_CALLER:-${BASH_SOURCE[1]}}" "$name" "$@") (informational; never gates)"; return 0; fi
  CORPUS_YOGA_DECLARATION="$(step_declaration "$name" "${@:2}")" "$@" || true
}

step_if_ok() {
  local guard="$1" note="$2" name="$3"; shift 3
  if [[ "${plan:-0}" == "1" ]]; then echo "$(plan_line "${STEP_CALLER:-${BASH_SOURCE[1]}}" "$name" "$@") (only $note; informational; never gates)"; return 0; fi
  if [[ "$guard" != "1" ]]; then return 0; fi
  CORPUS_YOGA_DECLARATION="$(step_declaration "$name" "${@:2}")" "$@" || true
}

# latest_version_file <family-dir> — the family's latest vN.json by numeric order:
# the latest version is the schema, the rest is history (issues/557), so validation
# enumerates this one file, never v*.json.
latest_version_file() {
  local f best="" best_n=-1 n
  for f in "$1"/v*.json; do
    [[ -e "$f" ]] || continue
    n="${f##*/v}"; n="${n%.json}"
    if (( n > best_n )); then best_n=$n; best="$f"; fi
  done
  [[ -n "$best" ]] && printf '%s\n' "$best"
}

# ── Next-free dispatch (issues/395) ─────────────────────────────────────────────────
# Independent tasks are enumerated capacity-blind and handed serially to the
# next free worker; each task's whole output is buffered and emitted in
# ENUMERATION ORDER — the dev gate's _call_many discipline for the usr gate:
# the dispatch is invisible in the artifact, bytes equal the serial loop's.
# The pool is a FIFO of worker tokens (bash 3.2 has no wait -n): the dispatcher
# blocks on the FIFO until a worker frees, so no task ever waits on a barrier.
# CORPUS_YOGA_JOBS lives HERE and nowhere else — enumerators and workers never know it.
CORPUS_YOGA_JOBS="${CORPUS_YOGA_JOBS:-$( (sysctl -n hw.ncpu || nproc || echo 4) 2>/dev/null | head -1 )}"

# dispatch <fn> <task>... — run fn once per task on the next free worker.
# Leaves each task's output in $DISPATCH_DIR/<i>.out and status in
# $DISPATCH_DIR/<i>.rc (enumeration order); sets DISPATCH_N. A caller that
# needs per-task post-processing reads the files itself and ends with
# dispatch_done; one that streams uses dispatch_emit.
dispatch() {
  local fn="$1"; shift
  DISPATCH_DIR="$(scratch_dir dispatch)"
  DISPATCH_N=0
  mkfifo "$DISPATCH_DIR/token"
  exec 9<>"$DISPATCH_DIR/token"
  local slot=0
  while [[ "$slot" -lt "$CORPUS_YOGA_JOBS" ]]; do printf '\n' >&9; slot=$((slot + 1)); done
  local task
  for task in "$@"; do
    read -r -u 9 _   # blocks until a worker slot frees — next-free dispatch
    # set +e inside the worker: the rc file must be written whatever fn did;
    # DISPATCH_I lets a worker deposit sidecars (counters) beside its own buffers.
    # shellcheck disable=SC2034  # DISPATCH_I is read inside fn by dynamic scope (the sidecar index)
    ( set +e; DISPATCH_I="$DISPATCH_N"; "$fn" "$task" >"$DISPATCH_DIR/$DISPATCH_N.out" 2>&1
      echo $? >"$DISPATCH_DIR/$DISPATCH_N.rc"
      printf '\n' >&9 ) &
    DISPATCH_N=$((DISPATCH_N + 1))
  done
  wait
  exec 9>&-
}

# dispatch_emit — the streaming face: cat every buffered output in enumeration
# order, then clean up; returns 1 iff any task did.
dispatch_emit() {
  local i=0 rc=0 irc
  while [[ "$i" -lt "$DISPATCH_N" ]]; do
    cat "$DISPATCH_DIR/$i.out"
    irc="$(cat "$DISPATCH_DIR/$i.rc" 2>/dev/null || echo 1)"
    [[ "$irc" -eq 0 ]] || rc=1
    i=$((i + 1))
  done
  dispatch_done
  return "$rc"
}

dispatch_done() { rm -rf "$DISPATCH_DIR"; unset DISPATCH_DIR DISPATCH_N; }

# A declared input path resolved for one provider: <provider> its name, <qualifier> the
# qualifier its first store in pipeline.json's provider member declares (issues/687). The one place a
# runner turns the declaration's template into a store it can read.
resolve_input() {
  local qualifier out
  qualifier="$(jq -r --arg p "$3" '.provider[$p][0].qualifier // ""' "$2")"
  out="${1//<provider>/$3}"
  echo "${out//<qualifier>/$qualifier}"
}

# The input a provider's store beyond the template's declares as its own, by what the store
# calls its unit (pipeline.json's provider member): claude's Docs, each unit a version.
store_input() {
  jq -r --arg p "$2" --arg u "$3" '.provider[$p][] | select(.unit == $u) | .input' "$1"
}
