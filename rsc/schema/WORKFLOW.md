# Schema change workflow

This document covers the end-to-end process for adding or changing a versioned schema.
Follow it in order. Pre-commit will catch most omissions, but `join.csv` review
(step 4) is a manual judgement call that automation cannot enforce.

A mint's data evidence - validation logs, observed values, the failing datum's
shape - comes from the usr room's runs; the build and its gate are hermetic. An
agent minting a version needs the evidence, never the corpus: what travels into
a PR is the anchored observation, not the data it observes.

---

## When to create a new version

Mint `vN+1.json` - rename `vN.json` in place (`git mv`) and edit it; the latest
version is the schema and the rest history (issues/557), so no other version file
exists in the family - when a datum of the union fails vN.

The union is what stands once the stage is promoted and the store's duplicates are
disposed: for each unit, the staged copy where the promote's relation (`relation` in
`src/main/corpus.py`) lets it replace the held one, the held copy where the relation
refuses, each copy where only one tier holds it - and no held copy that another unit
contains by its kind's measure (an export's atoms, `src/main/export/atoms.py`, held whole
within a later export; `held_twice` in `src/main/corpus.py` names it). Every datum of the
union passes v{N+1}; a held copy the stage supersedes is no datum of it (issues/1223).

A mint is two acts, in order. Step 2 decides, from the union, what v{N+1} says. Step 3
classifies each syntactic change of the diff from vN to v{N+1}, by the one table there.

Purely **refactored** changes (no validation effect) can go directly into the current version;
document them in the CHANGELOG narrative under `#### Refactored`, naming the vintage in prose.
A change to annotations alone - the keywords the grammar
`rsc/rpus/grammar/JSONSchema/draft04.g4` names in its `annotation` rule, `title` and
`description` among them, the schemas `definitions` holds excepted - admits what the version
admitted, and the promotion licence (`src/main/corpus.py`) holds a verdict at the reworded
version as one at origin/main's; any other refactor licenses its verdicts only once it merges.

That entry goes under the heading of **the latest version** - the one file the family
holds; an edit to content that older versions also carried names them in prose. The
sections run newest-first, so appending to the
end of the file files the note under the *oldest* version instead: done wrongly in three of
five families during the 2026-07-23 re-rooting, and caught only by checking placement
afterwards. Some families pre-seed the section with `None.`; fill that rather than adding a
second `#### Refactored` under the same version. The `RichLink.source` entry in
`rsc/schema/export/claude/conversations/CHANGELOG.md` is the worked precedent: what changed,
in which versions, "No validation effect", and what was deliberately left untouched.

If a datum of the union fails validation against the current latest version, that is the
signal to create a new version. Run the item-level validate command from the `corpus-yoga test run` fix
hints to see the exact error before changing the schema.

---

## What here is live text, and what is frozen

This directory holds two kinds of prose, and they take opposite treatment when the world
moves under them — a root migration, a renamed tier, a retired command:

- **Never edited: validating content, in any version.** Enums, required fields, types — a
  superseded version must keep accepting and rejecting exactly what it did, or the vintage
  it records stops being a fact. This is why the `RichLink.source` anonymisation left the
  closed site enums of v11 and earlier untouched while rewording the descriptions above them.
- **Frozen by intent: CHANGELOG version entries.** "stages to cache/dashboard and promotes to
  output/dashboard/. Minted 2026-07-10" is a true sentence about 2026-07-10 and a false one
  about today; correcting it would falsify the record the entry exists to keep.
- **Live: the CHANGELOG preamble and the current version's `description` fields.** The
  preamble above the version history (the shared "each datum directory under `cache/`
  carries a `matrix.md`" line) and the current descriptions state present mechanics, so a
  stale one is simply wrong. Correcting it is `#### Refactored` work per the rule above.
- **Judgement: a superseded version's prose.** Precedent runs both ways. `RichLink.source`
  was reworded in place across v12 and v13 because a repo-wide policy — anonymisation once
  the user-specific matrices moved out of the repo — made the old text wrong to keep
  standing. The 2026-07-23 re-rooting did the opposite, leaving superseded descriptions
  naming pre-migration roots as the record of their vintage. The question to ask is whether
  the old text is *misleading* or merely *dated*: a path that has moved is dated, and a
  sentence that would now leak or deceive is misleading.

This distinction carries weight because **this directory is excluded from automated path
sweeps** — the four-root migration held it in `SWEEP_SKIP_PREFIXES`, rightly, since a sweep
cannot tell a frozen sentence from a live one. The cost is that the live half must be updated
by hand and nothing will remind you: that migration left this file's own commands naming an
`input/` root that no longer existed, and the six broken invocations were found by reading,
not by any check.

When writing a CHANGELOG entry about a path that has moved or gone, **do not quote the old
path as a code span**. `xref` reads a backticked path as a live reference, finds it missing,
and the gate vetoes the commit. Describe the change instead — "gained the `data/` root (now
`data/output/indexing/…`)" rather than the old path in backticks beside the new one.

