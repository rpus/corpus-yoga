# suggestedRevision schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `cache/pipeline/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

## v1

A suggestion: a copy of a file from a claude.ai chat that the person saved, put by hand into
`data/input/claude/chat/suggested-revision/<chat uuid>/` at `<stem>-v<n><ext>`, the revision it is
suggested to be, beside a `README.md` that says why. No capture writes it. `corpus-yoga pipeline
collate` copies it into `data/output/claude/chat/suggested-revision/<chat>/` (issues/1348), as the
maintainer ruled in reading-room/claude/c47d8eb9 on 2026-12-22.

v1 restricts nothing: its keywords are annotations alone, so it admits every file, of any kind, and the
validator reads none of its bytes.
