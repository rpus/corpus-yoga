# presentedFile schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `cache/pipeline/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

## v1

A presentation: a revision of a file Claude handed over in a claude.ai chat. A `present_files` tool call's result names it as a
`local_resource`, or a `SendUserFile` result as `file_deliveries`, each with its uuid; the n-th revision of a
name is kept at `<stem>-v<n><ext>`. `corpus-yoga browser capture --provider claude` fetches it from the account's
organization's files request (issues/1247) into `stage/data/input/claude/chat/presented-file/<chat uuid>/`, which
`corpus-yoga browser promote` takes into `data/input/claude/chat/presented-file/` (issues/1300), as the maintainer
ruled in reading-room/claude/c47d8eb9 on 2026-12-17.

v1 restricts nothing: its keywords are annotations alone, so it admits every file, of any kind, and the
validator reads none of its bytes. The family records the route by which a chat's file arises.