---

## Naming a new family

Family names carry type information — the number is the shape, not a style
accident: a **plural** family validates an *array of units* (`conversations`:
the bulk export's whole array), a **singular** family validates *one unit*
(`apiConversation`, `sessionConversation`, `markdownConversation`, `session`).
Read `users` as "the array the export's users.json holds",
`sessionConversation` as "one conversation projected from one session".

## Step-by-step

### 1. Survey the union

```bash
corpus-yoga pipeline run browser data/input/claude/chat/API-capture/<uuid>
corpus-yoga pipeline run export  data/input/claude/chat/bulk-export/<batch>
corpus-yoga pipeline run agent   data/input/claude/code/machine-transport/<machine>/<project>
```

(agent converts each `.jsonl` before validating, so its runnable item is the project.)

Read the validation log in `cache/pipeline/run/<provider>/<channel>/<capture>/<unit>/validation/<schema>/vN.log` - the unit's own input address under `cache/pipeline/run/`.

A log, and the rehearsal's record, hold one fault per datum: the validator stops at the
first. The survey holds every fault of every datum of the union - each fault admitted in a
scratch copy of vN and the union validated again, until none remains - and anchors each
shape it finds: the room, the date, the unit, the path, how many datums carry it, and the
values they hold.

### 2. Mint the new schema version

This is the ONE mint, for every family; what differs per family is where the new
content comes from (a failing datum; for the house factoring, the reference
snapshot of step 5), never a second procedure. An upstream reference project under
`rsc/reference/` does not mint: it holds every lineage upstream publishes, brought
in by a commit from what `corpus-yoga reference fetch` recorded, and a lineage's
change is a section of its own changelog
(step 5).

```bash
git mv rsc/schema/<family>/vN.json rsc/schema/<family>/v{N+1}.json
```

Before editing, decide what `v{N+1}.json` says about each shape the survey found:

- **presence** - required where every datum of the union carries the field, optional
  where some datum lacks it;
- **domain** - a closed enum of the observed values, so that a new value fails loudly, or
  an open type where the values are free text, identifiers or measures;
- **cardinality and nullability** - an empty list, a null, a minimum or a maximum, each
  as the union holds it;
- **reading** - what the field means, stated as a reading with what would contradict it.

The assistant proposes each decision, anchored to the survey, in the mint's issue, and the
maintainer rules. Edit `v{N+1}.json` to say what was decided, and nothing else. The old
version's content is git history; its narrative stays in the CHANGELOG. Then
**diff against the parent and read the diff** - the rename shows as one, the edit
as the change:

```bash
git diff -M HEAD -- rsc/schema/<family>/
```

The diff IS the change: it should read as exactly what the CHANGELOG narrative
will say, and nothing else. Anything extra — re-escaped strings, re-indentation,
reordered keys — means the edit did more than the change, however it happened.

Run the repairs after editing - the BFS order of the definitions among them - then all
diagnostics, to catch principle violations:

```bash
corpus-yoga test run --fix   # each failing principle's repair, src/test/dev/repairs/<principle>.py
corpus-yoga test run         # will flag failing diagnostics in check_versioned_schema_diagnostics
```

A definition the root does not reach is declared, never tolerated:
`structure.all_definitions_reachable` reads `unreachable.csv` (name, reason)
beside the family's version file and fails on an undeclared unreachable
definition, on a declared name the root reaches, and on a declared name that is
no definition. `rsc/schema/export/claude/conversations/unreachable.csv` declares
the three API tool inputs no export has carried;
`rsc/schema/mcp/2026-07-28/mcpMessage/unreachable.csv` the result union no message
carries (issues/588).

### 3. Validate and register

Re-run the pipeline to generate validation logs for the new version:

```bash
corpus-yoga pipeline run browser
corpus-yoga pipeline run export
corpus-yoga pipeline run agent
```

A datum the latest version refuses is, from issues/687, a datum the room has staged and
cannot promote: the capturing noun's bare status names it, and the mint is tested over the
room's stage before the merge that licenses its promotion - `corpus-yoga pipeline run --stage-rehearsal`
runs the checkout's own code over the stage, laid out as the checkout is
(src/main/tier.py) and records what it saw and judged as stage/rehearsal.json
(src/main/rehearsal.py), so the run above is that one over the staged units.

Validation runs each datum against its family's LATEST version only - the latest
version is the schema, the rest is this file's history (issues/557) - and renders the datum's
machine-local validation matrix: a `matrix.md` in the datum's directory under `cache/`,
one verdict per family, beside its `validation/` log, written by `validate_versions.py` via
the shared renderer `src/validation_matrix.py` whenever the log changes, so it can never
lag it. Older `vN.log` files a previous run left there are history: nothing reads them. Git-ignored, because which data sits on which
machine is a local fact; the committed CHANGELOG.md beside the schema records only the
version *narrative*. To re-render every matrix without revalidating, e.g. after a renderer
format change:

```bash
corpus-yoga pipeline render <pipeline>
```

Whether every datum validates at its families' latest versions, each matrix agrees with
those logs, and every input entry has validation output is the data gate's judgment, not
the commit gate's (issues/535, issues/557): `corpus-yoga pipeline audit`
(`src/main/validation_audit.py`), which the collate also performs as its corpus step -
a violated property is a FAIL atom in the run log, and the version it names is owed here.

Add a `## v{N+1}` narrative section to the CHANGELOG: intro narrative first, then a
single `### Replaces` heading whose body is the predecessor's bare version, `v<N>` -
never a link, since the predecessor's file no longer exists - then the change
categories nested under it as constant-titled h4s: `#### Restricted`, `#### Relaxed`,
`#### Refactored`. State which data it now validates. A family's first section, `v1`,
replaces nothing and holds no `### Replaces`; `schema.changelog_replaces` holds the form.

Each syntactic change of the diff from vN to v{N+1} is one entry, under the one category
this table gives it. The table is the categories' one home: a change it holds no row for
gains its row here, in the same PR as the mint that makes it.

| the change in v{N+1} | category |
|---|---|
| `properties` gains a key, on an object with `additionalProperties: false` | Relaxed |
| `properties` gains a key, on an object that admits additional properties | Restricted |
| `properties` loses a key, on an object that admits additional properties | Relaxed |
| `required` gains a name | Restricted |
| `required` loses a name | Relaxed |
| `enum` gains a value | Relaxed |
| `enum` loses a value | Restricted |
| `type` gains a type | Relaxed |
| `type` loses a type | Restricted |
| `anyOf` gains a branch | Relaxed |
| `oneOf` gains a branch that overlaps no branch it held | Relaxed |
| `oneOf` gains a branch that overlaps a branch it held - a datum matching both now fails | Restricted |
| `minItems`, `minLength` or `minimum` lowered or removed; their maxima raised or removed | Relaxed |
| `minItems`, `minLength` or `minimum` raised or added; their maxima lowered or added | Restricted |
| `pattern` added or narrowed | Restricted |
| `pattern` removed or widened | Relaxed |
| a definition added or changed that the root reaches only through a change above | none of its own: the change above is the entry |
| an annotation alone - `title`, `description` and the rest of the grammar's `annotation` rule | Refactored |

`Restricted` / `Relaxed` / `Refactored` are the PR template's fractures / features /
fixes - semver's major / minor / patch. A key a datum must newly carry, under
`additionalProperties: false`, is two changes and two entries: `properties` gains it, a
relaxation, and `required` gains it, a restriction. Versions are observations of eras:
new-era data is data vN "now happens to reject", never data vN "rejected".

For a Restriction, also state its **materiality**: material means some datum of the union
that passed vN fails v{N+1} - name what is excluded and where it rests, and decide at the
mint what becomes of it: re-capture, re-model, or rule it out (issues/557), never left to
a log of vN. A held copy the stage supersedes is no datum of the union, so it makes no
restriction material. Non-material means every datum of the union passes both, and the
tightening bites only futures - mark the section `#### Restricted (non-material)` and
say what would now fail by name. A closed enum minted from a survey is the
typical non-material case (session v9, `ModelId`: no observed record excluded;
a new model id now fails loudly instead of sliding through a bare string). The
distinction tells a reader whether upgrading re-classifies any existing data or
only sharpens the frontier.

### 4. Review join.csv  ← **do not skip**

Machines now hold part of this step: `identical`/`snake_cased` edges are re-verified
structurally and falsified ones FAIL every `corpus-yoga metamodel` / pipeline run, as do
always-null claims the corpus has outgrown, and one-sided claims about a field the bulk export
and the API capture of one chat both hold at one place, and `same_value` claims a datum of
such a chat breaks (`rsc/metamodel/join_kinds.csv` states each kind's claim class and who
re-verifies it). The dev gate refuses a one-sided row whose field
another family declares under the same definition name. What stays yours is what no scan can
do: recognizing a counterpart under another FIELD name, judging relationships, and the coupling
foresight of step 3 below.

Whose duty (the maintainer's ruling, 2026-08-24): the assistant performs this
review at every schema mint as a matter of course - machine-checkable drift is
proposed by the machine, judgment cells are proposed by the assistant, and the
maintainer vets the proposals in the PR. A mint whose PR carries no join
review is incomplete.

Open `rsc/metamodel/join.csv` and:

1. **Pointers name no versions** — every cell is a versioned FAMILY DIR relative
   to the repo root (`rsc/schema/export/claude/conversations#/definitions/…`,
   `rsc/schema/agent/claude/session#/definitions/…`, `rsc/reference/mcp#/$defs/…` -
   each fragment spelling the container its family's latest file spells).
   `check_schema_join` resolves a schema family against its LATEST version and a
   reference project against its lineage (`src/main/latest.py`), so a mint costs this file
   no edit at all; if the mint renamed or removed a referenced definition, the
   pointer check fails — that failure IS the review prompt. (The old
   version-pinned grammar churned dozens of cells per mint, and its bare
   `vN.json#…` session cells contained neither "session" nor a pipeline name —
   invisible to search, which is how a 2026-07-10 review declared the file a
   no-op while 37 rows needed judgement. `check_metamodel_join_versions` now rejects
   any reintroduced pin.)

2. **Update stale notes** — fields that were "always null in observed exports" or
   `null_in_api` may now have real values; correct the relationship and note columns.

3. **Check for coupling** — look at every field you changed and ask:
   - Does the same field exist in another pipeline's schema?
   - Was it changed there too, or does it need to be?

   The `approval_options`, `approval_key`, `mcp_server_url`, and `IntegrationName`
   fields appeared in *both* `conversations` (v8) and `apiConversation` (v2) and required
   the same relaxation in the same upgrade cycle. This was visible in join.csv
   *after the fact* — the goal is to catch it *before* committing only one side.

4. **Name what the rerun reads** - a tool declared in `rsc/sandbox/sandbox.json` is named in the
   `tools` cell of a row for each field `src/main/cli/library/rerun.py` reads of its calls and
   results: `same_value` where the export and the capture agree, a one-sided row where one lacks
   it. The dev gate refuses a tool with a field no row names.

5. **Add new rows** for any new definitions that have counterparts in other schemas.
   New tool types (`SearchMcpRegistryToolUseBlock`) and new message fields
   (`compaction_summary`) are examples.

5. **Verify pointers and grammar** by running:

   ```bash
   corpus-yoga test run   # check_schema_join: pointer validity (family dirs → latest version)
                          # check_metamodel_join_versions: no version-pinned cells
   ```

### 5. Check rsc/reference

`rsc/reference/` holds upstream reference artefacts byte-for-byte, one directory
per upstream project and one directory per lineage upstream publishes, named as
upstream names it (issues/587) - `rsc/reference/mcp/<date>/` holds each dated lineage of
the Model Context Protocol's `schema.json` and `schema.ts` (the lineage
`src/main/mcp/derivation.json` declares read by `corpus-yoga mcp derive`, which generates the house factoring from it through the parser generated from the house TypeScript grammar (issues/597, issues/598) -
and by `corpus-yoga mcp reproduce`, the witness that upstream's generator turns it
into `schema.json`; `rsc/reference/mcp/generate.md` states the generation);
`rsc/reference/JSONSchema/draft-04/` holds the draft-04 meta-schema, the dialect
every house schema declares, and the declaration `src/schema_walk.py` derives every
keyword's position from (issues/571) - the diagnostics and the factoring read the grammar
there, never restate it, and `structure.keywords_declared` refuses a key the dialect
does not declare. Each lineage directory carries its own `CHANGELOG.md`: one
section per pin, the first stating the change from the lineage before. Beside the
lineages, a `README.md` explains the project, the provenance table
(`rsc/reference/mcp/provenance.csv`, `rsc/reference/JSONSchema/provenance.csv`)
pins every file (lineage, file, url, pin - an upstream commit or etag - and
sha256), and the reference declaration (`rsc/reference/mcp/reference.json`,
`rsc/reference/JSONSchema/reference.json`) names upstream and, where upstream
publishes lineages as a listing (mcp's dated `schema/` directory), the listing URL
and the files each lineage holds. Nothing here is a schema family: no datum
validates against it, no house diagnostic runs over it, and `rsc/metamodel/join.csv`
reaches it by the same family-dir grammar as any schema
(`rsc/reference/mcp#/$defs/…`, resolved against the lineage the derivation declares).

`corpus-yoga reference fetch` records what upstream publishes under
`fetch/reference`, and writes nothing under `rsc/reference`; `corpus-yoga
reference` reads that record and says, per project, each file missing here or
drifted from its pin, sending nothing, and `corpus-yoga mcp` judges upstream's
`schema.json` as fetched against the committed version. What a fetch brings
reaches `rsc/reference` as a commit - the fetched files and their `fetched.csv`
rows copied in - and the lineage's changelog section (`## <pin>`) is the hand act.
`corpus-yoga test run` holds the hermetic residue (`check_reference`): the committed
bytes hash to the pinned SHA256 (`reference.verbatim`), every lineage directory is
declared and every declared lineage held (`reference.lineage_declared`), and every
pin has its changelog section (`reference.lineage_changelog`). Every house schema
validates against the committed meta-schema (`check_schema_meta_validity`).

`rsc/schema/mcp/2026-07-28/mcpMessage/` is the house factoring of the mcp schema (issues/562, issues/598), a
committed derivation: `corpus-yoga mcp derive` (`src/main/mcp/factoring.py`)
generates its latest version from upstream's `schema.ts` alone - every declaration
read through the parser generated from `rsc/rpus/grammar/TypeScript` into the flat
shape upstream's generator would give it, one stated rule per TypeScript form
(`src/main/mcp/generation.py`), composed over the extends clauses and tagged by
the categories `src/main/mcp/extraction.py` reads (issues/581, issues/595; the two tables
faced under `cache/mcp/derive/`, `rsc/cache_io.csv`) - and from the hand-written tables
beside the version file: `rsc/schema/mcp/2026-07-28/mcpMessage/description.csv` (house
text for the definitions schema.ts leaves without a JSDoc),
`rsc/schema/mcp/2026-07-28/mcpMessage/unreachable.csv` (the definitions no message
carries, which `structure.all_definitions_reachable` reads and the derivation
refuses to disagree with), `rsc/schema/mcp/2026-07-28/mcpMessage/layer.csv` (the layers
the protocol reads by, one row each with its reading - jsonrpc, session, resources,
tools, prompts, content, agentic, tasks - the closed vocabulary; issues/595),
`rsc/schema/mcp/2026-07-28/mcpMessage/category_layer.csv` (the house's reading of the
`@category` tags into those layers), `rsc/schema/mcp/2026-07-28/mcpMessage/placement.csv`
(the definitions neither the tag nor the composition places, each with its reason)
and `rsc/schema/mcp/2026-07-28/mcpMessage/addition.csv` (where the house reads differently
from upstream at a JSON Pointer: the null upstream's generator drops from
`JSONValue`, the protocol version pinned on the `_meta` field that names it, read
from the constant schema.ts exports). Every definition's description ends with its
layer, the bare `corpus-yoga mcp` reports the partition and the additions, and a
definition the rule cannot place, or an addition row that fits neither reading,
refuses the derivation. The derive also writes the factoring's two faces under
`cache/mcp/derive/` (`src/main/mcp/face.py`, issues/605): the consumer face, every
definition flat and open, which a party validates what it receives against, and
the producer face, flat and closed, which it validates what it sends against -
each holding its law by construction, and each held derivable and valid draft-04
by the dev gate (`mcp.faces_derivable`). Upstream's `schema.json` beside `schema.ts` is the witness,
never a source: the dev gate holds the file byte-identical to the derivation
(`mcp.factoring_current`) and every upstream definition equal to its house
counterpart resolved and normalized, the declared additions set back
(`mcp.factoring_agrees`), and every held lineage's `schema.ts` parsed
(`mcp.lineages_parse`). Its history lives in
`rsc/schema/mcp/2026-07-28/mcpMessage/CHANGELOG.md`; its mint is the derive's, not step 2's
(issues/583): whenever the derivation differs from the latest version file - upstream
moved, or the house rules did - `corpus-yoga mcp derive` prints the diff and writes the
next version in place of the current one, by plain file operations; a version of
this family means that the derivation's output changed, and its changelog section
is written by hand from that diff, owed at the commit gate by
`schema.changelog_narrative`. Every house
diagnostic holds over it: its root, `MCPMessage`, gathers the typed message shapes
upstream exports but never references, every type alias is a reference wherever
schema.ts uses it, and a result union no message carries - a party's
results where upstream declares no requests for the other party (issues/588) - stands
unreachable, declared in `unreachable.csv`.

### 6. Dispose the metamodel.json obligations

`rsc/metamodel/metamodel.json` is the hand-curated cross-family type reference - a table of
shared types (name, description, occurrences by family), validated by the dev gate
against the row shape beside it, `rsc/metamodel/metamodel.schema.json` (`model.table_valid`,
issues/591) - under the `curate` disposal discipline (issues/19; rsc/CALCULUS.md) as TWO
loops with different pressure, both computed by `src/main/metamodel/curation.py`
from committed files only:

- **leisurely, advisory → `join.csv`**: the naive name scan (definition names in
  ≥2 families' latest versions) surfaces SHARED NAMES — the question, of which
  `name_collision` (the false friend) is one possible answer — and `corpus-yoga metamodel derive`
  renders them pre-filled at `cache/metamodel/derive/shared_name_candidates.csv` (path cells
  computed; `identical` proposed where the shapes are structurally equal, editable);
  a human disposes each by pasting the row into `join.csv` with its
  `relationship` kind, so an "ignore" is a row too and zero means disposed. The kinds
  are declared data — `rsc/metamodel/join_kinds.csv`, each with its claim class —
  and the gate holds every row to them (`model.join_kind_declared`). Anyone, anytime,
  no gate pressure on the disposals themselves.
- **blocking, gated `join` ↔ `metamodel.json`**: an edge whose kind asserts one shared
  type (`identical`, `snake_cased`) obligates `metamodel.json` — the type is DOCUMENTED
  there or REJECTED with a reason in `rsc/metamodel/rejected.txt` — and every
  documented type must be grounded by such an edge (no orphan documentation).
  `check_metamodel_obligations` gates both directions of the one grounding relation (by
  containing-definition name, or by property trail for inline field types like the
  account uuid), so the invariant is an equality: metamodel.json documents exactly the
  shared types join asserts, minus rejections. An undocumented asserted identity —
  or a documented type no edge asserts — is a defect, not a queue.

After schema changes:

```bash
corpus-yoga metamodel derive   # regenerate the per-schema catalogues (the review aid)
corpus-yoga metamodel        # both loops in numbers: obligations (gating) and unrecorded collisions
```

This step is falsifiable, not "if needed". Occurrence paths use the de-versioned
family-dir grammar (`export/conversations`, resolved against the family's latest
version — `join.csv`'s grammar), and `check_metamodel_occurrences` gates both the
grammar and that every instance pointer still resolves — a mint that renames a
documented field fails there, the review prompt.

### 7. Run `corpus-yoga test run`

```bash
corpus-yoga test run
git diff rsc/test/run.log
```

All checks should pass. The diff to `run.log` is the final record of what
changed — read it in the worktree, and stage it yourself when it says what you meant.
Nothing stages on your behalf.
A check declares the names it reports beside its function, in its subject's module under
`src/test/dev/check/`. Adding a schema version multiplies invocations of existing checks and
adds no check, so no declaration moves for it. A declared name that stops running, or a name
that runs and is declared by no check, fails the gate.

---
