"""
markdown_projection.py — Shared primitives for projecting a Conversation to the lean
markdownConversation shape and rendering it to markdown. Common code at the root of src/main/
(like schema_*.py, validate*.py); src/main is one of the import roots pyrightconfig.json
declares and src/run_python_script.sh sets, so the per-pipeline CLIs import it by name:

    from markdown_projection import project, render, ...

Consumers: project_markdown.py (renders markdown), compare_sources.py
(project+render to compare), export/atomise_bulk.py (slug/assign_name
to name the per-conversation pieces).

The per-message projection, in jq:
  {role: .sender,
   content: ([.content[] | select(.type == "text") | (.text | gsub("^\\s+|\\s+$"; ""))]
             | map(select(. != "")) | join("\n\n"))}
"""
import json
import re
from dataclasses import dataclass
from pathlib import Path
import tier  # the repository root, which corpus-yoga hands every run (issues/1173)

REPO = tier.REPO
MD_SCHEMA = REPO / 'rsc' / 'schema' / 'browser' / 'markdownConversation' / 'v5.json'


def turn_text(msg):
    """Rendered text of one turn: text-type blocks, each trimmed (the API prepends a
    leading space to most assistant blocks; the old scrape trimmed it too), joined."""
    blocks = (b['text'].strip() for b in msg['content'] if b.get('type') == 'text')
    return '\n\n'.join(b for b in blocks if b)


# A root message's parent_message_uuid is the zero-uuid sentinel (see the zero v4 UUID
# convention in the conversations schema); None covers formats omitting the field.
NO_PARENT = {None, '00000000-0000-4000-8000-000000000000'}

# Turn-heading anchors are inline HTML, which markdownlint flags (MD033); this file-scoped
# pragma, rendered into every generated .md, tells any lint-aware editor they are intended.
MD033_PRAGMA = '<!-- markdownlint-disable MD033 -->'


def tree_problems(messages):
    """Reasons this conversation's tree cannot be walked faithfully; [] if healthy.
    The projection renders the active path, which only exists if there is exactly one
    root and every other parent link resolves. The pre-tree export format (early 2026)
    lacks parent_message_uuid entirely — every message looks like a root — and until
    this check it silently projected to one-turn garbage that still validated."""
    if len(messages) <= 1:
        return []
    by_uuid = {m['uuid'] for m in messages}
    roots = sum(1 for m in messages if m.get('parent_message_uuid') in NO_PARENT)
    dangling = sum(1 for m in messages
                   if m.get('parent_message_uuid') not in NO_PARENT
                   and m.get('parent_message_uuid') not in by_uuid)
    problems = []
    if roots != 1:
        problems.append(f'{roots} root message(s), expected exactly 1')
    if dangling:
        problems.append(f'{dangling} dangling parent link(s)')
    return problems


def _path_to_root(messages, leaf_uuid):
    """Linear path from a leaf back to root via parent_message_uuid (excludes other branches)."""
    by_uuid = {m['uuid']: m for m in messages}
    chain, cur, seen = [], leaf_uuid, set()
    while cur in by_uuid and cur not in seen:
        seen.add(cur)
        chain.append(by_uuid[cur])
        cur = by_uuid[cur].get('parent_message_uuid')
    return list(reversed(chain))


def _lean(name, uuid, messages, summary=''):
    """Lean markdownConversation dict (metadata stripped) from a message list. Each turn
    keeps its message uuid — the turn's durable identity (identical across the browser-capture
    and bulk-export shapes), rendered as the heading anchor. The source's own summary is
    carried VERBATIM (both shapes always emit the key — the empty string where the backend
    has not summarised, observed only on the empty stub); since v5 the family requires
    neither, since a gemini scrape has neither (project_scrape)."""
    return {
        'title': name,
        'url': f"https://claude.ai/chat/{uuid}",
        'summary': summary,
        'messages': [{'role': m['sender'], 'content': turn_text(m), 'uuid': m['uuid']}
                     for m in messages],
    }


