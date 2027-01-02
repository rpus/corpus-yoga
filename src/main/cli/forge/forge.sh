#!/usr/bin/env bash
# forge.sh (corpus-yoga forge) - the forge's merge settings, and the operations that obey them.
#
# Usage:
#   corpus-yoga forge                 # declared vs live
#   corpus-yoga forge push            # make the forge agree with src/main/cli/forge/forge.csv; what it would set is the bare status's
#   corpus-yoga forge raise pr <issue>... --head <branch> --body <file>   # the PR, its title and aim lines generated from the issues (issues/884)
#   corpus-yoga forge raise issue --title <should> --body <file> [--blocked-by N]... [--blocks N]... [--supersedes N]   # the issue, its relations wired (issues/887)
#   corpus-yoga forge amend <number> --body <file>     # an issue's or a PR's standing body written again, what the forge wrote of it kept (issues/1466)
#   corpus-yoga forge comment <number> --body <file>   # a comment on its thread, the Signature stamped (issues/1466)
#   corpus-yoga forge merge <pr>      # the reviewer's one act (issues/483): refuse, relocate if the base moved, stand at the head and run the data gate, flip the body, squash, converge
#   corpus-yoga forge rebase <pr>     # the merge's relocation alone, on the reader's word (issues/1147): refuse, relocate if the base moved, resync a checkout that holds the branch
#   corpus-yoga forge clean           # remove what the status names: deletable branches, stale tracking refs
#   corpus-yoga forge capture            # deposit the forge's ledger under stage/data/input/github/forge/gh-CLI/<stamp>/ - nothing, if unchanged
#   corpus-yoga forge promote   # what capture staged, into data/input/github/forge/gh-CLI/

set -euo pipefail

REPO_DIR="${CORPUS_YOGA_ROOT:?the repository root, which corpus-yoga hands every run it starts}"
# shellcheck source=src/main/tier.sh
source "$REPO_DIR/src/main/tier.sh"
DECLARED="$REPO_DIR/src/main/cli/forge/forge.csv"
# shellcheck source=src/main/send.sh
source "$REPO_DIR/src/main/send.sh"
# shellcheck source=src/main/enact.sh
source "$REPO_DIR/src/main/enact.sh"
# shellcheck source=src/main/worktree.sh
source "$REPO_DIR/src/main/worktree.sh"
# shellcheck source=src/main/cli/parse_argv.sh
source "$REPO_DIR/src/main/cli/parse_argv.sh"
# shellcheck source=src/main/provider.sh
source "$REPO_DIR/src/main/provider.sh"   # provider_unsigned - why this room may post and commit nothing (issues/1361)
# shellcheck source=src/main/report.sh
source "$REPO_DIR/src/main/report.sh"   # effect - what an act reports after its lines (issues/876)

# rows: STATUS \t key \t detail \t remedy - parsed by status() and `corpus-yoga status`
reconcile() {
  [[ -f "$DECLARED" ]] || { echo -e "UNVERIFIED\tdeclared\t$(phrase "no src/main/cli/forge/forge.csv")\t"; return; }
  command -v gh &>/dev/null || { echo -e "UNVERIFIED\tgh\t$(phrase "not installed")\tbrew install gh\t$(phrase "installs it")"; return; }
  local live status=0
  live="$(cd "$REPO_DIR" && send quote repo)" || status=$?
  if [[ "$status" -eq "$SEND_REFUSED" ]]; then
    echo -e "UNVERIFIED\tlive\t$(phrase "CORPUS_YOGA_NO_SEND=1 refuses the send gh api")\t"
    return
  elif [[ "$status" -ne 0 ]]; then
    echo -e "UNVERIFIED\tlive\t$(phrase "unreachable, offline, no GitHub remote, or gh not logged in")\t"
    return
  fi
  # the default branch's protection (issues/623): the branch says whether it is protected, and
  # only a protected one has a protection to read - the forge answers 404 for the other
  local branch held protection=""
  branch="$(jq -r '.default_branch // empty' <<< "$live")"
  if [[ -n "$branch" ]] && held="$(cd "$REPO_DIR" && send quote branch "repos/{owner}/{repo}/branches/$branch")"; then
    if [[ "$(jq -r '.protected' <<< "$held")" == true ]]; then
      protection="$(cd "$REPO_DIR" && send quote branch "repos/{owner}/{repo}/branches/$branch/protection")" || protection=""
    else
      protection='{}'
    fi
  fi
  printf '%s' "$live" | "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/forge/reconcile.py" "$DECLARED" "$protection" 2>/dev/null \
    || echo -e "UNVERIFIED\tdeclared\t$(phrase "unreadable, malformed, or no venv")\t"
  # This checkout's origin against the repository the forge answers for it (issues/579). After a
  # rename the forge redirects, so its full_name is the current name while origin may still
  # spell the old one: every push is redirected and works, and a reader opened from the old
  # name misses this checkout's PRs. MOVED, not DRIFT: a redirected origin refuses nothing.
  local origin_url canonical named remedy_url
  origin_url="$(git -C "$REPO_DIR" remote get-url origin 2>/dev/null || true)"
  canonical="$(jq -r '.full_name // empty' <<< "$live")"
  named="$(sed -E 's#^(https?://[^/]+/|git@[^:]+:|ssh://git@[^/]+/)##; s#\.git$##; s#/$##' <<< "$origin_url")"
  if [[ -z "$origin_url" || -z "$canonical" ]]; then
    echo -e "UNVERIFIED\torigin\t$(phrase "no origin URL, or the forge's answer carries no full_name")\t"
  elif [[ "$named" == "$canonical" ]]; then
    echo -e "OK\torigin\t$(phrase "{url} names {name}, the repository the forge answers for it" url="$origin_url" name="$canonical")\t"
  else
    case "$origin_url" in
      git@*|ssh://*) remedy_url="$(jq -r .ssh_url <<< "$live")" ;;
      *)             remedy_url="$(jq -r .clone_url <<< "$live")" ;;
    esac
    echo -e "MOVED\torigin\t$(phrase "{url} names {named}, but the forge answers for {canonical} - renamed; pushes are redirected, and a reader opened from the old name misses this checkout's PRs" url="$origin_url" named="$named" canonical="$canonical")\tgit remote set-url origin $remedy_url\t$(phrase "names the repository as the forge answers for it")"
  fi
}

superseding_force_push() {  # <pr-number> <tip>
  local n="$1" tip="$2" events event before
  # shellcheck disable=SC2016
  # the document is a file so the echo names it rather than reciting it (issues/301):
  # src/main/cli/forge/superseded-heads.graphql
  events="$(cd "$REPO_DIR" && send quote superseded -F number="$n" \
    --jq '.data.repository.pullRequest.timelineItems.nodes[]')" || return 0
  [[ -n "$events" ]] || return 0
  while IFS= read -r event; do
    [[ -n "$event" ]] || continue
    before="$(jq -r .beforeCommit.oid <<< "$event")"
    if [[ "$tip" == "$before" ]] || git -C "$REPO_DIR" merge-base --is-ancestor "$tip" "$before" 2>/dev/null; then
      printf '%s\n' "$event"
      return 0
    fi
  done <<< "$events"
}

