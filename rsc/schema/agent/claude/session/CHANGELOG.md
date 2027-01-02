# session schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `tmp/cache/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

## v42

Claude Code writes one shape v41 did not admit. The session reading-room staged with
`corpus-yoga agent capture` on 2027-01-02, 3d41e95a, is refused at v41 by the rehearsal of
2027-01-02T114224Z (issues/1473). Surveyed whole - each of its 10,793 records validated on its
own - v41 refuses 1: an `api-request-blob` record whose `tool_addition` block holds a `tool` of
`type` `tool_reference` and a `name`, where the 31 others the session holds carry a definition.

The `api-request-shape` record last before it lists the tool that the reference names, and lists
none of the 31 defined. That a tool is named, not defined, where the request's own list defines
it already is a reading of that one record, and the description says what would contradict it.

Validated on reading-room, 2027-01-02, over the staged session: v42 refuses none of the 10,793
records. v42 adds a branch, narrowing nothing, so every datum v41 admits, v42 admits.

### Replaces

v41

#### Restricted

None.

#### Relaxed

- `ToolAdditionBlock`: `tool` admits a `ToolReference` - `type` and `name`, both required; no
  other key - beside a `ToolAddition`.

#### Refactored

- `ToolRemoval` is named `ToolReference`, since a `tool_addition` block holds it too; its keys are
  unchanged.

## v41

Claude Code writes three shapes v40 did not admit. The two sessions reading-room staged with
`corpus-yoga agent capture` on 2027-01-01 are refused at v40 by the rehearsal of
2027-01-01T174653Z (issues/1471). Surveyed whole - each of their 12,023 records validated on its
own - v40 refuses 9:

- four `data-flow-records` records of 3d41e95a, holding six entries of two calls that wrote a
  memory, `mcp__memory__memory_write` and `mcp__memory__memory_str_replace`: `touched` with the
  action `write`, and `created` or `previous_version`;
- a record type of its own, `data-flow-incomplete`, two records of aceb73fa, a session begun in
  July 2026 under Claude Code 2.1.201 and continued on 2026-12-29 under 2.1.352;
- three `data-flow-records` records of aceb73fa, each response entry with a `mark_sent_by`, the
  session's own id.

What the codes of `data-flow-incomplete` mean, and what `mark_sent_by` means, is stated nowhere
the corpus holds. That the record marks a session whose data flow cannot be known whole is a
reading of one session, and its description says what would contradict it.

Validated on reading-room, 2027-01-01, over the staged sessions: v41 refuses none of the 12,023
records. v41 adds a record type, an enum value and optional keys, narrowing nothing, so every
datum v40 admits, v41 admits.

### Replaces

v40

#### Restricted

None.

#### Relaxed

- `Record`: gains the branch `DataFlowIncompleteRecord` - `type` "data-flow-incomplete", `v`,
  `sessionId` and `codes`, all required; no other key; `codes` closed over 9 and 24.
- `DataFlowToolUseEntry`: `touched.action` gains the value "write".
- `DataFlowToolUseEntry`: `touched` admits an optional `created`, closed over true.
- `DataFlowToolUseEntry`: `touched` admits an optional `previous_version`, a `MemoryVersionId`.
- `DataFlowResponseEntry`: admits an optional `mark_sent_by`, a `UuidV4`.

#### Refactored

None.

## v40

Claude Code writes three shapes v39 did not admit. The three sessions reading-room staged with
`corpus-yoga agent capture` on 2026-12-26 are refused at v39 by the rehearsal of
2026-12-26T215416Z (issues/1430). Surveyed whole - each of their 91,227 records validated on its
own - v39 refuses 54:

- a record type of its own, `curious-sprout`, 44 records of 3d41e95a and 8 of c47d8eb9, written
  under Claude Code 2.1.358;
- a `last-prompt` record without `lastPrompt`, the one such record of 3d7bdebb, a session of 6
  records under 2.1.352 that holds no user turn;
- a `data-flow-records` record of 3d41e95a, its entries calls of `mcp__memory__memory_read`: one
  `server` of `type` `unknown` without `id`, and two `touched` naming a memory, with a `version`
  and a `resource_kind`. The rehearsal, which stops at a session's first fault, does not name it.

What `curious-sprout` means is stated nowhere the corpus holds. That its `began` is when the run
of Claude Code that writes it began is a reading of two sessions, and that a `last-prompt` lacks
`lastPrompt` where no prompt was given is a reading of one record; each description says what
would contradict it.

Validated on reading-room, 2026-12-26, over the staged sessions: v40 refuses none of the 91,227
records. v40 adds a record type, enum values, a branch and optional keys, and drops two
requirements, narrowing nothing, so every datum v39 admits, v40 admits.

### Replaces

v39

#### Restricted

None.

#### Relaxed

- `Record`: gains the branch `CuriousSproutRecord` - `type` "curious-sprout", `sessionId`,
  `began`, `account` and `organization`, all required; no other key.
- `LastPromptRecord`: `lastPrompt` is optional.
- `McpServer`: `type` gains the value "unknown".
- `McpServer`: `id` is optional.
- `DataFlowToolUseEntry`: `touched.kind` gains the value "memory".
- `DataFlowToolUseEntry`: `touched.id` admits a `MemoryId` beside a `UuidV4`.
- `DataFlowToolUseEntry`: `touched` admits an optional `version`, a `MemoryVersionId`.
- `DataFlowToolUseEntry`: `touched` admits an optional `resource_kind`, closed over "memory".

#### Refactored

None.

## v39

Claude Code runs its turns on a newer model. Home-room's session 98cb92e4, staged by
`corpus-yoga agent capture` on 2026-12-26 under Claude Code 2.1.357 and 2.1.358, is refused at
v38 by the rehearsal of 2026-12-26T203608Z at its record 28, an `api-request` of
2026-12-24T18:13:54.348Z whose `params.model` is `claude-opus-5-6` (issues/1428). v38 admits
that id as an advisor's and not as a turn's, since no turn then held it.

Surveyed whole on home-room, 2026-12-26, over that rehearsal's conversion of the session - each
of its 13,153 records validated on its own - v38 refuses 3,555 records, each for that id alone:
the `message.model` of all 2,538 `assistant` records, and the `params.model` of 1,017
`api-request` records. With the id admitted as a turn's, none is refused. v39 adds one value to
one enum and narrows nothing, so every datum v38 admits, v39 admits.

### Replaces

v38

#### Restricted

None.

#### Relaxed

- `TurnModelId`: the enum admits `claude-opus-5-6`.

#### Refactored

None.

## v38

A session names a model as its advisor that no turn has run on. Reading-room's session c47d8eb9,
staged by `corpus-yoga agent capture` on 2026-12-23 under Claude Code 2.1.332 to 2.1.357, is
refused at v37 by the rehearsal of 2026-12-23T164616Z at its record 84890 (issues/1369): the
`api-request-shape` record of 2026-12-23T16:12:33.955Z, the session's first under 2.1.357,
declares the advisor tool with `model` `claude-opus-5-6`, which `ModelId` did not hold.
Surveyed whole, the session fails at 6 records, all of that id: the request shape, and the
`advisorModel` of the 5 turns after it. Every one of its 17,321 turns was written by
`claude-opus-5-5`, and none calls the advisor.

Captured again at 18:37 and rehearsed at 2026-12-23T183819Z, the session is refused at v38 by
its record 85087, a `data-flow-records` record of 16:54 under 2.1.357, whose `delta.after`
names an MCP tool call - `tool_name` `mcp__claude-vscode__getDiagnostics`, with
`mcp_tool_name` and `server` - where v37 closed `after` to `tool_name`, `tool_use_id` and
`no_message`, a narrower copy of `DataFlowToolUseEntry`, the type of the records' entries,
which carries the MCP keys on 410 entries of the union. `after` now takes that type.

Validated on reading-room, 2026-12-23, over the union with the copy captured at 18:37 - 410,900
session records - v37 refuses 170 records, the 169 that name `claude-opus-5-6` and record
85087, and v38 none; over the 135 captures, apiConversation v20 and v21 each refuse none.

`ModelId` was one set shared with apiConversation (issues/1024), so admitting the id as an
advisor's would have admitted it as a turn's and as a claude.ai conversation's too, where no
record holds it. v38 splits it by role (issues/1370): `TurnModelId` for the model that runs a
turn and both ends of a fallback, `AdvisorModelId` for the advisor the harness offers, each
holding the ids its members hold in the union - 38 held sessions of home-room and reading-room
and this staged one, surveyed on reading-room, 2026-12-23. `rsc/metamodel/join.csv` relates
both to apiConversation's `ConversationModelId` as drawn from one vocabulary.

### Replaces

v37

#### Restricted (non-material)

- `ModelId` is gone; `AssistantMessage.model`, `ApiRequestParams.model`,
  `SystemRecordType.originalModel` and `.fallbackModel`, and `FallbackBlock.from.model` and
  `.to.model` are typed by `TurnModelId`: `claude-fable-5`, `claude-fable-5-1`,
  `claude-fable-5-2`, `claude-opus-4-8`, `claude-opus-5`, `claude-opus-5-5`,
  `claude-sonnet-4-6`. A turn of `claude-haiku-4-5-20251001`, `claude-opus-4-6`,
  `claude-opus-4-7`, `claude-sonnet-5` or `claude-sonnet-5-5`, which no turn of the union
  holds, now fails.
- `AssistantTurnType.advisorModel` and `ToolDefinition.model` are typed by `AdvisorModelId`:
  `claude-fable-5-1`, `claude-fable-5-2`, `claude-opus-5-5`, `claude-opus-5-6`. An advisor of
  any other id now fails.

#### Relaxed

- `AdvisorModelId` admits `claude-opus-5-6`, which `ModelId` did not hold.
- `DataFlowRecordsRecord.delta.after` is typed by `DataFlowToolUseEntry`: it admits
  `mcp_tool_name`, `server` and `touched`, and its `no_message` admits false as well as true.

