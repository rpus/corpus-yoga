# exportMetadata schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `cache/pipeline/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

## v1

Validates each staged `stage/data/input/claude/chat/exported-doc/<uuid>/<version>/exportMetadata.json`,
and each `data/input/claude/chat/exported-doc/<uuid>/<version>/exportMetadata.json` once promoted: the
capture's record of one version's export, which `corpus-yoga browser capture --provider claude
--artifact <uuid>` writes from the Claude Docs connector's export answers (issues/1276) - the session
that exported the Doc and, for each tab, the Markdown file's name, the tab's revision and size, the
export's notes, and each drawing the tab embeds. Each tab's Markdown is the `<tab>.md` beside it.
Judged so that `corpus-yoga browser promote` takes each version into the store (issues/1277).
Proposed in issues/1277's ledger and ruled by the maintainer in reading-room/claude/c47d8eb9 on
2026-12-15.

The survey is the two versions staged in reading-room on 2026-12-14. Each tab carries its
revision - 34 and 7 for the Noh Doc's two tabs, 12 for the Cayley-Dickson Doc's one - and its
notes: a date chip and a mention chip kept as text in the Cayley-Dickson Doc's tab and in the
Noh Doc's Tab 1, which also keeps a ref chip as text and drops one embedded widget, replaced by
a placeholder line. The capture keeps that widget's drawing, the stage plan `d21a4df7-1167`, at
`widget/d21a4df7-1167.jsx` and `img/d21a4df7-1167.png`, and names both files in the tab's embeds.

v1 admits a construct kept as text, whatever it is, since its text is in the Markdown. It admits
a dropped construct only where it is a widget, and refuses any other by name; a kind of note other
than these two fails, so that no construct the export lost passes unsaid. Each embed names its
code at `widget/<id>.jsx` and its picture at `img/<id>.png`. That each dropped widget has an embed,
and each embed both files, is the capture's to hold: it fails a tab whose export dropped more
drawings than its outline names, and one whose drawing's code or picture the session did not read.

Validates both versions surveyed.
