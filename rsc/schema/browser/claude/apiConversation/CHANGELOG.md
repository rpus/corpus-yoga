# apiConversation schema changelog

The validation matrix (which local datum validates against which version) is machine-local
and git-ignored: each datum directory under `tmp/cache/` carries a `matrix.md` beside its
`validation/` logs, rendered at validation time (see `rsc/schema/WORKFLOW.md`).

---

2026-08-24: three inline null-or-string type unions in v10 (ApiToolUseBlockBase's
approval_key and mcp_server_url, ApiToolResultBlockBase's mcp_server_url) were
amended in place to reference the NullableString definition the schema already
holds - the same review catch as conversations v19's signature, applied where
the reviewer found it. No validation effect: no new version. The fresh captures
of 2026-08-24 validate identically before and after.

## v21

The session family's v38 splits the model ids by role (issues/1370), and the set this family
shared with it, `ModelId` (issues/1024), goes with the split: `ApiConversation.model` is typed by
`ConversationModelId`, the ids the union's captures hold - 135 capture files under
data/input/claude/chat/API-capture, surveyed on reading-room, 2026-12-23. No capture holds
`claude-fable-5-2` or `claude-haiku-4-5-20251001`, which `ModelId` admitted for the session's
sake; `claude-opus-5-6`, which v38 admits as an advisor's, no capture holds either.
`rsc/metamodel/join.csv` relates `ConversationModelId` to the session's `TurnModelId` and
`AdvisorModelId` as drawn from one vocabulary.

### Replaces

v20

#### Restricted (non-material)

- `ModelId` is gone; `ApiConversation.model` is typed by `ConversationModelId`:
  `claude-fable-5`, `claude-fable-5-1`, `claude-opus-4-6`, `claude-opus-4-7`,
  `claude-opus-4-8`, `claude-opus-5`, `claude-opus-5-5`, `claude-sonnet-4-6`,
  `claude-sonnet-5`, `claude-sonnet-5-5`. A conversation last continued with
  `claude-fable-5-2` or `claude-haiku-4-5-20251001` now fails.

#### Relaxed

None.

#### Refactored

None.

## v20

claude.ai's API returns two more keys on every conversation, and a conversation uses a tool
no version knew. Home-room's browser capture of 2026-12-08 staged 135 conversations, and the
rehearsal of 2026-12-08T174019Z refused every one at v19 with `Additional properties are not
allowed ('misty_jelly', 'unavailable_actions' were unexpected)`. 130 of them are the 130
conversations held under data/input, each identical to its held capture by message uuids, so
promotion replaces every held copy; the other 5 are held nowhere. The union v20 admits is
therefore the 135 staged captures alone (rsc/schema/WORKFLOW.md, issues/1223).

Validating every fault of the 135 against v19, on home-room, 2026-12-08, found five shapes
(issues/1224). Every conversation carries `misty_jelly`, false in each, and
`unavailable_actions`, empty in 126 and `["CONVERSATION_USER_ACTION_SEARCH_MESSAGES"]` in 9; v20
requires both, since every datum of the union carries them. Conversation
`eec062a0-5630-4ef5-bf01-08db363fe736` ("Noh poem translation and wordplay") calls a tool
`SendUserFile` 7 times from 2026-12-01T19:53:19Z, each result carrying `file_deliveries`, and 3
of its message files carry `download_source` "files-api", a fourth none. Conversation
`1c14c603-655d-48d2-83b4-0356410a84cf` ("Apple Watch inbox workflow") carries
`voice_spoken_chars` on the text blocks of 2 messages of 2026-12-03. The bulk export of
2026-12-08 holds `SendUserFile` and `voice_spoken_chars` in the same messages (conversations
v27, and the join rows added with this mint).

Validated on home-room, 2026-12-08: v20 refuses none of the 135 staged captures, and refuses
each of the 130 held captures for lacking the two keys alone.

### Replaces

v19

#### Restricted (non-material)

- `ApiConversation`: `required` gains `misty_jelly`.
- `ApiConversation`: `required` gains `unavailable_actions`.

No datum of the union passed v19, so none that passed v19 fails v20. What now fails is a
conversation lacking either key: the 130 captures held under data/input, of 2026-11-24 and
before, each superseded by its capture of 2026-12-08.

#### Relaxed

- `ApiConversation`: `properties` gains `misty_jelly`, a boolean.
- `ApiConversation`: `properties` gains `unavailable_actions`, a list whose items are the
  closed enum `CONVERSATION_USER_ACTION_SEARCH_MESSAGES`.
- `ApiToolUseBlock`: `oneOf` gains `SendUserFileToolUseBlock` - `name` "SendUserFile", `input`
  a `ToolInputSendUserFile` of `caption`, `display` ("attach", "render"), `files` and `status`
  ("normal").
- `ApiToolResultBlock`: `oneOf` gains `SendUserFileToolResultBlock` - `name` "SendUserFile",
  requiring `file_deliveries`, a list of `FileDelivery`, `{file_uuid, path}`.
- `ApiToolResultBlockBase`: `properties` gains `file_deliveries`.
- `ApiMessageFile`: `properties` gains `download_source`, the closed enum "files-api".
- `ApiTextBlock`: `properties` gains `voice_spoken_chars`, an integer.

#### Refactored

None.

## v19

claude.ai's API returns a fourth flag on every conversation that no version knew.
Reading-room's browser capture of 2026-11-24 staged all 130 conversations of the
account under tmp/stage/usr/input, and the rehearsal of 2026-11-24T182126Z refused every
one at v18 with `Additional properties are not allowed ('offers_allowed' was unexpected)`:
each carries `offers_allowed` at the top of the conversation object, true in all 130, where
the 128 captures held under data/input, of 2026-11-13 and before, carry no such key. It is
admitted as an optional boolean beside `is_archived`, `workspace_upgraded` and
`is_multiplayer`, so that every capture held before 2026-11-24 validates at v19 unchanged;
all 128 held and all 130 staged captures do, validated by hand over the room's data on
reading-room, 2026-11-24 (issues/1137). With the key admitted, nothing else in the 130
refuses: v18's refusal hid no second fault. Nothing reached shared storage: the stage held
the refused captures.

### Replaces

v18

#### Relaxed

- `ApiConversation`: optional `offers_allowed`, a boolean, observed true on every
  conversation of 2026-11-24.

#### Refactored

None.

## v18

A conversation names a newer model, the harness looks for files, and a memory read's list
says what it did. Reading-room's browser capture of 2026-11-13 staged 128 conversations, two
of which the rehearsal of 2026-11-13T110854Z refuses at v17. `d11565d6-640e-465a-9aca-b77a96404d49`
("Questions for you", updated 2026-11-11T00:16:15Z) has `model` `claude-fable-5-2`, which
`ModelId` did not hold. `9a1bf550-0e28-4402-ada8-510e2c738859` ("Rilke scan"), in message 1
(`01a1b7e4-857d-7e2f-87a3-c7b29b21070d`, 2026-11-07T21:23:00Z), holds a tool_use named `Glob` -
`tool_origin` "first_party", `input` `{"pattern": "*"}`, message "Looked for files" - a tool
no block of the union names, and its tool_result, text items alone ("No files found").
Validating that capture fault by fault on reading-room, 2026-11-13, surfaced one more shape
behind them, in the same message: the `memory_read` result's `structured_content` is a list
of two documents that carries `memory_op_kind` "read" itself, beside `documents`, and whose
documents each carry `display_path_segments`, `memory_op_kind` and `memory_id`, as a single
document does since 2026-09 and 2026-10; the lists of 2026-08 carried none of them.

The bulk export of 2026-11-13 holds the same conversation with the same three shapes
(conversations v25, and the join rows added with this mint).

Validated over the 128 API captures staged on reading-room on 2026-11-13: v17 refuses the two;
v18 refuses none. v18 widens one enum, two unions and one object and narrows nothing, so every
datum v17 admits, v18 admits.

### Replaces

v17

#### Restricted

None.

#### Relaxed

- `ModelId`: the enum admits `claude-fable-5-2`.
- `ApiToolUseBlock`: admits `GlobToolUseBlock` - `name` "Glob", `input` a `ToolInputGlob` of `pattern`.
- `ApiToolResultBlock`: admits `GlobToolResultBlock` - `name` "Glob".
- `MemoryDocumentList`: admits `memory_op_kind`, a string, beside `documents`.

#### Refactored

- `ApiConversation.model`: the property says what it holds, where it carried no description - the model the conversation was last continued with, a `ModelId`; a change of model rewrites it, so it names no earlier turn's author. Observed 2026-11-17 in reading-room: "Questions for you" (d11565d6), switched from claude-fable-5-2 to claude-opus-5-5, was captured naming claude-opus-5-5 for all 405 messages (issues/1116). No validation effect.
- `MemoryDocument.display_path_segments`: the description says it stands inside the document list of 2026-11-07, where it said a list never carried it. No validation effect.

## v17

A model id is one closed set the corpus shares. A conversation's `model` was a bare string,
while the session family closed the same ids as `ModelId`; the captures carried five ids the
session's enum lacked, and on 2026-11-07 a session met one of them, `claude-opus-5-5`, and was
refused. `model` is now typed by `ModelId`, the set of every id either family knows, one
definition shared with session v28 and asserted identical in rsc/model/model_join.csv, so an id
neither knows refuses in both. The set says which ids are known, not where any was met.

Validated over the 127 API captures stored on reading-room on 2026-11-08: v17 refuses none of
them. v17 narrows `model` from any string to the set, so a capture naming an id outside it,
which v16 admitted, v17 refuses until a version of both families admits the id.

### Replaces

v16

#### Restricted

- `ApiConversation.model`: typed by `ModelId`, the enum `claude-fable-5`, `claude-fable-5-1`, `claude-haiku-4-5-20251001`, `claude-opus-4-6`, `claude-opus-4-7`, `claude-opus-4-8`, `claude-opus-5`, `claude-opus-5-5`, `claude-sonnet-4-6`, `claude-sonnet-5`, `claude-sonnet-5-5`, where it was any string.

#### Relaxed

None.

#### Refactored

- The family description (v17, in place) names the bulk export's family where it stands since 2026-11-10, `rsc/schema/export/claude/conversations/` (issues/1047). No validation effect.
- A description that names the table of shared types (in place) names it where it now stands, `rsc/metamodel/join.csv`, since 2026-11-10 (issues/1047). No validation effect.
None.

## v16

The harness turns a connected MCP server's tools on, and reads files, and a Read of an image
returns one. Reading-room's browser capture of 2026-11-06 staged 127 conversations, one of
which the rehearsal of 2026-11-06T200505Z refuses at v15: `95fc8e17-2d16-4f3b-bdc0-948e121e676a`
("Safari history access", created 2026-11-03) at message 5 (`c15376d4-02f0-4805-94c6-b1565caa54b8`,
2026-11-03T18:04:51Z), a tool_use named `enable__mcp__remote-devices__computer` - neither an
`<integration>:<tool>` nor an `mcp__<server>__<tool>` name - with its tool_result. Validating
the conversation fault by fault on reading-room, 2026-11-06, surfaced two more shapes behind
it, each first observed 2026-11-03 in this one conversation: a tool named `Read`, five
tool_use blocks whose input is `file_path` and, in one, `limit`, with five named results; and
in four of those results an item of type `image` - `file_uuid`, `preview_url` and
`thumbnail_url`, the paths under `/api/<organisation>/files/<file_uuid>/` - which the
result-item union closed. The bulk export of 2026-11-06 holds the same conversation at index
127 with the same tool names and the image items carrying `file_uuid` alone (the join rows
added with this mint say so, as judgments of two renders at one date). No other conversation
of the 127 captures carries any of the three.

Validated over the staged capture on reading-room, 2026-11-06: v15 refuses it at message 5
and stops; v16 refuses none of its 74 messages. v16 adds one tool-name shape, one tool with
its input and named result, and one result item, and narrows nothing, so every datum v15
admits, v16 admits.

### Replaces

v15

#### Restricted

None.

#### Relaxed

- `McpToolUseBlock`, `McpToolResultBlock`: `name` admits `McpEnablingToolName`, `^enable__mcp__.+$`.
- `ApiToolUseBlock`: admits `ReadToolUseBlock` - `name` "Read", `input` a `ToolInputRead` of `file_path` and an optional `limit`.
- `ApiToolResultBlock`: admits `ReadToolResultBlock`.
- `ApiToolResultBlockBase`: a result item admits `ApiToolResultImage` - `type` "image", `file_uuid`, `preview_url`, `thumbnail_url`.

#### Refactored

None.

## v15

A past-conversation link carries the linked conversation's state. Reading-room's API capture
sweep of 2026-10-30 at 08:49 staged 125 conversations, one of which the rehearsal of
2026-10-30T085756Z refuses at v14: `d11565d6-640e-465a-9aca-b77a96404d49` at message 154
(`01a140b3-d2b0-72b1-b1dc-ba49ac7f1e3f`), a `conversation_search` result of
2026-10-15T17:55:13Z whose `rich_content` items carry `linked_chat` - `updated_at`, an ISO
instant, and `summary_line`, a sentence - beside `title` and `url`, which
`ApiRichContentItem` closed. Three items of that one result carry it; no other item of the
125 captures does - 173 past-conversation links from 2026-04-11 carry `title` and `url`
alone - and the bulk export of 2026-10-30 holds the same message's items without it (the
join row added with this mint says so, as a judgment of two renders at one date).

