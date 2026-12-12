# artifacts schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `tmp/cache/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

## v1

The file the `frames` archive of a bulk export unpacks to, `artifacts/artifacts.json`: one
object whose `artifacts` array lists the account's claude.ai artifacts, each by its metadata.
The export's validation enumerates a batch's files and validates each one whose name matches a
family, so before this family the file reached the store unvalidated (issues/1248).

Minted from the union reading-room held on 2026-12-12: one datum, the bulk export of
2026-12-08, holding 4 artifacts - 2 of `type` `code` and `kind` `artifact`, 2 of `type`
`claude_docs` and `kind` `page`, all `private`, every count 0, each `link` decoding in
base58 to its `id`. The maintainer ruled each decision on issues/1248: every key required and
no other admitted; `type`, `kind` and `visibility` closed over the observed values; timestamps
as observed, with no fractional seconds; `artifacts` may be empty.