def project(conv):
    """Project one Conversation (browser apiConversation or bulk-export element) to the lean dict.
    Both shapes share name/uuid/chat_messages and differ only in the active leaf: a browser capture
    states it (current_leaf_message_uuid); the bulk export omits it, so the leaf is inferred as the
    latest-created message (editing and regenerating append recent-timestamped ones). compare_sources.py
    checks that inference reproduces the API's explicit active path."""
    msgs = conv['chat_messages']
    leaf = conv.get('current_leaf_message_uuid')
    if leaf is None:
        leaf = max(msgs, key=lambda m: m['created_at'])['uuid'] if msgs else None
    return _lean(conv['name'], conv['uuid'], _path_to_root(msgs, leaf),
                 summary=conv.get('summary') or '')


def project_scrape(md):
    """Project one gemini DOM scrape - the markdown dom.js writes in render()'s grammar - to
    the lean dict (issues/965): the title from the heading line, the URL from the <url> line,
    the turns from turn_seq, each a role and its text and nothing more, since a scrape
    carries no message uuid and no summary. The dual of the scrape's own grammar, as
    project() is of the API's."""
    body = strip_frontmatter(md)
    title = next((line[2:].strip() for line in body.splitlines() if line.startswith('# ')), '')
    url = next((line.strip()[1:-1] for line in body.splitlines() if line.startswith('<http') and line.rstrip().endswith('>')), '')
    role = {'H': 'human', 'A': 'assistant'}
    return {'title': title, 'url': url, 'messages': [{'role': role[r], 'content': text} for r, text in turn_seq(body)]}


CLAUDE_LINK = 'This conversation on claude.ai'


def render(conv, frontmatter=None, summaries_link=None):
    """lean markdownConversation dict -> markdown string. Each turn heading carries an HTML
    anchor named by the message uuid, so <file>.md#<uuid> addresses the turn durably
    (ordinals renumber; uuids don't). Anchors ride the heading line, where turn_seq's
    `## <Role> [^\\n]*` split ignores them — comparisons are anchor-blind by construction.

    `frontmatter` (ordered {key: value}, optional) renders as a leading YAML block —
    write-time PROVENANCE dressing, metadata about the file's derivation, not part of
    the conversation (outside the v3 schema; see strip_frontmatter, this file's other
    half of that contract). Right after the title, a bulleted SOURCE LIST carries the
    file's outbound links as proper named hyperlinks (clickable in any markdown
    renderer, not just the serve viewer): the conversation's claude.ai URL always, and
    — when `summaries_link` is given (the data/output/ render) — the conversation's summary
    readings index (summaries.py's deposits). The summary itself is DATA
    carried but never body-rendered; the preamble holds no bare URLs and no headings,
    so the file's only ## headings are the turns."""
    return compose(render_body(conv), frontmatter, summaries_link)


def render_body(conv):
    """The conversation alone - its title, its link on claude.ai and every turn - with no
    frontmatter and no summaries link: what reading the one conversation gives, the run's
    rendering of a unit (issues/1195), which compose dresses into render's file."""
    label = {'human': 'Human', 'assistant': 'Claude'}
    count = {'human': 0, 'assistant': 0}
    # the pragma placates markdownlint (MD033 no-inline-html) about the heading anchors;
    # it sits in the preamble, before the first turn heading, so turn_seq never sees it
    out = [f"# {conv['title']}", '', MD033_PRAGMA, '', f"- [{CLAUDE_LINK}]({conv['url']})", '']
    for m in conv['messages']:
        count[m['role']] += 1
        out += [f"## {label[m['role']]} ({count[m['role']]}) <a id=\"{m['uuid']}\"></a>",
                '', m['content'], '', '---', '']
    return '\n'.join(out).rstrip() + '\n'


def compose(body, frontmatter=None, summaries_link=None):
    """A rendered conversation dressed as render writes it: the frontmatter before it, and the
    summaries link beneath its claude.ai link - what reading the whole corpus adds, the
    collate's (issues/1195)."""
    lines = body.rstrip('\n').split('\n')
    if summaries_link:
        at = next(i for i, line in enumerate(lines) if line.startswith(f'- [{CLAUDE_LINK}]('))
        lines.insert(at + 1, f"- [Its distinct summary readings]({summaries_link})")
    if frontmatter:
        lines = ['---', *[f"{k}: {v}" for k, v in frontmatter.items()], '---', ''] + lines
    return '\n'.join(lines).rstrip() + '\n'