Validated over the staged capture on reading-room, 2026-10-30: v14 refuses it at message
154 and stops; v15 refuses none of its 263 messages. v15 adds one optional object and
narrows nothing, so every datum v14 admits, v15 admits.

### Replaces

v14

#### Restricted

None.

#### Relaxed

- `ApiRichContentItem`: each item admits `linked_chat`, an object of `updated_at` and `summary_line`.

#### Refactored

None.

## v14

claude.ai names its tools as Claude Code names them, and the capture grew in five other
places. Reading-room's browser capture of 2026-10-21 staged 125 conversations, two of which
the rehearsal of 2026-10-21T201504Z refuses at v13: `50eea711-…` (created 2026-10-14) at
its top, a key no version knew, `has_assistant_outputs`, true; `d11565d6-…` at message 138,
a tool_use named `WebFetch`, neither a `ToolName` nor an `<integration>:<tool>` name.
Validating the two fault by fault on reading-room, 2026-10-21, surfaced the rest, each
observed from 2026-10-09. Five tools v13 knew are named PascalCase - `Bash` for `bash_tool`, `WebFetch` for `web_fetch`, `WebSearch` for `web_search`, `ToolSearch` for `tool_search`, `SearchMcpRegistry` for `search_mcp_registry` - their
inputs the same keys with one or two optional keys more; seven tools no version knew -
`TaskCreate`, `TaskUpdate`, `Write`, `Edit`, `Skill`, `Artifact` and `SuggestConnectors` - each with its input and, in the capture, a named result; the MCP tools are named
`mcp__<server>__<tool>` (`mcp__Wolfram__WolframLanguageEvaluator`, five
`mcp__Claude_Docs__*`, `mcp__memory__memory_read`, `mcp__memory__memory_append`,
`mcp__claude_ai__conversation_search`), where every capture before used
`<integration>:<tool>`; a `memory_append` result, named in the old form, answers a
`mcp__memory__memory_append` use; one assistant message's uuid is version 5; a `WebFetch`
answer's citation carries `generic_metadata`; and the memory documents of `memory_read`
and `memory_append` carry `memory_id`, `forgiven`, `memory_op_kind` "write", `updated_at`
null and `parsed.blocks` null. The 123 other staged captures, and the 123 held under
data/input, use the old names and carry none of it.

