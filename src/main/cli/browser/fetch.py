"""
fetch.py (corpus-yoga browser fetch) - what a provider's account holds, read through Safari and
recorded whole at fetch/<provider>/chat/listing.json, so that bare `corpus-yoga browser` says which
chats are new or have grown since their capture, read against the account as last fetched,
without sending.

claude - one read of the account's chat list, each chat with the time it was last updated and its
title, beside the organization that serves the account's files (issues/1247); and
the account's artifacts, recorded at fetch/claude/artifact/listing.json as the artifacts page
answers its own listing request with the Docs it leaves out - the invisible Docs - put back
(issues/1258), less every credential it carries (issues/1279).
gemini - its list holds no such time, so each captured chat is opened and the end of its last
exchange recorded as it renders; a chat holds what it held, so a changed end is a grown chat.
"""
import json
import sys
import time
from pathlib import Path
import tier  # the tiers, one home (issues/702)
import facts
import send  # every Apple Event is the browser noun's declared safari send (issues/1022)
import account
from claude.credential import stripped
from declared_parser import verb_parser
from safari import PAGE_LOAD_WAIT, safari_close_work_tab, safari_eval_js, safari_navigate, safari_open_work_tab

REPO = tier.REPO


# NB: no // comments in eval'd JS - safari_eval_js flattens newlines to spaces, so a line
# comment would swallow the rest of the function.
CLAUDE_LIST_JS = """(async function(){
  const orgId = document.cookie.match(/lastActiveOrg=([^;]+)/)?.[1];
  if (!orgId) { window.__fetched = 'ERROR: no lastActiveOrg cookie - not logged in?'; return; }
  const r = await fetch('/api/organizations/' + orgId + '/chat_conversations?limit=10000',
                        {credentials: 'include'});
  if (!r.ok) { window.__fetched = 'ERROR: HTTP ' + r.status; return; }
  const d = await r.json();
  const arr = Array.isArray(d) ? d : (d.data || d.chat_conversations || []);
  window.__fetched = JSON.stringify({org: orgId, chats: arr.map(c => [c.uuid, c.updated_at, c.name || ''])});
})();"""

# The artifacts page's listing request answers 404 without the headers the page sends, so the page's
# own request is resent from inside the page with its own settings, never read out of it. The page
# sends it with empty=exclude, which leaves out the Docs the account marks empty; resent without
# it, the answer holds every artifact. A request with kind= lists only some kinds, so it is passed by.
ARTIFACT_HOOK_JS = """(function(){
  if (window.__artifactHooked) { return; }
  window.__artifactHooked = true;
  const original = window.fetch;
  window.fetch = function(input, init) {
    const url = typeof input === 'string' ? input : (input instanceof URL ? input.href : input.url);
    if (!window.__artifacts && /\\/api\\/frame\\/artifacts\\?/.test(url) && !/[?&]kind=/.test(url)) {
      window.__artifacts = 'pending';
      const every = url.replace(/([?&])empty=exclude(&|$)/, (all, before, after) => after ? before : '');
      const resent = (typeof input === 'string' || input instanceof URL) ? original.call(window, every, init) : original.call(window, new Request(every, input), init);
      resent.then(r => r.ok ? r.text() : Promise.reject('HTTP ' + r.status))
            .then(text => { window.__artifacts = text; })
            .catch(why => { window.__artifacts = 'ERROR: ' + why; });
    }
    return original.apply(this, arguments);
  };
})()"""

ARTIFACT_PAGE_JS = """(function(){
  const link = document.querySelector('a[href="/artifacts"]');
  if (!link) { return 'ERROR: no link to /artifacts on ' + location.pathname; }
  link.click();
  return 'opened';
})()"""

# Each part is sliced SEPARATELY: a long final response must not evict the human end from the
# returned text.
GEMINI_END_JS = """(function(){
  var uq = document.querySelectorAll('user-query');
  var mr = document.querySelectorAll('model-response');
  var u = uq.length ? (uq[uq.length - 1].innerText || '') : '';
  var m = mr.length ? (mr[mr.length - 1].innerText || '') : '';
  return (u.replace(/\\s+/g, ' ').slice(-600) + ' | ' + m.replace(/\\s+/g, ' ').slice(-600));
})()"""


