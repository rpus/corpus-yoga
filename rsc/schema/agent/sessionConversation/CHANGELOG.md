# sessionConversation schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `tmp/cache/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

## v3

Minted 2027-01-01 in reading-room so that a turn no person wrote is not called human
(issues/1464).

Evidence, reading-room's 63 session logs, held and live, on 2027-01-01, each user record that
projects a turn counted once:

- 7401 have an `origin`: 6548 of kind `human` and 853 of kind `task-notification`. Every turn
  that begins as a task's notice has the second.
- 116 have `isCompactSummary` true: 83 summaries of a long session, and 33 that begin with
  artifact content.
- 456 prompts of a person's hold, beside what was typed, a text block that is whole an element
  named `ide_opened_file`, 406, or `ide_selection`, 50: what the editor held, which Claude Code
  writes. None holds such an element within another block. Each is a turn of the harness's,
  before the prompt's, and has no uuid, the record's being the prompt's.
- 1874 have neither. 1682 of these have a `permissionMode`, and none of those begins as a note
  of Claude Code's own; 1671 are from before 2.1.210, the first version seen to write an
  `origin`, and 11 are later. 192 have no `permissionMode`, of every version: 150 that begin
  `[Request interrupted`, 23 that hold a slash command and 19 its output.

That `permissionMode` marks a submitted prompt is a reading of those records. A prompt a
person submitted that has no `permissionMode`, or a note of Claude Code's own with one and no
`origin`, would contradict it.

### Replaces

v2

#### Restricted

- `SessionConversation` requires `unattributed`, how many turns have a record that does not
  say who wrote them, by the role each was read as. Every projection is rewritten by its
  provider's `project_conversation.py` on the run that brings this version.

#### Relaxed

- `Message.role` admits `harness`, for a turn the harness wrote itself.

#### Refactored

- The family description and `Message.role` say what each role is. No validation effect.

## v2

Minted 2026-09-17 on home-room so that a gemini code session projects into this family
beside claude's (issues/635). Validates the projections of the two captured Antigravity
sessions, home-room's 5bb62af7 (2 turns) and reading-room's a821b300 (227 turns), and every claude
session as before.

### Replaces

v1

#### Restricted

- `SessionConversation` requires `provider`, the provider whose harness recorded the
  session, and `harness`, that harness's name: a conversation says whose it is, and the
  render reads both from it and from nowhere else. Every projection is rewritten by its
  provider's `project_conversation.py` on the run that brings this version.

#### Relaxed

- `Message.uuid` is optional. A claude record carries a uuid; an Antigravity step carries
  none, its step indices repeating where the harness resumed the session, so a gemini
  turn is anchored in the corpus by role and count, as a gemini chat's turns are.

#### Refactored

- The family description (v2, in place) names the markdown family by its key since the pipelines are named for their nouns, 2026-11-10, `browser/markdownConversation` (issues/1047). No validation effect.
- A description that names the table of shared types (in place) names it where it now stands, `rsc/metamodel/join.csv`, since 2026-11-10 (issues/1047). No validation effect.
- The family description names no one provider: what projects is each provider's own rule,
  stated in its `project_conversation.py`; claude's follows as before. The corpus root reads
  `data/output/markdown/<provider>/code/conversations/`. No validation effect.
- `title`, `session_id`, `created`, `last_activity` and `Message.timestamp` say what each
  is for either provider: the title's source, the name the harness stores the session
  under, and timestamps to the harness's own precision (claude milliseconds, gemini
  seconds). No validation effect.

## v1

Inaugural version, minted 2026-07-11 from the six local sessions (two projects).
The family models a session read as TALK: `project_conversation.py` projects each
converted session (`session.json`, the `session` family's datum) to a
`conversation.json` beside it — user and assistant records only (no sidechains,
no meta records, no tool-result carriers), each reduced to its visible text; a
record whose projection is empty contributes no turn. Roles use the corpus
vocabulary (`human`/`assistant`, matching `browser-captures/markdownConversation`)
because this shape is the projection source for the session corpus render under
`output/markdown/claude/code/conversations/`.

Evidence notes:

- `title` — every observed local session carries an ai-title; `''` is reachable
  by construction (a session never titled) and legal.
- `messages` — non-empty in all six observed sessions; empty is reachable by
  construction (a session that is all tool work) and legal, so no `minItems`.
- `Message.content` — `minLength: 1` by construction: an empty projection
  contributes no turn at all.
- `created` / `last_activity` — ISO 8601 with milliseconds and `Z` in every
  observed record; carried as plain strings (the format is described, not
  pattern-enforced, pending a survey of non-turn record timestamps).

### Open questions

- Whether any real session projects to zero messages (all observed have talk).
- Whether `thinking` blocks should ever project (currently working-not-talk,
  like tool blocks; the session family retains them in full).

#### Refactored

- `SessionConversation` and `.uuid` descriptions (v1, in place) — the render path re-rooted
  `output/markdown/claude/code/conversations/` → `data/output/…`, and the cache reference
  `cache/` → `tmp/cache/`, for the four-root migration (pull/20), which `rsc/schema/` was
  excluded from sweeping. No validation effect.