#### Refactored

- `AssistantTurnType.advisorModel`: the description reads the member as the model of the advisor
  the harness offered the turn, called or not, where it read it as the model consulted, and drops
  its one observed value.

## v37

Claude Code's session of 2026-12-22 carries two shapes v36 did not admit. Reading-room's session
c47d8eb9, staged by `corpus-yoga agent capture` on 2026-12-22 under Claude Code 2.1.332 to
2.1.353, is refused at v36 by the rehearsal of 2026-12-22T202251Z at its record 77523
(issues/1353). Surveyed whole - each record validated against v36 - it fails at 3 records:

- a record type of its own, `declined-call`, at records 77523 and 77650, both naming one Bash
  call the person declined at 2026-12-22T14:01:58.765Z, the second adding when the person wrote
  and sent the reason;
- a data-flow delta's `after` carrying `no_message`, true, at record 80199, the one delta whose
  `total` exceeds the one before by its 179 entries exactly, where each of the other 9 exceeds it
  by its entries less 1 or 2.

The second fault contradicts v36's description of `delta`, which said every `total` exceeds the
one before by its entries less 1 or 2; the description now names the exception.

v37 adds a record type and an optional key, narrowing nothing, so every datum v36 admits, v37
admits.

### Replaces

v36

#### Restricted

None.

#### Relaxed

- `Record`: gains the branch `DeclinedCallRecord` - `type` "declined-call", `sessionId` and
  `call`, all required; no other key. `call` holds `id`, `name`, `fromHost`, `madeElsewhere`,
  `at`, `input`, `message` and `markers`, all required, and `personWroteAt`, `personSentAt` and
  `personPostedAtMs`, optional; no other key.
- `DataFlowRecordsRecord`: a `delta`'s `after` admits an optional `no_message`, closed over true.

#### Refactored

- `DataFlowRecordsRecord`: the `delta` description names the delta whose `after` carries
  `no_message`, and `total`'s observed range reaches 6,733. No validation effect.

## v36

Claude Code's sessions of mid-December 2026 carry nine shapes v35 did not admit. The 10 sessions
reading-room's `corpus-yoga agent capture` staged on 2026-12-22, under Claude Code 2.1.332 to
2.1.353, are refused at v35 by the rehearsal of 2026-12-22T100333Z (issues/1340). Surveyed whole -
each fault admitted in a scratch copy of v35 and the sessions validated again, record by record,
until none failed - the faults are:

- a `session-owner` record's `via`, `"login"` on all 1,943 such records of sessions 02f1041c,
  8c9825eb and c47d8eb9;
- `entrypoint` `"sdk-cli"`, on 260 user, assistant and attachment records of the 9 staged
  sessions other than c47d8eb9;
- a record type of its own, `call-started`, 1,578 records of c47d8eb9 from
  2026-12-17T14:12:02.553Z, each naming a tool call by the id of a tool_use block of the session;
- a `data-flow-records` record's `delta`, on 7 records of c47d8eb9;
- a tool-use data-flow entry's `touched`, on 32 entries of c47d8eb9;
- a version-4 uuid as an MCP server's `id`, on the 4 entries whose server answers
  `mcp__claude-vscode__*`;
- a cache-control value without `ttl`, 6 values on two api-request records of 9fdd1e36;
- an api-request-blob message whose content is an empty array, once in c47d8eb9;
- an image block in a user turn's `toolUseResult` array, on 4 turns of 8c9825eb, 9699652d,
  b3345f72 and c47d8eb9.

What each key means is a reading, stated in the description that admits it with what would
contradict it. One reading in issues/1340 met its contradiction in the survey: `delta.total` is
not the count of the entries written before it (5,070 where 71,431 stand before); each `total`
exceeds the one before by its record's entries less 1 or 2, and the reading admitted is that the
record restates the entries after the one it names.

Validated on reading-room, 2026-12-22: v35 refuses the 10 staged sessions, and v36 admits them,
75,849 records, and the 28 sessions the store holds, 262,034 records. v36 adds optional keys, an
enum value, a record type and two branches, and drops a requirement and a minimum, narrowing
nothing, so every datum v35 admits, v36 admits.

### Replaces

v35

#### Restricted

None.

#### Relaxed

- `SessionOwnerRecord`: admits an optional `via`, closed over "login".
- `Entrypoint`: gains the value "sdk-cli".
- `Record`: gains the branch `CallStartedRecord` - `type` "call-started", `sessionId`,
  `timestamp`, `toolUseId`, `name`, `input`, `promptUuid` and `lastRowUuid`, all required; no
  other key.
- `DataFlowRecordsRecord`: admits an optional `delta` - `after`, a tool use's `tool_name` and
  `tool_use_id`, and `total`, a non-negative integer, both required; no other key.
- `DataFlowToolUseEntry`: admits an optional `touched` - `action` closed over "read", `kind`
  closed over "artifact", `id` a `UuidV4`, all required; no other key.
- `McpServer`: `id` admits a `UuidV4` beside a `UuidV5`.
- `CacheControlValue`: `ttl` is optional.
- `ApiRequestMessageContent`: an array may be empty.
- `UserTurnType`: a `toolUseResult` array's items admit an `ImageBlock` beside a `TextBlock`.

#### Refactored

None.

## v35

A tool use's data-flow entry can name the MCP server that answered it. Reading-room's session
`c47d8eb9-e7e5-463a-9933-86d8e60f5bdf`, staged on 2026-12-12, is refused at v34 by the rehearsal
of 2026-12-12T193603Z at its record 16512, a `data-flow-records` record, at `records/0`
(issues/1256). Surveyed whole against v34, the session's 19,388 records fail on 4, and on nothing
but 12 entries of `DataFlowToolUseEntry` across them. Each of the 12 is one of the session's calls
to an MCP tool, carrying two keys v34 did not admit:

- `mcp_tool_name` - `read` (8), `guide` (2), `list_artifacts` (2), each the part of `tool_name`
  after its last `__`.
- `server` - `type` `claude_ai_connector` with `id` and `directory_id` null (10, the Claude Docs
  connector), or `type` `anthropic` with `id` alone (2, the artifacts server). All 12 `id`s are
  version-5 uuids.

No other held or staged session carried either key on 2026-12-12. That `mcp_tool_name` is the
tool's name on its server, and that `server` names the server that answered, are readings of one
session's 12 entries, which a value that is not the suffix of `tool_name`, or a `server` on a tool
no MCP server provides, would contradict.

Validated on reading-room, 2026-12-12, over the staged session: v34 refuses it at its 4 records,
and v35 admits all 19,388. v35 adds two optional keys to an entry and two definitions, and
narrows nothing, so every datum v34 admits, v35 admits.

### Replaces

v34

#### Restricted

None.

#### Relaxed

- `DataFlowToolUseEntry`: admits an optional `mcp_tool_name`, a string.
- `DataFlowToolUseEntry`: admits an optional `server`, an `McpServer` - `type` closed over
  "claude_ai_connector" and "anthropic", and `id` a `UuidV5`, both required; `directory_id`
  null and optional; no other key.

#### Refactored

None.

## v34

A session can carry the route its API requests take, and an api-request record the account it ran
under. Home-room's session `1e0630ef-74a9-4112-a65c-cb008f1c5017`, written from 2026-12-08 by Claude
Code 2.1.337 to 2.1.341 and staged by `corpus-yoga agent capture` on 2026-12-10, is refused at v33 by
the rehearsal of 2026-12-10T223531Z at its record 1, of type `api-request-route` (issues/1236).
Surveyed whole against v33, each record against the `Record` branch nearest it, the session's
conversion (3,291 records) fails on 345 records, in two shapes, and no others:

- `api-request-route`, a record type no version declared: 152 records, the first at record 1, each
  with exactly `type`, `provider`, `credential` and `sessionId` - `provider` "anthropic",
  `credential` "login" and `sessionId` the session's own on all 152.
- `account` on an `api-request` record: 193 of the session's 355, every one from record 1552, of
  2026-12-08T22:30:06.410Z under Claude Code 2.1.339, onward - 64 lowercase hexadecimal digits, one
  value on all 193. The 162 before it carry none, nor do the 8,199 `api-request` records of the 27
  held sessions.

That the route record names where the session's requests go and with what credential, and that
`account` is a digest naming the account a request ran under, are readings of one session, which
requests sent to another provider than the route records name, or a second `account` within one
account's sessions, would contradict.

Validated on home-room, 2026-12-10, over the rehearsal's conversion of the staged session and the
27 held sessions' verdict records: v33 refuses the staged one, at its 345 records, and admits the
27; v34 admits all 28. v34 adds one record branch, whose type no other branch admits, and one
optional key, and narrows nothing, so every datum v33 admits, v34 admits.

### Replaces

v33

#### Restricted

None.

#### Relaxed

- `Record`: admits an `ApiRequestRouteRecord` - `type` "api-request-route", `provider` and
  `credential` strings, `sessionId` a `UuidV4`, all four required, no other key.
- `ApiRequestRecord`: admits an optional `account`, a `HexDigest64`.

#### Refactored

None.

## v33

A subagent's hand-back carries a tool use id, and a data-flow entry can mark a tool use no message
of the transcript carries. Reading-room's live session `c47d8eb9-e7e5-463a-9933-86d8e60f5bdf`, of
Claude Code 2.1.332, staged by `corpus-yoga agent capture`, is refused at v32 by the rehearsal of
2026-11-29T180221Z at its record 11997: a peer origin holding the key `handbackToolUseId`
(issues/1214). Checked against v32 whole, the rehearsal's conversion of the session (12,711
records) fails on seven records, in two shapes, and no others:

- `handbackToolUseId` on the origin of four `user` turns of 2026-11-28, records 11997, 12018,
  12038 and 12057, each a subagent's final report: `kind` "peer", the six keys v32 declares beside
  it - `name` "Explore", `handback` true, `from` equal to `senderTaskId` on all four - and
  `handbackToolUseId`, `toolu_` and 24 letters and digits on all four. None of the four is the id
  of a `tool_use` block in the transcript; the `Agent` calls that launched the four subagents,
  records 11928 to 11931, carry four other ids.
- `no_message` true on six `{tool_name, tool_use_id}` entries of three `data-flow-records` records
  without `snapshot`, records 12012, 12031 and 12053: three with `tool_name` "SubagentHandback",
  each `tool_use_id` the `handbackToolUseId` of records 11997, 12018 and 12038, and three with
  `tool_name` "Bash", whose ids no `tool_use` block in the transcript holds either. The session's
  other 954 such entries, all on its two `snapshot` records, carry no `no_message`.

That `handbackToolUseId` is the id the harness gives the hand-back itself, and that `no_message`
marks a tool use no message of this transcript carries, are readings of one session, which a
hand-back carrying the id of the `Agent` call that launched its subagent, or a marked entry whose
id a `tool_use` block in the transcript holds, would contradict.

Validated on reading-room, 2026-11-29, over the rehearsal's conversion of the staged session and
the 26 held sessions' conversions: v32 refuses the staged one, at its seven records, and admits the
26; v33 admits all 27. v33 adds two optional keys and narrows nothing, so every datum v32 admits,
v33 admits.

### Replaces

v32

#### Restricted

None.

#### Relaxed

- `PeerTurnOrigin`: admits an optional `handbackToolUseId`, a `ToolUseId`.
- `DataFlowToolUseEntry`: admits an optional `no_message`, a boolean.

#### Refactored

- `PeerTurnOrigin`'s description and its `name`'s, and `DataFlowToolUseEntry`'s description, name
  the four hand-backs and six entries of c47d8eb9 beside the observations v30 and v32 recorded. No
  validation effect.

## v32

A session records that it continues from a session it compacted, and Claude Code 2.1.332 records
each request's place in a thread. Two of reading-room's live sessions, staged by `corpus-yoga agent
capture` on 2026-11-26, are refused at v31 by the rehearsal of 2026-11-26T115120Z:
`380a1912-9383-46d7-8203-2b8d527eb727` at its record 5283, a record of a kind the union did not
list, `{"type": "derived-from", ...}`, and `c47d8eb9-e7e5-463a-9933-86d8e60f5bdf` at its record 26,
an `api-request` record carrying `thread` and `echoWireToolInputs` (issues/1175). Checked against
v31 whole, the rehearsal's conversions of the two sessions (5,310 and 3,209 records) carry three
new shapes and no other fault:

- `derived-from`, once in each, at record 5283 and record 2363: `type`, `v` 1, `sessionId` the
  session's own uuid, and `sessions`, one entry `{id, type, via}` - `id` the session's own uuid,
  `type` "claude_code_session", `via` "compact".
- `data-flow-records` with `snapshot` true, once in each, four and eight records after the
  `derived-from`: its `records` hold the four entry shapes v31 admits and a fifth,
  `{tool_name, tool_use_id}`, 517 and 232 times; every `tool_use_id` is `toolu_` and 24 letters and
  digits, every `tool_name` Bash, Write, Edit, Read, Skill or ToolSearch. The other 1,124
  `data-flow-records` records carry neither.
- `thread` and `echoWireToolInputs` on every one of c47d8eb9's 387 `api-request` records, of
  Claude Code 2.1.332: `echoWireToolInputs` true on all; `thread` `{type: "create"}` on 15 and
  `{type: "continue", previous_message_id}` on 372, every `previous_message_id` `msg_` and 24
  letters and digits. Record 26's `params.betas` lists `message-threads-2026-08-12`. 380a1912's
  585 `api-request` records, of 2.1.331, carry neither key.

None of the 25 sessions held on reading-room carries any of the three. That `derived-from` marks
a session continuing from one it compacted, that the snapshot restates the data flow across that
compaction, and that `thread` places a request in a server-side message thread are readings of two
sessions, which a `via` other than compact, an `id` naming another session, or a continue naming
no earlier response would test.

Validated on reading-room, 2026-11-26, over the rehearsal's conversions of the two staged sessions
and the 25 held sessions' conversions: v31 refuses the two staged ones, at records 5283 and 26, and
admits the 25; v32 admits all 27. v32 adds one record kind, one entry kind and three optional keys
and narrows nothing, so every datum v31 admits, v32 admits.

### Replaces

v31

#### Restricted

None.

#### Relaxed

- `Record`: admits `DerivedFromRecord` - `type` "derived-from", `v` 1, `sessionId` a `UuidV4`, and `sessions`, an array of `DerivedFromSession` (`id` a `UuidV4`, `type` and `via` strings), each closed.
- `DataFlowRecordsRecord`: admits an optional `snapshot`, a boolean.
- `DataFlowEntry`: admits `DataFlowToolUseEntry` - `tool_name` and `tool_use_id`, a `ToolUseId` (`^toolu_[0-9A-Za-z]{24}$`), closed.
- `ApiRequestRecord`: admits an optional `thread`, an `ApiRequestThread` - `ApiRequestThreadCreate` (`type` "create") or `ApiRequestThreadContinue` (`type` "continue" and `previous_message_id`, a `ResponseId`), each closed - and an optional `echoWireToolInputs`, a boolean.

#### Refactored

None.

## v31

A session records which responses and events fed which. Reading-room's live session
`380a1912-9383-46d7-8203-2b8d527eb727`, of Claude Code 2.1.331, staged by `corpus-yoga agent
capture`, is refused at v30 by the rehearsal of 2026-11-25T103040Z at its record 10: a record of
a kind the union did not list, `{"type": "data-flow-records", "v": 1, "sessionId": "380a1912-…",
"records": [...]}`. As staged for the rehearsal of 2026-11-25T131106Z the transcript holds 485 such
records of its 3,794 lines, the first at line 11; every one has those four keys and `v` 1;
`records` is empty on 1, holds one entry on 479 and two on 5. The 489 entries take four shapes -
`{response_id}` once, the session's first; `{response_id, listed}` on 483, `listed` one earlier
response id; `{event_id, tool_name}` twice, HookText and Read; `{event_id, touched}` twice, each
`{kind: "memory", action: "write"}`, its `id` `local_instructions_380a1912-…` and
`local_380a1912-…`; and `{event_id, source}` once, `{type: "unknown", id: null}`. Every response id
is `msg_` and 24 letters and digits, every event id `event_` and a version 4 uuid. No session held
on reading-room carries the kind (issues/1155). That it is the harness's record of which responses
and events fed which is a reading of one session, which an entry naming anything else would test.

A first cut of v31, closed to the three shapes the transcript held at 10:30, was refused by the
rehearsal of 13:11 at record 3714 for the `source` entry; the session was still running, and its
transcript can show a shape no earlier part held.

Validated on reading-room, 2026-11-25, over the 13:11 rehearsal's conversion of the staged
session and the 24 held sessions' conversions: v30 refuses the staged one at record 10 and admits
the 24; v31 admits all 25. v31 adds one record kind and narrows nothing, so every datum v30
admits, v31 admits.

### Replaces

v30

#### Restricted

None.

#### Relaxed

- `Record`: admits `DataFlowRecordsRecord` - `type` "data-flow-records", `v` 1, `sessionId` a `UuidV4`, and `records`, an array of `DataFlowEntry`: a `DataFlowResponseEntry` (`response_id` and an optional `listed`, each a `ResponseId`), a `DataFlowToolEntry` (`event_id`, an `EventId`, and `tool_name`), a `DataFlowTouchEntry` (`event_id` and `touched`, of `kind`, `id` and `action`) or a `DataFlowSourceEntry` (`event_id` and `source`, of `type` and an `id` that is a string or null), each closed.

#### Refactored

None.

## v30

A turn can come from another agent of the session. Reading-room's session
`e2d2039d-b1e5-4691-99f9-f0629d13e243`, staged on 2026-11-13, is refused at v29 at its
record 48370, a `user` turn of Claude Code 2.1.322 that delivers a subagent's final report to
the session that launched it. Its `origin` has `kind` "peer" and six more keys, which
`TurnOrigin` closed: `from` and `senderTaskId`, both the subagent's 17-character hexadecimal
id; `name`, its agent type, "general-purpose"; `body`, the report beneath a frame the harness
writes; `handbackReportText`, the report alone; and `handback`, true. It is the only record of
the session with that kind. That the six keys belong to every peer origin, and `handback`
marks a final report among other peer messages, are readings of one record, which a peer
message that is no hand-back would test.

`TurnOrigin` becomes a union keyed by `kind`, each kind admitting only its own keys. A survey
of reading-room's 44 live session files on 2026-11-14 (Claude Code 2.1.263 to 2.1.322) finds
three kinds on 2,156 origins: `human` with `kind` alone on 1,909; `task-notification` with
`kind` alone on 22 and with `producer` and `runId` beside it on 224; and `peer` on the one
record above.

Validated on reading-room, 2026-11-14, over the live session's 49,271 records: v29 refuses
record 48370 alone; v30 refuses none.

### Replaces

v29

#### Restricted (non-material)

- `TurnOrigin`: a union of `HumanTurnOrigin`, `TaskNotificationTurnOrigin` and `PeerTurnOrigin`, each with `kind` a one-value enum - "human", "task-notification", "peer" - so a fourth kind, or a `human` origin with `producer`, which v29 admitted, is refused. No observed origin is excluded.

#### Relaxed

- `PeerTurnOrigin`: admits `from`, `senderTaskId`, `name`, `body` and `handbackReportText`, strings, and `handback`, a boolean, each optional.

#### Refactored

None.

## v29

