"""
project_conversation.py — project one converted session (session.json) to its
conversation form, conversation.json, the sessionConversation datum
(rsc/schema/agent/sessionConversation).

The conversation is the session read as TALK: user and assistant records only —
no sidechain records (a subagent's transcript is its own session), no meta
records, no tool-result carrier records (a user record with toolUseResult is
the harness returning a tool's output, not the user speaking) — each reduced
to its visible text: text blocks joined; thinking, tool_use and tool_result
blocks are working, not talk, and remain in session.json. A record whose
projection is empty (a pure tool step) contributes no turn. Roles use the
corpus vocabulary, as the markdownConversation projection does, and a third: a user
record projects as 'human' where a person wrote it and as 'harness' where Claude Code
did - a background task's notice, the summary of a long session, and the note it puts
beside a person's prompt of what the editor holds (issues/1464).

The title is the LAST ai-title record's aiTitle (the same dressing authority
agent.py's census uses); '' where the session never received one. created /
last_activity are the min/max record timestamps — the whole session's span,
not the projected turns' (a session that ends in tool work still ends then).

A session copied from another room's (issues/1373) projects from where it leaves its source: the
records its copied-from.json counts are the source's talk, and render.py names it.

Usage:
    src/run_python_script.sh src/main/agent/claude/project_conversation.py \
        <session-dir>    # reads <session-dir>/session.json, writes conversation.json beside it
"""
import json
import re
import sys
from pathlib import Path

from write_if_changed import write_if_changed


def turn_text(message):
    """The record's visible text: a bare string content verbatim, else its text
    blocks joined by blank lines. Thinking/tool blocks contribute nothing."""
    content = message.get('content')
    if isinstance(content, str):
        return content.strip()
    parts = (block.get('text', '') for block in content or []
             if isinstance(block, dict) and block.get('type') == 'text')
    return '\n\n'.join(p for p in (s.strip() for s in parts) if p)


EDITOR_NOTE = re.compile(r'<(ide_[a-z_]+)>.*</\1>', re.S)


def editor_note(message) -> tuple[dict, str]:
    """A prompt without the blocks that say what the editor holds, and those blocks' text. Claude
    Code writes each as a block of its own, never within the person's."""
    content = message.get('content')
    if not isinstance(content, list):
        return message, ''
    notes = [block for block in content if isinstance(block, dict) and EDITOR_NOTE.fullmatch((block.get('text') or '').strip())]
    return {**message, 'content': [block for block in content if block not in notes]}, turn_text({'content': notes})


def author(record) -> tuple[str, bool]:
    """Who wrote a user record, 'human' or 'harness', and whether the record says so: its
    origin, or the mark of a summary. Claude Code records an origin from 2.1.210. A record
    without one is read by its permission mode, which every prompt submitted carries and
    Claude Code's own notes do not."""
    if record.get('isCompactSummary'):
        return 'harness', True
    kind = (record.get('origin') or {}).get('kind')
    if kind:
        return ('human' if kind == 'human' else 'harness'), True
    return ('human' if 'permissionMode' in record else 'harness'), False


def project_session(records, session_id, project, copied=0):
    """One session's records -> the sessionConversation dict, the first `copied` of them another
    session's: they give a title where no later record does, and nothing else."""
    title = next((r['aiTitle'] for r in reversed(records[:copied]) if r.get('type') == 'ai-title' and r.get('aiTitle')), '')
    messages = []
    unattributed = {'human': 0, 'harness': 0}
    own = records[copied:]
    times = sorted(r['timestamp'] for r in own if r.get('timestamp')) or sorted(r['timestamp'] for r in records if r.get('timestamp'))[-1:]
    for r in own:
        kind = r.get('type')
        if kind == 'ai-title':
            title = r.get('aiTitle', '') or title
            continue
        if kind not in ('user', 'assistant'):
            continue
        if r.get('isSidechain') or r.get('isMeta'):
            continue
        if kind == 'user' and ('toolUseResult' in r or 'sourceToolAssistantUUID' in r):
            continue
        role, said = author(r) if kind == 'user' else ('assistant', True)
        message = r.get('message') or {}
        if role == 'human':
            message, note = editor_note(message)
            if note:   # with no uuid: the record's is the prompt's
                messages.append({'role': 'harness', 'timestamp': r['timestamp'], 'content': note})
        text = turn_text(message)
        if not text:
            continue
        if not said:
            unattributed[role] += 1
        messages.append({'uuid': r['uuid'],
                         'role': role,
                         'timestamp': r['timestamp'],
                         'content': text})
    return {'provider': 'claude',
            'harness': 'Claude Code',
            'title': title,
            'project': project,
            'session_id': session_id,
            'created': times[0] if times else '',
            'last_activity': times[-1] if times else '',
            'unattributed': unattributed,
            'messages': messages}


def main() -> int:
    if len(sys.argv) != 2:
        print('usage: project_conversation.py <session-dir>', file=sys.stderr)
        return 1
    session_dir = Path(sys.argv[1]).resolve()
    records = json.loads((session_dir / 'session.json').read_text())
    source = session_dir / 'copied-from.json'
    copied = json.loads(source.read_text())['records'] if source.is_file() else 0
    conv = project_session(records, session_dir.name, session_dir.parent.name, copied)
    out = session_dir / 'conversation.json'
    write_if_changed(str(out), lambda dst: json.dump(conv, dst, indent=1, ensure_ascii=False))
    print(f'  conversation.json: {len(conv["messages"])} turn(s)'
          + (f", titled '{conv['title']}'" if conv['title'] else ', no ai-title'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