The export of 2026-10-21 shows the same change from its side, so conversations v22 is
minted in the same cycle, the coupled change: the widened blocks and the new tools'
definitions are one shape under one name in both families (rsc/model/model_join.csv), as
is the markdown projection's uuid union, markdownConversation v4. Where the two families
differ is the results - named here, unnamed in the export - and the citation's metadata,
which the export does not carry.

Validated on reading-room, 2026-10-21: v13 refuses `50eea711-…` at its top and `d11565d6-…`
at message 138 and stops; v14 refuses neither, nor any of the 123 other staged captures nor
the 123 held. v14 adds alternatives, keys and values and narrows nothing, so every datum v13
admits, v14 admits.

### Replaces

v13

#### Relaxed

- `ApiConversation`: optional `has_assistant_outputs`, a boolean, observed true once.
- The renamed tools: `BashToolUseBlock`, `WebFetchToolUseBlock`, `WebSearchToolUseBlock`,
  `ToolSearchToolUseBlock` and `SearchMcpRegistryToolUseBlock`, and their result blocks,
  name the new name beside the old; `ToolInputBash` gains optional `timeout` and
  `run_in_background`, `ToolInputWebFetch` optional `prompt`, `ToolInputWebSearch` optional
  `mode`, `ToolInputToolSearch` optional `max_results`.