A session names a newer model, and is told a tool is gone. Reading-room's session
`e2d2039d-b1e5-4691-99f9-f0629d13e243`, captured on 2026-11-12 by `corpus-yoga agent capture`
into the stage, is refused at v28 by the rehearsal of 2026-11-13T104129Z at its record 45418,
an `api-request` of 2026-11-11T22:10:22Z (Claude Code 2.1.322) whose `params.model` is
`claude-fable-5-2`, which `ModelId` did not hold: the session was switched to that model on
2026-11-11, and 706 of its records carry the id. Validating the session fault by fault on
reading-room, 2026-11-13, surfaced one more shape behind it: record 46984, an
`api-request-blob` beside an `api-request` of 2026-11-12T22:18:06Z, holds a system message
whose first block is a text opening "The following tools are no longer available" and whose
other three are of type `tool_removal`, each `{"type": "tool_removal", "tool": {"type":
"tool_reference", "name": ...}}` naming one MCP tool, which the blob's block union closed. No
other record of the session's 47,075 carries the type. It is read as the counterpart of
`tool_addition` - a tool withdrawn after the request shape was written - an inference from
its position and that text.

`ModelId` stays the one set shared with apiConversation, v18 of which admits the same id.

Validated over the rehearsal's conversion of the staged session on reading-room, 2026-11-13:
v28 refuses it at record 45418 and stops; v29 refuses none of its 47,075 records. v29 widens
one enum and one union and narrows nothing, so every datum v28 admits, v29 admits.

### Replaces

v28

#### Restricted

None.

#### Relaxed

- `ModelId`: the enum admits `claude-fable-5-2`.
- `ApiRequestContentBlock`: admits `ToolRemovalBlock` - `type` "tool_removal", `tool` a `ToolRemoval` of `type` and `name`, both strings.

#### Refactored

None.

## v28

A model id is one closed set the corpus shares. Reading-room's session
`e2d2039d-b1e5-4691-99f9-f0629d13e243`, captured on 2026-11-07 by `corpus-yoga agent capture`
into the stage, is refused at v27 by the rehearsal of 2026-11-07T160259Z at its record 32743,
an `api-request` of 2026-11-07T15:19:47Z (Claude Code 2.1.319) whose `params.model` is
`claude-opus-5-5`, which `ModelId` did not hold. The API captures already carried that id and
four more the enum lacked, since apiConversation typed its `model` as a bare string. `ModelId`
is now the set of every id either family knows, one definition shared with apiConversation v17
and asserted identical in rsc/model/model_join.csv, so an id neither knows refuses in both. The
set says which ids are known, not where any was met.

Validated over the rehearsal's conversion of the staged session on reading-room, 2026-11-08:
v27 refuses it at record 32743 and stops; v28 refuses none of its records. v28 widens one enum
and narrows nothing, so every datum v27 admits, v28 admits.

### Replaces

v27

#### Restricted

None.

#### Relaxed

- `ModelId`: the enum is `claude-fable-5`, `claude-fable-5-1`, `claude-haiku-4-5-20251001`, `claude-opus-4-6`, `claude-opus-4-7`, `claude-opus-4-8`, `claude-opus-5`, `claude-opus-5-5`, `claude-sonnet-4-6`, `claude-sonnet-5`, `claude-sonnet-5-5` - five ids more, wherever a member is typed by it.

#### Refactored

- A description (v28, in place) says the bulk export where it said the pipeline that reads it, `chat-export`, since the pipelines are named for their nouns, 2026-11-10 (issues/1047). No validation effect.
- A description that names the table of shared types (in place) names it where it now stands, `rsc/metamodel/join.csv`, since 2026-11-10 (issues/1047). No validation effect.
- `ModelId`: the description says the set is the corpus's known ids, shared with apiConversation, and no longer narrates where each was first observed.

## v27

A session says whose it is. Reading-room's session `e2d2039d-b1e5-4691-99f9-f0629d13e243`,
captured on 2026-11-06 by `corpus-yoga agent capture` into the stage, is refused at v26 by
the rehearsal of 2026-11-06T200505Z at its record 30127, `{"type": "session-owner",
"accountUuid": "e5b78a25-…", "organizationUuid": "0fc4c1e0-…", "sessionId": "e2d2039d-…"}` -
a record kind the union did not list, standing once among the session's 30,130 records
between two `cost-state` records after the `tools-used` record, after the last timestamped
record, of 2.1.314 (2026-11-02T19:55:09Z), with no timestamp and no version of its own.
No other session held on reading-room carries it. Its account uuid is the account-holder
uuid the export families carry under four dressings (rsc/model/model_join.csv's
`account.uuid` edge), and its organisation uuid is the one a bulk export's directory name
opens with - `data-0fc4c1e0-…-2026-11-06-18-42-24` on reading-room - which no property of
any family carries; the export and API conversation families carry no organisation
(`SessionOwnerRecord` joins as `cli_only`, as `ToolsUsedRecord` does).

Validated over the rehearsal's conversion of the staged session on reading-room, 2026-11-06:
v26 refuses it at record 30127 and stops; v27 refuses none of its 30,130 records. v27 adds
one record kind and narrows nothing, so every datum v26 admits, v27 admits.

### Replaces

v26

#### Restricted

None.

#### Relaxed

- `Record`: admits `SessionOwnerRecord` - `type` "session-owner", `accountUuid`, `organizationUuid` and `sessionId`, each a `UuidV4`.

#### Refactored

None.

## v26

Two things Claude Code 2.1.312 writes. Reading-room's session `e2d2039d-b1e5-4691-99f9-f0629d13e243`,
captured on 2026-10-30 by `corpus-yoga agent capture` into the stage, is refused at v25 by
the rehearsal of 2026-10-30T000655Z at its record 24512, `{"type": "tools-used", "tools":
["Bash", "Write"], "sessionId": …}` - a record kind the union did not list, standing once
among the session's 25,493 records between two `cost-state` records, after the last record
of 2.1.310 (2026-10-26T20:05:18Z) and before the first of 2.1.312 (2026-10-29T18:25:48Z),
with no timestamp and no version of its own. Admitted, v25 refuses the same session at its
last record, 25492, a `cost-state` whose `modelUsage` for one of its two models carries
`cacheCreationEphemeral1hInputTokens` (582744) and `cacheCreationEphemeral5mInputTokens`
(0) beside `cacheCreationInputTokens` (15705227), which `ModelUsage` closed; the record
follows a 2.1.312 record of 2026-10-30T00:03:03Z. No other session held on reading-room
carries either. The export and API conversation families name tools per block and carry
no usage per model (rsc/model/model_join.csv: `ToolsUsedRecord` joins as `cli_only`, as
`CostStateRecord` does).

Validated over the rehearsal's conversion of the staged session on reading-room, 2026-10-30:
v25 refuses it at record 24512 and stops; v26 refuses none of its 25,493 records. v26 adds
one record kind and two optional keys and narrows nothing, so every datum v25 admits, v26
admits.

### Replaces

v25

#### Restricted

None.

#### Relaxed

- `Record`: a `ToolsUsedRecord` branch - `type` `tools-used`, `tools` an array of tool names, `sessionId`.
- `ModelUsage`: `cacheCreationEphemeral1hInputTokens` and `cacheCreationEphemeral5mInputTokens`, optional integers.

#### Refactored

None.

## v25

The harness stops sending safeguards. Reading-room's session `e2d2039d-b1e5-4691-99f9-f0629d13e243`,
captured on 2026-10-26 by `corpus-yoga agent capture` into the stage, is refused at v24 by
the rehearsal of 2026-10-26T112156Z at its record 22488, an `api-request` whose `params`
carries no `safeguards`, which v24 required: from 2026-10-26T10:10:00Z every request record
the session writes omits the key - 53 of its 1172 - and every earlier one carries it, the
`classifier_context` v23 declared open. Read as the harness no longer passing the
safeguards parameter on its API calls; whether it returns is the next capture's to say.
No other family carries the key (rsc/model/model_join.csv names no row for it).

Validated over the staged session's conversion on reading-room, 2026-10-26: v24 refuses it
at record 22488 and stops; v25 refuses none of its 22,600 records. v25 drops one
requirement and narrows nothing, so every datum v24 admits, v25 admits.

### Replaces

v24

#### Relaxed

- `ApiRequestParams`: `safeguards` no longer required.

#### Refactored

None.

## v24

One shape of a user turn's `toolUseResult` that v23 did not admit. Reading-room's session
`e2d2039d-b1e5-4691-99f9-f0629d13e243`, captured on 2026-10-21 by `corpus-yoga agent capture`
into the stage, is refused at v23 by the rehearsal of 2026-10-21T141229Z at its record
11165: the turn that fed back the result of the VS Code diagnostics tool,
`mcp__claude-vscode__getDiagnostics`, carries `toolUseResult` as an array of one text
block - `[{"type": "text", "text": "[\n  {\n    \"uri\": ...`, the tool's result content
as the MCP server returned it - where v23 declared a string or an object. The session
holds 1722 object forms, 24 string forms and this one array; its one element is a
`TextBlock`. The held copy of the same session under data/input stops short of the turn.

Read as the harness writing an MCP tool's result content through unchanged where a built-in
tool's result is written as its own object: `ToolResultBlock.content` has carried the same
array-of-text-blocks form since v1.

Validated over the staged session's conversion on reading-room, 2026-10-21: v23 refuses it
at record 11165 and stops; v24 refuses none. v24 adds an alternative and narrows nothing,
so every datum v23 admits, v24 admits.

### Replaces

v23

#### Relaxed

- `UserTurnType.toolUseResult` - an array of `TextBlock`s beside the string and the object.

#### Refactored

- `TextBlock` - moves earlier in the file, the BFS order repair placing it where
  `UserTurnType` first references it. No validation effect.

## v23

