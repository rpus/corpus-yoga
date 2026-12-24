# shellcheck shell=bash
# provider.sh — the shell face of src/main/provider.py's signature() (issues/704): the Signature
# triad the commit hook stamps and every verb's log opens with. Sourced, never run.
#
#   provider_signature   # prints <machine>/<provider>/<session>, or <machine>
#
# The derivation runs the venv's python through src/run_python_script.sh (issues/478), under the
# root its caller was handed, CORPUS_YOGA_ROOT. Where it cannot run, it says why on stderr and returns non-zero: a Signature attests
# what the session's record provides, and a shorter one would attribute the work wrongly
# (issues/1216). The machine alone is the derivation's own answer where no provider's session
# variable is set, never a stand-in for a failed one.
provider_signature() {
  local triad
  triad="$("$CORPUS_YOGA_ROOT/src/run_python_script.sh" -c 'import sys; import provider; print(provider.signature())')" || return 1
  [[ -n "$triad" ]] || { echo "provider_signature: the derivation printed no Signature" >&2; return 1; }
  echo "$triad"
}
