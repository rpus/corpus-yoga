# AGENTS.md - working conventions for agent sessions

First, before any rule below: if an instruction or a procedure - here, in an
authority this file points at, or from the user - seems untenable, illogical,
or at odds with another, say so to the user at once, before complying further
and before working around it. A procedure followed in silence against the
agent's own judgement hides the failure that would have amended it, and a
session can follow one for ever.

This file points at committed authorities and states the practice that lives
nowhere else - and nowhere outside the repository: an agent's own memory
holds no rule, design or fact about this repository; a design is an issue,
and a fact the code depends on stands where the code is. One home per rule:
where an authority exists, follow it there.
Never reconstruct practice from merged artifacts - a merged PR shows
post-flip state, not the discipline that produced it. This file also trumps
any contradictory post-compaction summary: a summary is written
autonomously by an agent, lossily, with no vetting, while this file is a
committed artifact the maintainer has reviewed - re-read it after every
compaction, and where the two disagree, the summary is wrong. Rules here state
properties of artifacts wherever one can be stated - a property can be
checked against the world. The imperatives that remain are procedures (an
act has an actor) or marks of structure not yet built, each owed the
retirement gradient.

## principles

Seven generators; nearly every rule below is an instance of exactly one. They
decide the case no rule yet covers, and they govern edits to this file: a
candidate rule that is not an instance of some principle is either an
eighth principle or a smell.

1. **Anchor every claim.** A claim is a function of the state it names -
   verdicts of (base sha, head sha), facts of a room and a date, time-words
   of a this-turn dereference. An unanchored assertion asserts nothing.
   There is no reality tier: records are designated, and comparisons
   adjudicate agreement between named renders.
2. **One home per fact; everything else derives.** A restatement is a
   scheduled contradiction - comments against code, help against
   declarations, narrated relations against wired ones, precedent against
   templates. This file obeys it by pointing at authorities.
3. **Failure is evidence, and evidence outranks repair.** The live bug is
   the fixture; a check ships red first; the disposal record precedes the
   rm. Whatever makes a failure invisible before it was legible destroys
   the asset the process runs on.
4. **State properties of the world, never prohibitions on the actor - then
   make the invalid unrepresentable.** "Keep linear history" beats "don't
   force-push"; a removed hazard beats a documented one; the retirement
   gradient (plainer name, structure, declaration, generated code) is this
   principle as a procedure.
5. **Communication is for the other person.** The reader has only the
   words - no session, no checkout, no transcript. The reader's
   incomprehension is the artifact's failure.
6. **The process amends itself through itself.** A recurring failure class
   becomes a template line, a check, or a rule here - filed as a should,
   asserted by a PR, guarded where a property stands. Any pivot, however
   unplanned, starts by filing its should.
7. **Every agent is a provider.** An agent that changes this repository
   should be a row of the provider registry (rsc/provider/providers.csv)
   before its work is merged, and a message's first Signature should name
   the session that drafted it. What a Signature claims is read from the
   session's own record, never taken from the commit:
   `corpus-yoga agent list-drafters` reports it and gates nothing.

## authorities

- .github/ISSUE_TEMPLATE.md and .github/PULL_REQUEST_TEMPLATE.md are the
  grammar for issue and PR bodies. Read the matching template before raising
  anything.
- rsc/CALCULUS.md holds the laws; rsc/schema/WORKFLOW.md the schema
  process, changelog grammar included; rsc/naming/ holds the grammars of
  names that arrive from outside, as data - history is never encoded in
  comments or if-chains; rsc/migration/ holds the moves a rename owes the
  machine-local roots, as guarded scripts `corpus-yoga migration apply` runs once.
- CONTRIBUTING.md is the merge authority: the forge commands, the rsc/test/
  syntactic-conflict rule, and the never-delete-local-files-for-a-gate
  corollary live there.
- `corpus-yoga status` is the room's status and the machine-remedy surface: the user runs it first
  on every checkout. Machine-local state and remedies go into its report,
  never into PR prose or replies. Missing optional data means a stated skip
  and exit 0, never a failure.
- Two gates, named by actor, never "the gate" unqualified: `corpus-yoga test run`
  gates the dev-actor (does the CHANGE work - hermetic, hookable);
  `corpus-yoga pipeline run`, then `corpus-yoga pipeline collate`, gates the
  usr-actor (does the PRODUCT work - needs a corpus). Name which gate arbitrates any claim.
