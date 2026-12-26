"""
Shared Safari automation utilities for browser scripts.
Called by capture.py and audit.py — do not invoke directly.
"""
import json
import re
import shutil
from dataclasses import dataclass
import subprocess
import sys
import time

import tier  # the act's stamp, one reading (issues/912)
from pathlib import Path
from markdown_projection import turn_extent  # the format authority owns the parsers
import enact  # the send bound
import send  # every Apple Event below is a send the declaration names (issues/1022)
from send import SendRefused  # noqa: F401 - its catchers import it from here

REPO = tier.REPO


DOWNLOADS        = Path.home() / 'Downloads'
PAGE_LOAD_WAIT   = 3
DOWNLOAD_TIMEOUT = 30

FETCH_API_JSON_JS = """
(async function() {
  const orgId = document.cookie.match(/lastActiveOrg=([^;]+)/)?.[1];
  const uuid  = window.location.pathname.split('/').pop();
  if (!orgId || !uuid) return;
  const r = await fetch('/api/organizations/' + orgId + '/chat_conversations/' + uuid
    + '?tree=true&rendering_mode=messages&render_all_tools=true', {credentials: 'include'});
  if (!r.ok) return;
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(await r.json(), null, 2)],
    {type: 'application/json'}));
  a.download = uuid + '.json';
  document.body.appendChild(a); a.click();
  document.body.removeChild(a); URL.revokeObjectURL(a.href);
})();
"""


