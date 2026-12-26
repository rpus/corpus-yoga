# shellcheck shell=bash
# provider.sh — the shell face of src/main/provider.py's signature() (issues/704): the Signature
# triad the commit hook stamps and every verb's log opens with. Sourced, never run.
#
#   provider_signature <repo-root>   # prints <machine>/<provider>/<session>, or <machine>
#
# The derivation runs the venv's python through src/run_python_script.sh (issues/478), handed
# the root. Where it cannot run, it says why on stderr and returns non-zero: a Signature attests
# what the session's record provides, and a shorter one would attribute the work wrongly
# (issues/1216). The machine alone is the derivation's own answer where no provider's session
# variable is set, never a stand-in for a failed one.
provider_signature() {
  local repo="$1" triad
  triad="$(CORPUS_YOGA_ROOT="$repo" "$repo/src/run_python_script.sh" -c 'import sys; import provider; print(provider.signature())')" || return 1
  [[ -n "$triad" ]] || { echo "provider_signature: the derivation printed no Signature" >&2; return 1; }
  echo "$triad"
}

# provider_unsigned <repo-root>   # prints why nothing may be signed here, or nothing where a machine is bound
#
# What a commit and a forge post ask before they carry a Signature (issues/1361).
provider_unsigned() {
  CORPUS_YOGA_ROOT="$1" "$1/src/run_python_script.sh" -c 'import provider; print(provider.unsigned() or "")'
}
