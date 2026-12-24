#!/usr/bin/env bash
# rsc/migration/1350.sh - every deposit stands under data/input, so that data/output holds only what
# its verbs remake (issues/1350): each memory state and each summary reading an earlier collate
# deposited under data/output stands in its store, a reading under its conversation's uuid.
set -euo pipefail
# shellcheck source=rsc/migration/step.sh
source "${BASH_SOURCE[0]%/*}/step.sh"

deposit data/output/memories data/input/claude/chat/memory-state ''
deposit data/output/markdown/claude/chat/summaries data/input/claude/chat/summary-reading uuid
retire data/output/memories
