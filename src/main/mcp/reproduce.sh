#!/usr/bin/env bash
# Reproduce the mcp snapshot: is rsc/reference/mcp/<lineage>/schema.json what
# upstream's own generator makes of the schema.ts beside it?
#
# Upstream (modelcontextprotocol/modelcontextprotocol) writes schema.ts by hand and
# generates schema.json from it - scripts/generate-schemas.ts runs the npm package
# typescript-json-schema over the .ts and relabels its draft-07 output as 2020-12 -
# and keeps the two in step with the same script's --check mode, which regenerates
# from the .ts and compares with the committed .json. This script runs THAT check
# over OUR committed copies and relays its verdict. It restates nothing of the
# generator: no command line, no flags, no substitutions - those are upstream's,
# fetched at the pinned commit, so a change upstream makes to its generator reaches
# this script through the pin alone.
#
# Every input it reads is pinned, and each is fetched once, into cache/mcp/reproduce/ (issues/1298):
#   upstream/<commit>/     what the generator reads of upstream, at the commit provenance.csv pins
#   image/<version>        the digest of the node image of the version upstream's .nvmrc names
#   packages/<version>/<sha256>/   what npm ci of that node installs from the package-lock.json of that sha256
# A run that finds all three sends nothing, so its verdict is a function of the pin and of the
# committed schema.ts and schema.json. Each is made beside its address and moved there whole, so
# that a fetch cut short leaves nothing a later run would read. The packages are kept only where none
# the platform needs is missing, since npm ci exits 0 without one the lock file marks optional (issues/1442).
#
# Steps, in the order the code takes them:
#   1. the pin: the lineage and upstream commit from the schema.json row of
#      rsc/reference/mcp/provenance.csv, the repository from reference.json
#   2. each input above, fetched where the cache lacks it: a shallow, sparse git fetch;
#      a docker pull; npm ci in a container of the image
#   3. a working copy of upstream's files, the committed schema.ts over its own, so the
#      generation runs on the repo's bytes
#   4. docker run the image with no network, the packages mounted read-only:
#      `tsx scripts/generate-schemas.ts` - upstream's generation as upstream runs it,
#      which rewrites every lineage's schema.json in the copy
#   5. diff the committed schema.json against the regenerated one: the diff, if any,
#      then one verdict line
#
# Exit status: 0 when the bytes are identical, 1 when they are not or when which packages are
# missing could not be read, 75 when an input the cache lacks could not be fetched whole, or was
# refused, so that nothing was compared.
#
# Reading the output: the generator prints one line per lineage in upstream's
# schema/ directory (it generates them all); only the pinned lineage's file is
# compared. The comparison is byte-level (`diff`), stricter than upstream's own
# --check, which trims surrounding whitespace before comparing. A diff reads
# `<` for the committed file, `>` for what the generator made of the committed
# schema.ts.
#
# Usage:
#   corpus-yoga mcp reproduce            # the diff if any, then the verdict; exit 0 iff identical
#   src/main/mcp/reproduce.sh            # the same, run directly
#
# Effects (declared in src/main/cli/mcp/reproduce.json): the three fetches, each a send, and what
# they leave under cache/mcp/reproduce/; the working copy is removed on exit. CORPUS_YOGA_NO_SEND=1
# refuses a fetch (src/main/send.sh), and a run whose inputs are held needs none.
# Needs git, and docker with its daemon running.

set -euo pipefail

REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/tier.sh
source "$REPO_DIR/src/main/tier.sh"   # scratch_dir (issues/906)
# shellcheck source=src/main/report.sh
source "$REPO_DIR/src/main/report.sh"   # effect - what an act reports after its lines (issues/876)
# shellcheck source=src/main/enact.sh
source "$REPO_DIR/src/main/enact.sh"
# shellcheck source=src/main/send.sh
source "$REPO_DIR/src/main/send.sh"

PROJECT="$REPO_DIR/rsc/reference/mcp"
PYTHON="$REPO_DIR/src/run_python_script.sh"

