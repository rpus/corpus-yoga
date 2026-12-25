#!/usr/bin/env bash
# rsc/migration/1279.sh - the artifact listing corpus-yoga browser fetch keeps holds no credential
# (issues/1279): one kept before the fetch removed them loses each field named for a token and each
# URL's query, where a thumbnail's __frame_t travels.
set -euo pipefail
# shellcheck source=rsc/migration/step.sh
source "${BASH_SOURCE[0]%/*}/step.sh"

redact fetch/claude/artifact/listing.json