- The new tools: for each of `TaskCreate`, `TaskUpdate`, `Write`, `Edit`, `Skill`, `Artifact` and `SuggestConnectors`, a `<Tool>ToolUseBlock` with `ToolInput<Tool>`, a closed
  object of the keys observed, and a `<Tool>ToolResultBlock`; `ApiToolUseBlock` and
  `ApiToolResultBlock` gain the alternatives.
- `McpPrefixedToolName`, `mcp__<server>__<tool>`: `McpToolUseBlock` and `McpToolResultBlock`
  name a `NamespacedToolName` or a `McpPrefixedToolName`.
- `MemoryAppendToolResultBlock`, the `memory_append` result.
- `UuidV5`, and `UuidV4orV5orV7` in place of `UuidV4orV7` wherever a message, attachment or
  file uuid was typed - a rename, every reference moved with it.
- `GenericMetadata`, and `ApiCitation.metadata` a `WebpageMetadata` or a `GenericMetadata`,
  `WebpageMetadata.type` its discriminator.
- `MemoryDocument`: optional `memory_id` and `forgiven`; `memory_op_kind` "write", an open
  set; `updated_at` null or a Timestamp. `MemoryDocumentParsed`: optional `blocks`, null.

#### Refactored

- The new definitions stand where the BFS repair places them; no earlier definition moved.
  No validation effect.

