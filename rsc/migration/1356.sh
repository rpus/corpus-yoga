#!/usr/bin/env bash
# rsc/migration/1356.sh - the capture in use is the latest paid capture held under data/input/indexing
# (issues/1356): each capture an earlier corpus-yoga indexing capture deposited under data/output
# stands in the store under its stamp, where the promote now puts every capture.
set -euo pipefail
# shellcheck source=rsc/migration/step.sh
source "${BASH_SOURCE[0]%/*}/step.sh"

fold data/output/indexing/capture data/input/indexing/API-capture