# rows: STATUS \t branch \t detail [\t remedy] - parsed by status() and clean() - and, last, each
# open PR as PR \t number \t head branch, which status() names the merge of (issues/947). A KEPT row
# whose keeping rests on evidence - commits the base or the merge does not hold - carries
# the reader's act in words as its remedy, never a command, so that bare status says it
# and status satisfy never runs it (issues/866).
branches() {
  if ! command -v gh &>/dev/null; then
    echo -e "UNVERIFIED\tlive\t$(phrase "gh not installed")"
    return
  fi
  local prs status=0
  prs="$(cd "$REPO_DIR" && send quote prs)" || status=$?
  if [[ "$status" -eq "$SEND_REFUSED" ]]; then
    echo -e "UNVERIFIED\tlive\t$(phrase "CORPUS_YOGA_NO_SEND=1 refuses the send gh pr list")"
    return
  elif [[ "$status" -ne 0 ]]; then
    echo -e "UNVERIFIED\tlive\t$(phrase "gh pr list failed, its message above")"
    return
  fi
  local b tip pr_json n st oid holder base
  base="$(base_branch)"
  while read -r b; do
    [[ -n "$b" ]] || continue
    tip="$(git -C "$REPO_DIR" rev-parse "refs/heads/$b")"
    holder="$(git -C "$REPO_DIR" worktree list --porcelain | awk -v r="refs/heads/$b" '
      /^worktree /{w=$2} /^branch /{ if ($2==r) print w }')"
    pr_json="$(jq -c --arg b "$b" 'map(select(.headRefName == $b)) | sort_by(.number) | last // empty' <<< "$prs")"
    if [[ -z "$pr_json" ]]; then
      # A name is not an identity: a worktree copy carries the same head under
      # another name, so ask the forge which PR has THIS commit as its head.
      pr_json="$(jq -c --arg oid "$tip" 'map(select(.headRefOid == $oid)) | sort_by(.number) | last // empty' <<< "$prs")"
      if [[ -n "$pr_json" ]]; then
        n=$(jq -r .number <<< "$pr_json"); st=$(jq -r .state <<< "$pr_json"); nm=$(jq -r .headRefName <<< "$pr_json")
        if [[ -n "$holder" ]]; then
          echo -e "KEPT\t$b\t$(phrase "pull/{pr} ({state}) holds {tip} as its head under the name {name}, but the branch is checked out at {holder}" pr="$n" state="$st" tip="${tip:0:8}" name="$nm" holder="$holder")\tgit checkout $base\t$(phrase "then it is deletable")"
        else
          echo -e "DELETABLE\t$b\t$(phrase "pull/{pr} is {state} and {tip} is its head under the name {name} - the forge holds these commits" pr="$n" state="$st" tip="${tip:0:8}" name="$nm")"
        fi
      elif [[ -n "$holder" ]]; then
        echo -e "KEPT\t$b\t$(phrase "no PR on the forge refers to it, and the branch is checked out at {holder}" holder="$holder")\tgit checkout $base\t$(phrase "then it is deletable")"
      elif git -C "$REPO_DIR" merge-base --is-ancestor "$tip" "refs/heads/$base" 2>/dev/null; then
        echo -e "DELETABLE\t$b\t$(phrase "no PR refers to it, and {tip} is contained in {base}" tip="${tip:0:8}" base="$base")"
      else
        echo -e "KEPT\t$b\t$(phrase "no PR on the forge refers to it, and it holds commit(s) {base} does not" base="$base")\t$(phrase "read git log {base}..{branch} for what it holds; raise a PR for it, or delete the branch when nothing of it is owed" base="$base" branch="$b")"
      fi
      continue
    fi
    n=$(jq -r .number <<< "$pr_json"); st=$(jq -r .state <<< "$pr_json"); oid=$(jq -r .headRefOid <<< "$pr_json")
    # The verdict on a merged PR's branch is a function of the branch and the merge, never
    # of which objects this checkout happens to hold (issues/864): a head pushed from another
    # room and deleted at the merge is fetched from the PR's own ref before containment
    # is judged, and where it cannot be held the row is UNVERIFIED, never KEPT.
    if [[ "$st" == MERGED ]] && ! git -C "$REPO_DIR" cat-file -e "$oid^{commit}" 2>/dev/null; then
      local fetched=0
      (cd "$REPO_DIR" && send quiet pull-head "refs/pull/$n/head") || fetched=$?
      if ! git -C "$REPO_DIR" cat-file -e "$oid^{commit}" 2>/dev/null; then
        if [[ "$fetched" -ne "$SEND_REFUSED" ]]; then
          echo -e "UNVERIFIED\t$b\t$(phrase "pull/{pr} merged, but its head {head} is not held here and the fetch of refs/pull/{pr}/head did not bring it" pr="$n" head="${oid:0:8}")"
        else
          echo -e "UNVERIFIED\t$b\t$(phrase "pull/{pr} merged, but its head {head} is not held here and CORPUS_YOGA_NO_SEND=1 refuses the send git fetch" pr="$n" head="${oid:0:8}")"
        fi
        continue
      fi
    fi
    if [[ "$st" == CLOSED ]]; then
      if [[ -n "$holder" ]]; then
        echo -e "KEPT\t$b\t$(phrase "pull/{pr} is CLOSED, but the branch is checked out at {holder}" pr="$n" holder="$holder")\tgit checkout $base\t$(phrase "then it is deletable")"
      elif git -C "$REPO_DIR" merge-base --is-ancestor "$tip" "refs/heads/$base" 2>/dev/null; then
        echo -e "DELETABLE\t$b\t$(phrase "pull/{pr} is CLOSED, and {tip} is contained in {base}" pr="$n" tip="${tip:0:8}" base="$base")"
      else
        local unique
        unique="$(git -C "$REPO_DIR" cherry "$base" "$b" 2>/dev/null | grep -c '^+' || true)"
        if [[ "$unique" == 0 ]]; then
          echo -e "DELETABLE\t$b\t$(phrase "pull/{pr} is CLOSED, and every commit of it is in {base} by patch" pr="$n" base="$base")"
        elif [[ "$tip" == "$oid" ]] || git -C "$REPO_DIR" merge-base --is-ancestor "$tip" "$oid" 2>/dev/null; then
          echo -e "DELETABLE\t$b\t$(phrase "pull/{pr} is CLOSED with {tip} in its head - evidence-safe, the PR keeps its commits and diff and the reasoning lives in its thread" pr="$n" tip="${tip:0:8}")"
        else
          echo -e "KEPT\t$b\t$(phrase "pull/{pr} is CLOSED, and {n} commit(s) of it are not in {base} or in the PR's own head - this is the only copy" pr="$n" n="$unique" base="$base")\t$(phrase "read git log {base}..{branch} for what it holds; raise a PR for it, or delete the branch when nothing of it is owed" base="$base" branch="$b")"
        fi
      fi
    elif [[ "$st" != MERGED ]]; then
      if [[ "$st" == OPEN ]] && pr_behind "$REPO_DIR" "$base" "$oid"; then
        echo -e "KEPT\t$b\t$(phrase "pull/{pr} is {state}; behind {base}" pr="$n" state="$st" base="$base")\t$(spell forge rebase "$n")"
      else
        echo -e "KEPT\t$b\t$(phrase "pull/{pr} is {state}" pr="$n" state="$st")"
      fi
    elif [[ -n "$holder" ]]; then
      echo -e "KEPT\t$b\t$(phrase "pull/{pr} merged, but the branch is checked out at {holder}" pr="$n" holder="$holder")\tgit checkout $base\t$(phrase "then it is deletable")"
    elif git -C "$REPO_DIR" merge-base --is-ancestor "$tip" "$oid" 2>/dev/null; then
      if [[ "$tip" == "$oid" ]]; then
        echo -e "DELETABLE\t$b\t$(phrase "pull/{pr} merged, and {tip} is the head it merged" pr="$n" tip="${tip:0:8}")"
      else
        echo -e "DELETABLE\t$b\t$(phrase "pull/{pr} merged, and {tip} is contained in the merged head {head}" pr="$n" tip="${tip:0:8}" head="${oid:0:8}")"
      fi
    else
      local match after created
      match="$(superseding_force_push "$n" "$tip")"
      if [[ -n "$match" ]]; then
        after="$(jq -r .afterCommit.oid <<< "$match")"
        created="$(jq -r .createdAt <<< "$match")"
        echo -e "DELETABLE\t$b\t$(phrase "pull/{pr} merged; {tip} was a former head, force-pushed to {after} at {created} - superseded, not diverged" pr="$n" tip="${tip:0:8}" after="${after:0:8}" created="$created")"
      else
        echo -e "KEPT\t$b\t$(phrase "pull/{pr} merged, but {tip} is not contained in it - it holds commits the squash did not" pr="$n" tip="${tip:0:8}")\t$(phrase "read git log {base}..{branch} for what the squash did not take; raise a PR for it, or delete the branch when nothing of it is owed" base="$base" branch="$b")"
      fi
    fi
  done < <(git -C "$REPO_DIR" for-each-ref --format='%(refname:short)' refs/heads/ \
             | grep -v "^$base\$")

  local server_refs sb
  local listed=0
  server_refs="$(cd "$REPO_DIR" && send quote server-branches)" || listed=$?
  if [[ "$listed" -eq 0 ]]; then
    while read -r sb; do
      [[ -n "$sb" && "$sb" != "$base" ]] || continue
      pr_json="$(jq -c --arg b "$sb" 'map(select(.headRefName == $b)) | sort_by(.number) | last // empty' <<< "$prs")"
      [[ -n "$pr_json" ]] || continue
      n=$(jq -r .number <<< "$pr_json"); st=$(jq -r .state <<< "$pr_json")
      [[ "$st" == CLOSED ]] || continue
      echo -e "SERVER_DELETABLE\t$sb\t$(phrase "pull/{pr} CLOSED unmerged - the forge still holds the branch" pr="$n")"
    done < <(printf '%s\n' "$server_refs" | awk '{print $2}' | sed 's#^refs/heads/##')
  elif [[ "$listed" -eq "$SEND_REFUSED" ]]; then
    echo -e "UNVERIFIED\tlive\t$(phrase "CORPUS_YOGA_NO_SEND=1 refuses the send git ls-remote")"
  else
    echo -e "UNVERIFIED\tlive\t$(phrase "git ls-remote unreachable")"
  fi
  # each open PR by its number with its head branch (issues/947): the standing names its merge
  jq -r 'map(select(.state == "OPEN")) | sort_by(.number) | .[] | "PR\t\(.number)\t\(.headRefName)"' <<< "$prs"
}

