# shellcheck shell=bash
# rsc/migration/step.sh - the steps a migration script is made of, sourced by each
# rsc/migration/<issue>.sh. A step is guarded so that a second
# run does nothing; bare, the script states each step it would take, and --apply takes
# them. A from and a to both present halt with the pair named: nothing here chooses.

REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
MIGRATION="$(cd "$(dirname "${BASH_SOURCE[1]}")" && pwd)/$(basename "${BASH_SOURCE[1]}")"
MIGRATION="${MIGRATION#"$REPO_DIR"/}"   # the running migration, as its messages name it
cd "$REPO_DIR" || exit 1

APPLY=0
MOVED=()     # bare: what the moves stated above would have taken away
ARRIVED=()   # bare: where the moves stated above would have put something
case "${1-}" in
  --apply) APPLY=1 ;;
  '') ;;
  *) echo "usage: $MIGRATION [--apply]" >&2; exit 2 ;;
esac

# uncached <path>...: a step's paths, refused where any segment is a cache - the verb that writes
# a cache rebuilds it, and what a former layout left there is corpus-yoga cache clean's residue.
uncached() {
  local path
  for path in "$@"; do
    [[ "/$path/" != */cache/* ]] \
      || { echo "FAIL: $path stands under a cache - corpus-yoga cache clean removes what a former layout left there, and no migration moves it" >&2; exit 1; }
  done
}

# stands <path>: whether something stands at the path once the steps stated above are taken -
# bare, what they would have moved away or put there counted as done.
stands() {
  local path="$1" entry
  for entry in ${ARRIVED[@]+"${ARRIVED[@]}"}; do [[ "$path" == "$entry" ]] && return 0; done
  for entry in ${MOVED[@]+"${MOVED[@]}"}; do [[ "$path" == "$entry" ]] && return 1; done
  [[ -e "$path" || -L "$path" ]]
}

# move <from> <to>: a file or directory at a former address to its current one.
move() {
  local from="$1" to="$2"
  uncached "$from" "$to"
  stands "$from" || return 0
  if stands "$to"; then
    echo "FAIL: $from and $to both exist - resolve by hand, then run $MIGRATION again" >&2
    exit 1
  fi
  echo "mv $from $to"
  if (( APPLY )); then mkdir -p "$(dirname "$to")" && mv "$from" "$to"; else MOVED+=("$from"); ARRIVED+=("$to"); fi
}

# strip <file> <prefix>: the lines of a file that begin with the prefix, removed; every
# other line kept as it stands.
strip() {
  local file="$1" prefix="$2" n
  uncached "$file"
  [[ -f "$file" ]] || return 0
  n="$(awk -v p="$prefix" 'index($0, p) == 1 { n++ } END { print n + 0 }' "$file")"
  (( n > 0 )) || return 0
  echo "strip $n line(s) beginning $prefix from $file"
  if (( APPLY )); then awk -v p="$prefix" 'index($0, p) != 1' "$file" > "$file.stripped" && mv "$file.stripped" "$file"; fi
}

# redact <file>: a kept JSON answer's credentials - each field named for a token, each URL's query -
# removed by the one reader the fetch writes through, src/main/cli/browser/claude/credential.py;
# everything else kept as it stands.
redact() {
  local file="$1" n
  uncached "$file"
  [[ -f "$file" ]] || return 0
  n="$("$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/browser/claude/credential.py" "$file")"
  (( n > 0 )) || return 0
  echo "redact $n credential(s) from $file"
  if (( APPLY )); then "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/browser/claude/credential.py" "$file" --apply > /dev/null; fi
}

# discard <entry>: a file or directory of rebuildable derivations at a retired address,
# removed with what it holds, its read-only directories made writable first; only a __pycache__
# under src (issues/1052), stage/dev, which every dev gate run made afresh (issues/1171), or the
# working files of a finished rehearsal, stage/scratch/tmp and stage/scratch/extent.json (issues/1163).
discard() {
  local entry="$1"
  uncached "$entry"
  [[ "$entry" == src/__pycache__ || "$entry" == src/*/__pycache__ || "$entry" == stage/dev \
     || "$entry" == stage/scratch/tmp || "$entry" == stage/scratch/extent.json ]] \
    || { echo "FAIL: discard $entry - only a __pycache__ under src, stage/dev or a finished rehearsal's working files is discarded" >&2; exit 1; }
  [[ -e "$entry" && ! -L "$entry" ]] || return 0
  echo "rm -r $entry"
  if (( APPLY )); then chmod -R u+w "$entry" && rm -r "$entry"; else MOVED+=("$entry"); fi
}

