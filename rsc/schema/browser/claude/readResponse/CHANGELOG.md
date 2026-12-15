# readResponse schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `cache/pipeline/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

## v1

Validates each staged `stage/data/input/claude/chat/exported-doc/<uuid>/<version>/readResponse.json`, and each
`data/input/claude/chat/exported-doc/<uuid>/<version>/readResponse.json` once promoted: the read answer of the
Claude Docs connector for one version of a Doc, as `corpus-yoga browser capture --provider claude
--artifact <uuid>` keeps it, with every field named for a token and every URL's query removed
(issues/1276), judged so that
`corpus-yoga browser promote` takes each version into the store beside the versions held before
it (issues/1277). Proposed in issues/1277's ledger and ruled by the maintainer in
reading-room/claude/c47d8eb9 on 2026-12-15.

The survey is the two versions staged in reading-room on 2026-12-14: `51d42229` ("Orpheus.
Eurydike. Hermes - a Noh in the making") at `rev-34.7-pub-2`, and `9c6974d8` ("Where the
Cayley-Dickson identity hierarchy stops") at `rev-12`. Both carry `name`, `artifact` - its
`slug` the uuid the version's folder is named by, beside `ws`, `org`, `bound` and `creator` - and
`tabs`, two and one, each with a `name` and an `order` (`a0`, `a1`; `V`), by an id of eight hex
digits, a hyphen and four; the Noh Doc also carries `display`. v1 requires the name, the slug and
the tabs, types each tab's id, name and order, and admits every other field at every level, as
the maintainer ruled for what Claude Code published on 2026-12-13: the connector's answer
changes without notice.

The bulk export holds the same artifact in its artifacts family (`rsc/schema/export/claude/artifacts`),
by an `id` equal to this answer's `artifact.slug`. `rsc/metamodel/join.csv` holds the
conversation families' columns alone, so the counterpart is stated here, not there.

Validates both versions surveyed.
