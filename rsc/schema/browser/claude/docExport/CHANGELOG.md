# docExport schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `cache/pipeline/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

## v1

Validates each staged `stage/cache/pipeline/claude/chat/exported-doc/<uuid>/<version>/docExport.json`, and
each `cache/pipeline/claude/chat/exported-doc/<uuid>/<version>/docExport.json` once promoted, which
`src/main/browser/claude/doc_export.py` builds from the version's `export.json` and the files beside it,
`stage/data/input/claude/chat/exported-doc/<uuid>/<version>/` when staged: what the version's
Markdown export kept of each tab (issues/1277). A tab's Markdown is not
always the whole tab, and judging a version reads the export's notes rather than pass the
Markdown as the whole Doc. Proposed in issues/1277's ledger and ruled by the maintainer in
reading-room/claude/c47d8eb9 on 2026-12-15.

The survey is the two versions staged in reading-room on 2026-12-14. Each tab's export carries
its revision - 34 and 7 for the Noh Doc's two tabs, 12 for the Cayley-Dickson Doc's one - and its
notes: a date chip and a mention chip kept as text in the Cayley-Dickson Doc's tab and in the
Noh Doc's Tab 1, which also keeps a ref chip as text and drops one embedded widget, replaced by
a placeholder line. The capture keeps that widget's drawing, the stage plan `d21a4df7-1167`, at
`widget/d21a4df7-1167.jsx` and `img/d21a4df7-1167.png` (issues/1276).

v1 admits a construct kept as text, whatever it is, since its text is in the Markdown. It admits
a dropped construct only where it is a widget paired with a drawing whose code and picture the
version holds, and refuses any other by name. A kind of note other than these two fails, so that
no construct the export lost passes unsaid.

Validates both versions surveyed.