Three record types Claude Code 2.1.300 writes that v22 did not declare. Home-room's
session `67f2899c-…`, captured on 2026-10-15 by `corpus-yoga agent capture` into the stage,
is refused at v22 by the rehearsal of 2026-10-15T110202Z at its record 835, the first
record it wrote under 2.1.300, at 2026-10-15T10:15:23Z; validation stops at the first
fault, and 187 of its 1399 records carry a type v22 does not declare. They are:
`api-request-shape`, once, the system prompt's text blocks and fifteen tool definitions
under a hash; `api-request-blob`, 157 times, one message each under a hash, the messages'
blocks of the five types text, thinking, tool_use, tool_result and `tool_addition`, the
last carrying one MCP tool's definition; and `api-request`, 29 times, one per assistant
turn, the request's parameters, its shape by hash, its messages by reference - `base`, the
previous record's id, `keep`, a count, and `tail`, blob hashes - with cache control and a
request digest. Together they are 46 percent of the file's bytes. The 21 sessions held
under data/input on home-room carry none of the three types, nor does the other session
in home-room's live store, 41ff13e9, last written 2026-09-30.

Read, from the hashes and the references, as the harness recording each API call it makes,
content-addressed - the shape once, each message once, each call as its parameters plus
what it reuses and what it adds. That is an inference: 135 of the 292 hashes the first
request's tail names have no blob in the file, and the next harness version may write
otherwise.

Two members are declared open at this mint, a decision recorded here: a tool definition's
`input_schema`, a JSON Schema document whose keys are the tool's, and a safeguard's
`classifier_context`, about 55K bytes a record nested seven deep, whose eighteen observed
top-level keys the description names. Their members are undeclared until a reading needs
them.

Validated over the staged session's conversion on home-room, 2026-10-15: v22 refuses it
at record 835 and stops; v23 refuses none. v23 adds alternatives and definitions and
narrows nothing, so every datum v22 admits, v23 admits (issues/892).

### Replaces

v22

#### Relaxed

- `Record` - three alternatives: `ApiRequestShapeRecord`, `ApiRequestBlobRecord` and
  `ApiRequestRecord`, each closed over the keys observed.
- `ApiRequestShapeRecord` - `shape`, an `ApiRequestShape` of `system`, text blocks, and
  `tools`, each a `ToolDefinition` closed over the seven keys observed across the shape's
  tools and the tool_addition blocks, `name` alone required.
- `ApiRequestBlobRecord` - `message`, an `ApiRequestMessage` whose `role` is user,
  assistant or system, whose content is a string or `ApiRequestContentBlock`s - the four
  turn block types observed plus `ToolAdditionBlock`, a `ToolAddition` carrying a
  `ToolDefinition` - with optional `output_config` and `clear_at`, each observed once.
- `ApiRequestRecord` - `params`, an `ApiRequestParams` of `model`, `betas`, `max_tokens`,
  `thinking`, `context_management` with its edits, `safeguards` with an open
  `classifier_context`, and `output_config`; `base` optional, absent on the first record;
  `keep`; `tail`, empty on one record; `cacheControl` entries of a path and a value;
  `requestDigest`.
- `HexDigest64` - a 64-character lowercase hexadecimal string, every hash and digest
  the three records carry.

#### Refactored

- `TextBlock` - moves earlier in the file, the BFS order repair placing it where
  `ApiRequestShape` first references it. No validation effect.

## v22

One key Claude Code 2.1.283 writes that v21 had closed. Home-room's session
`41ff13e9-…`, captured on 2026-10-13 by `corpus-yoga agent capture` into the stage, is
refused at v21 by the rehearsal of 2026-10-13T092955Z; validated record by record, 1 of
its 15647 records fails and no other. It is an `artifact-autoreact-ledger` record of
2026-09-27T20:16:32Z whose one entry, for the artifact `3329fd9e-…` titled "Corpus Site
Dataflow", carries `"interrupted": true` between `turnTimestamps` and `threads`, where
`ArtifactLedgerEntry` was closed over its six required keys. The ledger record before it
for the same artifact and the one 32 seconds after it carry no `interrupted`, nor do the
session's other 270 ledger records or its 31 comment-monitor records. The 21 sessions
held under data/input on home-room carry no `interrupted` and validate at v21, the held
copy of the same session, of 2026-09-17, among them.

The record is saved in the same millisecond as a queue operation carrying the user's
interrupt of a tool use, "[Request interrupted by user for tool use]", and two records
before a task notification whose summary is "1 artifact auto-reply subscription paused by
the interrupt"; the ledger record after the user's next typed message carries no
`interrupted`. The key is read, from that notification, as the watch's paused state. That
is an inference: the session's two earlier interrupts, of 2026-09-15, precede its first
comment-monitor record, and reading-room's session be12fa7c, held under data/input, has
a plain interrupt of 2026-10-07 (2.1.291) under an armed watch with no ledger record
saved and no such notification, so what makes the harness write the key is not known.

Validated over the staged session's conversion on home-room, 2026-10-13: v21 refuses
the 1 record and no other; v22 refuses none (issues/860).

### Replaces

v21

#### Relaxed

- `ArtifactLedgerEntry` - optional `interrupted`, a boolean, observed `true` on one
  entry of 2026-09-27 and absent on every other.

## v21

One key Claude Code 2.1.294 writes that v20 had closed. Reading-room's session
`e2d2039d-…`, captured on 2026-10-09 by `corpus-yoga agent capture` into the stage, is
refused at v20 by the rehearsal of 2026-10-09T131819Z; validated record by record, 3 of
its 3216 records fail and no other. Each is a user turn, a task notification, from
2026-10-09T10:57:30Z on, whose `origin` is
`{"kind": "task-notification", "producer": "session-task", "runId": "0mv0upcup-38fcf3a9"}`
where `TurnOrigin` was closed over `kind` and `producer`. The 20 sessions held under
data/input on reading-room carry no `runId` and validate at v20, as do the two other
claude sessions the rehearsal judged, 5c631cf4 and be12fa7c.

Validated over the staged session's conversion on reading-room, 2026-10-09: v20 refuses
the 3 records and no other; v21 refuses none (issues/847).

### Replaces

v20

#### Relaxed

- `TurnOrigin` - optional `runId`, a string, observed `0mv0upcup-38fcf3a9` on every
  task-notification turn from 2026-10-09.

## v20

Two shapes Claude Code 2.1.289 writes that v19 had closed. Reading-room's session
`be12fa7c-…`, captured on 2026-10-07 by `corpus-yoga agent capture --all` into the
stage, is refused at v19 by the rehearsal of 2026-10-08T194222Z; validated record by
record, 26 of its 36207 records fail and no other. Twenty-one are user turns from
2026-10-05T21:25:50Z on, each a task notification, whose `origin` is
`{"kind": "task-notification", "producer": "session-task"}` where `TurnOrigin` was
closed over `kind` alone. Five are queue-operation records from 2026-10-06T18:36:53Z
on, each a `remove` with reason `absorbed_mid_turn`, carrying `commandUuid` and
`deliveryId`, two v4 uuids, where `QueueOperation` was closed without them. The copy
of the session held under data/input, of 2026-10-04, carries neither key and
validates at v19, as do the 19 other held sessions.

The same records carry `promptSource` `system` and `turnOrigin` `task_notification`,
both admitted as strings; `promptSource`'s description now records the value. The
versions seen on the user turns carrying `producer` are 2.1.289 and 2.1.291.

Validated by hand over the staged session's conversion on reading-room, 2026-10-08:
v19 refuses the 26 records and no other; v20 refuses none (issues/827).

### Replaces

v19

#### Relaxed

- `TurnOrigin` - optional `producer`, a string, observed `session-task` on every
  task-notification turn from 2026-10-05.
- `QueueOperation` - optional `commandUuid` and `deliveryId`, each a `UuidV4`,
  observed together on every remove with reason `absorbed_mid_turn` from 2026-10-06.

#### Refactored

- `promptSource` - its description records the observed value `system`. No
  validation effect.

## v19

A member observed where v18 had seen none. v18 declared a cost-state record's
`modelUsage` an object "observed empty in every record; its members are undeclared
until observed", and closed it. Reading-room session `be12fa7c-…`, captured on
2026-09-29 by `corpus-yoga agent capture --all` into the stage, now carries five
cost-state records: the three of the v18 mint, and two more after a record of
2026-09-29T14:14:17Z whose totals are no longer 0 - `totalCostUSD` 264.73,
`totalAPIDuration` 15628591, `totalToolDuration` 3269989, 1157 lines added and 8
removed - and whose `modelUsage` holds two members keyed by model id,
`claude-fable-5-1` and `claude-haiku-4-5-20251001`, each with six integer counts
(`inputTokens`, `outputTokens`, `thinkingTokens`, `cacheReadInputTokens`,
`cacheCreationInputTokens`, `webSearchRequests`) and a `costUSD`. The rehearsal of
15:46:46Z read the log `fails claude/session v18` at the first of the two, and nothing
reached shared storage (issues/733).

