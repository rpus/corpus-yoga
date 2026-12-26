#!/usr/bin/env bash
# Convert one captured Antigravity session to session.json, the gemini session family's
# datum: the untruncated transcript_full.jsonl where the capture holds it, else
# transcript.jsonl, one step per line become one array.
#
# Usage:
#   src/main/agent/gemini/session_to_json.sh <session-dir> <output.json>
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/report.sh
source "$REPO_DIR/src/main/report.sh"   # halt - why this stopped, for the act that runs it

if [[ $# -ne 2 ]]; then
  halt "$0 takes <session-dir> <output.json>"
fi
echo "${SCRIPT_DIR#"$REPO_DIR/"}/$(basename "$0")"
"$REPO_DIR/src/run_python_script.sh" "$SCRIPT_DIR/transcript_to_json.py" "$1" "$2"
