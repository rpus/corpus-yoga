#!/usr/bin/env bash
# rsc/migration/1273.sh - where a file stands in a conversation's library directory says how it
# came to be held (issues/1273): the answer claude.ai gave each revision a capture was refused,
# recorded at <stem>-v<n><ext>.error.txt beside the revision's name, stands at
# uncapturable/<stem>-v<n><ext>.txt.
set -euo pipefail
# shellcheck source=rsc/migration/step.sh
source "${BASH_SOURCE[0]%/*}/step.sh"

LIBRARY=data/output/artifacts/claude/chat/downloaded
[[ -d $LIBRARY ]] || exit 0
while IFS= read -r record; do
  move "$record" "${record%/*}/uncapturable/$(basename "$record" .error.txt).txt"
done < <(find "$LIBRARY" -mindepth 2 -maxdepth 2 -type f -name '*.error.txt' | sort)