# rows: STATUS \t ref \t detail - parsed by status() and clean()
stale_tracking() {
  local out line ref status=0
  out="$(cd "$REPO_DIR" && send quote dropped-refs)" || status=$?
  if [[ "$status" -eq "$SEND_REFUSED" ]]; then
    echo -e "UNVERIFIED\torigin\t$(phrase "CORPUS_YOGA_NO_SEND=1 refuses the send git remote prune --dry-run (tracking refs unverified)")"
    return
  elif [[ "$status" -ne 0 ]]; then
    echo -e "UNVERIFIED\torigin\t$(phrase "unreachable - cannot tell which tracking refs the forge has dropped")"
    return
  fi
  while read -r line; do
    [[ "$line" == *"[would prune]"* ]] || continue
    ref="${line##* }"
    echo -e "STALE\t$ref\t$(phrase "the forge no longer has this branch; this checkout still tracks it")"
  done <<< "$out"
}

upstream() {
  local current sha
  current="$(git -C "$REPO_DIR" branch --show-current)"
  if [[ -z "$current" ]]; then
    sha="$(git -C "$REPO_DIR" rev-parse --short HEAD)"
    echo -e "OK\tcheckout\t$(phrase "detached at {sha} - no upstream to compare" sha="$sha")\t"
    return
  fi
  if ! git -C "$REPO_DIR" rev-parse --abbrev-ref "$current@{upstream}" &>/dev/null; then
    echo -e "OK\tcheckout\t$(phrase "{branch} has no upstream - nothing to compare" branch="$current")\t"
    return
  fi
  local status=0
  (cd "$REPO_DIR" && send quiet upstream "$current") || status=$?
  if [[ "$status" -eq "$SEND_REFUSED" ]]; then
    echo -e "UNVERIFIED\tcheckout\t$(phrase "CORPUS_YOGA_NO_SEND=1 refuses the send git fetch (checkout vs upstream unverified)")\t"
    return
  elif [[ "$status" -ne 0 ]]; then
    echo -e "UNVERIFIED\tcheckout\t$(phrase "unreachable - checkout vs upstream unverified")\t"
    return
  fi
  if git -C "$REPO_DIR" merge-base --is-ancestor "origin/$current" HEAD 2>/dev/null; then
    if git -C "$REPO_DIR" merge-base --is-ancestor HEAD "origin/$current" 2>/dev/null; then
      echo -e "OK\tcheckout\t$(phrase "{branch} is level with origin/{branch}" branch="$current")\t"
    else
      echo -e "OK\tcheckout\t$(phrase "{branch} is ahead of origin/{branch} - local commits not pushed" branch="$current")\t"
    fi
  elif git -C "$REPO_DIR" merge-base --is-ancestor HEAD "origin/$current" 2>/dev/null; then
    echo -e "WRONG\tcheckout\t$(phrase "{branch} is behind origin/{branch} - the corpus-yoga acting here is older than the branch's own newest" branch="$current")\tgit -C $REPO_DIR pull --ff-only\t$(phrase "puts it right")"
  else
    echo -e "WRONG\tcheckout\t$(phrase "{branch} and origin/{branch} have diverged" branch="$current")\t$(phrase "reconcile {branch} with origin/{branch} yourself" branch="$current")"
  fi
}

base_branch() {
  (cd "$REPO_DIR" && send quote default-branch 2>/dev/null) || echo main
}

# The standing report (issues/759): each probe's rows under its section's name, typed and said as
# one shape by status.py - with --stage, the stage's units after it. Returns 1 on
# refuse-class drift, the merge's gate.
# The rows' reads narrate as items at the depth: the bare status keys them under `reads:`,
# one deeper, since its output is a mapping; the merge's chain takes them as events of the
# step that read them (issues/943).
status_rows() {
  local rows raw_stale
  rows="$(branches)" || return 1
  raw_stale="$(stale_tracking)" || return 1
  reconcile | awk '{print "settings\t" $0}'
  awk '{print "branches\t" $0}' <<< "$rows"
  awk '{print "refs\t" $0}' <<< "$raw_stale"
  upstream | awk '{print "checkout\t" $0}'
}

status() {
  opening reads >&2
  CORPUS_YOGA_NARRATION_DEPTH=$(( ${CORPUS_YOGA_NARRATION_DEPTH:-0} + 1 )) status_rows | "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/forge/status.py" "$@"
}

# count <n> <singular> <plural>: a verdict's count of one kind, as src/main/cleaner.py says it.
count() { if (( $1 == 1 )); then echo "$1 $2"; else echo "$1 $3"; fi; }