# sever <link>: a symbolic link a retired layout made, removed; what it points at stands.
sever() {
  local link="$1"
  uncached "$link"
  [[ -L "$link" ]] || return 0
  echo "rm $link"
  if (( APPLY )); then rm "$link"; else MOVED+=("$link"); fi
}

# dispose <entry>: an agent's memory directory the store or the stage holds,
# <root>/claude/code/machine-transport/<room>/<project>/memory, removed whole, its files
# counted and sized on the line before it goes (issues/1090); or a record of the indexing
# judgement, its lines and bytes counted (issues/1189) - the disposal record, which the
# migration's log keeps.
dispose() {
  local dir="$1" files bytes
  uncached "$dir"
  if [[ "$dir" =~ ^data/output/indexing/(accepted|rejected)-semantic-concepts\.txt$ ]]; then
    # the indexing judgement's records, retired with it (issues/1189): a file, counted by its lines
    [[ -f "$dir" && ! -L "$dir" ]] || return 0
    echo "rm $dir - $(wc -l < "$dir" | tr -d ' ') line(s), $(wc -c < "$dir" | tr -d ' ') bytes"
    if (( APPLY )); then rm "$dir"; else MOVED+=("$dir"); fi
    return 0
  fi
  [[ "$dir" =~ ^(data/input|tmp/stage/input)/claude/code/machine-transport/[^/]+/[^/]+/memory$ ]] \
    || { echo "FAIL: dispose $dir - only an agent's memory directory under data/input or tmp/stage/input, or the indexing judgement's records, is disposed of" >&2; exit 1; }
  [[ -d "$dir" && ! -L "$dir" ]] || return 0
  files="$(find "$dir" -type f ! -name .DS_Store | wc -l | tr -d ' ')"
  bytes="$(find "$dir" -type f ! -name .DS_Store -exec cat {} + | wc -c | tr -d ' ')"
  echo "rm -r $dir - $files file(s), $bytes bytes"
  if (( APPLY )); then rm -r "$dir"; else MOVED+=("$dir"); fi
}

