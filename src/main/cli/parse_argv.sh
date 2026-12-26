# shellcheck shell=bash
# parse_argv.sh — the bash face of parse_argv.py (issues/474): sourced by a bash target,
# called at each verb's dispatch as `parse_argv <command> <verb> "$@"`. Answers
# -h/--help from the verb's declaration and refuses argv the declaration does not
# express; on validated argv it returns and the caller proceeds with "$@" unchanged.
# The python face is the one reader of src/main/cli/ — this file is a courier of
# its verdict and parses nothing itself.

PARSE_ARGV_REPO="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/report.sh
source "$PARSE_ARGV_REPO/src/main/report.sh"   # halt - why a command stopped before its verb

parse_argv() {
  local out rc=0 python
  # The face renders under the venv python, the one interpreter (issues/478):
  # argparse's help format varies by python version, and the gate's expectation
  # (cli.verb_help_answered) renders in-process under the venv - any other
  # interpreter fails the byte comparison. Absent the venv, refuse as
  # run_python_script.sh does, naming the mint.
  python="${CORPUS_YOGA_VENV:-$HOME/venvs/general}/bin/python"
  [[ -x "$python" ]] || halt "venv not found at ${CORPUS_YOGA_VENV:-$HOME/venvs/general} - ./corpus-yoga status satisfy mints it"
  # `|| rc=$?` keeps a caller's set -e from killing the script at the substitution
  # itself. A refusal (rc 2) needs no relay: argparse wrote it to stderr, which
  # $(...) does not capture.
  # shellcheck source=src/import_roots.sh
  source "$PARSE_ARGV_REPO/src/import_roots.sh"
  import_roots "$PARSE_ARGV_REPO" "$python"
  out="$("$python" "$PARSE_ARGV_REPO/src/main/cli/parse_argv.py" "$@")" || rc=$?
  # $(...) ate the face's trailing newline; printf '%s\n' restores exactly one,
  # so the courier's bytes equal the face's (cli.verb_help_answered holds this).
  case "$rc" in
    0) [[ -z "$out" ]] || { printf '%s\n' "$out"; exit 0; } ;;
    *) exit "$rc" ;;
  esac
}
