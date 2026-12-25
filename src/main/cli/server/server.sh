#!/usr/bin/env bash
# Local HTTP server for browsing and searching markdown files, with LaTeX rendering.
#
# Usage:
#   src/main/cli/server/server.sh                 # status: daemon + render-asset presence + the book index
#   src/main/cli/server/server.sh build           # write data/output/markdown/index.md from the index
#   src/main/cli/server/server.sh start [--markdown <dir>] [--port <n>] [--daemon]
#   src/main/cli/server/server.sh stop
#   src/main/cli/server/server.sh ensure-assets   # fetch the render libs into ext/lib/, then exit
#
# Defaults: --markdown data/output/markdown (the corpus the server exists to serve), --port 8182.

set -euo pipefail

REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/tier.sh
source "$REPO_DIR/src/main/tier.sh"
# shellcheck source=src/main/cli/parse_argv.sh
source "$REPO_DIR/src/main/cli/parse_argv.sh"
# shellcheck source=src/main/report.sh
source "$REPO_DIR/src/main/report.sh"   # effect - what an act reports after its lines (issues/876)
# The record of the act is the launcher's tee (issues/708), logs/server/start/<stamp>.log. The
# daemon outlives the act and writes beside it: one immutable artifact per start (issues/370),
# stamped, colon-free, named <stamp>.daemon by the launcher's stamp, never as the record.
LOG_FILE="$LOGS_DIR/server/start/$(stamp_of server start).daemon"
PY=("$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/server/serve_markdown.py")

# print only the leading usage block (comment lines until the first non-comment line),
# not every '# ' comment in the file
help() { awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0"; }

start() {
  local daemon=0 markdown="$DATA_DIR/output/markdown" port=8182 pyargs=()
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --daemon) daemon=1; shift ;;
      --markdown) markdown="$2"; shift 2 ;;
      --port) port="$2"; shift 2 ;;
      *) pyargs+=("$1"); shift ;;
    esac
  done
  pyargs+=(--markdown "$markdown" --port "$port")
  mkdir -p "$(dirname "$LOG_FILE")"
  export PYTHONUNBUFFERED=1
  if [[ "$daemon" -eq 1 ]]; then
    # the daemon's own words go to its log, at no depth but the log's own, and never to the act's
    # effect, which is said here
    nohup env -u CORPUS_YOGA_EFFECT -u CORPUS_YOGA_NARRATION_DEPTH "${PY[@]}" "${pyargs[@]}" > "$LOG_FILE" 2>&1 &
    local daemon_pid=$! said
    # it serves once it has said where: until then it may be fetching a render lib, or have ended
    until grep '^Browse: ' "$LOG_FILE"; do
      if ! kill -0 "$daemon_pid" 2>/dev/null; then
        grep '^Browse: ' "$LOG_FILE" && break
        said="$(tail -1 "$LOG_FILE")"
        [[ "$said" == "$(act server start): NOT DONE - "* ]] || said="$(act server start): NOT DONE - $(phrase "the daemon ended as it began; {log} holds what it said" log="${LOG_FILE#"$REPO_DIR/"}")"
        effect "$said"
        exit 1
      fi
      sleep 0.1
    done
    effect "$(act server start): DONE - $(phrase "serves {markdown} at http://localhost:{port} in the background; the daemon writes {log}" markdown="${markdown#"$REPO_DIR/"}" port="$port" log="${LOG_FILE#"$REPO_DIR/"}")"
  else
    "${PY[@]}" "${pyargs[@]}"
  fi
}

stop() {
  if pkill -f '/serve_markdown[.]py .*--port ' 2>/dev/null; then
    effect "$(act server stop): DONE - $(phrase "stopped the serve_markdown daemon")"
  else
    effect "$(act server stop): DONE - $(phrase "no serve_markdown daemon was running")"
  fi
}

case "${1:-}" in
  "")             exec "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/server/status.py" ;;   # bare noun → status; there is no `status` verb (this IS it)
  -h|--help|help) help ;;
  start)          shift; parse_argv server start "$@"; start "$@" ;;
  stop)           shift; parse_argv server stop "$@"; stop ;;
  ensure-assets)  shift; parse_argv server ensure-assets "$@"; "${PY[@]}" --ensure-assets ;;
  build)          shift; parse_argv server build "$@"; exec "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/server/book_index.py" ;;
  *) echo "server: unknown verb '${1}' — expected build, start, stop, ensure-assets (bare: status)" >&2; help; exit 1 ;;
esac
