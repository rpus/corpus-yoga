#!/usr/bin/env bash
# src/main/cli/status/status.sh — what this machine has, and what it still needs.
#
# The BARE noun is strictly read-only: no directories created, no symlinks, no venv, no
# installs. Safe as the first command on a fresh clone, which is the whole point of it.
#
# `satisfy` is the effecting verb, and prints the acts the report's now says the room MUST run
# rather than the report (issues/1050). What it would run is the report's (issues/881); it writes outside the repo, and it runs only what is
# the repo's to run: the mint of its venv, and each act its declaration names - the
# parsers, the live stores' mounts, the hooks. A brew install is not ours to perform; the
# machine binding is a decision, not a derivation.
#
# Exit status: non-zero only if a required tool (jq, Python 3) is missing.
#
# Usage:
#   corpus-yoga status              # what still needs attention; a section with nothing to say is not shown
#   corpus-yoga status --show-all   # the full report, what is satisfied included
#
# A row is keyed by what it is about, its value what stands; the commands that act on it stand beside it.
# corpus-yoga pipeline run and collate write only data/input/, cache/, data/output/, logs/ and the venv.

set -euo pipefail
REPO_ROOT="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/tier.sh
source "$REPO_ROOT/src/main/tier.sh"
: "${CORPUS_YOGA_VENV:=$HOME/venvs/general}"
# shellcheck source=src/main/send.sh
source "$REPO_ROOT/src/main/send.sh"   # a send run by its name (issues/29, issues/1022)
# shellcheck source=src/main/cli/parse_argv.sh
source "$REPO_ROOT/src/main/cli/parse_argv.sh"
# shellcheck source=src/main/report.sh
source "$REPO_ROOT/src/main/report.sh"   # effect - what an act reports after its lines (issues/876)
# shellcheck source=src/main/enact.sh
source "$REPO_ROOT/src/main/enact.sh"   # the faces a send runs through

SHOW_ALL=0
SATISFY=0
parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      satisfy)    SATISFY=1; shift ;;
      --show-all) SHOW_ALL=1; shift ;;
      --help|-h) awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
      *) echo "status: NOT DONE - $(phrase "{word} is no word it takes; the words are --show-all, or satisfy" word="$1")" >&2; exit 2 ;;
    esac
  done
}

