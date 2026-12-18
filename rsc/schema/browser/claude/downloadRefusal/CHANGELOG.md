# downloadRefusal schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `cache/pipeline/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

## v1

A download refusal: the answer claude.ai gave when a capture asked for a revision it no longer serves, kept with the address asked
and when. `corpus-yoga browser capture --provider claude` writes one for a file Claude presented in a chat at
`stage/data/input/claude/chat/download-refusal/<chat uuid>/<stem>-v<n><ext>.txt` (issues/1270), and one for a version of a page
a Claude Code session published at `stage/data/input/claude/code/download-refusal/<session uuid>/<stem>-v<n><ext>.txt`
(issues/1286); `corpus-yoga browser promote` takes each into `data/input` (issues/1300), as the maintainer ruled in
reading-room/claude/c47d8eb9 on 2026-12-17.

v1 restricts nothing: its keywords are annotations alone, so it admits every file, and the validator reads none
of its bytes. The family records the route by which a chat's file, or a page's version, is found lost.
