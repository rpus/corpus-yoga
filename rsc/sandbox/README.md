# sandbox

The container `corpus-yoga browser rebuild` reruns a claude.ai chat's calls in - the second
rebuild strategy beside reading the record (issues/1318). `sandbox.json` declares how a chat's
container runs and which tools' calls are rerun; `Dockerfile` declares the image. `corpus-yoga
sandbox` says whether a docker daemon answers and whether the image of this folder's current
content is built; `corpus-yoga sandbox build` builds it. The image is tagged by the digest of
this folder and of `rsc/reference/skills`, so any change to either names an image every room
builds before its next rerun.

## what the rerun holds to

- A fresh container per chat, the chats in series. No network, every capability dropped, no new
  privileges; the chat's uploads are the one mount, read-only (`check_sandbox_sends_nothing`).
- Each command runs under `/bin/sh` - the records' errors read `/bin/sh: 1:` - with
  `SOURCE_DATE_EPOCH` set to the call's own `start_timestamp`, so a tool that honours it (pdfTeX,
  zip writers) stamps the time the call ran.
- The record is the oracle, call by call: a file a command whose answer differs from the
  record's changed is untrusted, and so is a file whose edit or view the rerun finds otherwise.
  The tree compared is `watched` less `unwatched`.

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