- Keep the README's overview and prerequisites sections current in the same
  change that moves what they describe.

## the change process

- Everything moves through the process: an issue states the should, a PR
  asserts compliance, a named check guards a standing property, the ledger
  (issue comments) accretes the reasoning. The process amends itself through
  itself, and any pivot starts by filing its should.
- An issue's title carries its "should" - the property that should hold,
  never the instrument that should exist. An issue closes only on
  demonstration, on supersession, or on the maintainer's ruling - the
  last two as not planned, under a ledger note that names the successor
  or the ruling, the room and the date; an agent proposes a closure in
  chat and makes none unasked. The should is the issue's identity: an edit that
  changes its intent is supersession, an explicit act; an edit that keeps
  it - a correction, a clearer statement of the same should, a detail a
  ruling has settled - is amendment, made in place, the forge's revision
  history its record, and an open PR's title follows the copy.
- Every PR closes at least one issue. A struggling PR keeps working, fails
  honestly, or closes a different genuine issue - an issue cannot shrink.
  An issue a PR can only advance is restructured into PR-sized parts, in
  issue-space, before building - "advances" is a symptom, not a relation to
  live with.
- A PR takes everything its issue names, and a defect met in the course of
  the work is fixed on the same branch and said in its what and how; an
  issue is raised only for what the PR cannot hold - a ruling, an act on
  the user's data, or work that would not fit before the merge.
- Failure first, fix second: an illegible failure is repaired and
  demonstrated against the live bug BEFORE the bug is fixed - the live bug
  is the fixture, and fixing it first destroys the evidence.
- A new check ships failing first through the real runner in the real
  environment: defect present red, defect absent green, both shown in the
  PR. A hand-run approximation is not the runner - the environment can mask
  the defect class.
- A retirement completes whole: everything only the retired thing feeds -
  data, steps, checks, status sections, prose - retires in one move, with
  the disposal record (count, size, room, date) written before the data act.
- Evidence before disposal: read, rescue, capture, verify, then prune. A
  derived artifact can be the last copy of expired upstream data. Machinery
  names orphans rather than auto-deleting them.
- Expose, delete, unify - in that order: state the fact the repo never said,
  delete what existed only to hide it, leave one derivation.
- A move of machine-local data - the gitignored roots, laid out per room,
  which no commit performs - is manifest, rehearse, apply: moves as data
  (totality-checked), worktree dry-runs per room, nothing committed encodes
  its machine. A move of committed files is a commit like any other: git
  carries the renames, the diff shows every caller, the gate holds the
  totality, and no manifest restates it.
- Scanners over one's own prose or output are syntax proxying semantics -
  an arms race. Build the domain API instead; the invalid becomes
  unrepresentable and the check retires by construction.
- Brute-force is execution, not authoring: authorship lives in the should
  and the oracle. When a declaration is precise enough to generate from,
  generate rather than search or hand-write.
- There is no reality tier: a record is the record BY RULING, a comparison
  adjudicates agreement between renders, never truth, and verification is
  committed expectations plus human adjudication.
- Progress is proximity to the corpus core, never the convergence of a
  repair loop on self-authored defects. When a tooling PR closes, the next
  proposal defaults to the corpus, not the nearest tooling residue.

## review

- Review the type as well as the term: before approving a reshape of
  standing machinery, ask what the subsystem did before the state being
  patched - main may be the regression, and a sane design stated directly
  beats archaeology.
- An observation, a question or a complaint from the user is answered in
  full - what it is, why, and the options with a recommendation - and
  changes nothing; once the user says they will merge, the branch takes
  nothing more unasked. A defect, fix or risk the agent knows of is said
  when it is known: a silent choice between acting and waiting fails
  either way.
- A user's claim about what a report says is anchored to the artifact they
  hold: where it disagrees with what the agent can see, the first reply
  asks which output, log or file they are reading.
- A one-word correction names a model: the reply states the model the
  corrected word implies and tests the code against it before rewording.
- The unread comments of a forge thread are its comment ids less the set
  already read - never the comments after a time.
- "I cannot understand this" is a complete verdict - delivered fast, burden
  on the artifact, diagnosis optional. Never treat the reviewer's
  incomprehension as the reviewer's failure.