def corpus_index(md_dir):
    """[(ordinal, stem, title, id)] for a projected conversation corpus — the format
    authority reading back what it wrote. `md_dir` is either ONE conversations dir
    (data/output/markdown/claude/chat/conversations) or the corpus root (data/output/markdown), whose
    <source>/conversations dirs are combined: claude first (canonical), other
    sources appended alphabetically, ordinals a fresh 1..N enumeration (prompt-local
    presentation — for claude alone it coincides with the filename ordinals, which
    are contiguous by construction). Per file: the '<NN>-<slug>' stem gates entry
    (both sources now carry ordered naming), the title from the h1, and the IDENTITY
    from conv_id — the frontmatter uuid (claude) or the <url> line's app id (gemini:
    no uuids exist; the 16-hex app id is the identity). The content-dashboard capture
    sources its chat list and its ordinal↔id rekey map from here: the model reads the
    same corpus the dashboard describes, whole batches nowhere involved."""
    root = Path(md_dir)
    # corpus-root detection FIRST: data/output/markdown legitimately holds *.md of its own
    # (index.md, the book index), so the presence of <provider>/<channel>/conversations
    # dirs is what marks a root; a bare dir of conversation files is the single-source
    # case, the one case whose stem is the bare '<NN>-<slug>' - under a root the stem is
    # always '<provider>/<channel>/<NN>-<slug>', one channel or many (issues/692). Order: claude first (canonical), then alphabetical; channels alphabetical
    # within a provider (chat before code) — the same corpus sequence the fused
    # layout produced (claude, claude×code, gemini), so ordinals are stable across
    # the unfusing.
    subs = sorted((d for d in root.glob('*/*/conversations') if any(d.glob('*.md'))),
                  key=lambda d: (d.parent.parent.name != 'claude',
                                 d.parent.parent.name, d.parent.name))
    dirs = list(subs) if subs else [root]
    out, n = [], 0
    for d in dirs:
        for f in sorted(d.glob('*.md')):
            if not re.match(r'\d+-', f.stem):
                continue
            head = f.read_text()[:600]
            t = re.search(r'^# (.+)$', head, flags=re.M)
            cid = conv_id(head)
            if t and cid:
                n += 1
                stem = (f'{d.parent.parent.name}/{d.parent.name}/{f.stem}'
                        if d is not root else f.stem)
                out.append((n, stem, t.group(1), cid))
    return out


def strip_frontmatter(md):
    """The comparison half of the frontmatter contract: remove a leading YAML block
    (provenance dressing) so cross-source comparisons see only the conversation —
    title, URL, summary, turns. The dual of render(frontmatter=...): this file owns
    the format in both directions, so the delimiter never drifts from the writer."""
    if md.startswith('---\n'):
        end = md.find('\n---\n', 4)
        if end != -1:
            return md[end + len('\n---\n'):].lstrip('\n')
    return md


TURN_HEADING = re.compile(r'^## (Human|Claude|Gemini) \((\d+)\)(?: <a id="([^"]+)"(?: data-at="([^"]+)")?></a>)?[ \t]*$', re.M)
ROLES = ('human', 'assistant')   # the roles a turn count is kept by, as the frontmatter names them


@dataclass(frozen=True)
class Turn:
    """One turn as the projection wrote it: its role's heading word, its number among that
    role's turns, its anchor and instant where the heading carries them, and its body."""
    role: str
    n: int
    anchor: str | None
    at: str | None
    body: str


