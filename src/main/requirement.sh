# shellcheck shell=bash
# requirement.sh — what the venv holds of src/requirements.txt, read from each installed
# distribution's metadata (issues/1293). Sourced, never run: corpus-yoga status reports it, and
# corpus-yoga pipeline run and collate require it.
#
#   requirement_name <line>        # the distribution a manifest line names, versions and extras dropped
#   requirement_version <name>     # "<name> <version>" where the venv holds it, else non-zero
#   requirements_missing <file>    # each distribution the file names that the venv lacks, space-separated
requirement_name() { printf '%s' "$1" | sed -E 's/^[[:space:]]+//; s/[[:space:]].*//; s/[<>=!~;[].*//'; }

requirement_version() {
  local version
  version="$("$CORPUS_YOGA_VENV/bin/python" -c "import importlib.metadata as m; print(m.version('$1'))" 2>/dev/null)" || return 1
  printf '%s %s' "$1" "$version"
}

requirements_missing() {
  local line name missing=""
  while IFS= read -r line; do
    line="${line%%#*}"
    [[ "$line" =~ ^[[:space:]]*$ ]] && continue
    name="$(requirement_name "$line")"
    requirement_version "$name" >/dev/null || missing+="${missing:+ }$name"
  done < "$1"
  printf '%s' "$missing"
}
