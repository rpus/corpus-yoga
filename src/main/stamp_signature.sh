#!/usr/bin/env bash
# stamp_signature.sh — what the prepare-commit-msg hook runs: stamp each commit with its
# drafting SIGNATURE, and strip the volatile model co-author. This header is the
# grammar's ONE home — this file implements it, so nothing restates it elsewhere.
#
#   Signature: <machine>/<provider>/<session>      (a declared provider's session drafted it)
#   Signature: <machine>                           (no declared session in the environment)
#
# machine  — this machine's binding (machine-name.txt, its self-name), read at
#            commit time. The concrete axis, not the "room" metonym. A checkout that
#            binds none signs nothing: its commit is refused (issues/1361).
# provider — the AI provider that drafted it, a row of the provider registry
#            (rsc/provider/providers.csv) - the outer corpus identity coordinate, so a
#            signature reads like a corpus path.
# session  — the agent session id (uuid8) that drafted it, read from the variable the
#            provider's row declares (CLAUDE_CODE_SESSION_ID for claude); a row that
#            declares no variable is never attested, since nothing was observed.
#            It is the JOIN KEY into the captured session corpus
#            (data/input/<provider>/code/machine-transport/), a join corpus-yoga agent
#            list-drafters holds (issues/631); the MODEL that did the work
#            is DERIVABLE from it (corpus-yoga agent list-models), accurately and plurally — so it
#            is never asserted here. This retired `Co-Authored-By: <model>`.
#
# Attest ONLY what the environment positively provides: absence of a session is not
# evidence of a human (another tool, a bot, a scrubbed env all read the same), so the
# second form claims the machine and nothing whatever about the drafter. The registry
# is the only source of provider names: a variable no row declares attests nothing.
#
# The git AUTHOR stays the human: they own what lands; the signature records who
# DRAFTED it — the same split as "curation is capture by a user" (rsc/CALCULUS.md).
#
# MULTIPLE SIGNATURES. git parses trailers only in a message's LAST paragraph, so:
#   - co-drafting ONE commit (a second agent amends/cherry-picks/rebases it; each hook
#     run adds its line to the same block) -> every signature is a parsed trailer;
#     addIfDifferent admits a distinct line, never a duplicate. This is the clean case.
#   - separate commits squashed -> the messages concatenate, so only the LAST signature
#     parses; earlier ones survive as body text. A fair hint the PR was not atomic.
# And none of it reaches main unless the forge composes the squash body from the commit
# messages: squash_merge_commit_message, declared in src/main/cli/forge/forge.csv and reconciled by
# src/main/cli/status/status.sh. Under PR_BODY the message — trailers and all — is discarded whole.
#
# `corpus-yoga test install-hook` installs the hook as a copy of rsc/test/prepare-commit-msg-hook.sh,
# which runs this file from the committing tree, beside the pre-commit hook.
#
# A Signature that cannot be derived refuses the commit, saying why (issues/1216): a commit signed
# with less than its session would be attributed wrongly, and a refused one is made again once the
# cause is mended. Merges and squashes, which assemble their own message, are not stamped.

msg_file="${1:-}"; source_type="${2:-}"
[[ -n "$msg_file" && -f "$msg_file" ]] || exit 0
# merges and squashes assemble their own message; do not stamp them
case "$source_type" in merge|squash) exit 0 ;; esac

# the repository root, as git hands what it starts: the committing tree, a worktree's own where the
# commit is made in one (issues/1173, issues/1216); and handed on to what this runs
refuse() { echo "prepare-commit-msg: NOT DONE - $1; the commit is refused" >&2; exit 1; }
repo="$(git rev-parse --show-toplevel)" || refuse "no git work tree holds this commit"
export CORPUS_YOGA_ROOT="$repo"

# The triad is derived in one place, src/main/provider.py's signature() (issues/704): the
# machine from machine-name.txt, the provider from the first row of the registry
# (rsc/provider/providers.csv) whose declared session variable this environment carries,
# the session as that variable's first eight characters - and the machine alone where no
# row's variable is set. Every verb's log opens with the same triad (src/main/provider.sh),
# so a log and a commit carry one key. The derivation runs the venv's python through
# src/run_python_script.sh (issues/478); where that cannot run the commit is refused, as the
# header rules, whatever the cause.
# shellcheck source=src/main/provider.sh
source "$repo/src/main/provider.sh" || refuse "src/main/provider.sh could not be read"
triad="$(provider_signature "$repo")" || refuse "the Signature could not be derived - the line above says why"
unsigned="$(provider_unsigned "$repo")" || refuse "the machine binding could not be read - the line above says why"
[[ -z "$unsigned" ]] || refuse "$unsigned"
signature="Signature: $triad"

# A message handed to git by -m or -F is refused where its prose calls the maintainer by name
# (issues/1466). One written in the editor does not exist yet when this hook runs, and one that a
# rebase replays stands already: refusing it would halt the rebase.
if [[ "$source_type" == message && ! -d "$(git rev-parse --git-path rebase-merge)" && ! -d "$(git rev-parse --git-path rebase-apply)" ]]; then
  checked=0
  places="$("$repo/src/run_python_script.sh" "$repo/src/main/cli/forge/post.py" < "$msg_file")" || checked=$?
  case "$checked" in
    0) ;;
    3) echo "prepare-commit-msg: the message was not checked for the maintainer's name, which nothing here says" >&2 ;;
    *) [[ -n "$places" ]] || refuse "the message could not be checked for the maintainer's name - the line above says why"
       refuse "the message calls the maintainer by name at ${places//$'\n'/; }" ;;
  esac
fi

# The registry's rows, rendered one per line with the fields separated by the ASCII unit
# separator, so this hook parses no csv: the bot co-author patterns to strip.
rows="$("$repo/src/run_python_script.sh" -c 'import provider; print(provider.lines())')" \
  || refuse "the provider registry could not be read - the line above says why"
bot_filter=''
while IFS=$'\x1f' read -r provider _session_var _live bot _note; do
  [[ -n "$provider" ]] || continue
  [[ -n "$bot" ]] && bot_filter="${bot_filter:+$bot_filter|}$bot"
done <<< "$rows"

# Strip the model co-authors the registry declares, each anchored on its harness's bot
# e-mail — the invariant part, stable across model renames, and the only thing that
# reliably marks a machine line. A human co-author stays, even one named Claude
# (Claudette, Claude Debussy). Then git places the signature in the trailer block;
# addIfDifferent keeps it idempotent across amend while still letting distinct
# signatures accumulate.
if [[ -n "$bot_filter" ]]; then
  stripped="$(grep -viE "^Co-Authored-By: (${bot_filter})" "$msg_file" 2>/dev/null || true)"
else
  stripped="$(cat "$msg_file")" || refuse "the commit message could not be read"
fi
processed="$( { printf '%s\n' "$stripped"; } \
  | git interpret-trailers --if-exists addIfDifferent --trailer "$signature" )" || refuse "git interpret-trailers could not place the Signature"
[[ -n "$processed" ]] && printf '%s\n' "$processed" > "$msg_file"
exit 0