`claude-haiku-4-5-20251001` was no member of `ModelId`, and authors no turn of the
session: the harness calls it beside the model that drafts. `ModelId`'s description
had said "the harness's external attribution of who authored a completed turn", which
is the definition of one member, `AssistantMessage.model`, and not of the type - the
type's five other members say of themselves that the model advised, refused, or was
fallen back to or from (the maintainer's ruling, reading-room 2026-09-30). The type is
a model id; what a model did is said where the id is carried. So `ModelId` gains the
id, and the usage is keyed by `ModelId`. The draft-04 dialect has no keyword that
types a key, so the key's type is stated in `modelUsage`'s description, as the
artifact maps' uuid keys are stated in theirs.

Validated by hand over the staged log: v18 refuses the two records and no other; v19
refuses none.

### Replaces

v18

#### Relaxed

- `CostStateRecord.modelUsage` - its members are admitted: any key, each value a
  `ModelUsage`. v18 admitted the empty object alone.
- `ModelUsage` - new: `inputTokens`, `outputTokens`, `thinkingTokens`,
  `cacheReadInputTokens`, `cacheCreationInputTokens` and `webSearchRequests` integers,
  `costUSD` a number, every one required and none observed absent; closed.
- `ModelId` - gains `claude-haiku-4-5-20251001`, in every member typed by it.

#### Refactored

- `CostStateRecord` and its totals say in their descriptions what is observed of them
  on 2026-09-29 beside the 0 of 2026-09-28.
- `ModelId`'s description defines the type, a model id as the harness names it, and
  leaves each role to the member that carries the id.
- `ModelUsage` stands after `ArtifactLedgerEntry`, where the order repair places it.

## v18

A record kind no version knew. Reading-room session `be12fa7c-…`, written by Claude
Code 2.1.283 and captured on 2026-09-28 by `corpus-yoga agent capture --all` into the
stage of pull/689's branch, carries three `cost-state` records that v17 refuses - the
session's running cost and effort totals, `totalCostUSD` and the durations and line
counts all 0, `totalDuration` climbing across the three, `modelUsage` an empty object,
`hasUnknownModelCost` false - the first written after a record of 12:57:55Z that day;
the held copy of the same session, captured before, has none, and no other captured
session of either machine has one. `corpus-yoga pipeline rehearse code-transport` read
the log `fails claude/session v17`, and nothing reached shared storage (issues/713).

The same log carries a second form, found when the mint was validated by hand: from
record 17931, of 2026-09-26T18:59:33Z, every completed assistant record - 909 of them,
every one but the log's single API-error record - carries `advisorModel`
(`"claude-fable-5-1"` throughout), `serverClassifierRequest` (a v4 uuid, 508 distinct)
and, inside `message`, `input_transformations` (an array of `{path, reason, type}`,
127 distinct paths of the form `messages.N.content.0`, reasons
`prefix_binding_mismatch` and `model_binding_mismatch`, type `thinking_dropped`
alone). The held copy of the session, captured 2026-09-17 at 17846 records, has none
of the three; the 5730 assistant records before 17931 have none.

### Replaces

v17

#### Relaxed

- `Record` - gains `CostStateRecord`: type "cost-state", `sessionId` a `UuidV4`, the six
  totals and two durations numbers, `startTime` a number, `modelUsage` an object
  observed empty and closed until a member is observed, `hasUnknownModelCost` a
  boolean; every property required, none observed absent.
- `AssistantTurnType` - optional `advisorModel` (a `ModelId`) and
  `serverClassifierRequest` (a `UuidV4`), absent on every record before 2026-09-26
  and on the API-error record.
- `AssistantMessage` - optional `input_transformations`, an array of
  `InputTransformation`: `path`, `reason` and `type`, strings, all required, the
  observed values in their descriptions.

#### Refactored

- `ModelId` stands before `RenderedBlock`, and `InputTransformation` after
  `StopDetails`: the order the BFS repair gives now that `AssistantTurnType` reaches
  `ModelId` first. No validation effect.

## v17

Two forms the artifact machinery had not yet shown. Home-room session
`41ff13e9-…`, written by Claude Code to 2.1.272 and recaptured on 2026-09-17 at
9610 records, carries 50 that v16 refuses: 49 `artifact-autoreact-ledger`
records whose entry has a `stampHighWater` of `"2026-09-15T21:24:26.450Z"`, the
non-null form v16 recorded as unobserved, arriving once a reply on the artifact
had been handled; and one `attachment` record of 2026-09-16, a `queued_command`
typed while the model worked, whose `rendered[0].content` is an array of one text
block where the session's three other queued commands render as strings.

### Replaces

v16

#### Relaxed

- `ArtifactLedgerEntry.stampHighWater`: null or a `Timestamp`, where v16 admitted
  null alone.
- `RenderedBlock.content`: a string or an array of `TextBlock`, where v16 admitted
  a string alone.

#### Refactored

- `TextBlock` and `ContentBlock` stand earlier among the definitions: the order the
  BFS repair gives now that `RenderedBlock` reaches `TextBlock` first. No validation
  effect.

## v16

The artifact machinery enters the record, and the undeclared is surveyed.
Reading-room session `be12fa7c-…`, written by Claude Code 2.1.241 to 2.1.270
and recaptured on 2026-09-15 at 16190 records, carries 513 that v15 refuses:
338 `frame-link` records carrying `artifactCount`, 336 of them a count record
with no path or url at all, from 2026-09-02; and two record types no version knew,
`artifact-comment-monitor` (30) and `artifact-autoreact-ledger` (145), the
harness's map of the artifacts a session watches for comments and its ledger
of automatic replies on them. Each is admitted below as a closed object minted
from the observed records. The same survey, over both rooms' stores, found
eighteen keys that every version admitted undeclared on the open turn records
since harness 2.1.201 (2026-07-05) - a tool denial's kind, an MCP result's
source and meta, a turn's attribution to a skill or MCP tool, an error's
text, superseded uuids, a shutdown interruption, and the nine fields of a
`model_refusal_fallback` system event; v16 declares them with the types
observed, as v15 declared the retry trio. Every session in both rooms' stores
on 2026-09-15 validates at v16: v15 now happens to reject only the kinds its
era never showed.

### Replaces

v15

#### Restricted

- user records: `toolDenialKind`, `sourceToolUseID`, `mcpMeta`,
  `interruptedByShutdown`; assistant records: `attributionSkill`,
  `attributionMcpServer`, `attributionMcpTool`, `errorDetails`,
  `supersedesUuids`; system records: `direction`, `trigger`, `scope`,
  `originalModel`, `fallbackModel`, `apiRefusalCategory`,
  `apiRefusalExplanation` (null or string), `refusedUserMessageUuid`,
  `retractedMessageUuids` - declared where v15 left them undeclared on the
  open turn records. Non-material: every held datum passes (both rooms'
  stores, 2026-09-15).

#### Relaxed

- `artifact-comment-monitor`: a new record type, `ArtifactCommentMonitorRecord`,
  a closed object of `type`, `v`, `sessionId` and `artifacts`, the last a map
  from artifact uuid to `ArtifactMonitorEntry` (`state`, `writtenAtMs`,
  `title`), all required.
- `artifact-autoreact-ledger`: a new record type,
  `ArtifactAutoreactLedgerRecord`, a closed object of `type`, `v`, `sessionId`,
  `accountUuid` and `artifacts`, the last a map from artifact uuid to
  `ArtifactLedgerEntry` (`savedAt`, `stampHighWater` observed only null,
  `everBaselined`, `everHadThreads`, `turnTimestamps` and `threads` observed
  only empty), all required.
- `frame-link`: a second shape under the one type - the count record, `type`,
  `sessionId`, `timestamp` and `artifactCount` alone (336 of reading-room's
  records, from 2026-09-02) beside the publish record; `path` and `frameUrl`
  are no longer required, and a dependency keeps them a pair; `artifactCount`,
  an integer, may also ride a publish record (2 observed).

#### Refactored

- `MessageContent` moves in the file: the breadth-first order repair places it
  after the definitions the new record types reference. No validation effect.

## v15

The harness's growth over a month enters the record. Home-room session
`41ff13e9-…`, written by Claude Code 2.1.263 to 2.1.270 between 2026-09-07
and 2026-09-15 (entrypoint claude-vscode, through the VS Code bridge) and
captured on 2026-09-15 by `corpus-yoga agent capture --provider claude`,
carries 1598 records of 5101 that v14 refuses. Its first record is of a type
no version knows, `bridge-session`, so no version admits the session at all.
Validating the session record by record against v14: the bridge session
records (237) fail as an unknown type; the assistant records (1358) fail on
`effort`, `apiBlockIndex`, and from 2.1.269 `perTurnEffort`,
`wireToolInputs` and `wireIngestContext`; the three `remove` queue
operations fail on `reason`; user records carry `origin`, `promptSource`,
`classifierMetaLines` and `queueSkipAttachments`, attachment records
`rendered` and `renderedInHumanTurn` - each admitted below with the type
observed - and every assistant record names a model the id set had not seen,
claude-fable-5-1. The api_error system records also carry `retryInMs`,
`retryAttempt` and `maxRetries`; those are not new - reading-room's sessions
carry them from harness 2.1.156 - and v14 admitted them undeclared on the
open system record; v15 declares them. Every other session in both rooms'
stores on 2026-09-15 validates at v14 and validates at v15 unchanged: v14 now
happens to reject only the kinds its era never showed.

### Replaces

v14

#### Restricted

- system records: `retryInMs` (number, 0 upward - fractional values observed),
  `retryAttempt` and `maxRetries` (integers, 0 upward), declared where v14 left
  them undeclared on the open system record. Non-material: every held datum
  passes (60 api_error records across both rooms' stores, 2026-09-15).

#### Relaxed

- `message.model`: the model id set gains claude-fable-5-1 (home-room,
  harness 2.1.263, first observed 2026-09-07), the fifth real model.
- `bridge-session`: a new record type, `BridgeSessionRecord`, a closed object
  of `type`, `sessionId`, `bridgeSessionId`, `lastSequenceNum`,
  `ownerAccountUuid` and `ownerOrganizationUuid`, all six required since all
  are present on every observed record.
- assistant records: `effort` and `perTurnEffort` (strings, "high" observed),
  `apiBlockIndex` (integer, 0 to 5 observed), `wireToolInputs`
  (`WireToolInputs`: an object keyed by tool_use id, each an object) and
  `wireIngestContext` (`WireIngestContext`: an object keyed by tool_use id,
  each an object with `cwd`).
- user records: `origin` (`TurnOrigin`: a closed object with `kind`, "human"
  and "task-notification" observed), `promptSource` (string, "sdk"),
  `classifierMetaLines` (string), `queueSkipAttachments` (boolean).
- attachment records: `rendered` and `renderedInHumanTurn`, arrays of
  `RenderedBlock` (a closed object with `content`).
- queue operations: `reason` (string, "absorbed_mid_turn" on remove).

#### Refactored

None.

## v14

The harness's refusal enters the record. Reading-room session `5c631cf4-…`,
resumed on 2026-08-22 (harness 2.1.240, entrypoint claude-vscode), carries one
assistant record written at 22:37:35Z that no version admits: an API-error
message (`isApiErrorMessage` true, `error` invalid_request) whose
`message.model` is the not-a-model marker, whose `stop_reason` is "refusal" -
the free string every version admits - and whose `stop_details`, null on every
record of every session until that evening, is an object: type "refusal",
category "reasoning_extraction", the harness's explanation sentence,
`fallback_has_prefill_claim` false, `recommended_model` null. The 2026-08-23
survey over both rooms' stores and this checkout's cache found a non-null
`stop_details` in this one record only; validating the session record by
record against v13, it is the only failure. Every record valid under v13 is
valid under v14 unchanged: v13 now happens to reject only the kind its era
never showed.

### Replaces

v13

#### Restricted

None.

#### Relaxed

- `message.stop_details`: null-only becomes null-or-`StopDetails`, a closed
  five-field object (`type`, `category`, `explanation`,
  `fallback_has_prefill_claim`, `recommended_model`) - all five present in the
  observed record, so all required; `recommended_model` null-or-string, the
  one field observed only null.

#### Refactored

- The four content-block descriptions that cite the MCP counterpart (TextContent,
  ToolUseContent, ToolResultContent, ImageContent) name it as
  `rsc/reference/mcp#/$defs/…` (issues/572); they had named a snapshot file path that
  pull/558 deleted. No validation effect.
- `MessageContent` spells its union as `type: ["string", "array"]` with
  `minItems` and `items` beside - keywords draft-04 applies to the array member
  alone - instead of a `oneOf` of two inline types (2026-09-08, reading-room,
  judged against the documenter `rsc/rpus/documenter.json`). No validation
  effect.

---

## v13

The session log grows a lifecycle record kind. Reading-room session
`5c631cf4-…` (2026-08-17 to 2026-08-22, harness 2.1.234 to 2.1.240,
entrypoint claude-vscode) carries 70 records of a type no version names:
`{"type": "atis-latch", "atis": "", "sessionId": …}` - the ModeRecord family
(type, one string, sessionId; no timestamp), first written 2026-08-19T09:53Z
under 2.1.234. The 2026-08-22 survey over both rooms' stores and the live
projects found them in this one session only, `atis` the empty string in every
one, no further key; validating the session record by record against v12,
these 70 are the only failures. What the harness means by atis the corpus
does not say. Every record valid under v12 is valid under v13 unchanged: v12
now happens to reject only the kind its era never showed.

### Replaces

v12

#### Restricted

None.

#### Relaxed

- `Record` - gains `AtisLatchRecord`: type "atis-latch", `atis` a string
  (observed only as the empty string; the set is open), `sessionId` the
  session uuid; closed to other keys, so the next key the harness adds fails
  loudly by name (first observed 2026-08-19T09:53Z, reading-room, harness
  2.1.234).

#### Refactored

None.

## v12

The model enum meets the model family it was built to catch. Reading-room
session `dabe819e-…` (2026-07-25, harness 2.1.220, entrypoint claude-vscode)
carried assistant turns authored by `claude-opus-5` — and v9's closed
`ModelId` did exactly what it was minted for: the new model failed validation
by name instead of sliding through a string. The 2026-07-28 survey found
3,588 such records, all in reading-room's store; home-room shows none. Every
datum valid under v11 is valid under v12 unchanged: v11 now happens to
reject only the id its era never showed.

Recorded from the same survey, observed but not modelled: the era's records
carry turn-level keys the open turn object admits without a version boundary
— `effort` (8,134 records across both rooms, value `high` only),
`attributionSkill` (138), `attributionMcpTool`/`attributionMcpServer` (31
each), `errorDetails` (2). They pass every version silently, so no mint
marks their arrival; closing the turn object would give fields the same
drift-fails-loudly property `ModelId` gives models, and that judgment is
left open here.

### Replaces

v11

#### Restricted

None.

#### Relaxed

- `ModelId` — gains `claude-opus-5` (reading-room's sessions, first observed
  2026-07-25T10:29Z). `FallbackBlock.from.model` / `.to.model` widen with it,
  as they reference `ModelId`; no opus-5 fallback is yet observed.

#### Refactored

None.

## v11

The file-history ledger reaches outside the repo. Reading-room session
`5d680541-…` (2026-07-21, the memory work) edited a memory fact under
`~/.claude/projects/<project>/memory/` — a file OUTSIDE the session cwd —
and the resulting `file-history-delta` is the store's first whose
`trackingPath` is absolute and whose `backup` carries a fourth key:
`realParentDir`, the tracked file's real parent directory (`backupFileName`
null in the same record — no prior content to back up). The 2026-07-22
survey found 73 deltas across both rooms' stores; this record alone carries
the key. Every record valid under v10 is valid under v11 unchanged: v10 now
happens to reject only the shape its era never showed.

### Replaces

v10

#### Restricted

None.

#### Relaxed

- `FileHistoryBackup.realParentDir` — new optional key: absolute directory
  of the tracked file when it lives outside the session cwd; absent on
  ordinary in-repo edits (72 of 73 observed deltas).

#### Refactored

- `FileHistoryDelta.trackingPath` — description now records the absolute
  form the out-of-cwd record showed; the type was already `string`, so no
  validation change.

## v10

The file-history ledger grows a second grain. Reading-room session `eeafe24c-…`
(2026-07-13 → 14, the yoga-serve and xref-gitignore work) crossed three harness
builds overnight — 2.1.207 through 2.1.209 — and 23 minutes into the 2.1.208 era
the log's first `file-history-delta` appeared: where `file-history-snapshot`
records a turn's whole tracked-backup map, the delta records ONE file's backup
at edit time. Ten records observed, all in that session; 4 of its 47 snapshots
carry linked deltas. Every record valid under v9 is valid under v10 unchanged:
the mint admits its triggering records and nothing else — v9 now happens to
reject only the record type its era never showed.

### Replaces

v9

#### Relaxed

- `FileHistoryDelta` — new `Record` variant, discriminator `type:
  "file-history-delta"`: one tracked file's backup at edit time —
  `messageId` (the editing turn), `snapshotMessageId` (resolves to a
  `file-history-snapshot` in the same log, 10 of 10 observed), `trackingPath`
  (cwd-relative path of the edited file), `backup`, `timestamp`. All six
  fields present in every observed record, so all required; closed.
- `FileHistoryBackup` — the delta's `backup`: `backupFileName` names the
  stored copy in `~/.claude/file-history/` (`<16 hex>@v<version>`, the suffix
  agreeing with the `version` field in every observed record) and is nullable —
  null once, for a file created new in the session, no prior content to back
  up; `version` (ordinal, only 1 observed); `backupTime`. All three fields
  present in every observed record, so all required; closed.

## v9

The model field earns a type system. Since v1 `AssistantMessage.model` was a bare
string, which let one value hide in plain sight: `"<synthetic>"` is not a model id
but the harness's marker for records NO model authored (semantically null —
limit-death tombstones and other deterministic records rendered as agent speech;
the forensics of 2026-07-10, surfaced when `yoga agent models` censused both
rooms). v9 splits the field into two named types so the distinction is structural,
not tribal: `ModelId` (the real ids, exhaustive over both rooms' observed data)
and `NotAModel` (the lone `"<synthetic>"`). A new model in the data now fails
validation by name — model drift mints a version instead of sliding through a
string.

### Replaces

v8

#### Restricted (non-material)

The restriction excludes no observed record: every datum that passed v8 passes
v9 — both home-room sessions rest at v9 unchanged, and reading-room's census
(2026-07-10) shows only in-enum values, so its logs are expected to follow. The
tightening bites only futures: a new model id, or a marker where a model
belongs, now fails by name instead of sliding through a string.

- `AssistantMessage.model` — was any string; now `oneOf` [`ModelId`, `NotAModel`].
  `ModelId` enumerates the observed ids: `claude-fable-5`, `claude-opus-4-8`
  (home-room's sessions), `claude-sonnet-4-6` (reading-room's census,
  2026-07-10). `NotAModel` holds only `"<synthetic>"`.
- `FallbackBlock.from.model` / `.to.model` — now `ModelId`: a fallback moves
  between real models, never to the synthetic marker (observed pairs confirm:
  only `claude-fable-5` → `claude-opus-4-8`).

#### Refactored

- MCP cross-references in the TextBlock / ToolUseBlock / ToolResultBlock /
  ImageBlock descriptions (in v1–v9, in place, no validation effect) —
  `../../_reference/mcp.json#…` → `../../_reference/mcp/v1.json#…` when the protocol
  snapshot joined the versioned-family system (2026-07-10). Pinned to v1
  deliberately: these descriptions correspond to the snapshot as it stood when
  they were written.

## v8

The frontier datum is again `a6f25723-…`, and again it outgrew the schema by doing —
this time a thing it had already done once. On 2026-07-09 it published a second web
Artifact ("Schematise the surface — the Gemini arc"), and the harness's `frame-link`
record arrived one field richer than the two v6-era records that minted the type: it
now carries the page's display `title`. One record observed with it, two before it
without — so the field is optional and v8 is a pure relaxation, modelling both
vintages. A session schema minted from inside the session it validates, for the third
version running: v6 read this session's first publishes, v7 its forced fallback, v8
the record of the artifact that documented v7's arc.

### Replaces

v7

#### Relaxed

- `FrameLinkRecord` — optional `title` (string): the published artifact's display
  title. Observed 2026-07-09 in the one record written since; the two 2026-07-07
  records predate the field and rest unchanged (the record stays otherwise closed:
  `additionalProperties: false`, five original fields required).

## v7

Adds `FallbackBlock`, the record of an involuntary model fallback within a single
assistant turn. Surfaced first by the reading-room fork of `a6f25723-…` (which fell to
Opus on 2026-07-07), and exhibited by the very session that minted this version — the
local frontier datum forcing v7. The mechanical trace, read from that session's own log:
the message `model` field reads `claude-fable-5` through 2026-07-08T13:36; at 13:37, a
`system` record of subtype `model_refusal_fallback` (`apiRefusalCategory: "cyber"`,
raised on the agent's own output during reverse-engineering of a local binary and sqlite
store — not on any user input), an assistant turn carrying a `fallback` content block,
and the `model` field reading `claude-opus-4-8` for the 81 turns that followed.
`usage.iterations` shows the seam is intra-turn: one response begun under `claude-fable-5`
(406 output tokens) and finished under `claude-opus-4-8` (961) — two models, one turn,
one uuid.

The harness records only the involuntary direction. A fallback TO a model leaves this
block; a voluntary return leaves none, inferable at most from the `model` field changing
on later turns — so the log is a complete account of forced switches and a silent one
about reversions.

Worth recording as method, since the schema was written inside the affected session: the
`model` field is the harness's external attribution of each completed turn, and it is the
only authority available — a running agent has no introspective access to its own model.
In this datum a documented switch produced no corresponding change in the agent's
self-report, which went on naming the prior model for dozens of turns; the block marks
from the outside what the inside cannot perceive. This narrative therefore claims nothing
about who authored any turn beyond the harness's own attribution. (The same event family
also emits the `api_error` system subtype and a `fallback_message` iteration inside
`usage`; both already validate — `SystemRecordType` and `usage` are open — so only the
assistant-turn content block needed modelling.)

