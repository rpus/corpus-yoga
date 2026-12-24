# Contributing

Raise a PR with `./corpus-yoga forge raise pr <issue>... --head <branch> --body <file>`
(issues/884): the title is the first issue's title, verbatim, and the why section is one aim
line per issue, `- aims to complete #N - <title>`, both generated, so that no aim is
written by hand and the merge reads exactly what the forge wrote. Raise an issue with
`./corpus-yoga forge raise issue --title <should> --body <file> [--blocked-by N]...
[--blocks N]... [--supersedes N]` (issues/887): the title is held to be a should, each
relation is wired through the blocked_by API as the issue is raised and read back, and a
superseded issue is closed with its relations transferred and its ledger note posted,
in the one act. Both faces stamp the Signature from the triad the commit hook uses and
derive what they can - the PR's base, the issue's as-at anchor from the forge's main -
so the body file carries the drafter's sections alone, as the two templates teach them,
and nothing the forge writes. An open blocker not aimed at refuses a PR's raise as it
would the merge (issues/482). The body as sent is kept under `logs/forge/raise/`.

Amend a standing body with `./corpus-yoga forge amend <number> --body <file>`, the drafter's
sections again and whole: the Signature, the aim lines, the as-at anchor and the supersession
line stay as the raise wrote them. Comment on a thread with `./corpus-yoga forge comment
<number> --body <file>`, the Signature stamped. `raise`, `amend`, `comment` and `merge` each
refuse a post holding a value that names the person who runs the forge, and say its kind and
where it stands, never the value (issues/1359, `src/main/redaction.py`).

Rebase an open PR onto main with `./corpus-yoga forge rebase <pr>` whenever a test needs main's
merged work (issues/1147, `src/main/cli/forge/rebase.json`): the merge's own refusals and
relocation, by the steps the merge takes - in a detached worktree under `tmp/`, named for the act,
conflicts in `rsc/test/`'s regenerated artifacts taken by the syntactic rule below, any other halting with the branch and
this checkout as found, to be settled by hand - and every local copy of the branch brought
level with the relocated head, by reset, never by pull, which would merge the old commits with
their replays. It refuses where the merge's relocation would, and does
nothing the merge does after it.

Merge with `./corpus-yoga forge merge <pr>` — the reviewer's one act (issues/483). It is a straight
line of echoed commands — refuse, relocate if the base moved (in a detached worktree
under `tmp/`, never in this checkout - issues/507), stand at the head and run
the data gate, flip the body, squash pinned to the head every check saw, converge this
checkout — and every
refusal in it is git's or gh's own, relayed verbatim; the judgment lives in the forge's
declared settings (`src/main/cli/forge/forge.csv`, reconciled by `corpus-yoga forge` and
`corpus-yoga forge push`), never in the wrapper. The data gate is `corpus-yoga pipeline run`
(which opens on the commit gate), then `corpus-yoga pipeline collate`: the merge runs both at the head being merged in a detached
worktree of its own under `tmp/`, the head's code over this checkout's corpus
reached by link, and halts on red with the worktree disposed of and one last word naming
the halt (issues/541, issues/549, issues/601, issues/937); this checkout stands where it stood until
the fast-forward. Run the merge from any clean checkout of this repo - the corpus is what the
gate needs, and it lives here. It squash-merges with **no message flags**, because
`squash_merge_commit_message: COMMIT_MESSAGES` is what assembles the body from the
branch's commits and keeps each one's `Signature:` line, the join key into the
captured session corpus. A hand-written `--body` discards them all.

`forge.csv` also declares the default branch's protection, the rows named `protection.`:
main refuses a force-push and a deletion from every account, administrators included
(issues/623), so that linear history is the forge's refusal and no actor's care.

`./corpus-yoga forge` alone is the read-only reconciliation, so a reviewer or a fresh cloner
can see what the forge does to a merge without having to merge one to find out; and
`./corpus-yoga forge push` makes the forge agree with `src/main/cli/forge/forge.csv` rather than
printing a `gh` command for someone to copy; what it would set is the bare `./corpus-yoga forge`'s
to say, since the status is the dry run (issues/881). It writes outside the repo, to a server other people see.