## v13

claude.ai's API returns a third flag on every conversation that no version knew.
Reading-room's browser capture of 2026-10-07 staged all 123 conversations of the
account under tmp/stage/input, and the rehearsal of 2026-10-08T194222Z refused every
one at v12: each carries `is_multiplayer` at the top of the conversation object, false
in all 123, where the 121 captures held under data/input, of 2026-09-27 and before,
carry no such key. It is admitted as an optional boolean beside `is_archived` and
`workspace_upgraded`, so that every capture held before 2026-10-07 validates at v13
unchanged; all 121 held and all 123 staged captures do, validated by hand over the
room's data on reading-room, 2026-10-08 (issues/826). Nothing reached shared storage: the
stage held the refused captures.

### Replaces

v12

#### Relaxed

- `ApiConversation`: optional `is_multiplayer`, a boolean, observed false on every
  conversation of 2026-10-07.

#### Refactored

None.

## v12

claude.ai's API returns two flags on every conversation that no version knew.
Reading-room's browser capture of 2026-09-27 fetched all 121 conversations of the
account, staged under tmp/stage/input on pull/689's branch, and `corpus-yoga pipeline
rehearse` refused every one at v11: each carries `is_archived` and `workspace_upgraded`
at the top of the conversation object, false in all 121, where the held captures of
2026-09-17 carry neither. Both are admitted as optional booleans, so that every capture
held before 2026-09-27 validates at v12 unchanged; all 121 held and all 121 staged
captures do, on reading-room, 2026-09-27 (issues/698). Nothing reached shared storage this
time: the stage held the refused captures, where pull/678's sixteen of 2026-09-17 had
landed in data/input.

### Replaces

v11

#### Relaxed

- `ApiConversation`: optional `is_archived` and `workspace_upgraded`, each a boolean,
  observed false on every conversation of 2026-09-27.

#### Refactored

None.

## v11

The Memory integration reads, and the API catches up with the export's envelope.
Reading-room's browser capture of 2026-09-17 brought the store to 121 captures, 16
of which v10 refuses, every refused form claude.ai's. 119 thinking blocks of 12
captures carry `alternative_display_type` and `flags`, null in every one, where 252
blocks carry neither. Four captures of 2026-08-26 to 2026-09-15 use a tool no version
knew, `memory_read`: its input is empty or the one memory's `path`; its result's
text item has no `uuid` in the two later captures; its `structured_content`, null
until now, is the memory it read - one document, or `{documents}` of two or three -
and its rich-content display carries `url: null`; both blocks wear a new icon,
`bookText`. Seven tool_use blocks of five captures, across four tools, carry
`approval_key_legacy` null, and two carry `hidden_in_chat` and `tool_identifier`,
null, as two tool_result blocks carry `hidden_in_chat`. All 121 captures validate
at v11.

The export of 2026-09-17, deposited on home-room on 2026-09-21, shows the same tool
and icon, so conversations v20 is minted in the same cycle, the coupled change:
`IconName` stays one definition with the export's, and the memory definitions are
shared under one name (rsc/model/model_join.csv). Where the two sources differ is
`memory_read`'s input, empty here on the 2026-08 calls that the export shows as a
list of paths.

### Replaces

v10

#### Relaxed

- `ApiThinkingBlock`: optional `alternative_display_type` and `flags`, each null.
- `memory_read`: a new tool - `MemoryReadToolUseBlock` with `ToolInputMemoryRead`
  (a closed object of an optional `path`) and `MemoryReadToolResultBlock`. `ToolName`
  is left as it is: no datum needs the name there, it already omits `tool_search` and
  `search_mcp_registry`, and it is one definition with the export's.
- `ApiToolResultBlockBase.structured_content`: null, a `MemoryDocument` or a
  `MemoryDocumentList`, where v10 admitted null alone. `MemoryDocument` is a closed
  object of `path`, `path_segments`, `version`, `updated_at`, `parsed`
  (`MemoryDocumentParsed`) and `target` (`MemoryDocumentTarget`), with
  `display_path_segments` and `memory_op_kind` (`"read"`) optional; the parsed
  memory's `metadata`, `wikilinks` and `wikilink_refs` are admitted empty, as
  observed, their element forms unadmitted.
- `ToolResultContentItem`: `uuid` no longer required.
- `ApiRichContentItem`: an item's `url` is null or a string.
- `IconName`: `bookText`.
- `ApiToolUseBlockBase`: `approval_key_legacy` null or a string; optional
  `hidden_in_chat` and `tool_identifier`, each null. `ApiToolResultBlockBase`:
  optional `hidden_in_chat`, null.

#### Refactored

- The new definitions stand where the BFS repair places them; no earlier definition moved. No validation effect.

## v10

Now validates capture 6178046a (2026-08-13, 'The danger of active
negation'), the corpus's first memory write, which failed v1-v9 wholesale
on its one memory message, in three ways: the `memory_user_edits` tool_use
carries `command: "add"` where the enum held only "view"; its result's
display summary is a rich_content item with a subtitles string array and no
url (the past-conversation-link producer carries title and url); and both
blocks carry `tool_origin: "first_party"`, a new envelope field absent from
every other tool block in the live corpus, so it is optional. The
2026-08-17 bulk export renders the same conversation with the same three
deltas - conversations v18, the coupled change, minted in the same cycle;
see model_join.csv.

### Replaces

v9

#### Relaxed

- `ToolInputMemoryUserEdits.command` - the enum gains "add" beside "view": the first observed memory write (the memory text rides in a `control` string, which the open input object already admitted). remove and replace join the enum when a datum exhibits them.
- `ApiToolUseBlockBase.tool_origin` / `ApiToolResultBlockBase.tool_origin` - new OPTIONAL field, enum holding "first_party" only: present on the memory add call and its result, absent from every other observed tool block, so optionality models the corpus and a new value fails loudly.
- `ApiRichContentItem` - items require title only (url is absent on the memory_user_edits producer) and `subtitles` widens from null to null or a string array; past-conversation links keep their observed shape.

#### Refactored

- The family description (v10, in place) names the bulk-export family at its address since
  2026-09-16 (issues/632), `rsc/schema/pipeline/chat-export/claude/conversations/`, the layout
  by writer then provider that also moved this family to
  `rsc/schema/pipeline/chat-capture/claude/`. No validation effect.
- Schema typing rationalised, 2026-09-08 (reading-room), judged against the
  documenter (`rsc/rpus/documenter.json`) beside the draft-04 meta-schema:
  `ApiHumanMessage` and `ApiAssistantMessage` state `type: object` like every
  other discriminated branch in the house (the wrapper's base already imposed
  it); `NullableString` and `NullableBoolean` spell their union as
  `type: ["null", …]` instead of a `oneOf` of two inline types; `IntegrationName`
  refers to `NullableString` inside a `oneOf` of one instead of restating it. No
  validation effect.

## v9

The 2026-07 claude.ai API adds `thinking_hidden` to live thinking blocks,
beside the existing `hidden`: capture 233aa03f (2026-07-11, 'Persistent self
through alternating agents') is the first datum to carry it and failed v1–v8
wholesale (ApiThinkingBlock is closed). The API stamps the field on EVERY
thinking block it serves (all 4 blocks of the carrying capture), so v9
requires it — a post-introduction block without it is drift and fails
loudly, the ModelId precedent (session v9). The same field surfaced on the
bulk-export side within the same observed window (absent from the
2026-07-08 export, stamped across the whole 2026-07-11 one) —
conversations v16, the coupled change; see model_join.csv.

### Replaces

v8

#### Relaxed

- `ApiThinkingBlock.thinking_hidden` — one NEW REQUIRED field. Observed false only.

Refuses thereby: captures taken before the field appeared (pre-2026-07-11) - re-fetching updates them in place, so the live corpus is uniformly at latest.

## v8

Now validates all 98 captures from the 2026-07-03 re-capture, including the three that failed every prior version. Both changes had been foretold: the first is the API half of a coupling already applied at conversations v13; the second resolves a "no apiConversation counterpart yet" note in `model_join.csv`.

### Replaces

v7

#### Relaxed

- `ApiToolResultBlockBase.start_timestamp` / `stop_timestamp` — `null` → `Timestamp | null`. Real timestamps first observed on `web_search` tool results, in the same conversations that forced the identical relaxation at conversations v13 (the two schemas describe the same underlying blocks). Three captures were affected.
- `ApiToolUseBlockBase.approval_key_legacy` — field added, optional `string` (not nullable: the API has never emitted an explicit null — when unused the field is absent, which optionality already covers). First API observation: a single MCP tool call (of 1,843 surveyed tool_use blocks), carrying a real key string. The bulk-export side is the mirror-opposite: conversations v10+ requires the field and has only ever observed null. A future export will likely force one of two coupled changes there: a real value appears (`null` → `string | null`), or — at least as likely — the always-null emission is dropped in favour of this API shape, tripping the `required` constraint instead (required → optional `string`). Either way, minted only when an export exhibits it.

#### Refactored

- `ApiToolResultSearchItem` description (in place, no validation effect) — its parenthetical claimed `text`/`is_citable`/`prompt_context_metadata` were "always present in bulk-export ToolResultSearchItem"; true only while `web_search` was the shape's sole producer. The 2026-07-05 export carried a metadata-only `web_fetch` knowledge item, conversations v14 relaxed to match this side, and the description now names both producers instead of a stale asymmetry.

---

## v7

Now validates `e545ed1f-21c3-4e76-b355-bd711aa7f388` and any capture with a new integration name.

### Replaces

v6

#### Relaxed

- `IntegrationName` — closed enum → open `string | null`. A fresh capture used the file-creation tool, whose `integration_name` `"File Creation"` was not in the enum. The description already warned "likely an open set — do not treat as exhaustive"; this is the second unlisted value (after the v4/v8 additions), so it was opened to a free string rather than extended again — the same open-set call made for `RichLink.source` at conversations v12. `conversations`' `IntegrationName` is the identical closed enum and will want the same opening when a bulk export carries a new value (coupled).

---

## v6

### Replaces

v5

#### Relaxed

- `ApiThinkingBlock` — added required `hidden: boolean`. claude.ai began emitting this on every thinking block; a fresh browser re-capture found it present on all 135 observed thinking blocks (100%), so it is required, as with `approval_key_legacy` at conversations v10. Captures taken before the field appeared lack it and fail v6 — but re-fetching updates them in place, so the live corpus is uniformly v6. The 14 captures containing thinking blocks consequently drop from v4/v5 to v6 in the (machine-local) matrix.

The `conversations` (bulk-export) `ThinkingBlock` does not yet carry `hidden`; the committed bulk snapshot predates the field. When a fresh bulk export is taken it will need the same addition (coupled with this one).

---

## v5

Now validates `dbd06edd-6293-42a5-aa31-4ef1446ccda1` and any capture with an empty-content message.

### Replaces

v4

#### Relaxed

- `ApiMessageBase.content` — removed `minItems: 1`; empty content arrays observed in messages with no content blocks. `conversations` made the identical relaxation at v9 (`Message.content`); the two schemas describe the same conversation data from different angles, so this restriction had been one-sided.

---

## v4

Validates the current corpus, in which the claude.ai API now emits two root fields it didn't before. v3 and earlier remain the schema for the pre-drift corpus; v4 is the schema for modern captures, which always include these fields.

### Replaces

v3

#### Relaxed

v4 admits the two root fields the live API now includes on every response - v3, closed, refused every capture carrying them. Refuses thereby: a v3-era capture lacking them - re-fetching updates it in place, so every modern capture has them.

- `ApiConversation` — now requires `is_wiggle_enabled: boolean` and `effective_thinking_mode: string`; two root fields the claude.ai API began emitting after v3

#### Refactored

Recorded the observed value sets for the two new fields, surveyed across all 84 captures:

- `is_wiggle_enabled` — always `true` (no `false` observed); description noted
- `effective_thinking_mode` — `"off"` (70), `"auto"` (12), `"extended"` (2); kept as open `string` rather than a closed enum, since claude.ai has a history of adding values (cf. `IntegrationName`)

---

## v3

Now validates `1ded5137`.

### Replaces

v2

#### Relaxed

- `ApiTextBlock` — added optional `citations_grouping_mode: string` field; observed value `"combine"`, new claude.ai feature
- `ApiToolResultBlockBase.meta` — widened from `null` to `null | {output_format_category: string}`; observed values `"md"`, `"none"`, `"other"`

---

## v2

Now validates `9d7817e9`, `b1398a0e`, `c233a466`.

### Replaces

v1

#### Relaxed

- `IntegrationName` — opened from closed enum to `string | null`; MCP connector names (e.g. `"GitHub remote MCP server"`) now pass
- `ApiToolUseBlockBase.approval_key` — widened from `null` to `string | null`; observed non-null in MCP tool calls requiring user approval
- `ApiToolUseBlockBase.approval_options` — widened from `null` to `array<string> | null`; observed non-null in MCP tool calls
- `ApiToolUseBlockBase.mcp_server_url` — widened from `null` to `string | null`; observed non-null for connected MCP servers
- `ApiToolResultBlockBase.mcp_server_url` — widened from `null` to `string | null`
- `ApiToolUseBlock.oneOf` and `ApiToolResultBlock.oneOf` — extended with `SearchMcpRegistryToolUseBlock` and `SearchMcpRegistryToolResultBlock`; instances using `search_mcp_registry` now pass
- `ApiTextBlock` — added optional `flags: null` field; observed in `compaction_summary` items
- `ApiMessageBase` — added optional `compaction_summary` field (`array<ApiTextBlock>`); injected by Anthropic when a long conversation is compacted to free context window space

## v1

Initial schema.