### Replaces

v6

#### Relaxed

- `FallbackBlock` — new `ContentBlock` variant, discriminator `type: "fallback"`: an
  automatic model fallback recorded inline in the assistant turn (`from`/`to`, each an
  object with a `model` string). Emitted only for the involuntary harness fallback TO a
  model (observed `claude-fable-5` → `claude-opus-4-8`); a user's voluntary switch BACK
  leaves no block, visible only as the message `model` changing — the schema records
  when the harness overrides the user, not when the user reclaims control. `from`/`to`
  are left open (not `additionalProperties: false`): only `model` has been observed, but
  a fallback envelope may well carry more.

## v6

Now validates `a6f25723-…` (2026-07-04 →, the session of the yoga CLI, the plans, the
transports, and the reformed run log — reading which surfaced this very failure as its
first catch). The session published the rpus.co/yoga landing page as a web Artifact,
twice; the harness wrote a `frame-link` record per publish, and the session outgrew v5
by the same motion v5 itself was minted for: doing a new kind of durable thing. One
record type per kind of thing a session publishes — a PR at v5, a page at v6.

### Replaces

v5

#### Relaxed

- `FrameLinkRecord` — new `Record` variant, discriminator `type: "frame-link"`: links the
  session to a web Artifact it published (`sessionId`, `path`, `frameUrl`, `timestamp` —
  all five fields present in both observed records, so all required; closed). `path` is an
  absolute machine-local path and `frameUrl` is stable across redeploys — one record per
  publish, same URL.

