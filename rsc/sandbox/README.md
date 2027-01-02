# sandbox

The container `corpus-yoga browser rebuild` reruns a claude.ai chat's calls in - the second
rebuild strategy beside reading the record (issues/1318). `sandbox.json` declares how a chat's
container runs and which tools' calls are rerun; `Dockerfile` declares the image. `corpus-yoga
sandbox` says whether a docker daemon answers and whether the image of this folder's current
content is built; `corpus-yoga sandbox build` builds it. The image is tagged by the digest of
what the build reads - every file of this folder but `sandbox.json` and this README, and each held
skill's files - so a change to any names an image every room builds before its next rerun, and an
edit to a README or a changelog does not.

## what the rerun holds to

- A fresh container per chat, the chats in series. No network, every capability dropped, no new
  privileges; the chat's uploads are the one mount, read-only (`check_sandbox_sends_nothing`).
- Each command runs under `/bin/sh` - the records' errors read `/bin/sh: 1:` - at the call's own
  `start_timestamp`, in the whole second at or after it, never one before the call:
  `SOURCE_DATE_EPOCH` set to it for the tools that read it (pdfTeX), and the
  clock held there by libfaketime for those that ask the clock (the docx library, `date`).
- Each file or folder a call makes or changes has that call's time (`check_sandbox_files_have_their_calls_time`).
  The kernel stamps a file by the real clock, so `file_time.c`, built into the image and preloaded
  into every command, gives such a stamp as the call's time, and after the call the file is set to it
  (`dated`). A time a command sets itself stays.
- Each command lists every folder in the order of its entries' names: `sorted_listing.c`, built
  into the image and preloaded into every command, sorts what readdir hands out. A disk lists a
  folder in an order of its own - each room's Docker disk by a hash of its own - and a command that
  writes a folder's files in the order it lists them (the docx skill's `pack.py` zips its folder
  so) would write other bytes in each room (`check_sandbox_lists_by_name`). Claude's own sandbox
  listed by a hash too: no order reproduces the members of the one office file captured from it.
- Each command's python orders a set the same way every time, by `PYTHONHASHSEED=0`
  (`check_sandbox_orders_a_set_the_same_again`). Python orders it by a seed drawn for each process,
  so the order an answer in the record holds cannot be had again.
- A repeat rerun is compared with what `rebuilt/` holds up to the latitude `sandbox.json`
  declares per kind - for .docx, .xlsx and .pptx, the zip members' times; for .pdf, its identifier,
  and its two dates where they lie in the interval of the call that wrote them; and nothing else
  (`rerun.difference`). A file the same up to it stands untouched; the rebuild's line counts
  the same bytes, the same up to the latitude, and other - each other named. Any other is a
  finding: the expectation is curated, and a new latitude is declared here, with its evidence.
- A time a command writes into a file's content - `written_time`, by kind, member and element - is
  the same where it lies in the interval the record gives the call that wrote it, from its
  `start_timestamp` to its result's; the time the rerun wrote names the call. One outside is
  named. The rebuild compares a copy the person saved of a revision so.
- A copy the person saved (`data/input/claude/chat/suggested-revision/<chat>/<stem>-v<n><ext>`) is a
  candidate for that revision, planted in the rerun where the revision last came to stand. It is
  accepted where every answer of the record that turns on it is given with it in place, and else
  rejected by the first that is not (`rerun.vetted`). An answer turns on it where the rerun gives
  another without it. The answers that turn on it are read until the file is next changed. A later
  one that does not fit rejects nothing: the copy is wrong, or the record lacks a change made in
  between, and the record cannot tell which. The verdict names the first. Acceptance is
  consistency with the record: it never shows that Claude handed over those bytes. The file's
  modification time is what is said of when it was saved.
- The record is the oracle, call by call: a file a command whose answer differs from the
  record's wrote is untrusted, and so is a file whose edit or view the rerun finds otherwise. A
  file a command leaves with an untrusted file's bytes is its copy, untrusted too, even where it
  held those bytes before: the kernel's status-change time says that it was written. So is a file
  one command leaves with the same bytes as an untrusted file it changed. Copies are known by
  their bytes alone: where a trusted file and an untrusted one hold the same, nothing says which
  was copied, and the copy is untrusted.
- A command that failed in the chat can have further effects here: why is not known, since a chat
  does not record all a command depended on, such as the folder it ran in, and no such thing is
  guessed at. The answers decide. The chat is rerun again with each file that command changed put
  back, and the two reruns are compared at the first later answer that differs between them. Where
  that is the record's with the files put back, and not with them left in, they are put back
  (`rerun.undone`). Else they stay as the command left them, untrusted: it may have done in the
  chat too what it did here, and failed after. A file it newly made is not put back. Each remade
  file that is one put back, or a copy of one, says so beside it in `.working.txt`; a file that a
  command made from one does not.
- The tree compared is `watched` less `unwatched`.

## why the image is as it is

The evidence is the held records of 2026-12-21 (reading-room):

| line | evidence |
| --- | --- |
| Ubuntu 24.04 | the records' paths and package versions are 24.04's |
| TeX Live from the archive | the records' PDFs name pdfTeX 1.40.25, TeX Live 2023/Debian; 19c0cb0b's 21 PDFs rerun byte-identical twice |
| python 3.12, `python` | tracebacks under `/usr/local/lib/python3.12`; commands run `python` |
| no LANG | npm's tree in the records is ASCII (`` `-- ``) |
| npm prefix, docx 9.5.3 | `npm ls` in the records names `/home/claude/.npm-global` and docx@9.5.3 |
| pip packages | what the records' scripts import; the versions are those the image was first built with - the records do not name theirs |
| skills | `rsc/reference/skills`, held at the last upstream commit holding `rsc/reference/skills/docx/scripts/office/unpack.py` and its `pack.py`, which 9a680e8c and a4c93d29 run |
| no LibreOffice, no mermaid | the one call needing LibreOffice (1b5157dd's `recalc.py`) failed in the sandbox; no record calls mermaid |
| faketime | without it the docx library stamps the rerun's own time, and a4c93d29's and 9a680e8c's 13 .docx come out with other bytes each run; with it they repeat |
| file time | in reading-room on 2027-01-02, 1ded5137's answer at 2026-06-09T21:26:57, the listing of a zip, differed from the rerun's in its ten times alone, and its zip was given up for that |
| latitude | before a file had its call's time, across two reruns on 2026-12-21 (reading-room), the clock held, 12 files differed - a4c93d29's 10 .docx made by `pack.py` and 1b5157dd's 2 .xlsx - each in its zip members' times alone |
| written time | in reading-room on 2026-12-21 a saved copy of `arithmetic_universes_v4-v1.docx` (issues/1337) and the rerun's held 16 zip members, 15 the same; `docProps/core.xml` differed in `dcterms:created` and `dcterms:modified` alone, the saved copy's 2026-03-15T14:50:21.972Z between the call's 14:49:07.586 and its result's 14:50:32.067 |
| PDF date and identifier | in home-room on 2026-12-29 the person's `dialogue-v12.pdf` and the one the rerun compiles from the person's `dialogue-v12.tex` were 165287 bytes each and differed in 68, all in `CreationDate`, `ModDate` and `/ID`; the saved one's date, 14:18:40, lies in its call, which began at 14:18:38.894 |
| npm offline | without network npm retried past the 180s limit (a4c93d29's `npm install -g docx`); offline it answers from the image's cache at once |

The apt packages are the archive's current 24.04 builds at build time - a fracture: a rebuild
months apart may install newer point releases. The rerun's comparison says where that matters.

The records hold one sandbox per era, not one for all time: the newer tool family (`Bash`,
`Write`, `Edit`, `Read`, `SendUserFile`, in eec062a0, 50eea711, 95fc8e17) ran where `import
sympy` failed. The image models the older era; the newer era's commands mostly diverge, which
untrusts what they changed rather than giving wrong bytes.

## changing a line or a pin

A line changes only on evidence, and only where the rerun is no (demonstrably) worse:

1. Raise an issue whose should names the property - a record the image answers otherwise than
   the sandbox did, or a file the rerun could give and does not.
2. Change the line (or the pin, as `rsc/reference/skills/README.md` says), here and in the
   table above.
3. `corpus-yoga sandbox build`, then `corpus-yoga browser rebuild` in the room holding the
   corpus; compare its counts against the run before. The change stands where no file moves from
   "the same" to "other" and no file the rerun gave is lost; a file whose bytes change is read.
4. The PR's to-test gives both runs' counts.