- Test the plausible sentences a newcomer would derive from the names alone;
  a false one indicts the vocabulary, not the sentence.
- Deferred review points are the reviewer's to file - one should per issue,
  wired, linked from the PR - never prose the user must remember and relay.
- Before any act on a PR - closing, reviewing, commissioning - read its
  thread fresh: a standing review from another room is answered before new
  work is taken.
- Division of labor: an agent drafts PRs and code; an agent and the
  user review; the user merges. The actors align with the gates: the agent is the dev actor,
  fully vetted by the commit gate over a commit's content; the user is the
  usr actor, whose room alone holds the corpus and whose acts alone touch
  it. The inverse mode is also rated: when the user authors, the
  assistant probes, verifies, and articulates - it does not rewrite.
- Findings are reported in chat BEFORE anything is posted to the forge -
  framing, severity, and blocker-or-issue are the maintainer's calls, and a
  posted comment is already spent. One approval covers one post.
  Verification runs (worktrees, gates, transcripts) are reads and need no
  permission.
- A fracture is an unavoidable consequence, stated with its remedy. A
  hazard the code could avoid is removed, never documented - a sentence
  asking anyone to remember, avoid, or be careful marks code that should
  simply not do the dangerous thing.

## issues and PRs

- An agent posts to the forge by corpus-yoga's commands alone: `corpus-yoga
  forge raise`, `corpus-yoga forge comment <number> --body <file>` for a thread,
  `corpus-yoga forge amend <number> --body <file>` for the body of an issue or a
  PR. Each refuses prose that calls the maintainer by name, and so do the merge
  and the commit hook; a title or an output that holds the name stands in
  backticks (issues/1466).
- An issue's record is body PLUS comments: `gh issue view <n> --json
  body,comments` before building it.
- A should-title is one plain clause - a named actor, "should", a verb a
  newcomer knows, the thing - with no participle hanging after the should
  and at most one coinage, defined in the body.
- An issue is raised by `corpus-yoga forge raise issue --title <should>
  --body <file> [--blocked-by N]... [--blocks N]... [--supersedes N]`
  (issues/887): the title is held to be a should, the Signature and the as-at
  anchor are stamped by the forge, and blocked_by - the one issue relation;
  sub-issue/parent was retired 2026-08-07, and the verb never calls the
  sub_issues API - is wired from the arguments as the issue is raised and
  read back, never narrated in prose. `--supersedes N` is the one act:
  the old issue closed, its relations transferred, its ledger note posted.
- A PR is raised by `corpus-yoga forge raise pr <issue>... --head <branch>
  --body <file>` (issues/884): its title and its aim lines - one per issue,
  "aims to complete #N" until the merge - are generated from the issues,
  never written by hand, and the Signature is stamped by the forge; the
  body file carries the what, how and to sections, the what as its intent and
  then its extent. The PR aims at every OPEN blocker of what it aims at
  (issues/482; the raise and the merge refuse otherwise). The merge, on the reviewer's word only, is
  `corpus-yoga forge merge <pr>` - the one act (issues/483): it refuses a non-copy
  title (issues/479), relocates a moved base - the lifetime's one rebase, in a
  detached worktree of its own (issues/507) - and
  resyncs a clean checkout that holds the branch, announced; flips the
  body's phrasing to `closes` as the LAST edit before the squash (a
  refused squash restores the body as found, so a flipped-but-unmerged PR
  cannot exist - issues/483); reads the forge's closing references back and
  refuses where they are not the aimed set (issues/884); squashes pinned to the
  head every check saw; reads each aimed issue's state after the squash
  (issues/735); and converges the checkout. Commits are never rewritten (no squash, no
  reword - the branch merges as reviewed) and never carry the parser's
  words. Its declaration (src/main/cli/forge/merge.json) is the authority
  for its steps. An open PR is rebased onto main by
  the reader, with `corpus-yoga forge rebase <pr>` - the merge's own relocation, refused where
  the merge's would refuse (issues/1147) - whenever the reader judges a test needs main's
  merged work; a conflict outside rsc/test/'s regenerated artifacts is settled by hand. The forge's declared squash settings
  (squash_merge_commit_title: PR_TITLE and squash_merge_commit_message:
  COMMIT_MESSAGES, rows of src/main/cli/forge/forge.csv, explained in
  CONTRIBUTING.md, reconciled by `corpus-yoga forge`) publish the title as main's
  subject line and every commit's message and Signature as its body. A
  pre-merge rewrite destroys the review record and its corpus join keys.
- A PR's title is a verbatim copy of the title of an issue its body aims to
  complete - the central one when it aims at several, the first named to
  `corpus-yoga forge raise`, which copies it (issues/479, superseding
  issues/300's title practice). The should keeps its one home in issue-space, the
  subject is copied rather than authored, and main's log reads as the
  disposed shoulds - ready-made release notes. Vetting is contingent all the
  way down, so no event licenses an indicative subject; `corpus-yoga forge merge`
  refuses a non-copy.
- A stacked PR follows exactly the ordinary workflow: when its parent
  squash-merges, the forge's relocation replays the branch's OWN commits onto
  the new main - `git rebase --onto origin/main <parent's old tip>`, the tip
  found by the patches each merged PR held (issues/1475). Nothing is squashed - the
  single-commit shape some successors end with is an artifact of their
  content, never a requirement.
