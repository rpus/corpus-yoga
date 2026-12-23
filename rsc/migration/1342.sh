#!/usr/bin/env bash
# rsc/migration/1342.sh - corpus-yoga indexing capture keeps only its latest capture, as the one in
# use (issues/1342): the deposits every earlier capture left retire with the verb that chose among
# them, their folders' files counted and sized on the line before they go.
set -euo pipefail
# shellcheck source=rsc/migration/step.sh
source "${BASH_SOURCE[0]%/*}/step.sh"

dispose data/output/indexing/capture