clean() {
  # The forge's cleaner (issues/871): what it removes is what the status names - each DELETABLE
  # or SERVER_DELETABLE branch, each STALE tracking ref - and its lines are the one shape
  # every clean verb prints (src/main/cleaner.py): will remove: over the entries, did or
  # did NOT remove beneath each, the effect last (issues/801, issues/896). No flag: the status is
  # the dry run.
  local rows stale st key detail kind why item removed_branches=0 removed_refs=0
  local -a items=() left=()
  opening reads >&2
  rows="$(CORPUS_YOGA_NARRATION_DEPTH=$(( ${CORPUS_YOGA_NARRATION_DEPTH:-0} + 1 )) branches)" || return 1
  stale="$(CORPUS_YOGA_NARRATION_DEPTH=$(( ${CORPUS_YOGA_NARRATION_DEPTH:-0} + 1 )) stale_tracking)" || return 1
  while IFS=$'\t' read -r st key detail _; do
    case "$st" in DELETABLE|SERVER_DELETABLE) items+=("branch"$'\t'"$st"$'\t'"$key"$'\t'"$detail") ;; esac
  done <<< "$rows"
  while IFS=$'\t' read -r st key detail; do
    [[ "$st" == STALE ]] && items+=("ref"$'\t'"$st"$'\t'"$key"$'\t'"$detail")
  done <<< "$stale"
  if (( ${#items[@]} == 0 )); then pair 'will remove' '{}'; else opening 'will remove'; fi
  for item in ${items[@]+"${items[@]}"}; do
    IFS=$'\t' read -r kind st key detail <<< "$item"
    opening "$key" 1
    why=""
    case "$st" in
      DELETABLE)
        pair deletable "$detail" 2
        enact git -C "$REPO_DIR" branch -D "$key" >/dev/null 2>&1 || why="$(phrase "git branch -D failed")" ;;
      SERVER_DELETABLE)
        pair "deletable on the forge" "$detail - $(phrase "evidence-safe, the PR keeps its commits and diff and the reasoning lives in its thread")" 2
        local deleted=0
        (cd "$REPO_DIR" && send enact delete "$key" >/dev/null 2>&1) || deleted=$?
        if [[ "$deleted" -eq "$SEND_REFUSED" ]]; then
          why="$(phrase "CORPUS_YOGA_NO_SEND=1 refuses the send git push origin --delete")"
        elif [[ "$deleted" -ne 0 ]]; then
          why="$(phrase "git push origin --delete failed")"
        fi ;;
      STALE)
        pair stale "$detail" 2
        enact git -C "$REPO_DIR" update-ref -d "refs/remotes/$key" >/dev/null 2>&1 || why="$(phrase "git update-ref -d failed")" ;;
    esac
    if [[ -z "$why" ]]; then
      pair 'did remove' it 2
      if [[ "$kind" == branch ]]; then removed_branches=$((removed_branches + 1)); else removed_refs=$((removed_refs + 1)); fi
    else
      pair "did NOT remove" "$why" 2
      left+=("$kind: $key - $why")
    fi
  done
  local counts=""
  (( removed_branches )) && counts="$(count "$removed_branches" branch branches)"
  (( removed_refs )) && counts="${counts:+$counts, }$(count "$removed_refs" ref refs)"
  if (( ${#left[@]} )); then
    effect "$(act forge clean): NOT DONE - did remove ${counts:-nothing}; did NOT remove $(IFS='; '; echo "${left[*]}")"
    return 1
  fi
  effect "$(act forge clean): DONE - did remove ${counts:-nothing}"
}

# The act (issues/881): what it would set is the bare status's, drift by drift; this sets each.
push() {
  send_cleared patch || refuse forge push "$(send_refusal patch)"
  local rows drift=0 words protected=0
  rows="$(reconcile)"
  while IFS=$'\t' read -r st key detail remedy; do
    [[ "$st" == DRIFT ]] || continue
    drift=1
    echo "  did set: $key"
    read -ra words <<< "$remedy"
    if [[ "$key" == protection.* ]]; then
      # the forge sets a protection whole (issues/623): every drifted protection row carries the
      # one call, its words after `gh api -X PUT` the path and each field, and it runs once
      (( protected )) && continue
      protected=1
      (cd "$REPO_DIR" && send enact protect "${words[@]:4}" >/dev/null) || refuse forge push "$(phrase "{key} failed - settings unchanged for it" key="$key")"
      continue
    fi
    # a merge setting's remedy ends on the field it sets, its flag before it
    (cd "$REPO_DIR" && send enact patch "${words[@]: -2}" >/dev/null) || refuse forge push "$(phrase "{key} failed - settings unchanged for it" key="$key")"
  done <<< "$rows"
  if [[ "$drift" == 0 ]]; then
    if ! grep -q $'^OK\t' <<< "$rows"; then
      effect "$(act forge push): NOT DONE - $(phrase "the live settings could not be read; nothing verified, nothing to agree")"
      return 1
    fi
    effect "$(act forge push): DONE - $(phrase "no drift; the forge agrees with src/main/cli/forge/forge.csv")"
    return 0
  fi
  echo "after:"
  reconcile | while IFS=$'\t' read -r st key detail _; do
    [[ -n "$st" ]] && echo "  $([[ "$st" == OK ]] && echo ✓ || echo ✗) $key: $detail"
  done
  effect "$(act forge push): DONE - $(phrase "did set each drifted setting; the forge agrees with src/main/cli/forge/forge.csv")"
}

# The merge is the reviewer's one act (issues/483): every refusal (OPEN, an aims-to-
# complete body, the title copy issues/479, the blockers issues/482, refuse-class drift),
# the relocation only if the base moved (the lifetime's one rebase, replaying only
# the commits the base does not already hold - issues/585, issues/1475; a conflict in
# rsc/test/'s regenerated artifacts is CONTRIBUTING's syntactic class, taken from the branch
# and re-derived; any other conflict aborts to review), the held checkout resynced, the body's
# aims-to-closes as the LAST edit before the squash - and a failed squash
# un-flips the body, leaving the world as found, so a flipped-but-unmerged PR
# cannot exist. No squash, reword or amend exists below: commits cannot come to
# carry the parser's words through this command. The chain is teed into one run
# log; PIPESTATUS carries the verdict past the tee, so the pipe launders nothing.
merge() {
  local pr="$1" rc=0
  # the record is the launcher's tee of the whole verb (issues/708), header included
  merge_chain "$pr" || rc=$?
  local record; record="$(record_of forge merge)"
  if [[ -n "$record" ]]; then echo "Log: ${record#"$REPO_DIR/"}"; fi
  return "$rc"
}

# The PR a base commit is the merge of, and the final head its squash was pinned to, as
# "<number> <sha>" (repos/{owner}/{repo}/commits/<sha>/pulls). Empty when no merged PR made the
# commit, the send is refused or the forge unreachable.
merged_pr_of() {  # <repo> <sha>
  (cd "$1" && send quote commit-pulls "repos/{owner}/{repo}/commits/$2/pulls" \
      --jq '[.[] | select(.merged_at)][0] // empty | "\(.number) \(.head.sha)"') || true
}

# The patch-id of a commit, the regenerated artifacts aside (SYNTACTIC_CLASS, which the settle makes
# again); empty for a commit that changes nothing else, or nothing a patch can say.
patch_id() {  # <repo> <sha>
  git -C "$1" show "$2" --format= -- . "${SYNTACTIC_CLASS[@]/#/:!}" | git patch-id --stable | cut -d' ' -f1
}

# What a base holds since a commit, one "<patch-id> <PR or ->" per line (issues/1475): each of its
# commits, and each commit of each PR merged as one of them, which a squash of several is the patch
# of none of. The forge names the PR; git confirms that its final head has the tree of the commit it
# was merged as, and a PR it cannot confirm is named and holds nothing.
held_patches() {  # <repo> <since> <base-ref>
  local repo="$1" since="$2" base_ref="$3" sha own pr final id
  for sha in $(git -C "$repo" rev-list "$since..$base_ref"); do
    id="$(patch_id "$repo" "$sha")"
    read -r pr final < <(merged_pr_of "$repo" "$sha") || true
    [[ -z "$id" ]] || echo "$id ${pr:--}"
    [[ -n "$pr" ]] || continue
    git -C "$repo" cat-file -e "$final^{commit}" 2>/dev/null || (cd "$repo" && send enact fetch "refs/pull/$pr/head") >&2 || true
    if [[ "$(git -C "$repo" rev-parse --verify --quiet "$final^{tree}")" != "$(git -C "$repo" rev-parse "$sha^{tree}")" ]]; then
      say "pull/{pr} - its final head {final} has not the tree of {sha}, the commit it was merged as, so its commits are not known to be held" pr="$pr" final="${final:0:7}" sha="${sha:0:7}" >&2
      continue
    fi
    for own in $(git -C "$repo" rev-list "$sha^..$final"); do
      id="$(patch_id "$repo" "$own")"
      [[ -z "$id" ]] || echo "$id $pr"
    done
  done
}

# standing <repo> <sha> <held>: how a commit stands to what held_patches printed - held, and by
# which PR, where its patch is there; regenerated where it changes the regenerated artifacts alone,
# so that it says nothing either way; own otherwise.
standing() {  # <repo> <sha> <held>
  local id changed
  id="$(patch_id "$1" "$2")"
  if [[ -n "$id" ]]; then
    awk -v id="$id" '$1 == id { print "held", $2; found = 1; exit } END { if (!found) print "own" }' <<< "$3"
    return
  fi
  changed="$(git -C "$1" diff-tree --no-commit-id --name-only -r "$2")"
  if [[ -n "$changed" && -z "$(outside_the_syntactic_class <<< "$changed")" ]]; then echo regenerated; else echo own; fi
}

# The point a branch relocates from (issues/585, issues/1475): the last of its commits since the
# merge-base before which every one is held by the base - else the merge-base itself, the plain
# rebase. The first commit the base does not hold ends it, so none such is ever skipped.
# Prints "<onto> <commits held> <own commits to replay> <the merged PRs that held them, by commas, or ->".
relocation_point() {  # <base-ref> <head-ref>
  local base_ref="$1" head_ref="$2" merge_base held onto sha how pr named=""
  merge_base="$(git -C "$REPO_DIR" merge-base "$base_ref" "$head_ref")" || return 1
  held="$(held_patches "$REPO_DIR" "$merge_base" "$base_ref")"
  onto="$merge_base"
  for sha in $(git -C "$REPO_DIR" rev-list --reverse --topo-order "$merge_base..$head_ref"); do
    read -r how pr < <(standing "$REPO_DIR" "$sha" "$held")
    case "$how" in
      held) onto="$sha"; [[ "$pr" == - || ",$named," == *",$pr,"* ]] || named="${named:+$named,}$pr" ;;
      own) break ;;
    esac
  done
  echo "$onto $(git -C "$REPO_DIR" rev-list --count "$merge_base..$onto") $(git -C "$REPO_DIR" rev-list --count "$onto..$head_ref") ${named:--}"
}

# The last words of a replay that stopped with no file in conflict (issues/1425), as one line: what
# the hook said before git named it, or git's own last line.
last_words() {  # <what the replay printed>
  tr '\r' '\n' <<< "$1" | sed -E 's/^Rebasing \([0-9]+\/[0-9]+\)//' | awk '
    !NF { next }
    /hook failed/ { print "hook", before; told = 1; exit }
    { before = $0 }
    END { if (!told) print "git", before }'
}