def turns(md):
    """The turns of a rendered markdown, in order (issues/1001). A heading is one the projection
    wrote when its number is the next for its role - human, or the assistant, Claude or
    Gemini - so a message that quotes a rendered conversation's headings adds no turn. The
    one reading of the format's turns: every count, split and anchor derives from it."""
    count = {'H': 0, 'A': 0}
    heads = []
    for m in TURN_HEADING.finditer(md):
        side = 'H' if m[1] == 'Human' else 'A'
        if int(m[2]) == count[side] + 1:
            count[side] += 1
            heads.append(m)
    return [Turn(m[1], int(m[2]), m[3], m[4], md[m.end():heads[k + 1].start() if k + 1 < len(heads) else len(md)])
            for k, m in enumerate(heads)]


def turn_seq(md):
    """Ordered [(role, normalized_body)] - role 'H' (Human) or 'A' (Claude/Gemini) - of a
    rendered markdown string, from turns(). The trailing --- turn divider is not part of the
    turn's content: an empty turn must normalize to ''."""
    seq = []
    for turn in turns(md):
        body = re.sub(r'\s+', ' ', turn.body).strip()
        body = re.sub(r'\s*---$', '', body)
        seq.append(('H' if turn.role == 'Human' else 'A', body))
    return seq


def frontmatter(md) -> dict[str, str]:
    """The leading YAML block's items, as written: {key: value}; empty where none stands."""
    if not md.startswith('---\n'):
        return {}
    end = md.find('\n---\n', 4)
    return dict(line.split(': ', 1) for line in md[4:end].splitlines() if ': ' in line) if end != -1 else {}


def turn_counts(md) -> dict[str, int]:
    """A rendered conversation's turns by role, from the one home the projection writes them
    in, its frontmatter (issues/1001); KeyError where the render predates it."""
    items = frontmatter(md)
    return {role: int(items[role]) for role in ROLES}


def counted(md) -> dict[str, int]:
    """The turns a rendered markdown holds by role, as its headings say them - what the
    projection counts as it writes, and what its frontmatter is held to."""
    roles = [turn.role for turn in turns(md)]
    return {'human': roles.count('Human'), 'assistant': len(roles) - roles.count('Human')}


def disagreement(md) -> str | None:
    """Why a render may not be written (issues/1001): its frontmatter's turn counts and its
    headings disagree, or it declares none; None where they agree."""
    try:
        said = turn_counts(md)
    except (KeyError, ValueError):
        return 'its frontmatter declares no turn counts by role'
    found = counted(md)
    return None if said == found else f'its frontmatter declares {said} and its headings hold {found}'


def turn_extent(md):
    """(human turns, total turns) — how much conversation a rendered markdown holds.

    The monotone measure of an append-only conversation (L4). Gemini has no API, so its
    DOM capture IS the record, and the page renders only its last few human turns before
    a walk reaches the top: a capture that ends up SHORTER than the one it would replace
    is a failed walk, not a shrunken conversation. Every writer on that path compares
    with this, so "shorter" means one thing in the capture, in the projection, and in
    the audit that reports on both."""
    seq = turn_seq(md)
    return sum(1 for r, _ in seq if r == 'H'), len(seq)


def conv_id(md):
    """The conversation id: the frontmatter uuid item render()'s provenance dressing
    carries (claude projections), else the <url> line's last path segment (gemini
    scrapes, and any render predating the frontmatter). Robust pairing key --
    different sides slugify different titles, so filenames can diverge."""
    m = re.search(r'^uuid: ([0-9a-f-]{36})$', md[:500], flags=re.M)
    if m:
        return m.group(1)
    m = re.search(r'<(https?://[^>]+)>', md)
    if not m:
        return None
    return m.group(1).split('?')[0].split('#')[0].rstrip('/').rsplit('/', 1)[-1]


def slug(title):
    return re.sub(r'[^a-z0-9]+', '_', title.lower()).strip('_')[:100] or 'conversation'


def assign_name(title, uuid, seen):
    """Unique filename stem from the title, disambiguated by uuid on collision."""
    name = slug(title)
    if name in seen:
        name = f"{name}-{uuid[:8]}"
    seen.add(name)
    return name