# Failures-only by default: ✓ (satisfied) lines are withheld unless --show-all, and a
# section header prints lazily — only when its first shown line (– or ✗) appears — so an
# all-satisfied section vanishes entirely: the default is the short "what still needs
# attention" list.
# The report's rows (issues/753, issues/763, issues/771): section \t kind \t subject \t what stands
# [\t command \t what it does]..., collected as the checks run and said once, as one
# shape, by report.py. A row is keyed by what it is about - a tool, a hook, a pipeline and
# its provider - never by its kind, and a subject may nest: `a / b` stands beneath `a`, so
# a row's last part names the property its value is of (`jq / installed`, `no - ...`) or
# is the thing itself by its address. A command is a column of its own, never a clause of
# the text, and stands beside the row's last part, in the mapping that holds it. A section
# is named and no more: what a section is, the help says.
#   sec   <name>
#   ok    <subject> <what stands>                            # only in the full report
#   info  <subject> <what stands>                            # how things stand: it takes no command
#   todo  <subject> <what stands> [<command> <what it does>]...
#   bad   <subject> <what stands> <command> <what it does> [...]   # required, and absent
#   graft <section> <noun> <pointer> [standing]              # what a noun's own status says there (issues/777)
# What a noun's status says is taken from that status, never probed a second way: a graft
# row names the noun and the spot of its facts, and report.py loads them - whole in the
# full report, and otherwise only where the row says standing (issues/824), the spot as it
# stands: every other spot's acts reach the report through now:, the fold of every noun's own.
_hdr=""
_rows=()
sec()    { _hdr="$1"; }
_row() {
  local row="$_hdr"$'\t'"$1"$'\t'"$2"$'\t'"$3"; shift 3
  while [[ $# -gt 0 ]]; do row+=$'\t'"$1"$'\t'"${2-}"; shift; [[ $# -eq 0 ]] || shift; done
  _rows+=("$row")
}
ok()     { if (( SHOW_ALL )); then _row ok "$1" "$2"; fi; }
info()   { [[ $# -eq 2 ]] || { echo "status: info takes a subject and what stands - a row with a command is a todo or a bad" >&2; exit 2; }; _row note "$1" "$2"; }
# todo is a row the reader acts on, and only it and `bad` carry commands; a command is the
# report's data, so `satisfy` reads what to run from the report itself (issues/777), not from a tag.
todo()   { _row todo "$@"; }
bad()    { _row missing "$@"; }
graft()  { _rows+=("corpus-yoga $1"$'\t'"graft"$'\t'"$1"$'\t'"$2"$'\t'"${3-}"); }   # <noun> <pointer> [standing]: the section is the command, its content what stands at the pointer

# The rows said through report.py: the report (`report`), or the acts it says the room MUST
# run, as rows of their own - command \t what it does \t where it stands (`must`).
# Under the venv's python where it exists, under python3 before the venv is minted, and as
# the bare rows where neither runs (a row above says so).
_say() {
  local mode="$1" python
  if [[ -x "$CORPUS_YOGA_VENV/bin/python" ]]; then python="$CORPUS_YOGA_VENV/bin/python"
  elif command -v python3 &>/dev/null; then python="$(command -v python3)"
  else
    [[ "$mode" == report ]] || return 0
    local r
    for r in ${_rows[@]+"${_rows[@]}"}; do echo "$r"; done
    return 0
  fi
  local rows_file
  rows_file="$(scratch_file status)"
  printf '%s\n' ${_rows[@]+"${_rows[@]}"} > "$rows_file"
  # shellcheck source=src/import_roots.sh
  source "$REPO_ROOT/src/import_roots.sh"
  import_roots "$REPO_ROOT" "$python"
  CORPUS_YOGA_VENV="$CORPUS_YOGA_VENV" "$python" "$REPO_ROOT/src/main/cli/status/report.py" "$mode" "$rows_file" "$SHOW_ALL"
  rm -f "$rows_file"
}
# The satisfy, spelt as the reader can run it at the moment the row is read: through the
# launcher once the venv exists (the launcher refuses without one), else by its script.
satisfy_line() {
  if [[ -x "$CORPUS_YOGA_VENV/bin/python" ]]; then spell status satisfy
  else echo "./src/main/cli/status/status.sh satisfy"; fi
}

count_glob_dirs() {
  local n=0 d
  for d in "$@"; do
    [[ -d "$d" ]] && n=$((n + 1))
  done
  echo "$n"
}

check_tools() {
  sec "tools"
  if command -v jq &>/dev/null; then
    ok jq "$(jq --version 2>/dev/null)"
  else
    bad "jq / installed" "$(phrase 'no - no pipeline runs without it')" "brew install jq" "$(phrase 'installs it')"
  fi
  if command -v python3 &>/dev/null; then
    ok python3 "$(phrase "{version} - it mints the venv; everything else runs the venv's python (issues/478)" version="$(python3 --version 2>&1)")"
  else
    bad "python3 / installed" "$(phrase 'no - nothing runs without it, the CLI included')" "brew install python" "$(phrase 'installs it')"
  fi
  # Informational, never a ✗: absent, the gate skips its type check and still gates
  # deterministically. pyright is Pylance's own engine and reads the same
  # pyrightconfig.json the editor does — one declaration, three readers. It is a python
  # package, so the venv this repo builds carries it; shellcheck below is not, which is
  # why one arrives with `corpus-yoga pipeline run` and the other needs brew.
  # Where the GATE looks, in the same order: $CORPUS_YOGA_VENV/bin first, then PATH. Asking
  # `command -v` alone reported "not found" on any shell without the venv activated —
  # while the venv held it and corpus-yoga test run used it — so the report contradicted both
  # the gate and its own requirements line a few rows below.
  local pyright_bin=""
  if [[ -x "$CORPUS_YOGA_VENV/bin/pyright" ]]; then
    pyright_bin="$CORPUS_YOGA_VENV/bin/pyright"
  elif command -v pyright &>/dev/null; then
    pyright_bin="$(command -v pyright)"
  fi
  if [[ -n "$pyright_bin" ]]; then
    ok pyright "$("$pyright_bin" --version 2>/dev/null | head -1 | awk '{print $2}')"
  else
    todo "pyright / installed" "$(phrase 'no - corpus-yoga test run skips its type check; it is in src/requirements.txt')" "$(satisfy_line)" "$(phrase 'installs the requirements')"
  fi
  # Informational, never a ✗: the gate skips its shellcheck pass when the tool is absent,
  # so a clone without it still gates deterministically — it simply lints nothing, and
  # this is the one place that says so.
  if command -v shellcheck &>/dev/null; then
    ok shellcheck "$(shellcheck --version | awk '/^version:/ {print $2}')"
  else
    todo "shellcheck / installed" "$(phrase 'no - corpus-yoga test run skips its shell lint')" "brew install shellcheck" "$(phrase 'installs it')"
  fi
  # Informational, never a ✗: the gate's mcp.reproducible check (corpus-yoga mcp reproduce)
  # runs upstream's generator in a node container, and skips when no docker daemon
  # answers - a clone without one still gates deterministically. Two states short of
  # ready, told apart because their remedies differ: no docker at all, or docker
  # installed with its daemon not running.
  if command -v docker &>/dev/null; then
    # the daemon is asked over the socket the CLI's context names, never through docker
    # itself: a status is a read, and the CLI with its plugins may start what it reports on.
    local docker_client docker_sock docker_answer docker_version docker_platform
    docker_client="$(docker --version 2>/dev/null | sed -n 's/^Docker version \([^,]*\).*/\1/p')"
    ok "docker / installed" "$(phrase 'yes - client {version}' version="${docker_client:-unread}")"
    docker_sock="$(docker context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null)"; docker_sock="${docker_sock#unix://}"
    docker_answer=""
    if [[ -S "$docker_sock" ]] && command -v curl &>/dev/null && command -v python3 &>/dev/null; then
      docker_answer="$(curl -s --max-time 3 --unix-socket "$docker_sock" http://localhost/version 2>/dev/null | python3 -c 'import json, sys
try:
    d = json.load(sys.stdin)
except ValueError:
    sys.exit(0)
print(d.get("Version", ""), d.get("Platform", {}).get("Name", ""), sep="\t")' 2>/dev/null)"
    fi
    docker_version="${docker_answer%%$'\t'*}"; docker_platform="${docker_answer#*$'\t'}"
    if [[ -n "$docker_version" ]]; then
      ok "docker / daemon" "$(phrase 'running ({version}) - answers on {socket} as {platform}' version="$docker_version" socket="${docker_sock/#$HOME/~}" platform="${docker_platform:-an unnamed platform}")"
    else
      todo "docker / daemon" "$(phrase 'not running - corpus-yoga test run skips mcp.reproducible and corpus-yoga mcp reproduce refuses')" "open -a Docker" "$(phrase 'starts Docker Desktop')"
    fi
  else
    todo "docker / installed" "$(phrase 'no - corpus-yoga test run skips mcp.reproducible and corpus-yoga mcp reproduce refuses')" "brew install --cask docker" "$(phrase 'installs it')"
  fi
  # The generated parsers are the grammar noun's to say (issues/777): its status is grafted
  # after the tools. Here, the tool that generates them: antlr4 (antlr4-tools, a python
  # package the venv carries) running the tool jar on the machine's java.
  if [[ -x "$CORPUS_YOGA_VENV/bin/antlr4" ]]; then
    if command -v java &>/dev/null; then
      ok "antlr4 and java" "$(phrase "antlr4-tools, java {version}" version="$(java -version 2>&1 | head -1 | sed -E 's/^[^"]*"([^"]*)".*/\1/')")"
    else
      todo "java / installed" "$(phrase 'no - antlr4 has no runtime to run its tool on; corpus-yoga grammar generate refuses and corpus-yoga test run cannot hold the parsers current')" "brew install openjdk" "$(phrase 'installs it')"
    fi
  else
    todo "antlr4 / installed" "$(phrase 'no - corpus-yoga grammar generate refuses and corpus-yoga test run cannot hold the parsers current; it is in src/requirements.txt')" "$(satisfy_line)" "$(phrase 'installs the requirements')"
  fi
  ok bash "$(phrase "{version} (3.2+ suffices)" version="$BASH_VERSION")"
}

check_venv() {
  sec "venv"
  if [[ -x "$CORPUS_YOGA_VENV/bin/python" ]]; then
    ok "$CORPUS_YOGA_VENV / minted" "$(phrase "{version}; CORPUS_YOGA_VENV= names another" version="$("$CORPUS_YOGA_VENV/bin/python" --version 2>&1)")"
    # what that python trusts (issues/971), read from the python itself and never from a
    # bundle's path alone: the bundle it loads, its roots, and the variable that pins a
    # bundle other than its own - a session's environment can pin one a terminal does not.
    local trust bundle roots own variable
    trust="$("$CORPUS_YOGA_VENV/bin/python" -c 'import os, ssl
paths = ssl.get_default_verify_paths()
variable = next((name for name in (paths.openssl_cafile_env, paths.openssl_capath_env) if os.environ.get(name)), "")
print(paths.cafile or paths.capath or "", ssl.create_default_context().cert_store_stats()["x509_ca"], paths.openssl_cafile, variable, sep="\t")' 2>/dev/null)"
    IFS=$'\t' read -r bundle roots own variable <<< "$trust"
    if [[ -n "$variable" && "$bundle" != "$own" ]]; then
      info "$CORPUS_YOGA_VENV / trusts" "$(phrase '{bundle} - {roots} roots, pinned by {variable}; unpinned, the python reads {own}' bundle="${bundle/#$HOME/~}" roots="$roots" variable="$variable" own="${own/#$HOME/~}")"
    elif [[ -n "$roots" ]]; then
      ok "$CORPUS_YOGA_VENV / trusts" "$(phrase '{bundle} - {roots} roots' bundle="${bundle/#$HOME/~}" roots="$roots")"
    else
      info "$CORPUS_YOGA_VENV / trusts" "$(phrase 'unread - the ssl module of the python did not answer')"
    fi
  else
    todo "$CORPUS_YOGA_VENV / minted" "$(phrase 'no - nothing python runs, corpus-yoga included (issues/478); CORPUS_YOGA_VENV= names another')" "$(satisfy_line)" "$(phrase 'mints it and installs src/requirements.txt')"
  fi
}

# check_dependencies <header> <manifest> <extract> <probe> <subject> <remediation>
#   One reporter for every pinned-dependency manifest. Both manifests hold one item
#   per non-comment/blank line by construction, so the read/count/report is shared;
#   only what varies is passed in — <extract> (a function: `<extract> <line>` echoes
#   the item id) and <probe> (a function: `<probe> <item> <line>` exits 0 and echoes a
#   version token if satisfied, else non-zero), plus the <subject>/<remediation>
#   wording. Each manifest supplies a <name>_extract / <name>_probe pair; the test
#   can't be a mere regex because it differs — a distribution-metadata lookup vs a
#   file existence check. Absence is only ever an informational –, never a ✗.
check_dependencies() {
  local header="$1" manifest="$2" extract="$3" probe="$4" subject="$5" remediation="$6"
  sec "$header"
  if [[ ! -f "$manifest" ]]; then
    info manifest "$(phrase "not found (unexpected) - nothing can say what this machine is missing")"
    return
  fi
  local detail="" seen="|" missing="" total=0 got=0 line item tok
  while IFS= read -r line; do
    line="${line%%#*}"                            # drop comment
    [[ "$line" =~ ^[[:space:]]*$ ]] && continue   # skip blank
    item="$("$extract" "$line")"
    total=$((total + 1))
    if tok="$("$probe" "$item" "$line")"; then
      got=$((got + 1))
      # de-duplicate version tokens (18 render assets collapse to 2 pinned packages)
      if [[ -n "$tok" ]]; then
        case "$seen" in *"|$tok|"*) ;; *) seen="$seen$tok|"; detail+="${detail:+, }$tok" ;; esac
      fi
    else
      missing+="${missing:+ }$item"
    fi
  done < "$manifest"
  if [[ "$got" -eq "$total" ]]; then
    ok "$subject" "$(phrase "{got}/{total} ({detail})" got="$got" total="$total" detail="$detail")"
  else
    info "$subject" "$(phrase "{got}/{total} - {remediation}; missing {missing}" got="$got" total="$total" remediation="$remediation" missing="$missing")"
  fi
}

# The parts that differ per manifest — a matched <name>_extract / <name>_probe pair.
# extract: line → item id. probe: item present? → echo a version token, else non-zero.

# Python requirements: name is the first field minus version specifiers/extras;
# presence and version come from the installed distribution's metadata.
req_extract() { printf '%s' "$1" | sed -E 's/^[[:space:]]+//; s/[[:space:]].*//; s/[<>=!~;[].*//'; }
req_probe() {
  local v
  v="$("$CORPUS_YOGA_VENV/bin/python" -c "import importlib.metadata as m; print(m.version('$1'))" 2>/dev/null)" || return 1
  printf '%s %s' "$1" "$v"
}

# Render libraries: item is the dest path (first field); presence is the cached file,
# and the pinned version comes from the line's /npm/<pkg>@<ver>/ URL.

check_optional_modes() {
  sec "optional modes"
  if [[ "$(uname)" == "Darwin" ]] && command -v osascript &>/dev/null; then
    ok "browser capture" "possible"
    # Modern Safari keeps this setting where `defaults` cannot see it, and the reliable
    # probe (`do JavaScript "1+1"`) would drive Safari — off-limits for this read-only
    # reporter. Report the state only when the legacy key happens to be readable;
    # otherwise say honestly that we cannot tell from here. Capture itself fail-fasts
    # with a clear error if the setting is actually off (safari_assert_js_allowed).
    js_from_ae="$(defaults read -app Safari AllowJavaScriptFromAppleEvents 2>/dev/null || true)"
    case "$js_from_ae" in
      1) ok "Safari's Allow JavaScript from Apple Events" "enabled" ;;
      0) info "Safari's Allow JavaScript from Apple Events" "disabled" ;;
      *) ok "Safari's Allow JavaScript from Apple Events" "$(phrase "not verifiable read-only")" ;;
    esac
  else
    info "browser capture" "unavailable"
  fi
  if [[ -n "${ANTHROPIC_API_KEY:-}" ]]; then
    ok "indexing capture" "possible"
  else
    info "indexing capture" "$(phrase "unavailable - ANTHROPIC_API_KEY is not set")"
  fi
  local claude_cli
  if claude_cli="$(command -v claude)"; then
    ok "doc capture" "$(phrase "possible - {version} at {path}" version="$(claude --version 2>/dev/null | head -1)" path="$claude_cli")"
  else
    info "doc capture" "$(phrase "unavailable - no claude CLI on the path; the README's prerequisites name it")"
  fi
}

check_environment() {
  # The variables this repository reads carry its name (issues/703); one exported under an old
  # name is machine-local state no code reads any more, and is said so once here.
  local old
  for old in YOGA_NO_SEND YOGA_JOBS YOGA_GATE_TIMINGS; do
    [[ -n "${!old-}" ]] || continue
    info "environment / $old" "$(phrase 'exported, and no code reads it - {name} is the name' name="CORPUS_YOGA_${old#YOGA_}")"
  done
  if [[ -n "${VENV-}" && -z "${CORPUS_YOGA_VENV-}" ]]; then
    info "environment / VENV" "$(phrase "exported, and corpus-yoga no longer reads it - CORPUS_YOGA_VENV names the venv; the default stands")"
  fi
}

check_machine() {
  # The binding names this machine (rsc/machine/README.md): rooted, gitignored,
  # and so spelt whole like anything else.
  local binding="$REPO_ROOT/machine-name.txt"
  local rel="${binding#"$REPO_ROOT/"}"
  local registry="$REPO_ROOT/rsc/machine/machines.csv"
  sec "machine"
  check_environment
  # The pre-move location, built in pieces — for the same reason the rooted
  # binding is not. This path must exist on NO clean clone, so a
  # committed literal naming it would be a dangling reference, and would resolve
  # one way on a machine that migrated and another on one that had not. Reported
  # first: on an un-migrated machine it is the answer to every other line here.
  # Transitional — delete this check once no machine carries the residue.
  # Split above 'machines', not above 'self.txt': the DIRECTORY vanishes on
  # migration too, so a literal naming it resolves on an un-migrated machine and
  # dangles on a migrated one — machine-dependent by the same rule. A fragment
  # beginning '/' is never read as a repo path, so this names nothing that can go.
  local legacy="$REPO_ROOT/rsc"; legacy+="/machines/self.txt"
  if [[ -f "$legacy" ]]; then
    local lrel="${legacy#"$REPO_ROOT/"}"
    info "legacy binding / at" "$(phrase '{legacy} - the binding moved to {binding} (2026-07-17)' legacy="$lrel" binding="$rel")"
  fi
  local declared=""
  [[ -f "$registry" ]] && declared="$(tail -n +2 "$registry" | cut -d, -f1 | tr '\n' ' ')"
  if [[ ! -f "$binding" ]]; then
    info "binding" "$(phrase 'absent - {binding} holds a name rsc/machine/machines.csv declares' binding="$rel")"
    declared="${declared% }"
    ok declared "${declared:-none}"
    return
  fi
  local name; name="$(cat "$binding")"
  if grep -qxF "$name" < <(tail -n +2 "$registry" 2>/dev/null | cut -d, -f1); then
    ok "binding" "$name"
  else
    # the same declaredness gate machine.py gives every consumer: an undeclared
    # binding would mint a phantom machine in the shared transport store
    info "binding" "$(phrase "{name}, undeclared in rsc/machine/machines.csv" name="$name")"
  fi
}

check_git_identity() {
  # The one git config committing requires. Machine-local and remediable, so a
  # species — the report warns before git's own first-commit refusal would. Report
  # only, never a satisfy act: a global identity is not this repo's to choose (the
  # ext/mnt/site ruling — report where the value cannot be known), unlike the venv
  # two lines below, whose contents ARE the repo's declaration.
  sec "git"
  if ! command -v git &>/dev/null; then
    todo "git / installed" "$(phrase 'no - nothing here works without it')" "brew install git" "$(phrase 'installs it')"
    return
  fi
  ok "git / installed" "$(git --version | awk '{print $3}')"
  local n e
  n="$(git -C "$REPO_ROOT" config user.name 2>/dev/null || true)"
  e="$(git -C "$REPO_ROOT" config user.email 2>/dev/null || true)"
  if [[ -n "$n" && -n "$e" ]]; then
    # --show-scope (git 2.26+) names the scope AS the flag stem — the affordance
    # --show-origin nearly served (a file path is a coordinate; the flag is the get)
    local s1 s2 scope=""
    s1="$(git -C "$REPO_ROOT" config --show-scope user.name 2>/dev/null | awk '{print $1; exit}' || true)"
    s2="$(git -C "$REPO_ROOT" config --show-scope user.email 2>/dev/null | awk '{print $1; exit}' || true)"
    if [[ -n "$s1" && "$s1" == "$s2" ]]; then scope=" (--$s1)"
    elif [[ -n "$s1$s2" ]]; then scope=" (name: --$s1, email: --$s2)"; fi
    ok "identity / set" "$n <$e>$scope"
  else
    info "identity / set" "$(phrase 'no - the first commit refuses; git config user.name and user.email hold it')"
  fi
}

check_pipeline_inputs() {
  # What each pipeline holds, by pipeline, provider and kind, as the store's own reading
  # counts it (src/main/corpus.py held): one count of one store (issues/771).
  sec "pipeline inputs"
  if [[ -x "$CORPUS_YOGA_VENV/bin/python" ]]; then
    local pipeline provider kind count
    while IFS=$'\t' read -r pipeline provider kind count _ _; do     # the store's address and its noun are the explanation's
      [[ -n "$pipeline" ]] || continue
      ok "$pipeline / $provider / $kind" "$(phrase "{count} held" count="$count")"
    done < <("$REPO_ROOT/src/run_python_script.sh" "$REPO_ROOT/src/main/corpus.py" held 2>/dev/null)
  else
    info held "$(phrase "read by the venv's python - the rows follow the mint")"
  fi

  # Each provider's live store, the harness's own, and the mount the census and capture
  # read it through (issues/628, issues/636).
  sec "live stores"
  # Per declared provider (rsc/provider/providers.csv): the agent store this
  # machine holds, and the live harness mount the census and capture read (issues/628),
  # ext/mnt/<provider>/code/machine-transport/<machine> (issues/636, issues/853).
  local p_name p_live p_mount p_served p_rows
  # The registry is read by the venv's python (issues/478); before the mint, the rows follow it.
  if [[ -x "$CORPUS_YOGA_VENV/bin/python" ]]; then
    # provider, live store, the mount as provider.mount() derives it, and whether the agent
    # verb serves the provider - a harness adapter present (src/main/cli/agent/transport.py):
    # each the rule's one home, none restated here.
    p_rows="$("$REPO_ROOT/src/run_python_script.sh" -c 'import sys; import provider, transport; print("\n".join(r["provider"] + "\x1f" + r["live_store"] + "\x1f" + (str(provider.mount(r).relative_to(provider.REPO)) if provider.mount(r) else "") + "\x1f" + ("served" if transport.adapter(r["provider"]) else "") for r in provider.providers()))')" || return 1
  else
    info providers "$(phrase "rsc/provider/providers.csv is read by the venv's python - the per-provider rows follow the mint")"
    p_rows=''
  fi
  while IFS=$'\x1f' read -r p_name p_live p_mount p_served; do
    [[ -n "$p_name" && -n "$p_live" && -n "$p_mount" ]] || continue
    [[ -d "${p_live/#\~/$HOME}" ]] || continue
    # A capture names the act that does what it says: the provider's own extent of the
    # capture verb where an adapter serves it, and the missing adapter where none does.
    if [[ "$p_served" == served ]]; then
      ok "$p_name / $p_live" "present"
    else
      info "$p_name / $p_live" "$(phrase "present, and no harness adapter serves {provider}" provider="$p_name")"
    fi
    local target; target="$(readlink "$REPO_ROOT/$p_mount" 2>/dev/null || true)"
    if [[ ! -e "$REPO_ROOT/$p_mount" && -z "$target" ]]; then
      todo "$p_name / $p_mount" "absent" "$(spell agent mount)" "$(phrase 'mounts it')"
    elif [[ -n "$target" && "${target/#\~/$HOME}" != "${p_live/#\~/$HOME}" && "$(cd "$REPO_ROOT/$p_mount" 2>/dev/null && pwd -P)" != "$(cd "${p_live/#\~/$HOME}" 2>/dev/null && pwd -P)" ]]; then
      todo "$p_name / $p_mount" "$(phrase 'linked elsewhere - to {target}' target="$target")" "$(spell agent mount)" "$(phrase 'points it at {live}' live="$p_live")"
    else
      ok "$p_name / $p_mount" "linked"
    fi
  done <<< "$p_rows"

  sec "deploy"
  # The deploy mount differs from the live-session mount in the one way that matters:
  # its TARGET is unknowable here (the site repo's clone lives wherever the human put
  # it), so satisfy cannot create it and absence is not a todo — deploying is
  # optional per machine. Present it is verified and named; absent it is stated as the
  # optional affordance it is, with the hand-make convention the README declares.
  if [[ -L "$REPO_ROOT/ext/mnt/site" || -d "$REPO_ROOT/ext/mnt/site" ]]; then
    if [[ -d "$REPO_ROOT/ext/mnt/site/." ]]; then
      ok "ext/mnt/site" "linked"
    else
      todo "ext/mnt/site" "$(phrase 'dangling - to {target}' target="$(readlink "$REPO_ROOT/ext/mnt/site" 2>/dev/null)")" "rm ext/mnt/site" "$(phrase 'removes it; ln -s <site-repo-clone> ext/mnt/site makes one that stands')"
    fi
  else
    ok "ext/mnt/site" "absent"
  fi
}

# What the report says the room MUST run, and of it what is satisfy's own to run (issues/777,
# issues/1050). The report is run for its rows; its MUST acts - the rows' commands as typed and
# every noun's own - come back as data, and satisfy runs each corpus-yoga act among them, its
# verb's own declaration having said MUST; each brew install, through its send; each command of
# the machine's own its declaration names (satisfy.json's `x`); and the mint, which is satisfy
# itself. Any other command is listed, the reader's.
_must=""
_held() { report >/dev/null; _must="$(_say must)"; }

satisfy() {
  local command does where declared own mine="" a
  own="$(satisfy_line)"
  declared="$(jq -r '.x[]' "$REPO_ROOT/src/main/cli/status/satisfy.json")"
  _held
  echo "corpus-yoga status satisfy - $(phrase "what this machine still needs"):"
  if [[ -z "$_must" ]]; then
    effect "$(act status satisfy): DONE - $(phrase "nothing; every prerequisite is satisfied")"
    return 0
  fi
  while IFS=$'\t' read -r command does where; do
    [[ -n "$command" ]] || continue
    echo "  - $where: $command - $does"
    if [[ "$command" == "$own" || "$command" == "brew install "* || "${command#./}" == "corpus-yoga "* ]] || grep -qxF -- "$command" <<< "$declared"; then
      grep -qxF -- "$command" <<< "$mine" || mine+="$command"$'\n'
    fi
  done <<< "$_must"
  echo
  if [[ -z "$mine" ]]; then
    effect "$(act status satisfy): DONE - $(phrase "none of these is mine to run; each is the reader's")"
    return 0
  fi
  while IFS= read -r a; do
    [[ -n "$a" ]] || continue
    echo "$a:"
    if [[ "$a" == "$own" ]]; then
      # Installing IS the work here: refuse loudly rather than half-fix the machine (issues/29).
      send_cleared requirements || exit 1
      [[ -x "$CORPUS_YOGA_VENV/bin/python" ]] || python3 -m venv "$CORPUS_YOGA_VENV"
      send labour pip-upgrade || exit 1
      send labour requirements "$REPO_ROOT/src/requirements.txt" || exit 1
      echo "  venv: $(phrase "{version}, src/requirements.txt installed" version="$("$CORPUS_YOGA_VENV/bin/python" --version 2>&1)")"
    elif [[ "$a" == "brew install "* ]]; then
      # shellcheck disable=SC2086   # the formula and its flags, as the row names them
      send labour brew ${a#brew install } || exit 1
    elif [[ "$a" == *corpus-yoga* ]]; then
      # a declared invocation is `corpus-yoga <command> ...`, bare words: run this tree's
      # shellcheck disable=SC2086
      "$REPO_ROOT/corpus-yoga" ${a#*corpus-yoga }
    else
      # a declared command of the machine's own, run where the report reads the tree
      # shellcheck disable=SC2086
      (cd "$REPO_ROOT" && labour $a)
    fi
  done <<< "$mine"
  echo
  echo "$(phrase "what remains - re-derived, not assumed"):"
  _held
  if [[ -z "$_must" ]]; then echo "  $(phrase "nothing")"; else
    while IFS=$'\t' read -r command does where; do [[ -z "$command" ]] || echo "  - $where: $command - $does"; done <<< "$_must"
  fi
  effect "$(act status satisfy): DONE - $(phrase "ran the {n} named; what remains is above, each the reader's" n="$(grep -c . <<< "$mine")")"
}

report() {
  _rows=()
  check_machine
  check_tools
  check_venv
  check_dependencies \
    "python requirements" \
    "$REPO_ROOT/src/requirements.txt" \
    req_extract req_probe \
    "requirements installed" \
    "$(phrase "corpus-yoga status satisfy, or automatically on the next corpus-yoga pipeline run")"
  check_optional_modes
  check_git_identity
  check_pipeline_inputs
  # the short report shows these spots of the stage; --show-all shows every standing noun's whole status
  graft stage "/invalid" standing
  graft stage "/unlicensed" standing
  graft layout "/undeclared" standing
  graft library "/unexplained" standing
  graft browser "/uncaptured" standing

  # A report is information: it exits 0 unless it could not BE produced. Severity
  # lives in the rows; refusal lives at the acts (forge merge refuses on the gate
  # row at merge time; a pipeline fails loudly on a missing tool at run time) —
  # severity and consumability decouple by LOCATION, not by a role or a bit.
  # Ruled 2026-07-31 (issues/141): the old exit-1-on-✗ made a pipelines-only machine
  # scriptably blocked by a hook it will never trigger.
  _say report
}

main() {
  # The satisfy verb's argv is the declaration's to answer (issues/474); the command-level
  # flags (--show-all) stay parse_args's, which cli.py's command help already covers.
  # parse_argv renders under the venv's python (issues/478), so it answers only where the venv
  # stands; before the mint, parse_args below takes satisfy itself (issues/757)
  if [[ "${1-}" == satisfy && -x "$CORPUS_YOGA_VENV/bin/python" ]]; then parse_argv status satisfy "${@:2}"; fi
  parse_args "$@"
  if [[ "$SATISFY" == 1 ]]; then satisfy; else report; fi
}

main "$@"