# The relocation of a moved base (issues/507, issues/585): in a detached worktree of its own
# under tmp/, named for the act, the merge's or the rebase's (issues/1147, issues/1170) - never in the invoking checkout - so a halt or an
# interruption leaves the checkout as found. Replays only the branch's own commits
# (relocation_point), takes a conflict in the regenerated artifacts by either side (the syntactic
# class, CONTRIBUTING.md) and halts on any other, settles the artifacts by the gate's own regeneration, commits
# that if anything changed, pushes leased against <old-sha>, and disposes of the
# worktree whatever happened. Prints the relocated head on success; every halt
# prints its own last line and returns 1.
relocated() {  # <verb> <base> <head> <old-sha>
  local verb="$1" base="$2" head="$3" old_sha="$4"
  local wt onto held own merged_prs printed conflicted outside conflicted_file who words oid
  local -a step
  wt="$(scratch_dir worktree)"
  dispose() { close_worktree "$wt"; }
  open_worktree "$wt" "refs/remotes/origin/$head" \
    || { say "relocation halted - could not open a worktree at origin/{head}" head="$head" >&2; return 1; }
  read -r onto held own merged_prs < <(relocation_point "refs/remotes/origin/$base" "refs/remotes/origin/$head") || true
  if [[ -z "$onto" ]]; then
    say "relocation halted - no relocation point; origin/{base} and origin/{head} share no merge-base" base="$base" head="$head" >&2
    dispose; return 1
  fi
  if (( held > 0 )); then
    if [[ "$merged_prs" != - ]]; then
      say "relocating in {worktree} - {held} commit(s) up to {onto} already stand on origin/{base}, merged by {prs}; replaying the {own} own commit(s) from there" worktree="$wt" held="$held" onto="${onto:0:7}" base="$base" prs="pull/${merged_prs//,/, pull/}" own="$own" >&2
    else
      say "relocating in {worktree} - {held} commit(s) up to {onto} already stand on origin/{base}; replaying the {own} own commit(s) from there" worktree="$wt" held="$held" onto="${onto:0:7}" base="$base" own="$own" >&2
    fi
  else
    say "relocating in {worktree} - replaying {own} commit(s) from the merge-base {onto}" worktree="$wt" own="$own" onto="${onto:0:7}" >&2
  fi
  # A paused rebase is an EXPECTED state, not a failure (issues/485): the attempt face relays no
  # verdict, git's advice channels are off, and the narration below names the state in the
  # mechanism's own voice. It is a conflict only where git names a conflicted file (issues/1425).
  step=(--onto "refs/remotes/origin/$base" "$onto")
  until printed="$(attempt git -C "$wt" -c core.editor=true -c advice.mergeConflict=false -c advice.resolveConflict=false rebase "${step[@]}" 2>&1)"; do
    printf '%s\n' "$printed" >&2
    conflicted="$(git -C "$wt" diff --name-only --diff-filter=U)"
    if [[ -z "$conflicted" ]]; then
      read -r who words < <(last_words "$printed")
      [[ ! -d "$(git -C "$wt" rev-parse --git-path rebase-merge)" ]] || enact git -C "$wt" rebase --abort >&2 || true
      if [[ "$who" == hook ]]; then
        say "relocation halted - the commit hook refused a replayed commit - {words}" words="$words" >&2
      else
        say "relocation halted - git stopped the replay, and no file conflicts - {words}" words="$words" >&2
      fi
      dispose; return 1
    fi
    say "rebase paused on conflicts - classifying against the syntactic rule (CONTRIBUTING.md)" >&2
    outside="$(outside_the_syntactic_class <<< "$conflicted")"
    if [[ -n "$outside" ]]; then
      say "conflict outside the regenerated artifacts - the syntactic rule does not apply" >&2
      while IFS= read -r conflicted_file; do narrate item "$conflicted_file" 1 >&2; done <<< "$outside"
      enact git -C "$wt" rebase --abort >&2
      say "relocation halted - a real conflict lands in the source; resolve it by hand, in review" >&2
      dispose; return 1
    fi
    say "conflict confined to the regenerated artifacts - the syntactic class, each taken from the branch" >&2
    while IFS= read -r conflicted_file; do
      enact git -C "$wt" checkout --theirs -- "$conflicted_file" >&2 || { dispose; return 1; }
      enact git -C "$wt" add -- "$conflicted_file" >&2 || { dispose; return 1; }
    done <<< "$conflicted"
    step=(--continue)
  done
  printf '%s\n' "$printed" >&2
  settle "$wt" \
    || { local kept_at
         kept_at="$(kept_settle "$wt" "$LOGS_DIR/forge/$verb/$(stamp_of forge "$verb")")"
         say "relocation halted - the settle run failed; a red check on the relocated head is a real failure - its run.log and report are kept at {kept}" kept="${kept_at#"$REPO_DIR/"}" >&2
         dispose; return 1; }
  if [[ -n "$(git -C "$wt" status --porcelain rsc/test/)" ]]; then
    if ! enact git -C "$wt" add rsc/test/ >&2 \
       || ! enact git -C "$wt" commit -m "regenerated artifacts settle on the relocated base" >&2; then
      say "relocation halted - the settle commit failed; the gate's veto above says why" >&2
      dispose; return 1
    fi
  fi
  (cd "$wt" && send enact relocate --force-with-lease="refs/heads/$head:$old_sha" origin "HEAD:refs/heads/$head") >&2 \
    || { say "relocation halted - the lease refused; the branch moved under the relocation" >&2; dispose; return 1; }
  oid="$(git -C "$wt" rev-parse HEAD)"
  dispose
  echo "$oid"
}

# settle <worktree>: the dev gate's settle run on a relocated tree. The worktree is a fresh tree:
# the machine-local parsers (src/gen, issues/597) are generated there before the gate needs them,
# and the settle runs FROM there, handed the worktree as its root: src/test/dev/run.sh refuses a root
# other than the tree it stands in, and the forge's own root is the checkout it was run in (issues/1230).
settle() {  # <worktree>
  local wt="$1"
  make_parsers labour "$wt" \
    || say "the parsers could not be generated in the worktree - the settle below will say what it lacks" >&2
  (cd "$wt" && labour env CORPUS_YOGA_ROOT="$wt" "$wt/src/test/dev/run.sh" --settle) >&2
}

# kept_settle <worktree> <dest>: a red settle's evidence kept before its worktree is disposed of -
# beside the act's record, under the act's stamp, since it outlives the act (issues/1170)
# (issues/1147) - the worktree's rsc/test/run.log, which names each failing check, and the newest
# report the run wrote beside it - so that the halt says where to read what failed. Prints <dest>.
kept_settle() {  # <worktree> <dest>
  local wt="$1" dest="$2" report
  mkdir -p "$dest"
  [[ -f "$wt/rsc/test/run.log" ]] && cp "$wt/rsc/test/run.log" "$dest/"
  report="$(find "$wt/logs/test/run" -name '*.report' -type f 2>/dev/null | sort | tail -1)"   # stamped names: the last is the newest
  [[ -n "$report" ]] && cp "$report" "$dest/"
  echo "$dest"
}

# gate_worktree <head-sha> <head>: a detached worktree of the head under tmp/, named for the act, for
# the data gate (issues/937), this checkout's corpus reached by link - each machine-local root
# whole but tmp, which holds only what lasts one run, the worktrees among it, and the machine
# binding (issues/1170) - and the machine-local parsers generated there (issues/597). Prints
# its path; every halt returns 1.
gate_worktree() {
  local oid="$1" head="$2" wt root
  wt="$(scratch_dir gate)"
  open_worktree "$wt" "$oid" || return 1
  for root in cache data ext fetch logs stage machine-name.txt; do
    [[ -e "$REPO_DIR/$root" ]] && ln -s "$REPO_DIR/$root" "$wt/$root"
  done
  PYTHONDONTWRITEBYTECODE=1 make_parsers quiet "$wt" \
    || say "the parsers could not be generated in the worktree - the gate below will say what it lacks" >&2
  echo "$wt"
}

# gate_pipeline <worktree> <verb>: the data gate's pipeline <verb>, the worktree's own, handed the
# worktree as its root (issues/1230), over this checkout's corpus reached by link. The gate's python writes no bytecode (issues/1069): the gate's
# worktree reaches the checkout's cache by link and lives for this one run, so what it wrote there
# would outlive its sources as an orphan of the cache.
gate_pipeline() {  # <worktree> <verb>
  CORPUS_YOGA_ROOT="$1" PYTHONDONTWRITEBYTECODE=1 "$1/src/main/cli/pipeline/pipeline.sh" "$2"
}

# pr_open <verb> <pr>: the refusals the merge and the rebase share (issues/1147) - sends
# cleared, the PR read, OPEN, a checkout that holds its head with a dirty tree, and a room that binds
# no machine, where the hook refuses each commit a relocation replays (issues/1361). The dirty
# tree refuses HERE (issues/975), before any read but the one that named the head: the dirt is
# usually a red gate's own findings in rsc/test/run.log, evidence left where the gate wrote it,
# and the refusal costs the reader one git read rather than the forge's reads and the fetch.
# Sets PR_BASE, PR_HEAD and PR_HERE, the branch this checkout holds; a refusal says its effect
# and returns 1.
pr_open() {  # <verb> <pr>
  local verb="$1" pr="$2" state dirty unsigned
  send_cleared pr     || { effect "$(act forge "$verb"): NOT DONE - $(phrase "sends refused (CORPUS_YOGA_NO_SEND)")"; return 1; }
  read -r state PR_BASE PR_HEAD < <(cd "$REPO_DIR" && send query pr "$pr"        --json state,baseRefName,headRefName --jq '[.state,.baseRefName,.headRefName]|@tsv')     || { effect "$(act forge "$verb"): NOT DONE - $(phrase "the PR read failed; does {pr} name a PR?" pr="$pr")"; return 1; }
  [[ "$state" == OPEN ]]     || { effect "$(act forge "$verb"): NOT DONE - $(phrase "pull/{pr} is {state}; only an open PR is merged or rebased" pr="$pr" state="$state")"; return 1; }
  PR_HERE="$(git -C "$REPO_DIR" branch --show-current)"
  if [[ "$PR_HERE" == "$PR_HEAD" ]]; then
    dirty="$(git -C "$REPO_DIR" status --porcelain | sed 's/^...//' | paste -sd ' ' -)"
    [[ -z "$dirty" ]]       || { effect "$(act forge "$verb"): NOT DONE - $(phrase "this checkout holds {head} with a dirty tree - {paths}" head="$PR_HEAD" paths="$dirty")"; return 1; }
  fi
  unsigned="$(provider_unsigned "$REPO_DIR")"     || { effect "$(act forge "$verb"): NOT DONE - $(phrase "the machine binding could not be read")"; return 1; }
  [[ -z "$unsigned" ]]     || { effect "$(act forge "$verb"): NOT DONE - $unsigned"; return 1; }
}

