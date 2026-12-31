# corpus-yoga

Wrangles AI conversations — Claude (bulk export, browser capture, Claude Code
sessions) and Gemini (browser capture) — into one validated, readable, indexed
corpus.

Its first end is durability: a provider's harness may expire or withdraw a
conversation, so none should hold the only copy. Its second is reach - reading
the corpus more fully than the provider does.

## Quickstart

```bash
./corpus-yoga status satisfy           # pre-venv, once: mint the venv (bare, the same report read-only)
./corpus-yoga                        # suggests what to run next; runs none of it
./corpus-yoga status                 # read-only: whether everything is well, and what needs doing
./corpus-yoga walkthrough            # walk the room's state: n next, m members, v value, b back, x runs the command it stands on
./corpus-yoga browser capture --all  # acquire: Safari sweep into the stage, stage/data/input/
./corpus-yoga pipeline run --stage-rehearsal  # judge what is staged, by the checkout's own code
./corpus-yoga stage promote          # every pipeline's promote: what the rehearsal found valid, into data/input/
./corpus-yoga pipeline run           # the usr gate's first half: each unit validated, extracted and rendered on its own (--plan previews)
./corpus-yoga pipeline collate       # its second half: the renderings named and placed, and the audit, over the whole corpus
./corpus-yoga server start --daemon  # read the corpus at http://localhost:8182
./corpus-yoga indexing capture       # PAID: the model reads the conversation titles for the index tables, staged
./corpus-yoga indexing promote       # the staged capture held beside every earlier one; the latest held is the one in use
./corpus-yoga indexing build         # the book index, from the capture in use
./corpus-yoga server build           # the book index the server serves, from the index
./corpus-yoga site build             # the rpus.co tree: its pages, and the corpus page from the index
./corpus-yoga test run               # the dev gate: the hermetic suite over src/ and rsc/
```

`./corpus-yoga -h` lists every command with its summary; `./corpus-yoga <command> -h` prints
the command's declaration - its forms, arguments and effects; `./corpus-yoga <command> <verb> --help` asks each target itself.

## The tiers

Where a checkout's files stand is declared once, in `rsc/layout.csv`: each directory, its tier -
git, every room, through the medium named beside it, or this room alone - what it holds, how long it lasts, whether a link may stand there and whether the links beneath it may lead out of it, a path ending in `**` declaring everything beneath it. `corpus-yoga layout` renders it, with the commands whose
declarations write and read each directory and what each root git does not hold is on this machine, and how much of what every room holds is on its disk,
and names whatever stands where the declaration names nothing, or is a link where it says none should be, or none where it says one should, or leads out where it says none may, which `corpus-yoga status` names too.