def is_empty(conv):
    """A content-free conversation stub (an abandoned chat): no message carries any
    content blocks, text, or attached files. A predicate FUNCTION, deliberately not a
    schema: emptiness is a cross-source semantic that would need re-stating per source
    format (the schema corpus is flat — versioned standalone files with no cross-file
    subtyping), whereas both source shapes share the chat_messages sub-shape read here.
    A zero-message conversation is vacuously empty."""
    return all(
        not m.get('content')
        and not (m.get('text') or '').strip()
        and not m.get('attachments')
        and not m.get('files')
        for m in conv.get('chat_messages', []))


def _empty(conv):
    """A conversation's emptiness, from its facts where the run recorded them, else read."""
    return conv['empty'] if 'empty' in conv else is_empty(conv)


# a unit's rendering under its cache address (issues/1195): a claude capture's one conversation;
# the conversations of a unit holding several - a gemini scrape's files, an export batch's
# pieces - each under its own name; and the facts the collate reads
RENDERED, RENDERINGS, FACTS = 'conversation.md', 'rendered', 'facts.json'


def facts(conv, valid):
    """What the collate names, places and dresses a conversation by, read from it alone: its
    order (created_at, uuid, emptiness), its name's slug, its turns by role, each message's
    time for the currency cross-check, and its problems - an unwalkable tree, a projection
    the markdownConversation family refuses."""
    lean = project(conv)
    problems = tree_problems(conv['chat_messages']) + ([] if valid.is_valid(lean) else ['fails markdownConversation'])
    return {'uuid': conv['uuid'], 'name': conv['name'], 'created_at': conv['created_at'],
            'updated_at': conv.get('updated_at'), 'empty': is_empty(conv),
            'human': sum(1 for m in lean['messages'] if m['role'] == 'human'),
            'assistant': sum(1 for m in lean['messages'] if m['role'] == 'assistant'),
            'messages': {m['uuid']: m['created_at'] for m in conv['chat_messages']},
            'problems': problems}


def write_if_changed(path, text) -> bool:
    """Write text at path unless it already holds it, so an unchanged rendering keeps its mtime."""
    path = Path(path)
    if path.is_file() and path.read_text() == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return True


def ordered(convs):
    """The single source of truth for how a conversation corpus is ordered and named — shared by
    the atomised json/ pieces, the rendered markdown/, the presentation timeline, and the inference
    chat list, so a conversation is "<ordinal>-<slug>" (and conversation N) everywhere.

    Sort ascending by created_at; assign a 1-based ordinal zero-padded to the corpus width (so
    lexicographic filename order == conversation order); name each "<ordinal>-<slug>". The ordinal
    is itself unique, so no uuid disambiguation is needed. Returns [(ordinal:int, name:str, conv)].

    Empty stubs (is_empty) are excluded from the numbering — a stub present in one corpus but not
    another (e.g. deleted live after an export) would dislocate the cross-corpus ordinal
    correlation — but nothing is skipped: they are returned last as (None, "empty-<uuid8>", conv),
    the name announcing what they are wherever they land."""
    convs = list(convs)
    live = sorted((c for c in convs if not _empty(c)),
                  key=lambda c: (c['created_at'], c['uuid']))  # uuid breaks created_at ties -> total, input-order-independent
    empties = sorted((c for c in convs if _empty(c)),
                     key=lambda c: (c['created_at'], c['uuid']))
    width = len(str(len(live)))
    return ([(i, f"{i:0{width}d}-{slug(c['name'])}", c) for i, c in enumerate(live, 1)]
            + [(None, f"empty-{c['uuid'][:8]}", c) for c in empties])


def load_convs(path) -> list:
    """The conversation objects for a batch, from EITHER the bulk conversations.json
    (a JSON array) or the atomised json/ dir (one object per file — the same elements,
    since atomisation just splits the array). ordered() consumes the result
    identically, so a consumer can read the normalized per-conversation CACHE
    (cache/pipeline/claude/chat/bulk-export/<batch>/json/) instead of reaching back into the raw INPUT
    (data/input/<batch>/conversations.json) — the source-agnostic per-conversation shape a
    non-claude source (gemini) can also produce."""
    p = Path(path)
    if p.is_dir():
        return [json.loads(f.read_text()) for f in sorted(p.glob('*.json'))]
    return json.loads(p.read_text())