# fold <from> <to>: every file and link under a directory at a former address, moved to the same
# place under its current one, which may already stand - the new code writes there before the room
# migrates. A file standing at both halts with the pair named, before anything moves; the emptied
# directories at the former address are removed.
fold() {
  local from="$1" to="$2" file rel gone n=0
  uncached "$from" "$to"
  [[ -d "$from" && ! -L "$from" ]] || return 0
  while IFS= read -r -d '' file; do
    for gone in ${MOVED[@]+"${MOVED[@]}"}; do [[ "$file" == "$gone"/* ]] && continue 2; done
    rel="${file#"$from"/}"
    if [[ -e "$to/$rel" || -L "$to/$rel" ]]; then
      echo "FAIL: $file and $to/$rel both exist - resolve by hand, then run $MIGRATION again" >&2
      exit 1
    fi
    n=$((n + 1))
  done < <(find "$from" \( -type f -o -type l \) -print0)
  echo "fold $from into $to - $n file(s)"
  if (( APPLY )); then
    while IFS= read -r -d '' file; do
      rel="${file#"$from"/}"
      mkdir -p "$(dirname "$to/$rel")" && mv "$file" "$to/$rel"
    done < <(find "$from" \( -type f -o -type l \) -print0)
    find "$from" -depth -type d -empty -delete
  else
    MOVED+=("$from"); ARRIVED+=("$to")
  fi
}

# deposit <from> <to> <folder>: each deposit a directory at a former address holds, moved into the
# store - a file named by a snapshot's time, <stamp>.json or <stamp>.md, and no other file there.
# <folder> is '' where the directory holds the deposits itself, and uuid where each of its folders
# holds one conversation's, whose index.md names the uuid the store keeps them under. A deposit the
# store holds with the same bytes is removed where the directory holds the deposits itself; in a
# conversation's folder it is what corpus-yoga summaries render writes there, and no step. One whose
# nearest earlier deposit, there or beside it, has the same bytes is removed: the deposit rule never
# stores that one (src/main/export/accumulate.py). One the store holds with other bytes halts,
# as does a folder of deposits whose index names no uuid, before anything moves.
deposit() {
  local from="$1" to="$2" folder="$3" file place uuid near earlier n=0 again=0
  local -a files=() places=()
  uncached "$from" "$to"
  [[ -d "$from" && ! -L "$from" ]] || return 0
  while IFS= read -r file; do
    [[ "${file##*/}" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{6}Z\.(json|md)$ ]] || continue
    place="$to"
    if [[ "$folder" == uuid ]]; then
      uuid=''
      [[ ! -f "${file%/*}/index.md" ]] || uuid="$(sed -n 's/^uuid: \([0-9a-f-]\{36\}\)$/\1/p' "${file%/*}/index.md" | head -1)"
      [[ -n "$uuid" ]] || { echo "FAIL: $file is a deposit whose folder's index.md names no conversation - resolve by hand, then run $MIGRATION again" >&2; exit 1; }
      place="$to/$uuid"
    fi
    if [[ -e "$place/${file##*/}" ]] && ! cmp -s "$file" "$place/${file##*/}"; then
      echo "FAIL: $file and $place/${file##*/} both exist and differ - resolve by hand, then run $MIGRATION again" >&2
      exit 1
    fi
    [[ "$folder" == uuid && -e "$place/${file##*/}" ]] && continue
    earlier=''
    for near in "$place"/*."${file##*.}" "${file%/*}"/*."${file##*.}"; do
      [[ "${near##*/}" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{6}Z\.(json|md)$ ]] || continue
      if [[ "${near##*/}" < "${file##*/}" && "${near##*/}" > "${earlier##*/}" ]]; then earlier="$near"; fi
    done
    if [[ -n "$earlier" ]] && cmp -s "$file" "$earlier"; then place=''; again=$((again + 1)); fi
    files+=("$file"); places+=("$place"); n=$((n + 1))
  done < <(find "$from" -type f | LC_ALL=C sort)
  (( n > 0 )) || return 0
  echo "deposit $from into $to - $n file(s)$( (( again == 0 )) || echo ", $again of them the same as the deposit before and removed")"
  (( APPLY )) || { MOVED+=("${files[@]}"); return 0; }
  for ((n = 0; n < ${#files[@]}; n++)); do
    if [[ -z "${places[n]}" ]]; then rm "${files[n]}"; continue; fi
    mkdir -p "${places[n]}"
    if [[ -e "${places[n]}/${files[n]##*/}" ]]; then rm "${files[n]}"; else mv "${files[n]}" "${places[n]}/"; fi
  done
}

# retire <directory>: a directory nothing writes any more, removed once empty - bare,
# once the moves stated above it would have emptied it; a directory still holding
# files is named and left. Finder's .DS_Store is no file of it: Finder writes one into
# any directory it shows, and rebuilds it.
retire() {
  local dir="$1" entry moved
  uncached "$dir"
  [[ -d "$dir" && ! -L "$dir" ]] || return 0
  for entry in "$dir"/* "$dir"/.[!.]*; do
    [[ -e "$entry" || -L "$entry" ]] || continue
    [[ "${entry##*/}" == .DS_Store ]] && continue
    for moved in ${MOVED[@]+"${MOVED[@]}"}; do [[ "$entry" == "$moved" ]] && continue 2; done
    echo "FAIL: $dir still holds $entry - move or remove it by hand, then run $MIGRATION again" >&2
    exit 1
  done
  echo "rmdir $dir"
  if (( APPLY )); then rm -f "$dir/.DS_Store" && rmdir "$dir"; else MOVED+=("$dir"); fi
}