A capture writes to `stage/data/input/`, at the address its unit will have under
`data/input/` - the claude browser capture, for a chat, each upload under
`claude/chat/uploaded-file/<chat uuid>/` - a preview claude.ai made of one at `<name>.preview.<format>` - each revision of each file Claude handed over under
`claude/chat/presented-file/<chat uuid>/` at its own `<stem>-v<n><ext>`, and the answer claude.ai
gave each it refused under `claude/chat/download-refusal/<chat uuid>/` at `<stem>-v<n><ext>.txt`.
Once promoted, `corpus-yoga pipeline collate` copies each file of each of these stores to
`data/output/` under the same address, in the chat's folder named for its place in the corpus -
`data/output/claude/chat/presented-file/<chat>/<stem>-v<n><ext>` - as it does each Doc version.
`corpus-yoga library` says each conversation lacking a file in one line, and offers the capture
that fetches what it lacks and `corpus-yoga browser rebuild`, which reruns the chat's calls in a
container that sends nothing and writes each refused revision at
`data/output/claude/chat/rebuilt/<chat>/<stem>-v<n><ext>`, or why not at that path with
`.error.txt` appended; with `--id`, one conversation's lacking revisions. The same rebuild writes
the history of each file a chat handed over at
`data/output/claude/chat/file-history/<chat>/<name>.history.md`: for each version, the stretch of the
conversation it came out of, the calls that changed it, and what is held for it and against it. A page a held Claude
Code session published that claude.ai no longer serves - a page the account no longer holds, or
an earlier version of one the store holds - has claude.ai's answer to its capture under
`claude/code/download-refusal/<session uuid>/`, and `corpus-yoga browser rebuild` writes the
version the session's record rebuilds at `data/output/claude/code/rebuilt/<session>/<stem>-v<n><ext>`. The tiers are a declared contract (`src/main/tier.py`):
every script reads its data, cache, logs and tmp under one root, the checkout's, or the stage,
`stage/`, laid out as the checkout is, when `CORPUS_YOGA_REHEARSAL` names a rehearsal's stamp, and
`corpus-yoga pipeline run --stage-rehearsal` is the checkout's own code run under that name, its input
`stage/data/input/`, judging the staged units there and writing the stage's `data/output/`,
`cache/` and `logs/` alone; what it saw and judged it then writes whole as the rehearsal record,
`stage/rehearsal.json` (`src/main/rehearsal.py`, its shape
`src/main/rehearsal.schema.json`), which the next rehearsal replaces and every promote
reads. Each capturing noun's `promote` verb - `corpus-yoga browser promote`,
`agent promote`, `export promote`, `forge promote`, over the same extent words as its
`capture` - is the one writer of `data/input/`, and it promotes a unit only where it
relates to the held one without loss - new, identical, extends, never ahead or diverged -
and every family its pipeline declares finds it valid at origin/main's version; the rest
it names (issues/687). Promotion is a copy: the stage is never written by it, and `corpus-yoga
stage clean` removes the units the store holds byte-equal.
So: `browser capture --provider claude`, `pipeline run --stage-rehearsal`, `browser promote
--provider claude` (or `stage promote`, every pipeline's), `pipeline run browser`, `pipeline
collate browser`; `corpus-yoga stage` reports the tier, and
each noun's bare status the units; `corpus-yoga store` reads shared storage in the same
terms - what is held, what is duplicated, and what the stage holds against it; the
store's status reads everything upstream of it - the stage, and this room's live stores
against the fuller of the staged and the held copy - and alone names what to run next,
while the stage's status names an act only where an orphan stands, the clean that removes it (issues/851). The stage's cleaner looks
forward, at what the store already holds, and the store's inward.

Inputs are typed `data/input/<provider>/<channel>/<capture>/` — providers `claude`,
`gemini` have channels `chat`, `code` and captures `bulk-export`, `API-capture`,
`DOM-capture`, `machine-transport`, and claude's chat has `exported-doc`, every captured version of
each claude.ai Doc, which the browser pipeline judges beside the API captures, and whose collate
copies each version to
`data/output/claude/chat/exported-doc/<chat>/<doc uuid>/<version>/`, the folder of the
chat that minted the Doc, named for its place in the corpus, and beside the versions
writes each earlier revision of the Doc's tabs at `rebuilt/<tab name>-v<n>.md`, n the revision
the Claude Docs connector gave it, where the chat's connector calls replay to it, and names one
they cannot vouch for - an edit made in the Doc's editor among them - at that path with
`.error.txt` appended, with why; and claude's code has
`published-page`, every captured version of each page Claude Code published on claude.ai, which
the browser pipeline judges by its `openResponse.json`, and whose collate copies each version into
`data/output/claude/code/published-page/<session>/<page uuid>/<live>/`, the folder of
the held session one of whose `Artifact` results says it published the page; `github` has
`forge` and `gh-CLI`. The readable corpus is
`data/output/markdown/<provider>/<channel>/`, and the pipelines never read
`~/.claude/projects` — sessions arrive via `corpus-yoga agent capture` through the
prefix-gated store.

Git carries machinery only. The corpus - conversation text, the files a
conversation exchanged, titles, readings - has one home, `data/`; `cache/`, `data/`, `ext/`,
`fetch/`, `logs/`, `pycache/`, `stage/`, `tmp/` and `machine-name.txt` are ignored and track nothing, so neither a corpus
datum nor a machine fact (a username, a home path) is representable in a commit,
and `corpus-yoga test run` holds both facts over every tracked file (L2). The history is
kept as it stands: its early commits carry the maintainer's own conversation
artifacts (removed from the tree on 2026-05-16) and one dashboard of the
maintainer's conversation titles, and nothing of any third party - audited on
reading-room, 2026-08-22, at 17e173c (issues/498).

## Where facts live

- the command surface: `src/main/cli/` (one file per command, one per subcommand) — grammar and gates: `src/main/cli/README.md`
- the doctrine (operations, laws L1–L10): `rsc/CALCULUS.md` (`corpus-yoga calculus`)
- every data shape: `rsc/schema/<writer>/[<provider>/|<lineage>/]<family>/vN.json` - a family sits at the path of the code that writes against it under `src/main` (a pipeline's, named for the noun whose `promote` deposits its input - `browser`, `export`, `agent`; `indexing`; `mcp`), then the provider's name where its instances are one provider's, as `data/input` names them, or the upstream lineage where it is derived from one, as `rsc/reference/<writer>` names it (`rsc/schema/mcp/2026-07-28/mcpMessage`, as `src/main/mcp/derivation.json` declares) - history in its `CHANGELOG.md`, minting in `rsc/schema/WORKFLOW.md`; `corpus-yoga test run` holds the join (`check_schema_layout`)
- the cross-family model: `rsc/metamodel/metamodel.json`, the table of shared types across the families (name, description, occurrences), validated against the row shape `rsc/metamodel/metamodel.schema.json` beside it; `rsc/metamodel/join.csv` the judged edges between families, `rsc/metamodel/join_kinds.csv` their kinds, `rsc/metamodel/rejected.txt` the rejections - curation in `rsc/schema/WORKFLOW.md`
- every upstream reference artefact: `rsc/reference/<project>/<lineage>/…`, byte-for-byte, every lineage upstream publishes (the MCP `schema.json` and `schema.ts` per dated lineage, the JSON Schema draft-04 meta-schema), each lineage with its own `CHANGELOG.md`, pinned by the `provenance.csv` beside them; `corpus-yoga reference fetch` records what upstream publishes under `fetch/reference`, `corpus-yoga reference` says what differs from what is held without sending, and what a fetch brings reaches `rsc/reference` as a commit
- the maintainer's own schema instruments, brought from the rpus repositories to read and judge the shapes above: `rsc/rpus/grammar/JSONSchema/draft04.g4` (the ANTLR grammar of draft-04 JSON Schema - a property named after a keyword is a name, never the keyword) and `rsc/rpus/grammar/TypeScript/` (the grammar of the TypeScript schema.ts speaks, its comments on a channel); the parsers ANTLR generates from them live under `src/gen/grammar/<project>/`, machine-local and gitignored, generated by `corpus-yoga grammar generate` (or `corpus-yoga status satisfy`) with the tool and runtime `src/requirements.txt` pins - the mcp factoring is generated from schema.ts through the TypeScript one, upstream's schema.json its witness, and its consumer and producer faces derive from it under `cache/mcp/derive/` and `rsc/rpus/documenter.json` (the documenter - a meta-schema of documented, non-degenerate definitions, stricter than draft-04's)
- naming vintages (as data): `rsc/naming/library_dir_vintages.csv`, `rsc/naming/memory_deposit_vintages.csv`; the checkout's paths, current and former, with `~` as each machine's home - the paths Claude Code keys a project by, so that a renamed checkout is one project in every room: `rsc/naming/checkout_paths.csv`
- the moves a rename owes the machine-local roots (data/output, ext/mnt - never a cache, which the verb that writes it rebuilds): `rsc/migration/<issue>.sh`, one per causing issue, guarded - `corpus-yoga migration` says each one's pending steps, `corpus-yoga migration apply` takes them, and `corpus-yoga status` carries that status
- the provider registry: `rsc/provider/providers.csv` (the AI providers the repository knows, as data - what the commit hook attests and the machine report and mounts iterate)
- the machine registry: `rsc/machine/machines.csv`; this machine's binding to it: the gitignored `machine-name.txt` at the root (`corpus-yoga status` reports both)
- commit trailers (the `Signature:` grammar): `src/main/stamp_signature.sh` (what the prepare-commit-msg hook runs to stamp it)
- the forge's merge settings (server-side, so declared here as data): `src/main/cli/forge/forge.csv`, the default branch's protection among them (`corpus-yoga forge` reconciles them against the live forge, and `corpus-yoga forge push` sets a drift)
- the checks: `src/test/dev/check/`, run by `src/test/dev/run.py` (`corpus-yoga test run`); cross-references: `corpus-yoga test xref` (bare `corpus-yoga test` shows status)

## Getting data

Bare `corpus-yoga status` says when each outside source the room cannot see into was last fetched (this room's own look) or captured (the moment its contents were taken, shared by every room), by the command that does it.

Bulk export: claude.ai → Settings → Data privacy controls → "Export data"; the
emailed link downloads a manifest, and `corpus-yoga export capture --manifest <file>`
stages it with the payload it lists. Browser captures:
Safari logged in to claude.ai / gemini.google.com, then `corpus-yoga browser capture`
(or the macOS Shortcut: `open -a Terminal src/main/cli/browser/capture.command`
— Terminal holds the folder permissions; Shortcuts' own shell is silently denied).
Code sessions: `corpus-yoga agent capture --all`; `corpus-yoga agent list-drafters` reads the Signatures on main against the sessions held. The forge's ledger (issues, pull
requests, comments, reviews, labels, blocked_by edges): `corpus-yoga forge capture` -
one stamped deposit under `data/input/github/forge/gh-CLI/` per run. Paid model readings:
`corpus-yoga indexing capture` (needs `ANTHROPIC_API_KEY` set; `corpus-yoga status`
reports it), always offered and staged; `corpus-yoga indexing promote` holds it under
`data/input/indexing/`, the collate places the latest held as the capture in use; `corpus-yoga indexing build` writes the index from the capture in
use, from which `corpus-yoga server build` writes the book index and
`corpus-yoga site build` the corpus page, each offered by its noun's status in turn. Disposal is computed, never assumed: `corpus-yoga store` reads what is duplicated, an earlier export held whole within a later one among it, and `corpus-yoga store clean` is its janitor.

## Prerequisites

Python 3, and the programs `rsc/machine/tool.csv` lists - every program a verb's declaration runs, `jq`, `git`, `gh`, `java` and the `claude` CLI (Claude Code) among them, each with the `brew install` that installs it; `corpus-yoga status` says under `tools` which the path holds, and offers the install of each it lacks; `./corpus-yoga status satisfy` creates the
shared venv (`~/venvs/general`, override via `CORPUS_YOGA_VENV=`) and installs `src/requirements.txt`,
the one act that does: `corpus-yoga status` offers it under `now:` wherever the venv lacks a requirement, and
`corpus-yoga pipeline run` and `collate` refuse until it has run. `corpus-yoga` itself and every `.py` run in the venv (issues/478). Only three commands run
before it stands, on the `python3` the path holds: `./corpus-yoga status`, its `satisfy`, and `./corpus-yoga walkthrough`. Browser capture needs macOS + Safari; a claude.ai Doc's capture needs the `claude` CLI (Claude Code), signed in to the claude.ai account whose Docs it captures, with the claude.ai Claude Docs connector, which `claude mcp list` lists - the capture starts it without `ANTHROPIC_API_KEY`, so that it signs in to claude.ai, whose login alone carries the connector. The repo ships no
data — every root git does not hold, `cache/ data/ ext/ fetch/ logs/ pycache/ stage/ tmp/`, is git-ignored. Install the hook (required;
`corpus-yoga status` reports whether it is):
`./corpus-yoga test install-hook`. And the
signature hook (convention, optional; grammar in its own header):
the same `./corpus-yoga test install-hook` — it installs both.

## Changing it

Two audiences beyond the one this file addresses, and each has its own home. A
**developer** changes code and runs the **dev gate** — `corpus-yoga test run` over
`src/test/dev/`, hermetic (no network, no `gh`, no corpus), which is why the pre-commit
hook can depend on it. The developer is typically an agent, building in a detached
worktree that holds no corpus and needs none: a commit is src/ and rsc/ only, the
dev gate is complete over exactly that, so the private corpus is never in the
agent's need or extent - need-to-know by construction, not by policy. A review that has to
try a change over the data does so in a worktree of its own, over the copy
`corpus-yoga test prepare --data` brings there. An **owner**
merges, prunes, and keeps the forge's declared
settings: `./CONTRIBUTING.md`. The reader of this file holds the other gate already:
`corpus-yoga pipeline run`, then `corpus-yoga pipeline collate`, is the **usr gate** — it arbitrates that the verbs run over a
corpus, which the dev gate, blind to data by design, cannot; every act that touches
the corpus runs in the owner's room, under the owner's hands.

## The public surface

Pages for <https://rpus.co> live under `rsc/site/`; deploy per `rsc/site/README.md`.
