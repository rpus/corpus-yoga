"""
page.py - each page Claude Code published on claude.ai, captured one version at a time into
stage/data/input/claude/code/published-page/<uuid>/<live>/ (issues/1264, issues/1265): the open
request's answer, every field named for a token removed, as openResponse.json, and beside it every
file the answer lists,
fetched from the content host - unless the stage or the store already holds that version, which
is then neither fetched nor written, as a Doc's held revision is not: the answer carries the
server's clock, so a second copy would differ from the first. Called by capture.py for a claude
capture.

The open request answers 404 without the headers the artifacts page sends on its own frame
requests, so it is sent from inside the page with the settings of the page's own listing request,
never read out of it. The files are fetched inside the page too, from the content host's
_f/<live>/_src/<path>, the address the artifact page's own Export reads: the content host refuses
a request from outside the browser and redirects a page opened at its own address back to
claude.ai. The answer's asset token stays in the page.

A page a held session published that claude.ai may no longer hold, or a version of a page the
content host may no longer serve, is asked after the same way (issues/1286): the open request for
the page, and the content host's _f/<version>/_src/<path> for each file the live version lists.
Only the answer's status and message leave the page - never the answer's body, which carries the
asset token.
"""
import base64
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

import facts
from safari import PAGE_LOAD_WAIT, safari_eval_js, safari_navigate

TOKEN = re.compile('token', re.I)

# NB: no // comments in eval'd JS - safari_eval_js flattens newlines to spaces.
HOOK_JS = """(function(){
  if (window.__publishedHooked) { return 'hooked'; }
  window.__publishedHooked = true;
  const original = window.fetch;
  window.__publishedFetch = original;
  window.fetch = function(input, init) {
    const url = typeof input === 'string' ? input : (input instanceof URL ? input.href : input.url);
    if (!window.__frameRequest && /\\/api\\/frame\\/artifacts\\?/.test(url)) { window.__frameRequest = {input: input, init: init}; }
    return original.apply(this, arguments);
  };
  const link = document.querySelector('a[href="/artifacts"]');
  if (!link) { return 'ERROR: no link to /artifacts on ' + location.pathname; }
  link.click();
  return 'hooked';
})()"""

OPEN_JS = """(function(){
  const held = window.__frameRequest;
  if (!held) { window.__opened = 'ERROR: the artifacts page sent no listing request'; return; }
  const org = (document.cookie.match(/lastActiveOrg=([^;]+)/) || [])[1];
  const url = location.origin + '/api/frame/%(uuid)s?org=' + org + '&via=user_open&bk=initial&actor=id&vt=1&rw=1&signed_out_doc=1';
  const sent = (typeof held.input === 'string' || held.input instanceof URL) ? window.__publishedFetch.call(window, url, held.init)
                                                                           : window.__publishedFetch.call(window, new Request(url, held.input), held.init);
  window.__opened = 'pending';
  sent.then(r => r.ok ? r.text() : Promise.reject('HTTP ' + r.status))
      .then(text => { window.__opened = text; })
      .catch(why => { window.__opened = 'ERROR: ' + why; });
})()"""


FILES_JS = """(function(){
  const answer = JSON.parse(window.__opened);
  const base = 'https://%(uuid)s.frame.claudeusercontent.com/_f/' + encodeURIComponent(answer.live) + '/_src/';
  const carried = '?__frame_t=' + encodeURIComponent(answer.assetToken);
  window.__files = 'pending';
  const encoded = buffer => { let text = ''; const bytes = new Uint8Array(buffer); for (let i = 0; i < bytes.length; i += 32768) { text += String.fromCharCode.apply(null, bytes.subarray(i, i + 32768)); } return btoa(text); };
  Promise.all((answer.files || []).map(listed => window.__publishedFetch.call(window, base + listed.path.split('/').map(encodeURIComponent).join('/') + carried)
      .then(r => r.ok ? r.arrayBuffer() : Promise.reject(listed.path + ' HTTP ' + r.status))
      .then(buffer => [listed.path, encoded(buffer)])))
    .then(pairs => { window.__files = JSON.stringify(Object.fromEntries(pairs)); })
    .catch(why => { window.__files = 'ERROR: ' + why; });
})()"""


ASK_JS = """(function(){
  const held = window.__frameRequest;
  window.__asked = 'pending';
  if (!held) { window.__asked = JSON.stringify({status: 0, message: 'the artifacts page sent no listing request'}); return; }
  const org = (document.cookie.match(/lastActiveOrg=([^;]+)/) || [])[1];
  const url = location.origin + '/api/frame/%(address)s?org=' + org + '&via=user_open&bk=initial&actor=id&vt=1&rw=1&signed_out_doc=1';
  const sent = (typeof held.input === 'string' || held.input instanceof URL) ? window.__publishedFetch.call(window, url, held.init)
                                                                           : window.__publishedFetch.call(window, new Request(url, held.input), held.init);
  sent.then(r => r.text().then(text => {
        if (r.ok) { window.__askedAnswer = text; }
        window.__asked = JSON.stringify({status: r.status, message: r.ok ? '' : text.slice(0, 300)});
      }))
      .catch(why => { window.__asked = JSON.stringify({status: 0, message: String(why)}); });
})()"""

