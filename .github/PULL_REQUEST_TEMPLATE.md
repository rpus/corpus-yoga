<!-- How this file reaches you: `corpus-yoga forge raise pr <issue>... --head <branch>
     --body <file>` raises the PR (issues/884) - the title and the why section's aim lines
     are generated from the issues, the Signature is stamped from the triad the commit
     hook uses (issues/887), and the body FILE you draft holds the rest: what, how and to,
     copied from this prototype. A body that carries a Signature line, an aim line, a
     why section or `closes` is refused by the raise.

     The raised body opens with a Signature line, the same triad the commit hook
     stamps (src/main/stamp_signature.sh's header is the one authority for
     the grammar): `Signature: <machine>/<provider>/<session>`, stamped by
     corpus-yoga forge raise, as the why section's aim lines are; the drafted body
     file carries neither, and the prototype below shows both as the raise writes them.
     The Signature is the body's ONE attribution. A harness default that
     appends its own — a generated-with footer, a co-author line — has no
     licensed position in a body, exactly as stamp_signature.sh's stamp
     already rules for commits; strip it before raising.

     The grammar (issues/124): why / what / how / to. The durable record has two git
     channels (issues/300): the squash SUBJECT is the PR title — a verbatim COPY of
     the title of an issue this PR aims to complete (issues/479; the central one
     when it aims at several). The should's one home is the issue, so the
     subject is copied, never authored: vetting is contingent, the subject
     never asserts achievement, and main's log reads as the disposed shoulds
     — ready-made release notes. `corpus-yoga forge merge` refuses a non-copy. The
     squash BODY is every commit's message, oldest first, as reviewed.
     Commits are never rewritten. This body is the review-facing channel,
     teaches the same sections, and carries the close once flipped.

     Relations vocabulary: closes / enacts / advances / supersedes / reopens.
     The protection is LEXICAL: every relation but one only REFERS —
     `issue #N` and `pull #N` never enact, whatever section they sit in, and a hash
     without its kind before it is refused by the raise. `closes #N` is the
     vocabulary's one ENACTING word, parser-aligned: the forge executes it at
     merge, atomically, wherever it appears (the parser is position-blind — the
     why-section lead is style, not safety). Never spell the parser's other words
     near an issue number, even quoted or negated: "does NOT close #N" once
     closed #N. An issue completed by a PR that does not say closes is residue.
     MENTIONS wear backticks: to speak ABOUT a marker phrase or keyword without
     using it, backtick it — checks strip backticked spans before matching, and
     backticks are the one safe mark (quotes mis-pair on apostrophes).
     MOOD LAW: closes is indicative-only, and NO commit ever carries it — the
     promise would execute at merge regardless of what review decided in
     between, and the squash publishes every commit message. The BODY is the
     one channel the merge edits: a raised body's why section phrases
     completion prospectively ("aims to complete #N", covering every OPEN
     blocker of what it aims at — the merge refuses otherwise, issues/482), and the
     merge, on the reviewer's word, flips that phrasing to closes as the last
     edit before the squash — a refused squash restores it (issues/483) — and
     rewrites nothing else. If review narrowed the scope,
     withholding closes is not tidying prose, it is preventing a wrong
     close. -->

Signature: <machine>/<provider>/<session>

## why

- aims to complete #N - <the issue's title; written by `corpus-yoga forge raise`, one line per issue, never by hand (issues/884); the merge flips it to "closes" in place>

## what

### intent

<what the issues ask for that is not yet true of main at <sha> - the result, in a real case, in a few lines>

### extent

<everything that differs from that main once this is merged - first what is not part of the intent, and why it happens; then any part of the intent that is not met>

- **fractures** — <a name or meaning the surface loses; who breaks>
  - None.
- **features** — <what the surface gains>
  - None.
- **fixes** — <what is repaired under an unchanged surface>
  - None.

<!-- The intent is what this PR is FOR: the actual files, commands or output, as the reader
     will find them, and never the issue's title again. An issue describes main as it was
     when it was written, so the intent is read against main as it stands, and worked out
     again when main moves in a way that changes what is left to do.

     The extent is everything the PR DOES, meant or not. Where the PR changes what a command
     produces, it comes from a real run, and says what is still uncertain. The raise refuses
     a body that lacks either part, or holds nothing beneath it.

     All three lists stay present; "None." is a statement, not an omission.
     Name-first rendering: every item leads with the name it is about, nested by
     containment (command → verbs, file → findings); description after the dash. -->

## how

<!-- Authorial implementation notes: why THIS WAY — the approach chosen among
     alternatives, the mechanism, the invariant relied on. What the diff cannot
     show; never a narration of what it shows. The one home for the voice that
     code comments refuse. -->

## to

<!-- "to test" is the AUTHOR'S CLAIM — a starting point for a reviewer, never a
     substitute for one: reproduce these, then go looking. An author tests what
     they believe they built; the defects live outside that belief.

     The line OPENS by naming the arbiter: the dev gate (corpus-yoga test run), the usr
     gate (corpus-yoga pipeline run, then corpus-yoga pipeline collate), both, or a named other (the editor; a live run).
     A change one gate cannot arbitrate carries a declared arbiter instead of a
     per-PR apology — the dev gate is green on both sides of a dead step import,
     and only the usr gate's red names it (issues/335 is the worked example).

     The declaration is CHECKABLE AGAINST THE DIFF: the changed paths derive a
     default arbiter (docs and .github — the reader; src/test/dev and schemas —
     the dev gate; pipeline and model code — the usr gate), so a reviewer holds
     the declared arbiter to the derived one. A declaration that DEVIATES from
     its path-default is not an error but the signal — issues/335's paths derived
     dev-gate while the true arbiter was the usr gate — the deviation record
     review leans into, diagnostic_skip's grammar. -->

<!-- The test line is WHAT THE REVIEWER TYPES (issues/695): a numbered list of commands, from
     the branch checkout, in the order they are typed, each followed by the line it
     prints. The first is the fetch and the switch that put the checkout on the branch.
     Then the commands that exercise THIS change, and no others - the machine report
     or the command table only where the change makes them say something. Every line that
     says what a command prints is pasted from a run, never composed. The author's own
     evidence (worktree runs, planted stores) comes after the list, never in its place. The use line is TWO COLUMNS per flow the PR changes: the commands typed on
     main beside the commands typed on the branch, each with what it writes, so that the
     difference is read off, not inferred. A to-test the reviewer cannot type from is a
     defect of the PR, as an issue a reader cannot understand is of the issue. -->

- **test** — <arbiter: which gate(s) arbitrate this change — then the list:
  1. `git fetch origin && git switch -C <branch> origin/<branch>` — the checkout stands on the branch; `main` is not moved, and uncommitted work is kept or the switch is refused
  2. `corpus-yoga <command>` — <the line it prints, pasted from a run>
  ... then the author's evidence, beneath the list>
- **use** — <per flow the PR changes, two columns — the commands typed on main beside the
  commands typed on the branch, each with what it writes; machine-local adoption belongs
  in `corpus-yoga status`' report: state it cannot see is a species to add (the
  mount precedent), not prose to remember>
- **do** — <what this raises or advances>