# Every Apple Event is a send under the send bound (issues/414, issues/1022): osascript against a
# wedged, beach-balling page blocks INDEFINITELY otherwise - below every python-level watchdog,
# which is how one tiny hung conversation held a whole sweep hostage. On expiry the call fails
# loudly naming itself, and the sweep records that conversation and moves on. `name` is the
# send the act's declaration names the event by - `safari` for driving the browser.
def osascript(code, name='safari'):
    try:
        r = send.process(name, code, capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        print(f'FAIL: osascript did not answer within {enact.bound()}s (Safari wedged?): '
              f'{code[:80]}', file=sys.stderr)
        return ''
    return r.stdout.strip()


def safari_focus():
    osascript('tell application "Safari" to activate')
    time.sleep(1)
    if osascript('tell application "Safari" to count windows') == '0':
        osascript('tell application "Safari" to make new document')
        time.sleep(1)
    safari_assert_js_allowed()


class JavaScriptBlocked(RuntimeError):
    """Why Safari ran no JavaScript, for the act to say in its effect line."""


def safari_assert_js_allowed():
    """Fail fast if Safari rejects 'do JavaScript' via Apple Events. Without this,
    every injection silently evaluates to '' and discovery 'finds' 0 conversations —
    a hard setup failure disguised as an empty result."""
    try:
        r = send.process('safari', 'tell application "Safari" to do JavaScript "1+1" in front document',
                         capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        raise JavaScriptBlocked(f'Safari did not answer within {enact.bound()} s') from None
    if r.returncode != 0:
        raise JavaScriptBlocked(f'Safari blocked JavaScript from Apple Events - {" ".join(r.stderr.split())}; enable "Show features for web '
                                'developers" in Safari\'s Advanced settings, then "Allow JavaScript from Apple Events" in its Developer settings')


def safari_navigate(url, name='safari'):
    osascript(f'tell application "Safari" to set URL of front document to "{url}"', name)


def safari_open_work_tab():
    """Open a dedicated work tab (and select it) so multi-conversation captures don't
    hijack whatever page the user had in their front tab. Returns the index of the
    previously-selected tab, for safari_close_work_tab to restore. The work tab must
    stay the CURRENT tab: Safari throttles timers and rendering in background tabs,
    which would starve the scraper's scroll/settle loops."""
    safari_focus()
    prev = osascript('tell application "Safari" to get index of current tab of front window')
    osascript('tell application "Safari" to tell front window to set current tab to (make new tab at end of tabs)')
    time.sleep(1)
    return prev


def safari_close_work_tab(prev_index):
    """Close the work tab and restore the user's previously-selected tab - saying so where the
    work tab stays open."""
    count = 'tell application "Safari" to count tabs of front window'
    before = osascript(count)
    osascript('tell application "Safari" to tell front window to close current tab')
    if osascript(count) == before:
        print('FAIL: the work tab is still open - close it by hand', file=sys.stderr)
    if prev_index:
        osascript(f'tell application "Safari" to tell front window to set current tab to tab {prev_index}')




def safari_run_js_file(js_path):
    code = (
        f'set jsCode to read POSIX file "{js_path}" as «class utf8»\n'
        'tell application "Safari" to do JavaScript jsCode in front document'
    )
    try:
        send.process('safari', code, capture_output=True)
    except subprocess.TimeoutExpired:
        print(f'FAIL: scrape injection did not answer within {enact.bound()}s '
              f'(Safari wedged?): {js_path}', file=sys.stderr)


def safari_eval_js(js_code, name='safari'):
    """Evaluate a JS string in Safari's front document and return the result."""
    escaped = js_code.replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ')
    try:
        r = send.process(name, f'tell application "Safari" to do JavaScript "{escaped}" in front document',
                         capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        print(f'FAIL: Safari did not answer within {enact.bound()}s (wedged page?): '
              f'{js_code[:60]}', file=sys.stderr)
        return ''
    if r.returncode != 0:
        print(f'osascript error: {r.stderr.strip()}', file=sys.stderr)
    return r.stdout.strip()


def safari_fetch_api_json(uuid, timeout=DOWNLOAD_TIMEOUT):
    escaped = FETCH_API_JSON_JS.replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ')
    start = time.time()
    osascript(f'tell application "Safari" to do JavaScript "{escaped}" in front document', 'api-json')
    deadline = start + timeout
    while time.time() < deadline:
        for f in DOWNLOADS.glob(f'{uuid}.json'):
            if f.stat().st_mtime > start:
                return f
        time.sleep(0.5)
    return None


ASKED = '__corpus_yoga_asset'


def own_download(arrived: str, asked: str) -> bool:
    """Whether a file arriving in Downloads is the one asked for: its own name, or the name Safari
    gives a second download of it, <stem>-<n><ext> or <stem> (<n>)<ext> - never another file that
    merely begins with its stem, as x-v1.svg and x-v10.html begin with x-v1."""
    stem, suffix = Path(asked).stem, Path(asked).suffix
    return re.fullmatch(re.escape(stem) + r'(?:-\d+| \(\d+\))?' + re.escape(suffix), arrived) is not None


@dataclass(frozen=True)
class Refused:
    """The answer the page was given in place of an asset: its status and the host's own message."""
    status: int
    message: str


def safari_fetch_asset(url_path, filename, timeout=DOWNLOAD_TIMEOUT):
    """Fetch a session-authenticated asset URL (issues/422 - the file handles the API
    capture names, e.g. /api/<org>/files/<uuid>/document_pdf) in the front
    claude.ai page and download it as `filename`; returns the Downloads path, the
    Refused answer the page was given the moment it is read back, or None when
    nothing was answered or arrived within the timeout."""
    js = (
        f"window.{ASKED} = 'pending';"
        "(async function() {"
        "  try {"
        f"    const r = await fetch({json.dumps(url_path)}, {{credentials: 'include'}});"
        "    if (!r.ok) {"
        "      let message = '';"
        "      try { message = ((await r.json()).error || {}).message || ''; } catch (e) {}"
        f"      window.{ASKED} = JSON.stringify({{ok: false, status: r.status, message: message}});"
        "      return;"
        "    }"
        "    const a = document.createElement('a');"
        "    a.href = URL.createObjectURL(await r.blob());"
        f"    a.download = {json.dumps(filename)};"
        "    document.body.appendChild(a); a.click();"
        "    document.body.removeChild(a); URL.revokeObjectURL(a.href);"
        f"    window.{ASKED} = JSON.stringify({{ok: true, status: r.status}});"
        "  } catch (e) {"
        f"    window.{ASKED} = JSON.stringify({{ok: false, status: 0, message: String(e.name)}});"
        "  }"
        "})();"
    )
    start = time.time()
    safari_eval_js(js, 'asset')
    deadline = start + timeout
    answered = False
    while time.time() < deadline:
        if not answered:
            said = safari_eval_js(f'String(window.{ASKED})', 'asset')
            if said.startswith('{'):
                answer = json.loads(said)
                if not answer.get('ok'):
                    return Refused(int(answer.get('status') or 0), str(answer.get('message') or ''))
                answered = True
        for f in DOWNLOADS.glob('*'):
            # Finalized only: an in-flight arrival is a <name>.download bundle, and a
            # bundle moved away mid-flight evaporates - Safari finalizes the file into
            # Downloads by file reference and cleans up the bundle wherever the move put it.
            if f.is_file() and f.stat().st_mtime > start and own_download(f.name, filename):
                return f
        time.sleep(0.5)
    return None


def wait_for_log(after_time, timeout):
    deadline = time.time() + timeout
    while time.time() < deadline:
        for f in DOWNLOADS.glob('*.log'):
            if f.stat().st_mtime > after_time:
                return f
        time.sleep(1)
    return None


_LEVEL_COLOUR = {'ERROR': '\033[31m', 'WARN': '\033[33m'}  # red, yellow (mirrors the in-page status box)
_RESET = '\033[0m'


def _colour_log_levels(text):
    """Colour each capture-log line by its [LEVEL] tag (ERROR red, WARN yellow), for TTY output
    only -- so a tee'd logfile or piped output stays plain. The [LEVEL] label is present either way."""
    if not sys.stdout.isatty():
        return text
    out = []
    for line in text.split('\n'):
        colour = next((c for lvl, c in _LEVEL_COLOUR.items() if f'[{lvl}]' in line), '')
        out.append(f'{colour}{line}{_RESET}' if colour else line)
    return '\n'.join(out)


def process_chain() -> str:
    """This process's ancestry (comm names, child ← parent), for TCC forensics:
    macOS attributes a file-access denial to some app up this chain, and which
    one is not knowable from here — so name them all and let the reader grant
    the outermost real app."""
    import os
    chain, pid = [], os.getpid()
    for _ in range(12):
        out = subprocess.run(['ps', '-o', 'ppid=,comm=', '-p', str(pid)],
                             capture_output=True, text=True).stdout.split(None, 1)
        if len(out) < 2:
            break
        chain.append(out[1].strip().rsplit('/', 1)[-1])
        pid = int(out[0])
        if pid <= 1:
            break
    return ' ← '.join(chain)


def collect_md_and_log(after_time, dest_dir, evidence_dir):
    """Move freshly-downloaded .md files into dest_dir (the capture's data directory under
    data/input/ - it holds data only) and print the .log, the in-browser capture log -
    including errors like 'No copy buttons found!' - into the capture's progress artifact,
    which stdout is under --progress (issues/413, issues/708): a failed scrape leaves its error in the
    progress file beside the record, never in a second file of its own, and the download
    is removed once said. A walk refused for being shorter than the record is kept as
    evidence in evidence_dir, the verb's log directory, as <stamp>.<provider>.<id>.short.md
    beside the record, the stamp the launcher's where it ran the verb. An empty return
    means the scrape produced no markdown (a failure - read the progress file)."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    moved = []
    try:
        downloads = sorted(DOWNLOADS.iterdir())
    except PermissionError:
        # macOS TCC: the same wall fetch_api hits — word it identically (the
        # claude path's curated FAIL), never a bare traceback: an uncaught failure
        # here dies raw while the claude path's error explains itself.
        print(f'FAIL: macOS denied reading {DOWNLOADS} from this process chain:\n'
              f'    {process_chain()}\n'
              '    grant the outermost app Downloads access (System Settings → Privacy & '
              'Security; Full Disk Access takes manual additions where Files and Folders '
              f'shows nothing). The scraped files are stranded in ~/Downloads — move the '
              f'.md into {dest_dir} by hand, or recapture '
              'from an already-granted Terminal:\n'
              f'    → run: corpus-yoga browser capture '
              f'--provider {dest_dir.parent.name} --id {dest_dir.name}'
              '  # first front the conversation in Safari',
              file=sys.stderr)
        return moved
    fresh_md = []
    for f in downloads:
        if f.stat().st_mtime <= after_time:
            continue
        if f.suffix == '.log':
            print(_colour_log_levels(f.read_text()), end='')   # into the progress artifact, the one copy
            f.unlink()
        elif f.suffix == '.md':
            fresh_md.append(f)

    # L4 at the one point a capture BECOMES the record. These conversations are
    # append-only, so a walk that ends up shorter than what is already here did not
    # shrink the conversation -- it failed partway (the page renders only its last few
    # human turns until the walk reaches the top). Both writes below destroy turns: the
    # move overwrites a same-named .md, and the supersession unlink removes the previous
    # one outright when the title slug has changed. So the comparison happens before
    # either, over the whole directory, and a short capture is treated as the failed
    # scrape it is -- which already has correct behaviour here: nothing is touched, and
    # the existing .md is retained as STALE.
    if fresh_md:
        before = max((turn_extent(m.read_text()) for m in dest_dir.glob('*.md')), default=(0, 0))
        after = max((turn_extent(m.read_text()) for m in fresh_md), default=(0, 0))
        if before > (0, 0) and (after[0] < before[0] or after[1] < before[1]):
            # kept, not discarded: the short capture is the evidence for why this failed - an
            # artifact beside the record, named by the act's stamp (issues/708)
            stamp = tier.stamp_of('browser capture')
            evidence = evidence_dir / f'{stamp}.{dest_dir.parent.parent.parent.name}.{dest_dir.name}.short.md'
            evidence_dir.mkdir(parents=True, exist_ok=True)
            for m in fresh_md:
                shutil.move(str(m), evidence)
            print(f'  REFUSED: this walk captured {after[0]} human turns of {after[1]}, '
                  f'against {before[0]} of {before[1]} already recorded — an append-only '
                  f'conversation cannot shrink, so the walk failed partway. The record is '
                  f'untouched; the short capture is kept at {evidence}')
            print(f'    → run: corpus-yoga browser capture --provider {dest_dir.parent.parent.parent.name} '
                  f'--id {dest_dir.name}  # retry the walk')
            return []
        for m in fresh_md:
            shutil.move(str(m), dest_dir / m.name)
            moved.append(m.name)
    if moved:
        # a successful scrape supersedes any previous .md whose title slug has since
        # changed — remove it, or downstream globs would see two markdowns per datum.
        # (On a FAILED scrape nothing is touched: the old .md is retained, as STALE.)
        for old in dest_dir.glob('*.md'):
            if old.name not in moved:
                old.unlink()
                print(f'  removed superseded {old.name}')
    return moved