VERSION_JS = """(function(){
  const answer = JSON.parse(window.__askedAnswer);
  const base = 'https://%(page)s.frame.claudeusercontent.com/_f/' + encodeURIComponent('%(version)s') + '/_src/';
  const carried = '?__frame_t=' + encodeURIComponent(answer.assetToken);
  window.__version = 'pending';
  Promise.all((answer.files || []).map(listed => window.__publishedFetch.call(window, base + listed.path.split('/').map(encodeURIComponent).join('/') + carried)
      .then(r => r.text().then(text => ({status: r.status, message: r.ok ? '' : text.slice(0, 300)})))))
    .then(said => { window.__version = JSON.stringify(said.find(one => one.status !== 200) || said[0] || {status: 0, message: 'the live version lists no file'}); })
    .catch(why => { window.__version = JSON.stringify({status: 0, message: String(why)}); });
})()"""


def stripped(node):
    """The answer with every field named for a token removed, at any depth."""
    if isinstance(node, dict):
        return {key: stripped(value) for key, value in node.items() if not TOKEN.search(key)}
    if isinstance(node, list):
        return [stripped(value) for value in node]
    return node


def write_version(root: Path, uuid: str, answer: dict, files: dict[str, bytes]) -> Path:
    """One captured version at <root>/<uuid>/<live>/: the answer without its tokens as openResponse.json,
    and each file the answer lists at its own path beneath."""
    out = root / uuid / answer['live']
    out.mkdir(parents=True, exist_ok=True)
    (out / 'openResponse.json').write_text(json.dumps(stripped(answer), indent=1, ensure_ascii=False) + '\n')
    for path, body in files.items():
        target = (out / path).resolve()
        if out.resolve() not in target.parents:
            raise RuntimeError(facts.phrase('{path} lies outside its version', path=path))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
    return out


def _awaited(expression: str, name: str = 'safari', tries: int = 40) -> str:
    said = ''
    for _ in range(tries):
        said = safari_eval_js(expression, name)
        if said and said != 'pending':
            return said
        time.sleep(0.5)
    return said


def open_page() -> None:
    """The work tab at claude.ai, hooked, moved to its artifacts page, which sends the listing
    request whose settings every open request takes."""
    safari_navigate('https://claude.ai/')
    time.sleep(PAGE_LOAD_WAIT + 2)
    hooked = safari_eval_js(HOOK_JS)
    if hooked.startswith('ERROR'):
        raise RuntimeError(hooked)
    if not _awaited('window.__frameRequest ? "seen" : ""'):
        raise RuntimeError(facts.phrase('the artifacts page sent no listing request'))


@dataclass(frozen=True)
class Captured:
    """One page's capture: its live version, and the folder written - None where a version
    held under the stage or the store already is that version."""
    version: str
    written: Path | None


def capture(uuid: str, root: Path, held_in: tuple[Path, ...]) -> Captured:
    """One artifact's live version, captured at <root>/<uuid>/<live>/ where no version held under
    `held_in` or `root` is that version, in a work tab open_page has readied."""
    safari_eval_js(OPEN_JS % {'uuid': uuid}, 'artifact-open')
    said = _awaited('window.__opened || ""', 'artifact-open')
    if not said or said == 'pending' or said.startswith('ERROR'):
        raise RuntimeError(facts.phrase('the open request failed ({why})', why=said or 'timeout'))
    answer = json.loads(said)
    if any((held / uuid / answer['live'] / 'openResponse.json').is_file() for held in (root,) + held_in):
        return Captured(answer['live'], None)
    safari_eval_js(FILES_JS % {'uuid': uuid}, 'artifact-open')
    fetched = _awaited('window.__files || ""', 'artifact-open', tries=120)
    if not fetched or fetched == 'pending' or fetched.startswith('ERROR'):
        raise RuntimeError(facts.phrase('the content host failed ({why})', why=fetched.removeprefix('ERROR: ') or 'timeout'))
    files = {path: base64.b64decode(body) for path, body in json.loads(fetched).items()}
    return Captured(answer['live'], write_version(root, uuid, answer, files))


def _answer(said: str) -> tuple[int, str]:
    if not said or said == 'pending':
        return 0, facts.phrase('no answer within the wait')
    given = json.loads(said)
    return int(given.get('status') or 0), ' '.join(str(given.get('message') or '').split())


def ask_page(address: str) -> tuple[int, str, str]:
    """claude.ai's answer to the open request for a page, by its uuid or slug: its status, its
    message where it refused, and the address asked, without the organization it was sent for -
    in a work tab open_page has readied."""
    safari_eval_js(ASK_JS % {'address': address}, 'artifact-open')
    return (*_answer(_awaited('window.__asked || ""', 'artifact-open')), f'https://claude.ai/api/frame/{address}')


def ask_version(page: str, version: str) -> tuple[int, str, str]:
    """The content host's answer for one version of a page whose open request ask_page last
    answered 200 - the first refusal among the files the live version lists, else 200 - and the
    address asked, without the token it was sent with."""
    safari_eval_js(VERSION_JS % {'page': page, 'version': version}, 'artifact-open')
    return (*_answer(_awaited('window.__version || ""', 'artifact-open', tries=120)),
            f'https://{page}.frame.claudeusercontent.com/_f/{version}/_src/')