## v5

Now validates `3b98fa60-…` (2026-07-05, the session that raised this repo's pull/1–pull/3 from
the second machine) — the first session in which Claude Code created pull requests, and so
the first to carry the record type this version admits. Aptly, the very session that
exposed the gap is the evidence for closing it; more aptly still, the prediction that the
PR proposing this version would write `pr-link` records into the session raising it CAME
TRUE and was verified: moments after `gh pr create` raised pull/4, the raising session
(`a6f25723-…`) gained `{"type": "pr-link", "prNumber": 4, …}` and on revalidation reads
"modelled by v5; not by v1, v2, v3, v4" — the second datum of the record type, produced by
the act of proposing it, validating only against the version it carries in its own diff.
(Provenance, learned the same way: the record is written by the harness asynchronously
when a PR is created from a session's shell — a first check that ran too early reported a
false negative.)

### Replaces

v4

#### Relaxed

- `PrLinkRecord` — new `Record` variant, discriminator `type: "pr-link"`: links the session
  to a GitHub pull request it created or updated (`prNumber`, `prUrl`, `prRepository`,
  `sessionId`, `timestamp` — all six fields present in all 59 observed records, so all
  required). Heartbeat-style like `ai-title`: re-emitted with fresh timestamps while the
  PR context is active (59 records across 3 PRs in the one observed session).

## v4

### Replaces

v3

#### Relaxed

- `ModeRecord` — new record type (`type: "mode"`) with required `mode: string` and `sessionId: UuidV4`. Observed with `mode: "normal"`. Written alongside other session lifecycle records. Sessions `83737fec` and `57289774` now pass; they fail v1–v3. Sessions `89515719` and `df71fdce` originally passed v1–v3 (registered before they emitted a `mode` record); both have since grown to include one, so they now fail v1–v3 and pass only v4 — the same transition, observed live.

---

## v3

### Replaces

v2

### Relaxed

- Added `DocumentBlock` content block type (`type: "document"`) to `ContentBlock.oneOf`. Observed when Claude Code passes a file as context to the model. Block shape: `{type, source: {type, media_type, data}, title}`. All observed instances have `source.type: "text"` and `source.media_type: "text/plain"`. Session `32bd7448` now passes; it fails v1 and v2.

### Refactored (description only)

- `AiTitleRecord.description`: corrected "Written once early in the session" to reflect observed behaviour — written repeatedly throughout the session (~299 times in a 4868-record session), appearing to be a heartbeat rather than a one-time write. No validation change.
- `AiTitleRecord.description`: further updated to reflect that the title is also set by user rename via the VS Code UI — all sources write the same record type with no distinguishing field; last record wins (`currentSessionTitle`).
- `AiTitleRecord.properties.aiTitle.description`: clarified that despite the field name the value is not exclusively AI-generated; also set by user rename. Last-wins semantics.

---

## v2

### Replaces

v1

### Refactored

- Extracted the root array type into a `Session` definition (`"type": "array", "minItems": 1, "items": {"$ref": "#/definitions/Record"}`), making the root consistent with every other top-level type in the schema (which use the `allOf` + `$ref` wrapper pattern). No change to validation behaviour — all sessions that pass v1 pass v2 and vice versa.

---

## v1

Initial schema. Validated against two Claude Code sessions from the
`claude-export-yoga` project.

### Record types

| Type | `additionalProperties` | Notes |
| --- | --- | --- |
| `user` | open (composition) | |
| `assistant` | open (composition) | |
| `attachment` | open (composition) | |
| `system` | open (composition) | |
| `queue-operation` | closed | |
| `permission-mode` | closed | |
| `last-prompt` | closed | `leafUuid` optional — absent in some observed records |
| `file-history-snapshot` | closed | |
| `ai-title` | closed | |

Turn-like records (`user`, `assistant`, `attachment`, `system`) share a `TurnBase`
envelope via `allOf`. `TurnBase` is intentionally open (`additionalProperties` absent)
because in draft-4, `additionalProperties` on a base schema used in `allOf` does not
see properties defined in sibling schemas — closing it would incorrectly reject the
type-specific fields added by each subtype.

### Content block types

| Type | `additionalProperties` | MCP counterpart |
| --- | --- | --- |
| `text` | closed | `TextContent` |
| `tool_use` | closed | `ToolUseContent` (adds `caller`) |
| `tool_result` | closed | `ToolResultContent` (snake_cased fields) |
| `thinking` | closed | — |
| `image` | closed | `ImageContent` (different structure) |

### AssistantMessage fields discovered during validation

`AssistantMessage` has `additionalProperties: false`. The following fields were
discovered iteratively by running `src/main/pipeline/code-transport/run.sh` and re-tightening:

| Field | Type | Notes |
| --- | --- | --- |
| `stop_sequence` | `["null", "string"]` | Empty string observed on rate-limit responses |
| `diagnostics` | `["null", "object"]` | Cache miss reason and similar metadata |
| `context_management` | `["null", "object"]` | `{applied_edits: [...]}` when context was managed |
| `container` | `"null"` | Always null in observed exports |

### Multi-type fields

Fields that are genuinely polymorphic across observed records, typed with `type` arrays:

| Field | Type | Observed values |
| --- | --- | --- |
| `UserTurnType.toolUseResult` | `["string", "object"]` | Rejection message string; object form not yet sampled |
| `AssistantTurnType.error` | `["string", "object"]` | `"rate_limit"` string; object form not yet sampled |
| `AttachmentRecordType.attachment` | `["string", "object"]` | JSON object (`deferred_tools_delta`); Python repr string in older exports |
| `SystemRecordType.content` | `["null", "string"]` | Null for `turn_duration`; `"Conversation compacted"` for `compact_boundary` |
| `ToolResultBlock.content` | `["string", "array"]` | Plain string (common); array of text blocks for richer results |
| `AssistantMessage.stop_reason` | `["null", "string"]` | Null mid-stream; `"tool_use"`, `"stop_sequence"` etc. when complete |
| `AssistantMessage.stop_sequence` | `["null", "string"]` | Null or empty string |
| `AssistantMessage.context_management` | `["null", "object"]` | See above |
| `AssistantMessage.diagnostics` | `["null", "object"]` | See above |

### Open questions

- `AttachmentRecordType.attachment` — Python repr string form not yet confirmed in current
  exports; only JSON object form observed. The repr form may be from older Claude Code versions.
- `FileHistorySnapshotPayload.trackedFileBackups` — internal structure not yet surveyed.
- `Entrypoint` enum — `cli` and `claude-vscode` observed; treated as closed pending further exports.
- `TurnBase.userType` — only `"external"` observed; presumably `"internal"` exists.
- `UserTurnType.toolUseResult` object form — string form observed; object form documented but not sampled.
- `AssistantTurnType.error` object form — string form observed; object form documented but not sampled.