# relocate <verb>: the relocation the merge and the rebase share (issues/1147), over PR_BASE,
# PR_HEAD and PR_HERE - both refs fetched; a held branch with commits origin lacks refused; an
# unmoved base said and left; a moved one relocated (relocated, leased) and a checkout that holds
# the branch resynced on it. Sets PR_FROM, the merge-base it stood on, PR_OID, the head now, and
# PR_MOVED; a halt says its effect and returns 1.
relocate() {  # <verb>
  local verb="$1" base="$PR_BASE" head="$PR_HEAD" old_sha
  PR_MOVED=0
  (cd "$REPO_DIR" && send enact fetch "$base" "$head")     || { effect "$(act forge "$verb"): NOT DONE - $(phrase "the fetch failed")"; return 1; }
  if [[ "$PR_HERE" == "$head" ]]; then
    holds_nothing_new "$REPO_DIR" "refs/heads/$head" "refs/remotes/origin/$head" "refs/remotes/origin/$base" || { effect "$(act forge "$verb"): NOT DONE - $(phrase "local {head} holds commits origin/{head} does not; push them first" head="$head")"; return 1; }
  fi
  PR_FROM="$(git -C "$REPO_DIR" merge-base "refs/remotes/origin/$base" "refs/remotes/origin/$head")"
  # The head is the verb's OWN sha (issues/488): the head fetched here, or the head the
  # relocation pushes below - never a PR-API re-read, which is eventually consistent and
  # served the pre-push sha in the same breath as the push (the two failed merges of
  # pull/486, 2026-08-14, this room's logs).
  PR_OID="$(git -C "$REPO_DIR" rev-parse "refs/remotes/origin/$head")"
  if git -C "$REPO_DIR" merge-base --is-ancestor "refs/remotes/origin/$base" "refs/remotes/origin/$head" 2>/dev/null; then
    say "base unmoved - origin/{head} already stands on origin/{base}; nothing to relocate" head="$head" base="$base"
    level_local "$REPO_DIR" "$head" "$PR_HERE" "$base" \
      || { effect "$(act forge "$verb"): NOT DONE - $(phrase "the resync failed; origin/{head} is the relocated copy, this checkout's {head} is not" head="$head")"; return 1; }
    return 0
  fi
  old_sha="$(cd "$REPO_DIR" && send quote lease "refs/heads/$head" | cut -f1)"
  [[ -n "$old_sha" ]] || { effect "$(act forge "$verb"): NOT DONE - $(phrase "origin has no refs/heads/{head} to lease against" head="$head")"; return 1; }
  PR_OID="$(relocated "$verb" "$base" "$head" "$old_sha")" || { effect "$(act forge "$verb"): NOT DONE - $(phrase "the relocation halted; its last line above names where")"; return 1; }
  PR_MOVED=1
  level_local "$REPO_DIR" "$head" "$PR_HERE" "$base" \
    || { effect "$(act forge "$verb"): NOT DONE - $(phrase "the resync failed; origin/{head} is the relocated copy, this checkout's {head} is not" head="$head")"; return 1; }
}

# holds_nothing_new <repo> <local-ref> <forge-ref> <base-ref>: whether the local copy holds no commit
# of its own beyond the forge's head (issues/1153) - each has its patch there or is held by the base,
# the test relocation_point makes (issues/1475) - so that a copy left behind by any number of
# relocations, each a rewrite, is known to hold nothing of its own, and one that does is known to.
# The forge is asked of the base's PRs only where a commit has no patch at the forge's head.
holds_nothing_new() {  # <repo> <local-ref> <forge-ref> <base-ref>
  local repo="$1" local_ref="$2" forge_ref="$3" base_ref="$4" merge_base there sha how lacking=()
  merge_base="$(git -C "$repo" merge-base "$local_ref" "$forge_ref" 2>/dev/null)" || return 1
  there="$(for sha in $(git -C "$repo" rev-list "$merge_base..$forge_ref"); do echo "$(patch_id "$repo" "$sha") -"; done)"
  for sha in $(git -C "$repo" rev-list "$forge_ref..$local_ref"); do
    read -r how _ < <(standing "$repo" "$sha" "$there")
    [[ "$how" != own ]] || lacking+=("$sha")
  done
  (( ${#lacking[@]} > 0 )) || return 0
  there="$(held_patches "$repo" "$merge_base" "$base_ref")"
  for sha in "${lacking[@]}"; do
    read -r how _ < <(standing "$repo" "$sha" "$there")
    [[ "$how" != own ]] || return 1
  done
}

# level_local <repo> <head> <here> <base>: every local copy of a relocated branch brought level with the
# forge's head (issues/1147) - reset where the checkout is on it, moved where it is not - by reset,
# never by pull, which would merge the old commits with their replays; a copy holding a commit the
# forge does not, by patch (issues/1153), is left as it was, since moving it would lose it.
# Sets PR_LOCAL: resynced, level, same where it stands there already, kept, or none where the
# clone holds no local copy.
level_local() {  # <repo> <head> <here> <base>
  local repo="$1" head="$2" here="$3" base="$4"
  PR_LOCAL=none
  git -C "$repo" show-ref --verify --quiet "refs/heads/$head" || return 0
  if [[ "$(git -C "$repo" rev-parse "refs/heads/$head")" == "$(git -C "$repo" rev-parse "refs/remotes/origin/$head")" ]]; then
    PR_LOCAL=same
    return 0
  fi
  if ! holds_nothing_new "$repo" "refs/heads/$head" "refs/remotes/origin/$head" "refs/remotes/origin/$base"; then
    PR_LOCAL=kept
    say "the local {head} holds commits the forge's head does not - left as it was" head="$head"
    return 0
  fi
  if [[ "$here" == "$head" ]]; then
    enact git -C "$repo" checkout "$head" && enact git -C "$repo" reset --hard "refs/remotes/origin/$head" || return 1
    PR_LOCAL=resynced
    say "resynced this checkout - {head} is the relocated copy of what was reviewed" head="$head"
  else
    enact git -C "$repo" branch -f "$head" "refs/remotes/origin/$head" || return 1
    PR_LOCAL=level
    say "the local {head} brought level with the relocated copy" head="$head"
  fi
}

# pr_behind <repo> <base> <head-oid>: whether the PR's head on the forge does not stand on its base
# (issues/1147) - the head the rebase acts on, never a local copy, which can lag the forge; false
# where this clone does not hold the head, which cannot be judged here.
pr_behind() {  # <repo> <base> <head-oid>
  git -C "$1" cat-file -e "$3^{commit}" 2>/dev/null || return 1
  ! git -C "$1" merge-base --is-ancestor "refs/remotes/origin/$2" "$3" 2>/dev/null
}

# The rebase is the merge's relocation on the reader's word (issues/1147): the refusals and the
# relocation the merge takes, the same steps, and nothing after them - no gate, no flip, no
# squash - so it is done exactly where the merge's relocation would be, and refuses exactly
# where that would. A conflict outside the regenerated artifacts leaves the branch and this checkout as found,
# for the reader to settle by hand.
rebase() {
  local pr="$1" rc=0
  rebase_chain "$pr" || rc=$?
  local record; record="$(record_of forge rebase)"
  if [[ -n "$record" ]]; then echo "Log: ${record#"$REPO_DIR/"}"; fi
  return "$rc"
}

# The syntactic class (CONTRIBUTING.md): the regenerated artifacts under rsc/test/, which the dev
# gate rewrites or reports, so that either side of a conflict in one is as good as the other. The
# two hooks beside them are code: a conflict in one is a real conflict, as one in the source is.
SYNTACTIC_CLASS=(rsc/test/run.log rsc/test/xref.csv rsc/test/xref_expected_score)

# outside_the_syntactic_class: of the conflicted paths read, those no syntactic resolution may take.
outside_the_syntactic_class() {
  grep -vxF -f <(printf '%s\n' "${SYNTACTIC_CLASS[@]}") || true
}

rebase_chain() {
  local pr="$1"
  local record_depth=${CORPUS_YOGA_NARRATION_DEPTH:-0}
  opening refuses
  export CORPUS_YOGA_NARRATION_DEPTH=$(( record_depth + 1 ))
  pr_open rebase "$pr" || return 1
  CORPUS_YOGA_NARRATION_DEPTH=$record_depth opening relocates
  relocate rebase || return 1
  # The verdict is said by the tree the resync converged on (as the merge's conclusion is, issues/910):
  # a resync can rewrite this forge.sh and the phrases the verdict reads, so a fresh bash of the
  # forge.sh on disk now says it, and this process reads nothing of the tree after this line.
  bash -c 'source "$1"; shift; rebase_concluded "$@"' _ "$REPO_DIR/src/main/cli/forge/forge.sh" \
    "$PR_HEAD" "$PR_BASE" "${PR_FROM:-}" "${PR_OID:-}" "$PR_MOVED" "${PR_LOCAL:-none}"
}

# rebase_concluded <head> <base> <from> <oid> <moved> <local>: the rebase's verdict, run by the
# forge.sh of the tree the resync converged on (issues/1147). The name and its arguments are the one
# contract between the tree that rebased and the tree rebased onto, and do not change.
rebase_concluded() {  # <head> <base> <from> <oid> <moved> <local>
  local PR_HEAD="$1" PR_BASE="$2" PR_FROM="$3" PR_OID="$4" PR_MOVED="$5" PR_LOCAL="$6"
  local stands
  if (( PR_MOVED )); then
    stands="$(phrase "{head} relocated from {from} onto origin/{base} as {oid}" head="$PR_HEAD" from="${PR_FROM:0:8}" base="$PR_BASE" oid="${PR_OID:0:8}")"
  else
    stands="$(phrase "origin/{head} already stands on origin/{base}; nothing to relocate" head="$PR_HEAD" base="$PR_BASE")"
  fi
  case "$PR_LOCAL" in
    resynced) effect "$(act forge rebase): DONE - $stands; $(phrase "this checkout resynced on it")" ;;
    level)    effect "$(act forge rebase): DONE - $stands; $(phrase "the local {head} brought level with it" head="$PR_HEAD")" ;;
    same)     effect "$(act forge rebase): DONE - $stands; $(phrase "the local {head} stands there already" head="$PR_HEAD")" ;;
    kept)     effect "$(act forge rebase): DONE - $stands; $(phrase "the local {head} holds commits the forge's head does not, and was left as it was" head="$PR_HEAD")" ;;
    *)        effect "$(act forge rebase): DONE - $stands; $(phrase "this clone holds no local {head}" head="$PR_HEAD")" ;;
  esac
}