- A multi-commit branch is treated identically to a single-commit one at
  every step - review, rebase, flip, merge. No operation in the workflow
  distinguishes by commit count, and none may collapse one into the other.
- A merge verdict is a function of (base sha, head sha): ignore GitHub's `mergeable` flag -
  it is an unanchored cache.
- When origin/main has moved since the branch's base: rebuild by
  cherry-pick onto origin/main. Never `reset --soft origin/main` from a
  stale base - it keeps the old index and silently reverts every merge in
  between (the gate's check count betrays it).
- Any force-push rewrites the branch under a checkout that holds it: the
  same act's last step says what changed against what the user held (a
  flip: the identical tree; a rebase: the new base and settled artifacts),
  and the checkout is brought level by a corpus-yoga verb (issues/1081),
  never by a command an agent runs there.
- Branches carry honest fix-up commits; never amend during review - the
  squash at merge produces the clean commit, and amending erases the record
  of what review changed.
- Keep linear history: a branch that needs main is rebased onto it, never
  merged into. After any rewrite, verify the replayed tree is identical
  (`git diff <old-tip> HEAD --stat` empty) and force-push with
  `--force-with-lease` against a sha read from `git ls-remote`, never one
  typed from memory. Hooks do not run at `rebase --continue` - a
  conflicted rebase can commit conflict markers unvetted; inspect before
  continuing. Never force-push any refspec containing main; before an amend
  or force-push, assert the branch as a hard gate
  (`[[ "$(git branch --show-current)" == "<branch>" ]]`), never as a
  printed check the chain ignores.
- A Signature is stamped, never typed: a commit's by the prepare-commit-msg
  hook, an issue's and a PR's by `corpus-yoga forge raise`, each derived
  from the session's own record (src/main/provider.py's signature()). A
  message drafted by hand carries none, so that a stamp that fails stands
  alone where it is seen. The grammar and the hooks are CONTRIBUTING.md's
  subject.

## building

- Build and test in a worktree outside the user's checkout, made by
  `corpus-yoga test prepare <pr|branch|commit> --in <scratch>/wt-<issue>`, run
  in that checkout, and by no other command: it leaves the worktree detached,
  at what the forge holds, with its parsers generated (issues/1443). Dispose of the worktree when its PR merges. The
  worktree holds no corpus and needs none: a commit is src/rsc only and the
  dev gate is complete over it - corpus data is never in the dev actor's
  extent, and any act that changes the user's data runs in the user's checkout
  on the user's word.
- A test over the user's data runs over a copy, in a worktree made for that
  test by the same command with `--data` and removed after it, never one
  made by hand; its answer is read before the command that changes anything
  is given (issues/1439). A worktree, or a folder of files with no
  repository, is refused, and not offered, an act that changes what it does
  not hold as its own, as rsc/layout.csv and rsc/machine/tool.csv say.
- An act a worktree is refused - `corpus-yoga test prepare`, the forge's merge
  and rebase, a migration - is tried in the user's checkout, on the PR's
  branch and on the user's word, never in a stand-in made by hand: no scratch
  clone, copied cache or linked data. The gate's own planted trees are no
  stand-in. Where any trial needs a step by hand before it can start or go on,
  that need is its result: it is told to the user and written in the PR before
  anything is repaired, and a later pass never replaces it. What neither the
  gate nor a trial has run is said in the PR to be untested (issues/1443).
