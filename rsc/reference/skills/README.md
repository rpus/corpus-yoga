# skills reference

The skills the claude.ai sandbox held at `/mnt/skills/public`, as anthropics/skills publishes
them (Apache-2.0, each skill's `LICENSE.txt` held with it), byte-for-byte: one directory per skill
the held records use - docx, frontend-design, pdf, xlsx - each holding every file upstream holds
beneath `skills/<skill>/` and its own `CHANGELOG.md`. `provenance.csv` pins every file's URL,
upstream commit and SHA256; `reference.json` names upstream, the folder holding the skills, and
the skills held. The image `rsc/sandbox/Dockerfile` builds copies them, changelogs left out, so
building it fetches nothing from GitHub.

## the pin

Every file is held as upstream held it at commit 9d2f1ae (2026-07-01), the last before fa0fa64
(2026-07-16) removed docx's office unpack and pack scripts - held here as
`rsc/reference/skills/docx/scripts/office/unpack.py` and its `pack.py` - which the held chats
9a680e8c and a4c93d29 run. Each skill's pin is the newest commit touching `skills/<skill>/` then.
The skills the records only view (md, product-self-knowledge and the other unpublished ones) are
not held: no published commit holds them.

## currency

`corpus-yoga reference fetch` records what upstream holds now under `fetch/reference/skills/`;
`corpus-yoga reference` says each file missing here, drifted from its pin, or gone upstream.
Drift is information, never a mandate: the sandbox the records ran in is the authority, and
upstream moving says nothing about it.

## changing a pin

A pin moves only when a held record shows the sandbox held other files - a chat running a script
or reading a line the held files lack or give otherwise:

1. Raise an issue naming the record and the property.
2. Copy the files at the new commit in, with their `provenance.csv` rows (a fetch's
   `fetched.csv` rows where the commit is upstream's newest) and a changelog section `## <pin>`
   saying which record moved it; the dev gate holds the bytes to the rows.
3. Follow `rsc/sandbox/README.md`'s steps from the build: the rerun's counts decide.
