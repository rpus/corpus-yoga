# conversations schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `tmp/cache/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

The API-format variants (`ApiConversation` etc.) live in [`rsc/schema/browser/claude/apiConversation/`](../../../browser/claude/apiConversation/)
and have their own versioning. See [`rsc/schema/browser/claude/apiConversation/`](../../../browser/claude/apiConversation/) for that schema's history.

---

2026-09-09: `ToolUseBlockBase.input`'s description was amended in place (issues/603): the
sentence naming three tools "documented in the API but not observed in this
export" - an indexical, dereferencing differently in every room and at every
date - now states the property of the version file that `unreachable.csv` holds:
no tool-use block of this family names them, so no block references their inputs
(v19, reading-room, 2026-09-09). A description change is not a validation change:
no new version.

## v27

A message carries a document block, the harness shares files, and a conversation can be
empty. Home-room's bulk export of 2026-12-08 (`data-0fc4c1e0-…-2026-12-08-16-19-07`), captured
by `corpus-yoga export capture` into the stage, is refused at v26 by the rehearsal of
2026-12-08T174019Z at conversation 132, message 26, content block 0: a block of `type`
"document". The export held under data/input, of 2026-11-27, is held whole within it by the
export's atoms, so the store disposes of it once the stage is promoted, and the union v27
admits is the staged export alone (rsc/schema/WORKFLOW.md, issues/1223).