def listing(raw: str) -> dict:
    """The record of the account's chat list as the page answered it: the organization that serves
    the account's files, and each chat's last update and title."""
    answered = json.loads(raw)
    return {'org': answered['org'], 'updated': {uuid: updated for uuid, updated, _ in answered['chats']},
            'title': {uuid: title for uuid, _, title in answered['chats'] if title}}


def claude() -> dict:
    """The account's chats, each with the time it was last updated and its title, and the
    organization that serves its files."""
    safari_navigate('https://claude.ai/')
    time.sleep(PAGE_LOAD_WAIT + 2)
    safari_eval_js(CLAUDE_LIST_JS)
    raw = ''
    for _ in range(30):
        raw = safari_eval_js('window.__fetched || ""')
        if raw:
            break
        time.sleep(0.5)
    if not raw or raw.startswith('ERROR'):
        raise RuntimeError(facts.phrase('listing fetch failed ({why})', why=raw or 'timeout'))
    return listing(raw)


def claude_artifacts() -> dict:
    """The account's artifacts, as the artifacts page answers its own listing request."""
    safari_eval_js(ARTIFACT_HOOK_JS)
    opened = safari_eval_js(ARTIFACT_PAGE_JS)
    if opened.startswith('ERROR'):
        raise RuntimeError(facts.phrase('listing fetch failed ({why})', why=opened))
    raw = ''
    for _ in range(40):
        raw = safari_eval_js('window.__artifacts || ""')
        if raw and raw != 'pending':
            break
        time.sleep(0.5)
    if not raw or raw == 'pending' or raw.startswith('ERROR'):
        raise RuntimeError(facts.phrase('listing fetch failed ({why})', why=raw if raw.startswith('ERROR') else 'the artifacts page sent no listing request'))
    return {'answer': json.loads(raw)}


def gemini() -> dict:
    """The account's chats, and the rendered end of each captured one."""
    from capture import PROVIDERS, ids_from_safari, wait_for_ready
    cfg = PROVIDERS['gemini']
    ids = ids_from_safari('gemini', cfg)
    captured = account.captured('gemini')
    ends = {}
    for cid in (i for i in ids if i in captured):
        safari_navigate(cfg['chat_url'].format(id=cid))
        time.sleep(PAGE_LOAD_WAIT)
        wait_for_ready(cfg['ready_sel'])
        ends[cid] = account.alnum(safari_eval_js(GEMINI_END_JS))
    return {'listed': ids, 'ends': ends}


def main() -> int:
    provider = verb_parser('browser', 'fetch').parse_args().provider
    try:
        previous = safari_open_work_tab()
        try:
            read = claude() if provider == 'claude' else gemini()
            artifacts = claude_artifacts() if provider == 'claude' else None
        finally:
            safari_close_work_tab(previous)
    except send.SendRefused as refused:
        facts.report(None, facts.act('browser', 'fetch') + f': NOT DONE - {refused}')
        return 1
    except RuntimeError as failed:
        facts.report(None, facts.act('browser', 'fetch') + f': NOT DONE - {failed}')
        return 1
    record = account.record(provider)
    record.parent.mkdir(parents=True, exist_ok=True)
    stamp = tier.stamp_of('browser fetch')
    record.write_text(json.dumps({'fetched': stamp, **read}, indent=1) + '\n')
    listed = len(read['updated']) if provider == 'claude' else len(read['listed'])
    said = facts.phrase('{n} chat(s) of the {provider} account recorded at {record}', n=listed, provider=provider, record=record.relative_to(REPO))
    if artifacts is not None:
        kept = account.artifact_record()
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(json.dumps({'fetched': stamp, **stripped(artifacts)}, indent=1, ensure_ascii=False) + '\n')
        said += '; ' + facts.phrase('{n} artifact(s) recorded at {record}', n=len(artifacts['answer'].get('artifacts', [])), record=kept.relative_to(REPO))
    facts.report(None, facts.act('browser', 'fetch') + ': DONE - ' + said)
    return 0


if __name__ == '__main__':
    sys.exit(main())
