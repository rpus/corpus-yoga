# openResponse schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `cache/pipeline/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

## v1

Validates each staged `stage/data/input/claude/code/published-page/<uuid>/<live>/openResponse.json`, and each
`data/input/claude/code/published-page/<uuid>/<live>/openResponse.json` once promoted: claude.ai's answer to
the request that opens one page Claude Code published, at its live version, as `corpus-yoga browser capture
--provider claude --artifact <uuid>` keeps it, with every field named for a token removed (issues/1264),
judged so that `corpus-yoga browser promote` takes each version into the store beside the versions held
before it (issues/1265). The fields required, and the refusal of a field named for a token, are as the
maintainer ruled in reading-room/claude/c47d8eb9 on 2026-12-13; the file's name, as the maintainer ruled
there on 2026-12-15.

The survey is the two versions held in reading-room on 2026-12-15, captured as `open.json` under
`data/input/claude/code/published/`: `cd7245ba` ("Reason, not the knead") at `1788715024-77cd`, 86
fields, and `3329fd9e` ("Corpus Site Dataflow") at `1789589626-0fb4`, 89 fields. Both carry `ver` equal
to `live`; `history`, two versions and six, newest first; `files`, one, `index.html` as `text/html`;
`title`; `created_at` and `updated_at`; `kind` `authed`; and `liveEntry` `publish`, beside feature
flags and a `serverNow` that differs on every request. Neither holds a field named for a token. v1
requires and types those nine fields, refuses a field named for a token at every depth, and admits
every other field.

Validates both versions surveyed.