Validating every fault of the staged export against v26, on home-room, 2026-12-08, found four
shapes (issues/1225), indexes counted from 0. The document block, the one of its kind, is in
conversation 132 (`eec062a0-5630-4ef5-bf01-08db363fe736`, "Noh poem translation and
wordplay"), message 26 (`ca07602a-b232-45bb-9b56-e53288b6078b`, human, 2026-12-01T19:43:39Z),
before the text block of what the person typed: `file_uuid`
`24964a46-706f-4ecd-ba4e-35a5d7766eb3`, `title` "RilkeOEH.pdf", and `start_timestamp`,
`stop_timestamp` and `flags` null; the same file stands in the message's `files`, and the API
capture of the message holds the file and a text block alone. The same conversation calls
`SendUserFile` in messages 31, 41, 43, 55, 57, 59 and 61, writing each result with an empty
name, which `UnnamedToolResultBlock` admits. Conversation 133 carries `voice_spoken_chars` on
the text blocks of messages 5 and 13. Conversations 134 to 139 have no messages, each with an
empty `name`, created between 2026-12-02T17:07Z and 2026-12-03T22:22Z; the API capture holds
none of them. The API capture holds `SendUserFile` and `voice_spoken_chars` in the same
messages (apiConversation v20, and the join rows added with this mint). The session family's
`DocumentBlock` shares the name and not the shape: it carries the document's `source`, where
this carries a file's uuid.

Validated on home-room, 2026-12-08: v27 refuses neither the staged export nor the held export
of 2026-11-27.

### Replaces

v26

#### Restricted

None.

#### Relaxed

- `ContentBlock`: `oneOf` gains `DocumentBlock` - `type` "document", `file_uuid` a uuid,
  `title` a string, `start_timestamp`, `stop_timestamp` and `flags` null, each required.
- `ToolUseBlock`: `oneOf` gains `SendUserFileToolUseBlock` - `name` "SendUserFile", `input` a
  `ToolInputSendUserFile` of `caption`, `display` ("attach", "render"), `files` and `status`
  ("normal").
- `TextBlock`: `properties` gains `voice_spoken_chars`, an integer.
- `Conversation.chat_messages`: `minItems` 1 removed.

#### Refactored

- `ContentBlock`: the description names the document block among the blocks claude.ai's
  own. No validation effect.

## v26

A citation's uuid can be version 5. Reading-room's bulk export of 2026-11-27
(`data-0fc4c1e0-…-2026-11-27-14-15-37`), captured by `corpus-yoga export capture` into the
stage, is refused at v25 by the rehearsal of 2026-11-27T151243Z at conversation 131
(`00e42340-beaa-45a0-8508-b53fbcb0e121`, "Tetris thermodynamics as Feynman-Kac"), message 5
(`01a20e0f-708d-70eb-8f53-df7ca139aef1`, assistant, 2026-11-24T14:57:30Z), content block 3: a
text block whose six `web_search_citation` citations each have a version-5 uuid, the first
`834c1163-8bcf-50e4-aa4a-522e2c6113f3`, where `Citation.uuid` admitted version 4 alone. They are
the export's only citations made after 2026-10-09: its other 78, in 14 conversations, are
version 4 and the held export of 2026-11-13 holds the same 78. A message's uuid has been
version 5 since 2026-10-14 (`UuidV4orV5orV7`), so this reads as that change reaching
citations; a later version-4 citation would contradict it. The API capture of the same
conversation holds that message without citations, so apiConversation meets no such uuid.

Validated on reading-room, 2026-11-27: v25 refuses the staged export at that text block
alone - the validator reports a failing block once, at its first citation - among 132
conversations; v26 refuses none of them, nor any of the 130 of the held export of 2026-11-13. v26 widens one property and narrows nothing, so every datum v25
admits, v26 admits.

### Replaces

v25

#### Restricted

None.

#### Relaxed

- `Citation.uuid`: a `UuidV4orV5`, a version-4 or version-5 uuid, where it was a `UuidV4`.

#### Refactored

None.

## v25

The harness looks for files, and a memory read's list says what it did. Reading-room's bulk
export of 2026-11-13 (`data-0fc4c1e0-…-2026-11-13-11-07-26`), captured by `corpus-yoga export
capture` into the stage, is refused at v24 by the rehearsal of 2026-11-13T110854Z at
conversation 100 (`9a1bf550-0e28-4402-ada8-510e2c738859`, "Rilke scan"), message 1
(`01a1b7e4-857d-7e2f-87a3-c7b29b21070d`, 2026-11-07T21:23:00Z): a tool_use named `Glob` -
`tool_origin` "first_party", `input` `{"pattern": "*"}` - a tool no block of the union names.
Validating the export fault by fault on reading-room, 2026-11-13, surfaced two more shapes
behind it in the same message: the tool_result named `Glob`, text items alone ("No files
found"), which the result union closed, where the Read results of 2026-11-03 were unnamed; and
the `memory_read` result's `structured_content`, a list of two documents that carries
`memory_op_kind` "read" itself beside `documents`. The API capture of the same conversation
on 2026-11-13 holds the same three shapes (apiConversation v18, and the join rows added with
this mint). No other conversation of the export's 130 carries any of them. The export carries
no model id, so the id apiConversation v18 and session v29 admit does not reach this family.

Validated over the staged export on reading-room, 2026-11-13: v24 refuses it at conversation
100, message 1, and stops; v25 refuses none of its 130 conversations. v25 adds one tool with
its input and its result, and one key of one object, and narrows nothing, so every datum v24
admits, v25 admits.

### Replaces

v24

#### Restricted

None.

#### Relaxed

- `ToolUseBlock`: admits `GlobToolUseBlock` - `name` "Glob", `input` a `ToolInputGlob` of `pattern`.
- `ToolResultBlock`: admits `GlobToolResultBlock` - `name` "Glob".
- `MemoryDocumentList`: admits `memory_op_kind`, a string, beside `documents`.

#### Refactored

- `MemoryDocument.display_path_segments`: the description says it stands inside the document list of 2026-11-07, where it said a list never carried it. No validation effect.

## v24

The harness turns a connected MCP server's tools on, and reads files, and a Read of an image
returns one. Reading-room's bulk export of 2026-11-06 (`data-0fc4c1e0-…-2026-11-06-18-42-24`),
captured by `corpus-yoga export capture` into the stage, is refused at v23 by the rehearsal of
2026-11-06T200505Z at conversation 127 (`95fc8e17-2d16-4f3b-bdc0-948e121e676a`, "Safari history
access"), message 5 (`c15376d4-02f0-4805-94c6-b1565caa54b8`, 2026-11-03T18:04:51Z): a tool_use
named `enable__mcp__remote-devices__computer` - neither an `<integration>:<tool>` nor an
`mcp__<server>__<tool>` name. Validating the export fault by fault on reading-room, 2026-11-06,
surfaced two more shapes behind it, each first observed 2026-11-03 in this one conversation: a
tool named `Read`, five tool_use blocks whose input is `file_path` and, in one, `limit`, their
results unnamed as the export writes them; and in four of those results an item of type
`image` carrying `file_uuid` alone, which the result-item union closed. The API capture of
the same conversation on 2026-11-06 holds the same names and the image items with
`preview_url` and `thumbnail_url` beside the uuid (the join rows added with this mint say so,
as judgments of two renders at one date). No other conversation of the export's 128 carries
any of the three.

Validated over the staged export on reading-room, 2026-11-06: v23 refuses it at conversation
127, message 5, and stops; v24 refuses none of its 128 conversations. v24 adds one tool-name
shape, one tool with its input, and one result item, and narrows nothing, so every datum v23
admits, v24 admits.

### Replaces

v23

#### Restricted

None.

#### Relaxed

- `McpToolUseBlock`, `McpToolResultBlock`: `name` admits `McpEnablingToolName`, `^enable__mcp__.+$`.
- `ToolUseBlock`: admits `ReadToolUseBlock` - `name` "Read", `input` a `ToolInputRead` of `file_path` and an optional `limit`.
- `ToolResultBlockBase`: a result item admits `ToolResultImage` - `type` "image", `file_uuid`.

#### Refactored

None.

## v23

A web fetch result's metadata gains the URL the fetch ended at. Reading-room's bulk export
of 2026-10-30 (`data-0fc4c1e0-…-2026-10-30-08-09-42`), captured by `corpus-yoga export
capture` into the stage, is refused at v22 by the rehearsal of 2026-10-30T081341Z at
conversation 118, message 232: a `web_fetch` result item of 2026-10-27T22:04:25Z
(conversation `d11565d6-640e-465a-9aca-b77a96404d49`) whose `prompt_context_metadata` is
`{"content_type": "html", "destination_url": "https://already-clean.goodfire.com",
"final_url": "https://already-clean.goodfire.com", "mime_type": "text/html; charset=utf-8"}`,
and `PromptContextMetadataFetch` closed its three keys. One of the export's 30 `web_fetch`
items carries `final_url`, equal to `destination_url`; the 29 earlier, the first of
2026-06-29, do not. The API capture of the same conversation, staged on reading-room on
2026-10-30 after the item (263 messages, updated 2026-10-27T23:14:42Z), holds the same
message, `01a17f63-1bb5-7d85-9687-cea97b02faa1`, with the same `web_fetch` item carrying
no `prompt_context_metadata` at all, where the export's item carries it with `final_url`
beside `is_citable`, `links` and `text`. So the key is the export's: `PromptContextMetadataFetch`,
one definition under one name in both families and identical by its rsc/model/model_join.csv
row since 2026-08-25, is from v23 the wider of the two, and the row says apiConversation's
is a subset of it.

Validated over the staged export on reading-room, 2026-10-30: v22 refuses it at that item
and stops; v23 refuses none of its 126 conversations. v23 adds one optional key and narrows
nothing, so every datum v22 admits, v23 admits.

### Replaces

v22

#### Restricted

None.

#### Relaxed

- `PromptContextMetadataFetch`: `final_url`, an optional string.

#### Refactored

None.

## v22

claude.ai names its tools as Claude Code names them, and the export stops writing what the
capture still carries. The export of 2026-10-21 (`data-0fc4c1e0-…-2026-10-21-20-22-10`),
captured on reading-room by `corpus-yoga export capture` into the stage, is refused at v21
by the rehearsal of 2026-10-21T202530Z at conversation 96, a `conversation_search` result's
text item without `uuid`, which v21 required: 100 items across the export lack it, on tools
of 2026-07-02 and on every result of the renamed and new tools. Validating the export fault
by fault on reading-room, 2026-10-21, surfaced the rest. From 2026-10-09 five tools v21 knew
are named PascalCase - `Bash` for `bash_tool`, `WebFetch` for `web_fetch`, `WebSearch` for `web_search`, `ToolSearch` for `tool_search`, `SearchMcpRegistry` for `search_mcp_registry`, `WebSearch` once on 2026-10-02 - with one or two optional
input keys more; seven tools no version knew - `TaskCreate`, `TaskUpdate`, `Write`, `Edit`, `Skill`, `Artifact` and `SuggestConnectors` - each with its input; the MCP tools
are named `mcp__<server>__<tool>`; the export writes the results of the renamed and the new
tools with an empty name, 77 of them, where the API capture of the same conversations
names each; three results, `TaskCreate` and `TaskUpdate`, are named and carry
`tool_origin`; every renamed or new tool's tool_use block has null `start_timestamp`,
`stop_timestamp` and `message`, which the API capture carries; a `memory_append` result
answers a `mcp__memory__memory_append` use; one message's uuid is version 5; an injected
prompt's source is `mcp_instructions_delta`, the harness's system reminder carrying the MCP
servers' instructions, since 2026-10-17; and the memory documents grew as the capture's did.

The browser capture of 2026-10-21 shows the same change from its side, so apiConversation
v14 is minted in the same cycle, the coupled change: the widened blocks and the new tools'
definitions are one shape under one name in both families (rsc/model/model_join.csv), as is
the markdown projection's uuid union, markdownConversation v4. Where the two differ is the
results - unnamed here, named in the capture.

Validated on reading-room, 2026-10-21: v21 refuses the export at conversation 96 and stops;
v22 refuses none of its 126 conversations, nor any export held under data/input. v22 adds
alternatives, keys and values, drops one requirement and narrows nothing, so every datum v21
admits, v22 admits.

### Replaces

v21

#### Relaxed

- The renamed tools: `BashToolUseBlock`, `WebFetchToolUseBlock`, `WebSearchToolUseBlock`,
  `ToolSearchToolUseBlock` and `SearchMcpRegistryToolUseBlock`, and their result blocks,
  name the new name beside the old; `ToolInputBash` gains optional `timeout` and
  `run_in_background`, `ToolInputWebFetch` optional `prompt`, `ToolInputWebSearch` optional
  `mode`, `ToolInputToolSearch` optional `max_results`.
- The new tools: for each of `TaskCreate`, `TaskUpdate`, `Write`, `Edit`, `Skill`, `Artifact` and `SuggestConnectors`, a `<Tool>ToolUseBlock` with `ToolInput<Tool>`, a closed
  object of the keys observed; `TaskCreateToolResultBlock` and `TaskUpdateToolResultBlock`,
  the two named results; `UnnamedToolResultBlock`, a result whose name is empty;
  `ToolUseBlock` and `ToolResultBlock` gain the alternatives.
- `McpPrefixedToolName`, `mcp__<server>__<tool>`: `McpToolUseBlock` and `McpToolResultBlock`
  name a `NamespacedToolName` or a `McpPrefixedToolName`.
- `MemoryAppendToolResultBlock`, the `memory_append` result.
- `ToolResultContentItem`: `uuid` no longer required.
- `ToolUseBlockBase`: `start_timestamp`, `stop_timestamp` and `message` null or as before.
- `InjectedPromptBlock.injection_source`: `mcp_instructions_delta`.
- `UuidV5`, and `UuidV4orV5orV7` in place of `UuidV4orV7` wherever a message or file uuid
  was typed - a rename, every reference moved with it.
- `MemoryDocument`: optional `memory_id` and `forgiven`; `memory_op_kind` "write", an open
  set; `updated_at` null or a Timestamp. `MemoryDocumentParsed`: optional `blocks`, null.

#### Refactored

- The new definitions stand where the BFS repair places them; no earlier definition moved.
  No validation effect.

## v21

The export stops timestamping text. The export of 2026-09-28, captured on
reading-room by `corpus-yoga export capture` into the stage of pull/689's branch,
carries 24 text blocks whose `start_timestamp` and `stop_timestamp` are null - all in
one conversation, `d11565d6-…`, in its 12 human and 12 assistant messages of
2026-09-27 - where v20 requires a `Timestamp` on a text block and admits null on tool
results alone. Across the whole export the newest message whose text blocks still
carry timestamps is of 2026-08-28; the API capture of the same conversation, staged the
same day, carries a timestamp on every one of those 24 blocks, matching each message's
`created_at` to the second. claude.ai's export has stopped writing text-block
timestamps since 2026-08-28 while its API still returns them: a loss in the export,
admitted here as it comes, the API capture recorded as the timestamps' durable source
(issues/718). The same conversation carries seven `injected_prompt_block`s whose `injection_source` no version knew: `memory_block_head`, `agent_listing`, `deferred_tools_delta`. The export of 2026-09-21 has neither form and validates as before.

### Replaces

v20

#### Relaxed

- `TextBlock.start_timestamp` and `TextBlock.stop_timestamp`: null or a `Timestamp`,
  where v20 admitted a `Timestamp` alone - the relaxation v13 made for tool results,
  now for text.
- `InjectedPromptBlock.injection_source`: three values more, `memory_block_head`,
  `agent_listing` and `deferred_tools_delta`, seven blocks of the same conversation on
  2026-09-27 - the user memory snapshot and the harness's system reminders in a
  conversation run from Claude Code - beside `date_note` and `melange_tombstone`.

#### Refactored

- None.

## v20

The export of 2026-09-17, deposited on home-room on 2026-09-21: 122 conversations,
four of which v19 refuses. It is the coupled change of apiConversation v11, minted
in the same cycle from the captures of the same conversations, and it shows three
things the captures do not.

The `memory_read` tool, claude.ai's Memory integration reading the account's
memory files, on 8 blocks from 2026-08-26: the icon `bookText`, and a result whose
`structured_content`, null until now, is the memory read - one document, or
`{documents}` of two or three. Its input is where the two sources part: the
2026-08 calls name their memories as a list of paths, which the live captures of
the same conversations show as an empty input. A second tool no version knew,
`web_search_fast`, once, on 2026-08-28: a query in, ten knowledge items out, as
`web_search`. And a content block type no version knew, `injected_prompt_block`,
on 14 human messages of two conversations (2026-08-26 to 2026-09-01): a prompt
claude.ai injected beside what the person typed, its `injection_source`
`date_note` or `melange_tombstone`. The captures carry no such block. Both held
exports validate at v20.

### Replaces

v19

#### Relaxed

- `memory_read`: `MemoryReadToolUseBlock` with `ToolInputMemoryRead` (a closed
  object of a required `path`, one string or a list of them) and
  `MemoryReadToolResultBlock`.
- `ToolResultBlockBase.structured_content`: null, a `MemoryDocument` or a
  `MemoryDocumentList`, where v19 admitted null alone; `MemoryDocument`,
  `MemoryDocumentParsed`, `MemoryDocumentTarget` and `MemoryDocumentList` are
  apiConversation v11's definitions, one definition under one name
  (rsc/model/model_join.csv).
- `web_search_fast`: `WebSearchFastToolUseBlock`, its input `ToolInputWebSearch`,
  and `WebSearchFastToolResultBlock`.
- `ContentBlock`: a fifth member, `InjectedPromptBlock`, a closed object of `type`,
  `prompt`, `injection_source`, `initial_turn_only`,
  `skip_on_truncated_continuation`, `flags` and the two timestamps, all required.
- `IconName`: `bookText`, as apiConversation v11, so the two remain one definition.

#### Refactored

- The `ContentBlock` description names the fifth member and says the API union
  lacks it. The definitions stand in the order the BFS repair gives with the new
  ones placed. No validation effect.

## v19

Now validates the manifest-era export of 2026-08-24 (the c3cfcf28 export), whose one v18 failure - the record-by-record sweep found exactly one failing block in 118 conversations - is a thinking block of 2026-08-23 carrying signature null with empty thinking and thinking_hidden true.

### Replaces

v18

#### Restricted

None.

#### Relaxed

- ThinkingBlock.signature: string becomes null-or-string - the harness leaves an unsigned blank on an empty hidden block, observed once; every other field of the block unchanged.

#### Refactored

- Schema typing rationalised, 2026-09-08 (reading-room), judged against the
  documenter (`rsc/rpus/documenter.json`) beside the draft-04 meta-schema:
  `NullableString` and `NullableBoolean` spell their union as
  `type: ["null", …]` instead of a `oneOf` of two inline types, and
  `IntegrationName` refers to `NullableString` inside a `oneOf` of one instead
  of restating it. No validation effect.

## v18

The 2026-08-13 conversation 6178046a ('The danger of active negation')
carries the corpus's first memory write, and the 2026-08-17 export (epoch
1786967454, batch deb4b507, 116 conversations) failed v1-v17 on exactly that
conversation, in three ways: the `memory_user_edits` tool_use carries
`command: "add"` where the enum held only "view"; its result's display
summary is a rich_content item with a subtitles string array and a null url
(the past-conversation-link producer carries the mirror image); and both
blocks carry `tool_origin: "first_party"`, a new envelope field on 2 of the
export's 3690 tool blocks - the carrying conversation only, so the
serializer does not re-render history with it (the opposite of
`tool_identifier` at v15) and the field is optional. The live capture of
the same conversation exhibits the same three deltas - apiConversation v10,
the coupled change, minted in the same cycle; see model_join.csv. Earlier
batches rest at their versions in the machine-local matrix.

### Replaces

v17

#### Relaxed

- `ToolInputMemoryUserEdits.command` - the enum gains "add" beside "view": the first observed memory write (the memory text rides in a `control` string, which the open input object already admitted). remove and replace join the enum when a datum exhibits them.
- `ToolUseBlockBase.tool_origin` / `ToolResultBlockBase.tool_origin` - new OPTIONAL field, enum holding "first_party" only: present on the memory add call and its result, absent from every other tool block of the export, so optionality models the corpus and a new value fails loudly.
- `RichContentItem` - `subtitles` widens from null to null or a string array, `url` from string to string or null: the memory_user_edits result summary is the shape's second producer (title names the act, subtitles preview the stored text, no chat to point url at); past-conversation links keep their observed shape.

## v17

The 2026-07-22 bulk export adds `hidden_in_chat` to the two tool-block
envelopes: batch 128fd3c8 (export epoch 1784702804, 101 conversations)
failed v1–v16 wholesale (both bases are closed). The serializer stamps the
field on EVERY `tool_use` and `tool_result` block — all 1843 of each,
oldest conversations included — so v17 requires it, the `thinking_hidden`
precedent (v16). Only null observed, so it is typed null: a non-null value
is drift and fails loudly, exactly as this family already treats `flags`,
`context`, and `tool_identifier`. The live API does NOT surface the field:
the same-day browser recapture (2026-07-22, 100 conversations, 43 carrying
tool blocks) shows it in none — bulk-export-only, the `tool_identifier`
precedent (v15), not the `thinking_hidden` coupling (v16); apiConversation
gets the field when a live capture first exhibits it, not before.

### Replaces

v16

#### Relaxed

- `ToolUseBlockBase.hidden_in_chat` — one NEW REQUIRED field. Observed null only.
- `ToolResultBlockBase.hidden_in_chat` — the same field on the result envelope.

Refuses thereby: every export before 2026-07-22, which lacks the field; each rests at its era's version as history (issues/557).

## v16

The 2026-07 bulk export adds `thinking_hidden` to thinking blocks, beside the
existing `hidden`: batch 6e2b6e2f (export epoch 1783806722) failed v1–v15
wholesale (ThinkingBlock is closed). The export serializer stamps the field
on EVERY thinking block — all 217 in the batch, its oldest conversations
included — so v16 requires it: a post-introduction block without it is drift
and fails loudly, the ModelId precedent (session v9). The live API surfaced the
same field within the same observed window (present on every block of a
2026-07-10 conversation's capture) — apiConversation v9, the coupled
change; see model_join.csv.

### Replaces

v15

#### Relaxed

- `ThinkingBlock.thinking_hidden` — one NEW REQUIRED field. Observed false only.

Refuses thereby: every export before 2026-07-11, which lacks the field; each rests at its era's version as history (issues/557).

## v15

Now validates `data-0fc4c1e0-4719-4e10-997a-697bf05599af-1783454107-540c98c0-batch-0000` (the 2026-07-07 export, 100 conversations). One drift point, uniform across the whole corpus: the bulk renderer re-rendered ALL history with one new envelope field — literally the sole difference between this export's and the 2026-07-05 export's rendering of the same March tool block.

### Replaces

v14

#### Relaxed

- `ToolUseBlockBase.tool_identifier` — added as required, null-only (`type: null`, the `context` idiom), following the required-envelope precedent of `mcp_server_url` (v2): present on all 1843 tool_use blocks of this export and null on every one, so instances lacking it now fail — earlier exports rest at v14, per the coverage/frontier doctrine. Absent from the live API captures and from apiConversation as of the same date (bulk-export-only so far), so no coupled api-side mint yet; `model_join.csv` records the pending coupling, and apiConversation gets the field when a live capture first exhibits it — not before, since no version may sit ahead of all data.

## v14

Now validates `data-0fc4c1e0-4719-4e10-997a-697bf05599af-1783252753-dd1e5d65-batch-0000` (the 2026-07-05 export, 99 conversations). Two drift points, one conversation, one observation each — and both had been foretold: one by the apiConversation side's looser typing (and a description parenthetical claiming the stricter bulk shape held "always"), the other by an explicit either-branch prediction in the apiConversation v8 narrative and `model_join.csv`.

### Replaces

v13

#### Relaxed

- `ToolResultSearchItem.text` — removed from required. The `knowledge` content-item shape gained a second producer: `web_fetch` tool results now carry a metadata-only knowledge item (title, url, webpage metadata, `is_missing` — no `text`, no `is_citable`, no `prompt_context_metadata`), whereas `web_search` items (the shape's only producer through v13) always carry `text`. This converges exactly on the live-API side's `ApiToolResultSearchItem` (apiConversation v8), whose looser required-set already accepted the same block in the same conversation's capture — the coupling `model_join.csv` now records with a direct row (it previously related the two only in prose, the same gap that once let `IntegrationName` diverge silently).
- `ToolUseBlockBase.approval_key_legacy` — `null` → `string | null`. The v8/model_join prophecy resolved on its first branch: a real key string appeared (1 of 1843 tool_use blocks; 1842 null, none absent — so the field stays required), on the very MCP tool call whose live capture had forced the field onto the api side at apiConversation v8. The two sides remain shape-divergent by emission style — the export always emits the field (null when unused), the api emits it only when used — which the updated model_join note now records as the settled state.

## v13

Now validates `data-0fc4c1e0-4719-4e10-997a-697bf05599af-1783005515-45e2d947-batch-0000` (the 2026-07-02 export, 96 conversations). Both drift points were single observations in one conversation; older batches rest at their existing versions.

### Replaces

v12

#### Relaxed

- `IntegrationName` — closed enum (plus null) → open `string | null`. The v12 description already warned "likely an open set — do not treat as exhaustive"; a `bash_tool` tool_use with `integration_name: "File Creation"` proved it. This is the `conversations` half of the coupling already applied on the live-API side at apiConversation v7 — missed then because `model_join.csv` had no `IntegrationName` row (added in this cycle, so the next divergence flags both sides).
- `ToolResultBlockBase.start_timestamp` / `stop_timestamp` — `null` → `Timestamp | null`. Real timestamps first observed on `web_search` tool results. The apiConversation side (`ApiToolResultBlockBase`) still pins these to null; it will need the same relaxation (apiConversation v8) when a live capture first exhibits them — not before, since no version may sit ahead of all data.

#### Refactored

- `RichLink.source` description (in v12 and v13, in place) — example site names generalised to "a site/publication slug": narratives and current schema descriptions are data-anonymised now that the user-specific matrices live outside the repo. No validation effect. (The closed site enums in v11 and earlier are validating and remain untouched.)

---

## v12

Now validates `data-0fc4c1e0-4719-4e10-997a-697bf05599af-1782939670-421f99ee-batch-0000`. The two pre-`hidden` batches fail v12 and rest at their last passing version (v10/v11) in the machine-local matrix — they are *not* dropped. That is the departure from v10: the "every entry passes latest" check was retired (see WORKFLOW.md), so an immutable snapshot may honestly sit below the latest version instead of being forced out.

### Replaces

v11

#### Relaxed

claude.ai began emitting `hidden` on every thinking block, and v12 admits it - v11, closed, refused every export carrying it. Refuses thereby: every export taken before the field shipped, which lacks it. Unlike the analogous `approval_key_legacy` restriction at v10, the pre-field batches are retained in the matrix at v11, recorded as unmodelled by v12 rather than pruned; motivating exactly that retirement.

- `ThinkingBlock` — now requires `hidden: boolean`. Present on all 135 thinking blocks in the new batch; universal in the current export format. Required to match the live-API `ApiThinkingBlock` (apiConversation v6) — the two schemas describe the same thinking blocks, so this is the `conversations` half of the coupling flagged in that v6 note.

- `RichLink.source` — closed enum → open `string`. The v11 description already warned "likely an open set — do not treat as exhaustive"; the first web_fetch of a previously-unseen site proved it. Now a free string, matching `apiConversation`'s `ApiRichLink.source`, which was already open — restoring agreement between the two coupled schemas rather than diverging.

---

## v11

Now validates `data-0fc4c1e0-4719-4e10-997a-697bf05599af-1782766739-34e2dc8d-batch-0000`.

### Replaces

v10

#### Relaxed

- `ToolResultSearchItem.links` — widened from `null` to `null | array[string]`. `null` remains the normal value — 1268 of 1270 observed search items — but two carried a short list of related URLs (observed in conversation `057271b2`), so the field had been typed `null`-only in error. Same correction as `approval_key` and `ToolResultBlockBase.meta`: a field typed `null` from its always-null samples, later found occasionally populated.

---

## v10

Now validates `data-0fc4c1e0-4719-4e10-997a-697bf05599af-1782546809-8e17dc80-batch-0000`. Older exports predating `approval_key_legacy` no longer validate and were pruned (retained in the external store).

### Replaces

v9

#### Relaxed

The claude.ai bulk export began emitting a new `tool_use` field that v9's closed schema rejected; v10 admits it. Refuses thereby: every export before 2026-06-27, which lacks it - the four pre-field exports were dropped at the time, as at v1→v2 and v2→v3.

- `ToolUseBlockBase` — now requires `approval_key_legacy: null`; deprecated/legacy form of `approval_key`, observed always null across the surveyed export (1820/1820). Typed `null` for now (widen to `string | null` if a non-null ever appears, as happened with `approval_key`)

---

## v9

Now validates `data-0fc4c1e0-4719-4e10-997a-697bf05599af-1781296027-128efb5a-batch-0000`.

### Replaces

v8

#### Relaxed

- `TextBlock` — added optional `citations_grouping_mode: string` field; observed value `"combine"`, new claude.ai feature
- `ToolResultBlockBase.meta` — widened from `null` to `null | {output_format_category: string}`; observed values `"md"`, `"none"`, `"other"`
- `Message.content` — removed `minItems: 1`; empty content arrays observed in human messages with no text

---

## v8

Now validates `data-0fc4c1e0-4719-4e10-997a-697bf05599af-1779222449-06d73759-batch-0000`.

### Replaces

v7

#### Relaxed

- `IntegrationName` — opened from closed enum to `string | null`; MCP connector names (e.g. `"GitHub remote MCP server"`) now pass
- `ToolUseBlockBase.approval_key` — widened from `null` to `string | null`; observed non-null in MCP tool calls requiring user approval
- `ToolUseBlockBase.approval_options` — widened from `null` to `array<string> | null`; observed non-null in MCP tool calls
- `ToolUseBlockBase.mcp_server_url` — widened from `null` to `string | null`; observed non-null for connected MCP servers
- `ToolResultBlockBase.mcp_server_url` — widened from `null` to `string | null`
- `ToolUseBlock.oneOf` and `ToolResultBlock.oneOf` — extended with `SearchMcpRegistryToolUseBlock` and `SearchMcpRegistryToolResultBlock`; instances using `search_mcp_registry` now pass
- `ToolResultSearchItem.is_citable` and `ToolResultSearchItem.prompt_context_metadata` — removed from required; absent in some web search results
- `ToolResultSearchItem` — added optional `links: null` field

---

## v7

### Replaces

v6

#### Refactored

- Extracted the root array type into a `Conversations` definition (`"type": "array", "minItems": 1, "items": {"$ref": "#/definitions/Conversation"}`), making the root consistent with every other top-level type in the schema (which use the `allOf` + `$ref` wrapper pattern). No change to validation behaviour — all exports that pass v6 pass v7 and vice versa.

---

## v6

Now validates `data-0fc4c1e0-4719-4e10-997a-697bf05599af-1777127504-a3d8c71b-batch-0000`

### Replaces

v5

#### Relaxed

- `Message.uuid` — widened from `UuidV7` to new `UuidV4orV7`; exports where some message UUIDs are v4 now pass
- `Message.parent_message_uuid` — widened from `ParentMessageUuid` (v5: `oneOf: [UuidV7, NoParentMessageUuidV4]`) to `UuidV4orV7`; exports where some parent message UUIDs are v4 now pass

#### Refactored

- `MessageFile.file_uuid` — changed from inline `oneOf: [UuidV4, UuidV7]` to `{$ref: UuidV4orV7}`; semantically equivalent, no validation effect
- `UuidV4` description — updated to document the zero v4 UUID convention
- `UuidV7` description — simplified

---

## v5

Now validates `data-0fc4c1e0-4719-4e10-997a-697bf05599af-1776950570-e265d361-batch-0000`

### Replaces

v4

#### Relaxed

- `ContentBlock.oneOf` — extended with `ThinkingBlock` and its supporting `ThinkingSummary` definition; exports containing extended thinking blocks now pass

---

## v4

Now validates `data-0fc4c1e0-4719-4e10-997a-697bf05599af-1776351468-ffffb6f7-batch-0000`

### Replaces

v3

#### Restricted (non-material — no known export uses the restricted values)

- `Attachment.file_type` — narrowed from open `string` to enum
- `ToolInputWebSearch.source` — narrowed from open `string` to enum

#### Relaxed

- `ToolUseBlock` and `ToolResultBlock` oneOf — extended with `McpToolUseBlock`/`McpToolResultBlock` and `ToolSearchToolUseBlock`/`ToolSearchToolResultBlock`; instances using MCP-namespaced tool names or `tool_search` now pass
- `ToolUseBlockBase.name` and `ToolResultBlockBase.name` — widened from `ToolName` enum to plain `string`; necessary to admit MCP-namespaced names through the base check
- `IntegrationName` — enum extended with `"Claude in Chrome"` and `"Tool Search"`
- `IconName` — enum extended with `"search"`

#### Refactored

- `Flags` definition removed; `type: null` inlined at each use site — no validation effect
- `ConversationSearchToolUseBlock.input` — `ToolInputWebSearch` replaced by dedicated `ToolInputConversationSearch` (identical shape: `{query: string}`) — no validation effect

---

## v3

Now validates `data-0fc4c1e0-4719-4e10-997a-697bf05599af-1775902176-0edcf839-batch-0000`

### Replaces

v2

#### Relaxed

- `Message.parent_message_uuid` — added as required field; instances lacking it now fail

- `MessageFile.file_uuid` — added as optional property; instances carrying it now pass (previously rejected by `additionalProperties: false`)
- `DisplayContentCodeBlock.language` — `"text"` added to enum; instances with this value now pass

---

## v2

Now validates `data-2026-03-30-14-51-46-batch-0000`

### Replaces

v1

#### Relaxed

- `ToolUseBlockBase.mcp_server_url` — added as required field; instances lacking it now fail
- `ToolResultBlockBase.mcp_server_url` — same

---

## v1

Now validates `data-2026-03-19-22-47-05-batch-0000`