def find_api_json(d):
    """The capture's apiConversation JSON (the one with chat_messages)."""
    for f in sorted(d.glob('*.json')):
        try:
            o = json.loads(f.read_text())
        except json.JSONDecodeError:
            continue
        if isinstance(o, dict) and 'chat_messages' in o:
            return o
    return None


def md_validator():
    """A Draft4 validator for the markdownConversation schema."""
    import jsonschema
    return jsonschema.Draft4Validator(json.loads(MD_SCHEMA.read_text()))


def reconcile_dir(out_dir, files: dict, identity=None) -> tuple:
    """Make out_dir hold EXACTLY {relative-name: text content}, touching only
    what changed. A file whose content already matches is left untouched — its
    mtime preserved — so re-running is silence on disk (L1) and a synced
    filesystem (iCloud) re-uploads only genuine changes; a differing or absent
    file is written; an existing file absent from `files` is removed (the orphan
    a rename would otherwise strand — the one thing the old wholesale rmtree got
    right), and with it any folder beneath out_dir that it leaves empty. Reconciling rather than wiping also keeps the previous output intact
    to diff against: you cannot check parity against a directory you deleted
    first.

    A renumber is a rename, not a prune (issues/419): with `identity` (a callable
    text -> id, e.g. conv_id), a departing file whose identity survives under
    an arriving name counts as RENAMED — routine, by design, ordinals being
    presentation — while a departing identity absent from the arrivals is a
    true prune, returned BY NAME so the caller can state its because; a bare
    count is indistinguishable from data loss at exactly the moment it matters.
    Returns (written, unchanged, renamed, pruned_names)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = unchanged = renamed = 0
    pruned = []
    for name, content in files.items():
        target = out_dir / name
        if target.exists() and target.read_text() == content:
            unchanged += 1
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        written += 1
    keep = set(files)
    arriving_ids = ({identity(content) for content in files.values()} - {None}
                    if identity else set())
    for f in out_dir.rglob('*'):
        if f.is_file() and f.name != '.DS_Store' and str(f.relative_to(out_dir)) not in keep:
            departing_id = identity(f.read_text()) if identity else None
            if departing_id is not None and departing_id in arriving_ids:
                renamed += 1
            else:
                pruned.append(str(f.relative_to(out_dir)))
            f.unlink()
    for d in sorted((d for d in out_dir.rglob('*') if d.is_dir()), key=lambda d: len(d.parts), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    return written, unchanged, renamed, pruned


def deposit(out_dir, files, label, *, identity=None, refuses=None, because='its source departed',
            note='', file=None):
    """Reconcile `files` into out_dir and narrate the ONE deposit shape (pull/426):
    '<label> to <dir><note> — W written, U unchanged[, R renamed by the new
    ordering], P pruned', each true prune named with the caller's because. The
    renamed segment appears only under an identity — an identity-less deposit
    cannot distinguish a rename, and must not imply it tried. `refuses`, where
    given, says why a file may not be written - `disagreement`, for the renders
    of conversations - and a file it refuses stands as it was, or is not
    written. The four corpus
    renders once carried four drifting copies of this coda; siblings share one
    shape, and the shape is the concept the renders share: derive, deposit,
    say what changed and why."""
    out_dir = Path(out_dir)
    for name, md in list(files.items()):
        why = refuses(md) if refuses is not None else None
        if why is not None:
            print(f'  REFUSED: {name}: {why} - the projection is left as it stands', file=file)
            held = out_dir / name
            if held.is_file():
                files[name] = held.read_text()
            else:
                del files[name]
    w, u, renamed, pruned = reconcile_dir(out_dir, files, identity=identity)
    shown = out_dir.relative_to(REPO) if out_dir.resolve().is_relative_to(REPO) else out_dir
    tally = f'{w} written, {u} unchanged, '
    if identity is not None:
        tally += f'{renamed} renamed by the new ordering, '
    tally += f'{len(pruned)} pruned'
    print(f'{label} to {shown}{note} — {tally}', file=file)
    for name in pruned:
        print(f'  pruned: {name} — {because}', file=file)
    return w, u, renamed, pruned