- A script an agent writes for itself is disclosed: the message that first
  relies on it, and any PR whose evidence came through it, says that it
  exists, why no corpus-yoga command served, and what it changes, repeats or
  leaves out. Disclosing one is never a fault, and is how a missing command
  is found: the user is told of the gap, and it is an issue to file. An
  undisclosed one makes every result that came through it unproven, and those
  results are said again as such.
- A gate, a check, a rebase and a merge are judged by the corpus-yoga command
  itself, and its own output is what is reported: a disclosed script may help
  to find a fault, and never says that there is none.
- A command that writes asserts its directory first: a scratch worktree can
  vanish between turns, and a failed cd leaves the shell in the user's
  checkout.
- Before every commit the diff's shape is read against the change's intent
  (`git diff --stat` and a spot-read): an append that deletes lines is a
  defect however green the gate.
- Commit the WHOLE worktree state (`git add -A`); never curate the index -
  a partially staged commit publishes a tree the gate never arbitrated.
  Commit-gate-commit until clean: add, commit, add, commit - let the try
  fail.
- Push as `git push origin HEAD:refs/heads/issue-<n>-<slug>`, after the
  last dev gate has run as the user's room runs it: `env -u
  CORPUS_YOGA_VENV ./corpus-yoga test run --fresh` in the worktree.
- A verdict is written after its evidence is read, never in the command
  that produces it: a commit and its push are separate calls with the
  hook's verdict read between them, and no chain that ends in a push runs
  in the background.
- Never pipe a gating command (`git commit ... | tail -1` reports the
  pipe's tail, not the veto) - run it bare and let its failure stop the
  chain.
- Never chain `--amend` after a fallible step: an amend aims at whatever
  HEAD is, and a silently failed predecessor re-aims it at the wrong
  commit. Where a specific commit is meant, create it by construction
  (`git cherry-pick -n <sha> && git commit -m "<message>"`) rather than
  amending it into being.
- A demonstration of uncommitted work runs in the worktree, never against
  the branch ref - the ref lacks the edits, and the demo silently exercises
  old code.
- The user's checkout is the room a PR is tested in, and it runs
  corpus-yoga commands only, the agent's included: gh, git, lints, probes
  and demonstrations run in the agent's worktree, and the room's state is
  read through corpus-yoga's status faces. Its hooks, shell rc, mounts,
  venv and caches are never altered to get an agent's commit through; an
  act with no corpus-yoga verb is an issue to file. No commit or push
  starts there unbidden, and the agent never asks to commit; the user
  announces satisfaction. Enacting verbs (satisfy, install, rm, deposit) run
  only when the current message asks; testing means the status and
  dry-run faces, and `corpus-yoga test prepare`, which an agent runs unasked,
  since it changes no file and no branch of the checkout.
- Outside its own worktrees and scratch folder, an agent asks before it runs
  a script of its own, or any command that is not corpus-yoga's, that changes
  something: disclosing it is not leave to run it. What this file already
  orders, such as the push of the agent's own branch, needs no second asking.
- Only the user's words ask: a message that is only a command, a path or an
  output line, and an editor's file-attachment notice, are subjects to
  discuss, never acts to perform.
- If the repo is not greppable enough, fix the repo. A rename fixes every
  caller, printed remedies included.
- A file lives at the level of its subject and is named for its operation,
  never its caller, occasion, or reader. Names are singular, containers
  included. Identifiers name their referent - no contractions (s, V, errs),
  in probes as much as in committed code.
- Names specify and unify: roots classify by purpose, never by file format
  or language - content type is dressing, and polyglot faces of one
  operation are siblings by stem. A verb is agentive and transitive - the
  invoker acts, the artifact undergoes.
- Every printed line is a fact built as data and rendered by the one
  printer (facts.lines, facts.opening); a command, an aim line or a YAML
  line is built through one API from the declaration it names, never
  typed at a print site, so that grep finds one call site per meaning.
- Sibling files share one shape: field order and encoding match the family.
  When editing files programmatically, match each file's existing encoding;
  never re-encode strings the change does not touch.
- Comments state constraints an otherwise-correct edit would violate -
  nothing else. No narration, no provenance, no dates, no history; the
  retirement gradient is plainer name, smaller structure, declaration,
  generated code. History lives in commit messages and changelogs.
- Declarations: `r`, `w` and `consumes` hold repo-relative file path
  prefixes only - `consumes` the prefixes a verb removes after reading, a
  dequeue from another command's `w`; anything reaching outside the tree is a
  send or x by definition. A verb's
  help says its intent; its declared effects are its extent, rendered from
  the declaration and never restated by hand.
- The repository root is found once, by the launcher standing at it, and
  handed to every run as CORPUS_YOGA_ROOT; what the launcher does not start is
  handed it by what starts it - git, for a hook. No script derives its root
  from its own address, so a moved script runs where it stands and xref finds
  what still names its old one.
- Scripted text edits use python string replacement, never sed or perl -
  path-laden patterns collide with delimiters.

## testing

- The user tests PRE-merge from the branch checkout, usr gate included, and
  merges from that checkout after the flip. Usr testing catches dev failure;
  the PR's "to test" prescribes that run and names its arbiter.
- A check over rendered output samples the gate's room: a state-dependent
  line is verified by planting the state and running the gate with it in
  place, and wording that only one state selects moves into declared data.
- Ordering and invalidation never derive from clocks: content and issued
  intents order; a timestamp is a label. CALCULUS L9 (Currency) is the
  system-side law.

## text and output

- Punctuation in everything repo-bound is " - " (space, hyphen, space).
  Both em-dash forms are wrong.
- The Signature is the only attribution: no generated-with footers, no
  co-author lines, anywhere.
- A post to the forge - an issue, a pull request, a comment or a commit
  message - calls the maintainer "the maintainer", never by name. A pasted
  path, a command's output and a title are data, and stay as they are. The
  summary an agent writes at a compaction calls the maintainer the same: the
  rest of the session takes its words from there (issues/1459).
- Write plainly: state the one fact, shortest path. Delete documentation
  that restates behavior rather than polishing it. Communication is for the
  other person - name branches, rooms, agents, and dates; no deixis, no
  knowledge that lives only in the writer's session.
- No arrow chains (a -> b -> c) in prose or replies - name the relation in
  words.
- No metonymy in output: printed relations name both sides concretely
  (local / remote-by-name); no repo imagery in code, output, commits, or
  replies.
- What a provider's key means is a reading, never a fact: a schema
  description, changelog, PR or finding states the observations with
  their anchors (session, record, version), names the reading as a
  reading, and says what would contradict it.
- Moods are load-bearing: indicative only for facts anchored to a sha or
  date; "should" for every normative clause, titles included.
- Committed artifacts carry no indexicals: name the room and the date -
  "this machine" dereferences differently per room.
- Every time-word derives from a dereference performed this turn or is not
  written.
- An anchor to the forge is written in the form its reader follows. In a
  committed file or a commit message it is the path segment, issues/N or
  pull/N, never a hash: a hash is YAML's comment, a URL's fragment and a
  shell's, and names no sequence (`anchor.names_its_sequence` holds the
  files). In prose an author writes for the forge - an issue's or a PR's body,
  a comment, a ledger note - it is `issue #N` or `pull #N`: GitHub links it,
  and the word names the kind, which the raise holds to the forge's own. What the forge generates for GitHub's
  parser keeps the grammar the parser reads. An author's anchor closes
  nothing: the raise refuses a PR's body that holds a closing word directly
  before a hash, and the merge reads the closing references back
  (issues/884).
- Verify world state before asserting: re-check cheap external facts (git,
  files, push state) rather than restating transcript memory; an anchored
  claim needs no re-check - the anchor is the scoping.
- Command output keeps the contract: one ask, one verdict (done or not
  done), evidence beneath as grist. A verb wrapping an external authority
  echoes the command, executes it, and relays its verdict verbatim - never
  simulates the authority's judgment.
- Every artifact serves both audiences - human-amenable and agent-amenable,
  dual forms derived from one authority.
- When corrected, the artifact carries the fact only - no defense of the
  superseded framing.
- Mechanisms keep their tenses: an exception is the immanent present; a
  notification is a certified past (carrying its get) or an intensive
  future. Storing an exception converts it, and the tense must change with
  it.