# The pin: the newest lineage's schema.json row of provenance.csv names the lineage and
# the upstream commit; reference.json names the upstream repository.
read -r LINEAGE PIN < <("$PYTHON" -c '
import csv, sys
rows = [r for r in csv.DictReader(open(sys.argv[1], newline="")) if r["file"] == "schema.json"]
row = max(rows, key=lambda r: r["lineage"])
print(row["lineage"], row["pin"])
' "$PROJECT/provenance.csv")
UPSTREAM="$("$PYTHON" -c 'import json, sys; print(json.load(open(sys.argv[1]))["upstream"])' "$PROJECT/reference.json")"

echo "reproduce: $UPSTREAM @ $PIN, lineage $LINEAGE"

HELD="$CACHE_ROOT/mcp/reproduce"
WORK="$(scratch_dir mcp-reproduce)"
trap 'rm -rf "$WORK"' EXIT
# A git hook exports GIT_DIR, GIT_INDEX_FILE and their kin, which would aim every git
# command below at the repository being committed rather than at the clone in $WORK.
unset "${!GIT_@}"

# not_run <what>: the act's effect where an input is neither held nor fetched - no comparison was made.
# Called on the fetch's own status, which tells a refused fetch from a failed one.
not_run() {
  local status=$? why="could not be fetched"
  if [[ -n "${LACKING:-}" ]]; then
    effect "$(act mcp reproduce): NOT DONE - not run: $LACKING was not installed; the next run fetches again"
    exit 75
  fi
  [[ $status -ne 75 ]] || why="its fetch was refused"
  effect "$(act mcp reproduce): NOT DONE - did not run; $1 is not held under cache/mcp/reproduce and $why"
  exit 75
}

# keep <made> <address>: what a fetch made, renamed whole to its address in the cache. Where another
# run placed the same input first, that one stands: mv would put this one inside it.
keep() {
  mkdir -p "${2%/*}"
  "$PYTHON" -c '
import os, sys
try:
    os.rename(sys.argv[1], sys.argv[2])
except OSError:
    if not os.path.exists(sys.argv[2]):
        raise
' "$1" "$2"
}

# Upstream at the pinned commit: only what the check reads.
fetch_upstream() {
  local clone="$WORK/upstream"
  mkdir "$clone"
  git -C "$clone" init -q
  git -C "$clone" remote add origin "$UPSTREAM"
  git -C "$clone" sparse-checkout set --no-cone \
    '/package.json' '/package-lock.json' '/.nvmrc' '/tsconfig.json' '/scripts/generate-schemas.ts' '/schema/'
  (cd "$clone" && send enact upstream "$PIN") || return
  git -C "$clone" checkout -q FETCH_HEAD || return
  rm -rf "$clone/.git"
  keep "$clone" "$1"
}

# The image's digest, which names one image for ever where the version's tag may move.
fetch_image() {
  send labour image "node:$NODE" || return
  docker image inspect --format '{{index .RepoDigests 0}}' "node:$NODE" > "$WORK/image" || return
  keep "$WORK/image" "$1"
}

# lacking <packages>: each package the image's platform needs that is not there, on one line.
lacking() {
  local platform
  platform="$(docker image inspect --format '{{.Os}} {{.Architecture}}' "$IMAGE")" || return
  # shellcheck disable=SC2086   # the image's system and architecture, two words
  "$PYTHON" "$REPO_DIR/src/main/mcp/missing_package.py" "$1" $platform | paste -sd' ' -
}

# unread: the act's effect where lacking failed, whose empty answer would read as none missing.
unread() {
  effect "$(act mcp reproduce): NOT DONE - nothing was compared: which packages are missing could not be read"
  exit 1
}

fetch_packages() {
  mkdir "$WORK/packages"
  cp "$READ/package.json" "$READ/package-lock.json" "$WORK/packages/"
  send labour packages -v "$WORK/packages:/work" -w /work "$IMAGE" \
    npm ci --ignore-scripts --no-audit --no-fund --loglevel=error --fetch-retries=1 --fetch-timeout=30000 || return
  LACKING="$(lacking "$WORK/packages")" || unread
  [[ -z "$LACKING" ]] || return 1
  keep "$WORK/packages" "$1"
}

READ="$HELD/upstream/$PIN"
[[ -d "$READ" ]] || fetch_upstream "$READ" || not_run "upstream at $PIN"
NODE="$(tr -d 'v[:space:]' < "$READ/.nvmrc")"
[[ -f "$HELD/image/$NODE" ]] || fetch_image "$HELD/image/$NODE" || not_run "the node:$NODE image"
IMAGE="$(cat "$HELD/image/$NODE")"
docker image inspect "$IMAGE" > /dev/null 2>&1 || send labour image "$IMAGE" || not_run "$IMAGE"
PACKAGES="$HELD/packages/$NODE/$(shasum -a 256 "$READ/package-lock.json" | cut -d' ' -f1)"
LACKING=""
if [[ -d "$PACKAGES" ]]; then
  held_lacks="$(lacking "$PACKAGES")" || unread
  # A set an earlier run kept without a package this platform needs is no use to any run.
  [[ -z "$held_lacks" ]] || mv "$PACKAGES" "$WORK/incomplete"
fi
[[ -d "$PACKAGES" ]] || fetch_packages "$PACKAGES" || not_run "what upstream's package-lock.json locks"

# The committed schema.ts stands in for upstream's, so the generation is over our bytes.
cp -R "$READ" "$WORK/run"
mkdir "$WORK/run/node_modules"
cp "$PROJECT/$LINEAGE/schema.ts" "$WORK/run/schema/$LINEAGE/schema.ts"

echo "reproduce: docker run $IMAGE, no network - tsx scripts/generate-schemas.ts"
labour docker run --rm --pull never --network none -v "$WORK/run:/work" -v "$PACKAGES/node_modules:/work/node_modules:ro" -w /work "$IMAGE" \
  node_modules/.bin/tsx scripts/generate-schemas.ts

COMMITTED="$PROJECT/$LINEAGE/schema.json"
GENERATED="$WORK/run/schema/$LINEAGE/schema.json"
STATUS=0
diff "$COMMITTED" "$GENERATED" || STATUS=1
if [[ $STATUS -eq 0 ]]; then
  effect "$(act mcp reproduce): DONE - rsc/reference/mcp/$LINEAGE/schema.json is byte-identical to what upstream's generator makes of schema.ts"
else
  effect "$(act mcp reproduce): NOT DONE - not reproduced; the diff above is committed (<) against generated (>)"
fi
exit $STATUS