Squash-only PRs (enforced by forge settings). main carries one narrated commit per
landed idea; if a PR can't be squashed, it was not atomic. A branch may hold many
commits — the squash keeps every one of their messages and signatures. The flip is a
STEP of the merge, not a command (issues/483): `corpus-yoga forge merge <pr>` refuses first (a
non-OPEN PR, a body with nothing to flip, a title that copies no aimed issue — issues/479 —
an unaimed open blocker — issues/482 — an aim line outside the aim's grammar — issues/884 — or refuse-class drift), relocates a moved base -
replaying only the commits the base does not already hold, tree for tree, so a
stacked branch sheds its merged parent (issues/585) - and resyncs a held checkout, then flips "aims to complete #N" to `closes #N` as the last
edit before the squash — a refused squash restores the body as found
(.github/PULL_REQUEST_TEMPLATE.md holds that grammar) — reads the PR's closing
references back from the forge and refuses, restoring the body, where they are not the
aimed set (issues/884), so what the flip rewrote and what the squash closes are one set; after
the squash it reads each aimed issue's state and counts what the forge closed: the squash publishes the
title — a verbatim copy of the title of an issue the body aims to complete — as
main's subject line, and the commits as reviewed, every message and Signature
intact.

An issue states what *should* be true; a PR that closes it reads as the claim that it
now is. Where that claim is a standing property the code must keep — not a one-off
change — make it a named check in `src/test/dev/run.py`, labelled for the property
and the issue, so the PR asserts a compliance the dev gate can see and a later regression
trips a check that names what it broke. issues/22 is the worked example: the issue states the
`accumulate` contract, `rsc/CALCULUS.md` carries the sentence, and
`check_accumulate_contract` (labelled `accumulate: the CALCULUS trajectory contract
(issues/22)`) holds the code to it — its own commit verified it by breaking the rule and
watching the check fail. A guarantee whose only witness is a pull-request description is
not guarded.

A PR's to-test names its arbiter gate. Where that arbiter is the usr gate — a change
the dev gate is green on both sides of — the merge waits until the usr gate has run
green over real data on some machine, and the PR says where and when. A data-less
room cannot run it and says so; a stated skip is honest, an unstated one reads as
green. The dev gate's half needs no such sentence: the pre-commit hook and the merge
chain run it themselves.

Merge with the bare command — **no message flags**:

```bash
gh pr merge <n> --squash
```

Do NOT pass `--subject` or `--body`. The forge sets `squash_merge_commit_message:
COMMIT_MESSAGES`, so GitHub composes the squash commit from the branch's commit
messages — which carry each `Signature:` trailer. A custom body overrides that
composition: the signature never reaches main, and the `Co-Authored-By` line the
commit hook strips locally survives instead — an unsigned, co-authored commit on
main. Write the record in the commits; the pull-request description is review
conversation, not the record.

Every commit is signed `Signature: machine/provider/session` by the local
`prepare-commit-msg` hook (`src/main/stamp_signature.sh`, which the installed copy of `rsc/test/prepare-commit-msg-hook.sh` runs from the committing tree), which also drops the
model co-author (it is derivable from the session), and refuses a commit whose Signature it
cannot derive, saying why - never signing it with less than its session (issues/1216). Every verb's log under `logs/`
opens with the same triad in its header line, so a log names the session that ran the
verb as a commit names the session that drafted it; `src/main/provider.py`'s
`signature()` is the one derivation, and `src/main/provider.sh` its shell face.

A merge conflict is almost always confined to the check's three regenerated artifacts -
two derived files and the curated expectation beside one of them:

- `rsc/test/run.log` (derived)
- `rsc/test/xref.csv` (derived) and `rsc/test/xref_expected_score` (curated)

Do not hand-merge any of them, and do not compute the counts. Because the dev gate rewrites
or reports all three, the resolution is **syntactic** — take either side of each conflicted
artifact (`git checkout --theirs -- <artifact>`; the choice cannot matter) to clear the
markers, then run `./corpus-yoga test run`: it rewrites the two derived files, and its `xref: …`
line reports the live counts the curated one should hold, `expected X, got Y`. Set the curated
file to what the check reports, stage what it rewrote, and run once more to confirm the dev gate
is green. The check computes the merged numbers; your job is to run it. The two hooks beside them
in `rsc/test/`, `pre-commit-hook.sh` and `prepare-commit-msg-hook.sh`, are code, outside the class:
a conflict in one is resolved by hand, as one in the source is - and `corpus-yoga forge merge`'s
relocation halts on it (`SYNTACTIC_CLASS` in `src/main/cli/forge/forge.sh`).

This works because the generated files absorb only the counting. A real conflict — two
branches changing what a check *asserts* — lands in the source (`src/test/dev/run.py`,
a schema file), where git makes you look at it, never inside `rsc/test/`. Since the
artifacts have their own directory now, the two cases are told apart by path: a conflict in
`rsc/test/` is syntactic; one outside it is real.

When a change's correctness depends on what a *fresh clone* sees — the expectation files
above, the xref counts, or anything deriving from `.gitignore` (the xref scan's skip-roots
do) — build it in a worktree outside the repo and run the dev gate from there rather than from
your working checkout. A checkout carries machine-local leftovers the scan can see; a fresh
worktree carries none, so the counts it reports are what a clone would report and not what
one disk happens to hold. It also keeps the evidence independent: the PR text asserts, the
diff shows, and the counts come from machinery that has read neither.

The same fact draws the line between the two actors. A detached worktree holds no corpus
and needs none: a commit is src/ and rsc/ only, and the dev gate is complete over exactly
that - so an agent building there never has the corpus in its extent, by construction
rather than by policy. The corpus lives in the owner's checkout, and every act that touches
it - the usr gate's run, the disposals, and the merge itself - runs there, under the owner's
hands; the merge is where the product half of a change's vetting happens, which is why it
is performed from that checkout and from nowhere else.

The corollary matters more than the technique: **never delete local files to make a gate
pass.** If a change would expose a machine's untracked leftovers to its own gate — dropping
an ignore rule does exactly that — say so in the pull request and let each machine clear its
own before the merge. Deleting state to get a green check destroys evidence and hides the
obligation from the room that owes it.
