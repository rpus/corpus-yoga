# uploadedFile schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `cache/pipeline/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

## v1

An upload: a file the person attached to a message of a claude.ai chat. The record names it in the message's `files`, by its
`file_name`, with the address that serves it - the document original where one is, else the image preview -
and `corpus-yoga browser capture --provider claude` fetches it into
`stage/data/input/claude/chat/uploaded-file/<chat uuid>/<file name>`, which `corpus-yoga browser promote` takes into
`data/input/claude/chat/uploaded-file/` (issues/1300), as the maintainer ruled in reading-room/claude/c47d8eb9 on
2026-12-17.

v1 restricts nothing: its keywords are annotations alone, so it admits every file, of any kind, and the
validator reads none of its bytes. The family records the route by which a chat's file arises.
