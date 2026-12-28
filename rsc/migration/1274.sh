#!/usr/bin/env bash
# rsc/migration/1274.sh - a preview claude.ai made of a file the person attached stands under a name
# that says it is one (issues/1274): each an earlier corpus-yoga browser capture wrote under the original's
# name, told by its size against the record's, takes that name with .preview and its own format.
set -euo pipefail
# shellcheck source=rsc/migration/step.sh
source "${BASH_SOURCE[0]%/*}/step.sh"

[[ -d data/input/claude/chat/uploaded-file ]] || exit 0   # a room that holds no upload
previews="$("$REPO_DIR/src/run_python_script.sh" -c 'import library, tier
for held, named in library.misnamed_previews():
    print(held.relative_to(tier.REPO), named.relative_to(tier.REPO), sep="\t")')"
while IFS=$'\t' read -r from to; do
  [[ -z "$from" ]] || move "$from" "$to"
done <<< "$previews"