# calls_no_one <field> <text>: a failure where the text's prose calls the maintainer by name, or the
# check could not run; each place is said by line and column, never the name (issues/1466)
calls_no_one() {
  local places position status=0
  places="$("$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/forge/post.py" <<< "$2")" || status=$?
  case "$status" in
    0) return 0 ;;
    3) say "the {field} was not checked for the maintainer's name, which nothing here says" field="$1"; return 0 ;;
  esac
  while read -r position; do
    [[ -z "$position" ]] || say "the {field} calls the maintainer by name at {position}" field="$1" position="$position"
  done <<< "$places"
  return 1
}

merge_chain() {
  local pr="$1"
  local base head body flipped n moved=0
  local oid landed
  # the record's depth is the one this verb was started at; each declared step opens a key
  # there, its events stand one deeper, and a verb run as a step three deeper (issues/941)
  local record_depth=${CORPUS_YOGA_NARRATION_DEPTH:-0}
  opening refuses
  export CORPUS_YOGA_NARRATION_DEPTH=$(( record_depth + 1 ))
  pr_open merge "$pr" || return 1
  base="$PR_BASE" head="$PR_HEAD"
  body="$(cd "$REPO_DIR" && send quote pr "$pr" --json body --jq .body)"     || { effect "$(act forge merge): NOT DONE - $(phrase "the body read failed")"; return 1; }
  # The aimed set is read in the aim's one grammar (src/main/cli/forge/aim.py, issues/884): one
  # line per issue, as corpus-yoga forge raise writes them; a line that says the phrase
  # otherwise refuses here, before any enacting step, since the flip could not read it either.
  local aimed
  aimed="$("$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/forge/aim.py" aimed <<< "$body")"     || { effect "$(act forge merge): NOT DONE - $(phrase "the body's aim lines are not in the aim's grammar; the line above names it, and corpus-yoga forge raise writes them (issues/884)")"; return 1; }
  [[ -n "$aimed" ]]     || { effect "$(act forge merge): NOT DONE - $(phrase "the body carries no aim line to flip")"; return 1; }
  # The title is a verbatim COPY of the title of an issue the body aims to
  # complete (issues/479): the should's one home is the issue, main's subject becomes
  # the disposed should, and a non-copy refuses HERE, before any enacting step.
  local title issue_number issue_title copied=0
  title="$(cd "$REPO_DIR" && send quote pr "$pr" --json title --jq .title)"     || { effect "$(act forge merge): NOT DONE - $(phrase "the title read failed")"; return 1; }
  local called=0
  calls_no_one title "$title" || called=1
  calls_no_one body "$body" || called=1
  [[ "$called" == 0 ]]     || { effect "$(act forge merge): NOT DONE - $(phrase "the PR calls the maintainer by name, or could not be checked - the lines above say where; corpus-yoga forge amend writes its body again (issues/1466)")"; return 1; }
  while read -r issue_number; do
    [[ -n "$issue_number" ]] || continue
    issue_title="$(cd "$REPO_DIR" && send quote issue "$issue_number" --json title --jq .title)" || continue
    [[ "$title" == "$issue_title" ]] && copied=1
  done <<< "$aimed"
  [[ "$copied" == 1 ]]     || { effect "$(act forge merge): NOT DONE - $(phrase "the title copies no issue the body aims at (issues/479); retitle the PR as the verbatim copy of the central issue's title")"; return 1; }
  # Every aimed issue's OPEN blockers must be aimed too (issues/482): closing a
  # blocked issue with its stated precondition unmet is what blocked_by
  # exists to prevent, and the refusal lands here, before any enacting step.
  local blocker_rows blocker_number blocker_state
  while read -r issue_number; do
    [[ -n "$issue_number" ]] || continue
    blocker_rows="$(cd "$REPO_DIR" && send quote dependencies "repos/{owner}/{repo}/issues/$issue_number/dependencies/blocked_by" --jq '.[] | [.number, .state] | @tsv')" || continue
    while IFS=$'\t' read -r blocker_number blocker_state; do
      [[ -n "$blocker_number" ]] || continue
      [[ "$blocker_state" == "closed" ]] && continue
      grep -qx "$blocker_number" <<< "$aimed"       || { effect "$(act forge merge): NOT DONE - $(phrase "issues/{issue} is blocked by open issues/{blocker}, which this body does not aim at (issues/482)" issue="$issue_number" blocker="$blocker_number")"; return 1; }
    done <<< "$blocker_rows"
  done <<< "$aimed"
  local standing
  standing="$(status_rows)"     || { effect "$(act forge merge): NOT DONE - $(phrase "refuse-class drift; the standing report above names it")"; return 1; }
  narrate opening "standing report"
  CORPUS_YOGA_NARRATION_DEPTH=$(( record_depth + 3 )) "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/forge/status.py" <<< "$standing"     || { effect "$(act forge merge): NOT DONE - $(phrase "refuse-class drift; the standing report above names it")"; return 1; }
  CORPUS_YOGA_NARRATION_DEPTH=$record_depth opening relocates
  relocate merge || return 1
  oid="$PR_OID" moved="$PR_MOVED"
  # The data gate (issues/541, issues/549, issues/937): corpus-yoga pipeline run, then pipeline
  # collate, at the head being merged, in a detached worktree of its own under tmp/, named for the act - the head's code over
  # this checkout's corpus, reached by link - so that this checkout stands where it stood
  # until the fast-forward, and the faces this process calls are the tree's it read.
  CORPUS_YOGA_NARRATION_DEPTH=$record_depth opening gates
  local gate_wt
  gate_wt="$(gate_worktree "$oid" "$head")"     || { effect "$(act forge merge): NOT DONE - $(phrase "could not open a worktree at {head} for the data gate" head="${oid:0:8}")"; return 1; }
  # The run reaches the terminal once, through the launcher's tee that keeps this record
  # whole (issues/954); the verdict file is read for the failing stages.
  local gate_rc=0 verdict stages gate_verb
  for gate_verb in run collate; do
    verdict="$(scratch_file verdict)"
    narrate opening "pipeline $gate_verb"
    # Under errexit a red pipeline would end the merge here, verdict unwritten (issues/601):
    # the run's status is read from the pipeline, never let veto the line.
    set +e
    # each is recorded whole beneath its item (issues/943): its sections, stages and verdict are
    # the one full account of what the gate ran, and the terminal is no record
    CORPUS_YOGA_NARRATION_DEPTH=$(( record_depth + 3 )) gate_pipeline "$gate_wt" "$gate_verb" 2>&1 | tee "$verdict"
    gate_rc=${PIPESTATUS[0]}
    set -e
    stages="$(sed -n 's/.*usr gate: FAIL - failing stage(s) //p' "$verdict" | head -1)"
    rm -f "$verdict"
    if [[ "$gate_rc" -ne 0 ]]; then
      close_worktree "$gate_wt"
      effect "$(act forge merge): NOT DONE - $(phrase "data gate red at {head} in pipeline {verb} - usr gate FAIL, failing stage(s) {stages} (the record above and the dev gate's report under logs/test/run/ name the findings)" head="${oid:0:8}" verb="$gate_verb" stages="${stages:-unstated}")"
      return 1
    fi
  done
  # The gate regenerates rsc/test/ where the branch's committed artifacts are stale; those
  # files are derived, and the worktree that holds them is disposed of either way.
  if [[ -n "$(git -C "$gate_wt" status --porcelain)" ]]; then
    close_worktree "$gate_wt"
    effect "$(act forge merge): NOT DONE - $(phrase "data gate green at {head} but it left rsc/test/ changed - the branch's committed artifacts are stale; run corpus-yoga test run on it and push" head="${oid:0:8}")"
    return 1
  fi
  close_worktree "$gate_wt"
  say "data gate green at {head}" head="${oid:0:8}"
  CORPUS_YOGA_NARRATION_DEPTH=$record_depth opening flips
  flipped="$("$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/forge/aim.py" flip <<< "$body")"
  printf '%s' "$flipped" | (cd "$REPO_DIR" && send enact edit "$pr" --body-file -)     || { effect "$(act forge merge): NOT DONE - $(if [[ $moved == 1 ]]; then phrase "the flip failed; the body still aims, nothing merged (the relocation stands)"; else phrase "the flip failed; the body still aims, nothing merged"; fi)"; return 1; }
  # The squash is pinned to the head every check above saw; between the flip
  # and here the closes phrasing exists for an instant, and a refused squash
  # restores the body as found (issues/483).
  # The forge's reading of the aim against GitHub's (issues/884): what the squash will close is
  # the PR's closing references, bound by GitHub from the flipped body; where they are not
  # the aimed set, the body is restored and nothing merges - the two readings cannot differ
  # on main. The references settle a moment after the edit, so the read is tried a few times.
  CORPUS_YOGA_NARRATION_DEPTH=$record_depth opening verifies
  local closing
  for _ in 1 2 3 4 5; do
    closing="$(cd "$REPO_DIR" && send quote closing -F "pr=$pr" --jq '.data.repository.pullRequest.closingIssuesReferences.nodes[].number' | sort -n)" || closing=""
    [[ "$closing" == "$(sort -n <<< "$aimed")" ]] && break
    sleep 2
  done
  if [[ "$closing" != "$(sort -n <<< "$aimed")" ]]; then
    printf '%s' "$body" | (cd "$REPO_DIR" && send enact edit "$pr" --body-file -) && say "the body is restored as found - it aims again, nothing closed"
    effect "$(act forge merge): NOT DONE - $(phrase "the forge would close [{closing}] where the body aims at [{aimed}]; nothing merged (issues/884)" closing="$(tr '\n' ' ' <<< "$closing")" aimed="$(tr '\n' ' ' <<< "$aimed")")"
    return 1
  fi
  CORPUS_YOGA_NARRATION_DEPTH=$record_depth opening squashes
  if ! squashed "$pr" "$oid"; then
    if printf '%s' "$body" | (cd "$REPO_DIR" && send enact edit "$pr" --body-file -); then
      say "the body is restored as found - it aims again, nothing closed"
    else
      echo "FAIL: $(phrase "the restore failed too - the body says closes on an unmerged PR; edit it by hand")"
    fi
    effect "$(act forge merge): NOT DONE - $(phrase "the squash refused; nothing merged")"
    return 1
  fi
  landed="$(cd "$REPO_DIR" && send query pr "$pr" --json mergeCommit --jq .mergeCommit.oid)"     || { effect "$(act forge merge): NOT DONE - $(phrase "merged, but the merge commit read failed; converge by hand with git fetch origin && git merge --ff-only")"; return 1; }
  CORPUS_YOGA_NARRATION_DEPTH=$record_depth opening converges
  if ! enact git -C "$REPO_DIR" checkout "$base"     || ! (cd "$REPO_DIR" && send enact fetch)     || ! enact git -C "$REPO_DIR" merge --ff-only "$landed"; then
    effect "$(act forge merge): NOT DONE - $(phrase "merged as {landed}, but this checkout did not converge; the last NOT-done line above names where" landed="${landed:0:8}")"
    return 1
  fi
  # The steps after the fast-forward run the tree the checkout converged on (issues/910): a
  # fresh bash of the new main's forge.sh, sourced as a library, runs conclude below.
  # This process read its forge.sh and report.sh before the squash, and the printer it
  # would call is read from disk at the call, so a merge that changes an interface
  # these steps use would break them here; the new tree runs them as one whole instead.
  bash -c 'source "$1"; conclude "$2" "$3" "$4"' _ "$REPO_DIR/src/main/cli/forge/forge.sh" "$pr" "$landed" "$aimed"
}

# squashed <pr> <head> [<tries> <pause>]: the squash step (issues/931) - gh pr merge, pinned to
# the head every check saw; where its reply is not done, the forge is read back, since a
# reply lost on the wire (pull/930, reading-room, 2026-10-20) follows a squash the forge has
# done. 0 where the forge holds the PR merged, 1 where it still holds it open.
squashed() {
  local pr="$1" oid="$2" tries="${3:-3}" pause="${4:-2}" state
  (cd "$REPO_DIR" && send enact squash "$pr" --squash --match-head-commit "$oid") && return 0
  local _try
  for (( _try = 0; _try < tries; _try++ )); do
    state="$(cd "$REPO_DIR" && send query pr "$pr" --json state --jq .state)" || state=""
    if [[ "$state" == MERGED ]]; then
      say "the squash's reply was lost, and the forge holds pull/{pr} merged - concluded as merged" pr="$pr"
      return 0
    fi
    sleep "$pause"
  done
  return 1
}

# conclude <pr> <squash> <aimed issues, one per line>: conclude the merge - the steps after
# the fast-forward: the cleaner, git's quiet status, each aimed issue's state, the effect -
# run by the forge.sh of the tree merged onto (issues/910). The name is the one contract between
# the tree that merged and the tree merged onto, and does not change.
conclude() {
  local pr="$1" landed="$2" aimed="$3"
  # the chain hands its events' depth down; the record's is one less (issues/941)
  local record_depth=$(( ${CORPUS_YOGA_NARRATION_DEPTH:-1} - 1 ))
  (( record_depth >= 0 )) || record_depth=0
  CORPUS_YOGA_NARRATION_DEPTH=$record_depth opening concludes
  export CORPUS_YOGA_NARRATION_DEPTH=$(( record_depth + 1 ))
  narrate opening "forge clean"
  if ! CORPUS_YOGA_NARRATION_DEPTH=$(( record_depth + 3 )) clean || ! quiet git -C "$REPO_DIR" status; then
    effect "$(act forge merge): NOT DONE - $(phrase "merged as {landed} and this checkout converged on it, but the sweep after it did not complete; the last NOT-done line above names where" landed="${landed:0:8}")"
    return 1
  fi
  # Each aimed issue's state after the squash, read from the forge (issues/735, issues/884): the
  # verdict counts what the forge closed, never what the body promised.
  local closed=() open=() state issue_number
  narrate opening aimed
  while read -r issue_number; do
    [[ -n "$issue_number" ]] || continue
    opening "issues/$issue_number" 2
    state="$(cd "$REPO_DIR" && CORPUS_YOGA_NARRATION_DEPTH=$(( record_depth + 4 )) send query issue "$issue_number" --json state --jq .state)" || state="unread"
    if [[ "$state" == CLOSED ]]; then closed+=("issues/$issue_number"); else open+=("issues/$issue_number"); fi
  done <<< "$aimed"
  export CORPUS_YOGA_NARRATION_DEPTH=$record_depth
  effect "$(act forge merge): DONE - $(merged "$pr" "${landed:0:8}" "${closed[*]-}" "${open[*]-}")"
}

# merged <pr> <squash> <closed issues> <issues left open>: the merge's verdict, naming each aimed
# issue the forge closed and each it did not by its anchor (issues/1044), never only how many.
merged() {
  local did="${3// /, }" unclosed="${4// /, }"
  if [[ -n "$unclosed" ]]; then
    phrase "pull/{pr} squashed as {landed}; did close {closed}; did NOT close {open}; this checkout converged on it" pr="$1" landed="$2" closed="${did:-none}" open="$unclosed"
  else
    phrase "pull/{pr} squashed as {landed}; did close {closed}; this checkout converged on it" pr="$1" landed="$2" closed="${did:-none}"
  fi
}

# The capture is src/main/cli/forge/capture.py's; this face only stamps the deposit.
# The run log (room, head, every gh command, the verdict) is the launcher's tee, as
# for every verb declaring sends or w (cli.py _log_enacting, issues/453).
capture() {
  "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/forge/capture.py" "$(date -u '+%Y-%m-%dT%H%M%SZ')" "$@"
}

[[ "${BASH_SOURCE[0]}" == "${0}" ]] || return 0

case "${1-}" in
  '')        status --stage ;;
  push)      shift; parse_argv forge push "$@"; push "$@" ;;
  clean)     shift; parse_argv forge clean "$@"; clean "$@" ;;
  raise)     shift; parse_argv forge raise "$@"; exec "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/forge/raise.py" "$@" ;;
  amend)     shift; parse_argv forge amend "$@"; exec "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/forge/amend.py" "$@" ;;
  comment)   shift; parse_argv forge comment "$@"; exec "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/cli/forge/comment.py" "$@" ;;
  merge)     shift; parse_argv forge merge "$@"; merge "$@"; exit ;;
  rebase)    shift; parse_argv forge rebase "$@"; rebase "$@"; exit ;;
  capture)   shift; parse_argv forge capture "$@"; capture "$@" ;;
  promote)   shift; parse_argv forge promote "$@"; exec "$REPO_DIR/src/run_python_script.sh" "$REPO_DIR/src/main/corpus.py" promote forge "$@" ;;
  --help|-h) awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' "$0" ;;
  *) parse_argv forge "$1" ;;
esac
