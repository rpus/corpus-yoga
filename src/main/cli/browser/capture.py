"""
capture.py — Capture conversations from claude.ai or gemini.google.com via Safari.

Scope is two independent restrictions, and the run is their intersection:
  --provider  <p>   claude | gemini      (default: every provider)
  --mechanism API|DOM                    (default: every mechanism the provider has)
Neither adds. A provider has the mechanisms PROVIDERS declares — claude API (DOM
retired, issues/418), gemini DOM — and a restriction can only take mechanisms away. Asking for one a
provider lacks selects nothing, which is reported rather than substituted for.

Each mechanism deposits under its own root — the capture axis of the corpus type
system (data/input/<provider>/<channel>/<capture>/):
  API-capture : data/input/<provider>/chat/API-capture/<id>/<id>.json
  DOM-capture : data/input/<provider>/chat/DOM-capture/<id>/<title>.md  (+ gemini's ordering.txt)
The same conversation id names the capture dir under both roots — the id is the join.

What the account holds is read as corpus-yoga browser fetch reads it: claude's list whole, gemini's
by scrolling its listing page.

Two orthogonal behaviours, selected by targeting (the invoker — CLI, browser.sh, or the
macOS Shortcut — is independent of the mode):
  (no args)   Read what the account holds, then navigate through and capture each chat and
              artifact nothing held brings level (issues/1269) - with --every, each it holds -
              in a dedicated work tab; the user's front tab is restored afterwards.
  --id <id>   Capture ONE conversation. If the front tab already shows it, capture
              in place (no navigation — the capture-what-you're-reading workflow);
              otherwise navigate to it in a work tab, like discovery mode for one id.
              With --files, the files its held record names and nothing holds, alone.

Requires Safari open, focused, and logged into the site throughout.
Called by capture.sh — do not invoke directly.

A claude capture COMPLETES each conversation's record: the JSON, and the files it
names, each deposited into its species' store under the stage where data/input does not
hold it - see complete_files.

Usage:
    python capture.py --provider claude                   [--api-capture  stage/data/input/claude/chat/API-capture]
    python capture.py --provider gemini --id <id>         [--dom-capture  stage/data/input/gemini/chat/DOM-capture]
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
import tier  # the tiers, one home (issues/702)
import facts  # the one face a sentence is said through (issues/909)
import spell
from safari import (
    osascript, safari_focus, safari_navigate, safari_run_js_file, safari_eval_js,
    safari_open_work_tab, safari_close_work_tab, collect_md_and_log,
    SendRefused,
    PAGE_LOAD_WAIT,
)
from claude.api import fetch_api, complete_files  # (the claude mechanism: the API fetch and the record's completion)
import provider as registry  # (rsc/provider/providers.csv - the one source of provider names)

REPO_DIR = tier.REPO
SCRIPT_DIR     = Path(__file__).resolve().parent

# ── channels (issues/413): the progress artifact carries the narrative, the terminal - and
# the launcher's record, its tee (issues/708) - the anchor, one line per conversation, and the
# verdict. TERM is the real terminal; when --progress is given, sys.stdout becomes the
# progress file (line-buffered — nothing sits
# in a buffer a ctrl-C could erase, issues/415) and sys.stderr writes to both.
TERM = sys.stdout


def emit(line=''):
    """A terminal-altitude line: printed to the terminal, recorded in the progress file
    (they are the same stream until --progress splits them)."""
    print(line)
    if TERM is not sys.stdout:
        print(line, file=TERM, flush=True)


class _BothStreams:
    """stderr under --progress: failures belong on the terminal AND in the progress file."""
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            st.write(s)
        self.flush()

    def flush(self):
        for st in self.streams:
            try:
                st.flush()
            except OSError:
                pass


def rel(path):
    """The repo-relative spelling of a path where one exists (issues/412): logs speak
    the repo's addresses, never a resolved machine path."""
    try:
        return str(Path(path).resolve().relative_to(REPO_DIR))
    except ValueError:
        return str(path)


# The run's own tally, written by capture_all and read by the footer — including
# the interrupted footer, which must say how far the run got (issues/415).
RUN = {'t0': None, 'total': 0, 'done': 0, 'failed': [], 'at': '', 'log': None, 'not_fetched': [], 'asked': {}}


def anchor(provider, mechanisms, conv_id, artifact=None):
    """The progress file's first words (issues/412): stamp, the Signature triad the commit hook
    stamps (issues/704), commit, invocation — written before any work, so a wordless artifact is
    impossible."""
    head = subprocess.run(['git', '-C', str(REPO_DIR), 'rev-parse', '--short', 'HEAD'],
                          capture_output=True, text=True).stdout.strip() or '(no commit)'
    dirty = bool(subprocess.run(['git', '-C', str(REPO_DIR), 'status', '--porcelain'],
                                capture_output=True, text=True).stdout.strip())
    stamp = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    what = (f'--provider {provider} --mechanism {"+".join(mechanisms)}' + (f' --id {conv_id}' if conv_id else '')
            + (f' --artifact {artifact}' if artifact else ''))
    emit(f'{stamp} · {registry.signature()} · {head}{" (dirty)" if dirty else ""}')
    emit(f'{spell.line("browser", "capture")} {what}')


def footer(interrupted=False):
    """The run's last words, on both channels: captured N of M, the failures by
    id with their reasons, the files not fetched, the published versions asked after, wall-clock.
    A ctrl-C is a verdict, not an eraser."""
    dt = time.time() - RUN['t0'] if RUN['t0'] else 0
    verdict = 'INTERRUPTED (ctrl-C)' if interrupted else 'done'
    at = f' at {RUN["at"]}' if interrupted and RUN['at'] else ''
    missed = RUN.get('not_fetched') or []
    files = ('; ' + facts.phrase('{n} file(s) not fetched in {conversations} conversation(s) - the notes name each',
                                 n=sum(n for _, n in missed), conversations=len(missed))) if missed else ''
    asked = RUN.get('asked') or {}
    versions = ('; ' + facts.phrase('{n} published version(s) claude.ai no longer serves asked after - {recorded} refused, {served} served, {unasked} not asked',
                                     n=sum(asked.values()), recorded=asked.get('recorded', 0), served=asked.get('served', 0), unasked=asked.get('unasked', 0))) if sum(asked.values()) else ''
    emit(f'--- {verdict}{at} - ' + facts.phrase('captured {done} of {total}, {failed} failed, in {seconds}s',
                                                 done=RUN['done'], total=RUN['total'], failed=len(RUN['failed']), seconds=f'{dt:.0f}') + files + versions + ' ---')
    for cid, why in RUN['failed']:
        emit(f'    {cid}: {why}')
SETTLE_PAUSE   = 2
READY_TIMEOUT  = 15   # first wait for a render; the caller retries 4x longer (see wait_for_ready)
SCRAPE_START_TIMEOUT = 5    # the scrape JS must signal window.__scrape within this, else it never ran
SCRAPE_STALL_TIMEOUT = 20   # max time with no newly-captured message before giving up on a scrape
SCROLL_PAUSE   = 2    # wait between scroll-to-bottom ticks while loading the conversation list
SCROLL_STABLE  = 3    # consecutive no-growth ticks before the list is deemed fully loaded
MAX_SCROLLS    = 80   # safety cap on scroll iterations


# What each provider HAS, and nothing about what runs. These two must not be
# conflated: a mechanism listed here can be asked for, and asking is a restriction
# (--mechanism), never an addition. The axis is the corpus's own — the third path
# component of data/input/<provider>/chat/browser-{API,DOM}/ — so the values here
# are the values on disk.
PROVIDERS = {
    'claude': {
        # DOM retired 2026-08-08 (issues/418): the walk's audit read showed DOM never
        # better than API — every finding was DOM missing turns while the API
        # record held the content. The API capture is the record; the scrape
        # machinery stays for gemini.
        'mechanisms':   ('API',),
        'chat_url':     'https://claude.ai/chat/{id}',
        # /chats is the 'view all' landing — the FULL listing. /recents still
        # exists but renders ~30 sidebar entries; sweeping it captured a third
        # of a 111-conversation room and called it the account (issues/424,
        # 2026-08-08 — the second time the site moved under the machinery).
        'discover_url': 'https://claude.ai/chats',
        'link_sel':     'a[href*="/chat/"]',
        'id_re':        None,
    },
    'gemini': {
        'mechanisms':   ('DOM',),
        'chat_url':     'https://gemini.google.com/app/{id}',
        'discover_url': 'https://gemini.google.com/app',
        'link_sel':     'a[href*="/app/"]',
        'id_re':        r'^[0-9a-f]{8,}$',
        'ready_sel':    'button[aria-label="Copy"]',
        # the DOM scrapes carry no timestamps, so the listing order is the one
        # ordering observation there is — persisted as ordering.txt on every
        # discovery sweep (claude needs none: created_at is its authority)
        'ordering_capture': True,
    },
}
assert set(PROVIDERS) <= set(registry.provider_names()), (
    f'PROVIDERS names {sorted(set(PROVIDERS) - set(registry.provider_names()))}, which rsc/provider/providers.csv does not declare')


def write_ordering(cfg, ids, dom_root):
    """Persist the discovery listing as the ordering CAPTURE, ordering.txt —
    gemini only (cfg['ordering_capture']): the web-UI lists newest-first by
    edit time, reversed here to ascending so line N is conversation N,
    paralleling claude's created_at ordinals. Refreshed on every discovery
    sweep; a --id capture observes no listing and leaves it untouched.
    Consumed by gemini/project_markdown for NN- naming."""
    if not cfg.get('ordering_capture') or not ids:
        return
    dom_root.mkdir(parents=True, exist_ok=True)
    out = dom_root / 'ordering.txt'
    header = (
        '# gemini conversation ordering — a CAPTURE of the web-UI listing (gemini.google.com/app),\n'
        '# reversed to ascending: the UI lists newest-first by edit time, so line N here is\n'
        "# conversation N, paralleling claude's created_at ordinals. Ordinals are presentation\n"
        '# and renumber as the corpus changes (an edit resurfaces a conversation; a new one\n'
        '# appends); the id is the identity. Refreshed by every discovery sweep\n'
        '# (capture ids_from_safari → write_ordering); consumed by\n'
        '# gemini/project_markdown for NN- naming.\n'
        # Provenance, not a clock-label: the run log holds the sweep this listing
        # came from, and its stamped name carries the when.
        + (f'# Captured by corpus-yoga browser capture — progress: {rel(RUN["log"])}\n'
           if RUN['log'] else '# Captured by capture.py (no progress file named).\n')
    )
    out.write_text(header + '\n'.join(reversed(ids)) + '\n')
    print('ordering: ' + facts.phrase('{n} conversation(s) written to {path}', n=len(ids), path=rel(out)))


def outcome(do_api, do_scrape, files, had_md):
    """Per-conversation success/failure. The apiConversation JSON is the reliable artifact; when
    both are captured a missing scrape .md is only a note. For a DOM-only provider (Gemini) a
    missing .md is the failure."""
    has_json = any(f.endswith('.json') for f in files)
    has_md = any(f.endswith('.md') for f in files)
    if do_api and not has_json:
        return facts.phrase('apiConversation JSON fetch failed - the FAIL line above carries the remedy'), None
    if do_scrape and not has_md:
        why = facts.phrase('no markdown - the in-browser scrape log is in the progress file, logs/browser/capture/<stamp>.<provider>.progress')
        if had_md:
            why += ' (' + facts.phrase('previous .md retained, now STALE') + ')'
        return (None, why) if do_api else (why, None)
    return None, None


def discover_js(cfg):
    """Build the conversation-id discovery snippet for this provider's link selector / id filter."""
    sel = cfg['link_sel']
    test = f'/{cfg["id_re"]}/.test(id) && ' if cfg['id_re'] else ''
    return (
        "(function(){var seen=new Set(),r=[];"
        "document.querySelectorAll('" + sel + "').forEach(function(a){"
        "var id=a.pathname.split('/').pop();"
        "if(id && " + test + "!seen.has(id)){seen.add(id);r.push(id);}"
        "});return r.join('\\n');})()"
    )


def wait_for_ready(selector, timeout=READY_TIMEOUT):
    """Poll until the conversation has rendered (>=1 `selector`, e.g. a copy button) or timeout --
    so slow (citation/LaTeX-heavy) conversations aren't scraped before their DOM exists.

    The caller waits again rather than scraping a page it has just decided is not ready:
    exports that DO succeed here take minutes (276s, 341s, 699s in one 27-conversation gemini
    run), so a 15-second verdict is a guess, and proceeding on it costs a whole walk to
    produce the failure it predicted."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if int(safari_eval_js(f"String(document.querySelectorAll('{selector}').length)") or 0) > 0:
                return True
        except (ValueError, TypeError):
            pass
        time.sleep(0.5)
    return False


def resolve_id(prefix, ids):
    """The one id of the listing the typed prefix names - the id itself, or exactly one id
    that starts with it - or None where it names none or several (issues/990). A prefix is
    never navigated to or filed under: the site resolves no prefix, and a unit's address is
    its conversation's full id, which a later sweep overwrites in place."""
    if prefix in ids:
        return prefix
    named = [i for i in ids if i.startswith(prefix)]
    return named[0] if len(named) == 1 else None


def full_id_in(url, provider):
    """The full conversation id a page URL carries, by the provider's declared shape
    (rsc/provider/providers.csv, issues/994); None where none."""
    found = re.search(registry.conversation_id_shape(provider), url or '')
    return found.group(0) if found else None


def wait_for_url(conv_id, timeout=READY_TIMEOUT):
    """Wait until the front tab's URL is this conversation, so the API fetch reads the right uuid
    from window.location."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if (safari_eval_js('location.pathname') or '').rstrip('/').endswith(conv_id):
            return True
        time.sleep(0.3)
    return False


def scrape_state():
    """Read the in-page scrape liveness/progress flag (window.__scrape), or None if not set yet."""
    raw = safari_eval_js('JSON.stringify(window.__scrape || null)')
    if not raw or raw == 'null':
        return None
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return None


def scrape_one(out_dir, js_script, evidence_dir):
    """Inject the DOM scraper and WATCH its in-page flag rather than waiting out a timeout: abort
    fast if it never starts (page wedged) or stalls (no new message), finish the moment it signals
    done. Returns the collected md filenames, or None if the scrape produced no markdown."""
    start = time.time()
    safari_run_js_file(js_script)
    print('  ' + facts.phrase('scrape injected, watching'))
    last_n, last_change = -1, time.time()
    while True:
        st = scrape_state()
        now = time.time()
        if st is None:
            if now - start > SCRAPE_START_TIMEOUT:
                print('  ' + facts.phrase('scrape never started (page wedged?) - skipping'))
                return None
        elif st.get('done'):
            if st.get('error'):
                print('  ' + facts.phrase('scrape failed - {error}', error=st['error']))
            break
        else:
            # progress is a heartbeat that ticks every scroll step: on virtualized pages the
            # walk-to-top phase captures nothing for minutes, but is not a stall.
            n = st.get('captured', 0) + st.get('progress', 0)
            if n != last_n:
                last_n, last_change = n, now
            elif now - last_change > SCRAPE_STALL_TIMEOUT:
                print('  ' + facts.phrase('scrape stalled at {n} message(s) - skipping', n=st.get('captured', 0)))
                return None
        time.sleep(0.5)
    time.sleep(SETTLE_PAUSE)   # let the .md/.log downloads land
    return collect_md_and_log(start, out_dir, evidence_dir)


def ids_from_safari(provider, cfg):
    safari_focus()
    print(facts.phrase('navigating to {url}', url=cfg['discover_url']))
    safari_navigate(cfg['discover_url'])
    time.sleep(PAGE_LOAD_WAIT)
    # The landing check, EARLY and confident (issues/423): the landed URL settles
    # login before any doomed scrolling — a redirect is evidence, not a detail.
    landed = safari_eval_js('String(location.href)') or '(URL unreadable)'
    if 'login' in landed:
        emit('FAIL: ' + facts.phrase('Safari is logged out of {provider} (landed on {landed}) - log in and re-run corpus-yoga browser capture --provider {provider}',
                                       provider=provider, landed=landed))
        raise SystemExit(1)
    if not landed.startswith(cfg['discover_url']):
        emit('note: ' + facts.phrase('navigation to {url} landed on {landed} - proceeding, but a moved listing page truncates discovery (issues/424)',
                                       url=cfg['discover_url'], landed=landed))
    print(facts.phrase('loading all conversations'))
    sel = cfg['link_sel']
    prev = stable = 0
    for _ in range(MAX_SCROLLS):
        # Scroll the scrollable holding the MOST listing links — the main list.
        # Walking up from the FIRST link scrolled whatever pane happened to
        # contain it: on claude's landing that was the recents SIDEBAR, and the
        # sweep exhausted ~30 sidebar entries as if they were the account (issues/424).
        safari_eval_js(
            "(function(){"
            "var links=document.querySelectorAll('" + sel + "');"
            "var seen=new Set(),best=null,bestN=0;"
            "links.forEach(function(a){var el=a.parentElement;"
            "while(el){var s=getComputedStyle(el);"
            'if((s.overflowY==="scroll"||s.overflowY==="auto")&&el.scrollHeight>el.clientHeight){'
            "if(!seen.has(el)){seen.add(el);"
            "var n=el.querySelectorAll('" + sel + "').length;"
            "if(n>bestN){bestN=n;best=el;}}"
            "break;}"
            "el=el.parentElement;}});"
            "if(best){best.scrollTo(0,best.scrollHeight);return;}"
            "window.scrollTo(0,document.body.scrollHeight);"
            "})()"
        )
        time.sleep(SCROLL_PAUSE)
        try:
            count = int(safari_eval_js("String(document.querySelectorAll('" + sel + "').length)"))
        except (ValueError, TypeError):
            break
        # only conclude the list is fully loaded after SCROLL_STABLE consecutive no-growth ticks --
        # a single slow lazy-load tick must NOT end the scroll (that dropped the older tail before)
        stable = stable + 1 if count == prev else 0
        if stable >= SCROLL_STABLE:
            break
        prev = count
    else:
        print('  ' + facts.phrase('hit MAX_SCROLLS ({n}) - list may be longer than discovered', n=MAX_SCROLLS), file=sys.stderr)
    print(facts.phrase('extracting conversation IDs'))
    raw = safari_eval_js(discover_js(cfg))
    ids = [u for u in raw.splitlines() if u]
    print(facts.phrase('found {n} conversations', n=len(ids)))
    if not ids:
        # Zero is a claim about the account, not a no-op (issues/411). Login was
        # settled at landing (issues/423), so the hedge here covers the genuinely
        # ambiguous residue: a page that looks right yet lists nothing.
        where = safari_eval_js('String(location.href)') or '(URL unreadable)'
        emit('FAIL: ' + facts.phrase('found 0 conversations at {where} - cannot positively identify an empty {provider} listing. If the account has conversations, the listing page may have moved (issues/424)',
                                       where=where, provider=provider))
        raise SystemExit(1)
    return ids


def capture_all(provider, ids, api_root, dom_root, navigate=True, mechanisms=(), files_alone=None):
    """Each conversation by each mechanism; of one named in `files_alone`, which gives the folder
    holding its record, the files that record names alone (issues/1235)."""
    files_alone = files_alone or {}
    cfg = PROVIDERS[provider]
    do_api = 'API' in mechanisms
    do_scrape = 'DOM' in mechanisms
    js_script = SCRIPT_DIR / provider / 'dom.js'
    # a refused walk's evidence is kept beside the record, in the verb's log directory (issues/708)
    evidence_dir = tier.LOGS / 'browser' / 'capture'
    # The operation is CAPTURE either way — discovery is ids_from_safari, the
    # listing sweep that found the ids; navigate is a mode, not a name. The old
    # label spelled the whole pass 'discover', so a 52-minute capture log opened
    # '--- discover started ---' and a logged-out no-op read 'discover: nothing
    # to do' — wrong twice in five words.
    label = 'capture'
    methods = '+'.join(m for m, on in (('API', do_api), ('DOM', do_scrape)) if on)
    if not ids:
        emit(f'{label}: ' + facts.phrase('nothing to do'))
        return []
    RUN['total'] += len(ids)
    # The bracket's extent (issues/418), from the discovery this run performed anyway —
    # the numbers this capture will change, at zero extra sends. 'Captured' means
    # every in-scope mechanism's dir exists for the id.
    roots = [r for r, on in ((api_root, do_api), (dom_root, do_scrape)) if on]
    whole = [i for i in ids if i not in files_alone]
    new = [i for i in whole if not all((root / i).is_dir() for root in roots)]
    emit('extent: ' + facts.phrase('{n} conversation(s) discovered - {new} never captured, {old} already captured (re-captured in place)',
                                     n=len(ids), new=len(new), old=len(whole) - len(new)) + (
         ', ' + facts.phrase('{files} whose files alone are fetched', files=len(files_alone)) if files_alone else ''))
    print(f'--- {label} started {time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())} ---')
    emit(facts.phrase('capturing {n} conversations ({methods})', n=len(ids), methods=methods))
    safari_focus()
    failed = []
    for i, conv_id in enumerate(ids):
        RUN['at'] = f'[{i+1}/{len(ids)}] {conv_id}'
        print(f'[{i+1}/{len(ids)}] {conv_id}')
        # one dir per mechanism, both named by the conversation id (the join key);
        # created only for the mechanism(s) this run performs — no empty twins
        api_dir = api_root / conv_id if do_api and conv_id not in files_alone else None
        dom_dir = dom_root / conv_id if do_scrape else None
        for d in (api_dir, dom_dir):
            if d is not None:
                d.mkdir(parents=True, exist_ok=True)
        had_md = any(dom_dir.glob('*.md')) if dom_dir is not None else False
        if navigate:
            safari_navigate(cfg['chat_url'].format(id=conv_id))
        start = time.time()
        files = []
        if do_api:
            if navigate:
                wait_for_url(conv_id)
                time.sleep(SETTLE_PAUSE)
            j = f'{conv_id}.json' if api_dir is None else fetch_api(conv_id, api_dir)
            if j:
                files.append(j if api_dir is not None else facts.phrase('its record left as it stands'))
                if provider == 'claude':
                    fetched, missed, notes = complete_files(conv_id, api_dir or files_alone[conv_id])
                    if fetched:
                        files.append(f'{fetched} file asset(s)')
                    if missed:
                        files.append(facts.phrase('{n} file(s) not fetched - the notes name each', n=missed))
                        RUN['not_fetched'].append((conv_id, missed))
                    for n in notes:
                        print(f'  note: {n}', file=sys.stderr)
        if do_scrape:
            if navigate:
                wait_for_url(conv_id)   # confirm the NEW conversation loaded, not a stale/transitioning page
                if not wait_for_ready(cfg['ready_sel']):
                    print('  ' + facts.phrase('not rendered after {seconds}s - waiting {more}s more', seconds=READY_TIMEOUT, more=READY_TIMEOUT * 4))
                    if not wait_for_ready(cfg['ready_sel'], timeout=READY_TIMEOUT * 4):
                        # Name the page it is actually on. The scrape is about to fail and say
                        # "wrong page?" as one of three guesses; the URL settles which it is.
                        where = safari_eval_js('String(location.pathname)') or '(URL unreadable)'
                        print('  ' + facts.phrase('still no {selector} after {seconds}s at {where} - scraping anyway',
                                                    selector=cfg['ready_sel'], seconds=READY_TIMEOUT * 5, where=where))
            safari_eval_js(f'window.__capture_progress = "{i + 1}/{len(ids)}"')  # in-page "conversation i/N"
            files += scrape_one(dom_dir, js_script, evidence_dir) or []
        fatal, note = outcome(do_api and api_dir is not None, do_scrape, files, had_md)
        if note:
            print(f'  note: {note}', file=sys.stderr)
        verdict = (facts.phrase('FAILED - {why}', why=fatal) if fatal
                   else facts.phrase('done in {seconds}s - {files}', seconds=f'{time.time() - start:.0f}', files=', '.join(files) or '(no files)'))
        emit(f'[{i+1}/{len(ids)}] {conv_id} - {verdict}')
        if fatal:
            failed.append((conv_id, fatal))
        else:
            RUN['done'] += 1
    print(f'--- {label} finished {time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())} ---')
    RUN['failed'].extend(failed)
    if failed and len(ids) > 1:
        # the sweep's bulk remedy, beside the footer's per-item lines: fix the cause
        # the FAIL lines name, then re-sweep — named as the command a reader types
        print('    corpus-yoga browser capture: ' + facts.phrase('re-sweeps after the cause the FAIL lines above name is fixed'), file=sys.stderr)
    return failed


# the artifacts a capture takes, by the source and type the listing declares (issues/1262)
CAPTURED = {('code', None): 'page', ('chat', 'Docs'): 'doc'}


def artifacts_listed() -> dict[str, tuple[str, dict]]:
    """Each artifact a capture takes - what Claude Code published and each Doc - by its id, with
    its kind and the listing's entry, as the artifact listing corpus-yoga browser fetch keeps
    lists them; none where no listing is kept, which is said."""
    import account
    record = account.artifact_record()
    if not record.is_file():
        emit(facts.phrase('no artifact listing kept - {fetch} keeps one', fetch=spell.line('browser', 'fetch', provider='claude')))
        return {}
    listed = json.loads(record.read_text())['answer']['artifacts']
    return {item['id']: (CAPTURED[key], item) for item in listed if (key := (item.get('source'), item.get('type_title'))) in CAPTURED}


def swept(provider: str, every: bool, held_in: tuple[Path, Path] | None = None) -> tuple[list[str], list[str], dict[str, tuple[str, dict]], dict[str, Path]]:
    """What a sweep of a provider captures, of what its account holds as the sweep reads it now, by the
    reading corpus-yoga browser fetch records: each chat listed; of those, each to capture; and
    each artifact to capture; and, by each chat whose record stands at the listing's update, the
    folder holding it, the files it names being all there is to fetch (issues/1235). To capture is what bare corpus-yoga browser names as uncaptured
    (issues/1269), or, with `every`, all of it, level or not - a change that leaves the listing's
    update where it was, as a Doc's edit does, is on no list of what is uncaptured."""
    import account
    import fetch
    kept = fetch.claude() if provider == 'claude' else {'listed': ids_from_safari(provider, PROVIDERS[provider]), 'ends': {}} if every else fetch.gemini()
    listed = sorted(kept['updated']) if provider == 'claude' else kept['listed']
    chats = account.against(provider, kept, held_in).chats
    wanted = listed if every else [cid for cid in listed if isinstance(chats, dict) and cid in chats]
    if provider != 'claude':
        return listed, wanted, {}, {}
    answer = fetch.claude_artifacts()
    reading = account.artifacts_against(answer, held_in)
    groups = (reading.chat.doc, reading.chat.invisible_doc, reading.code.page)
    taken = {uuid for group in groups if isinstance(group, dict)
             for uuid in ([uuid for uuid, artifact in group.items() if artifact.capture is None] if every else account.to_capture(group))}
    level = {cid: folder for cid in wanted if not every and account.record_level(cid, kept['updated'][cid], held_in)
             for folder in [account.record_of(cid, held_in)] if folder is not None}
    artifacts = {item['id']: (CAPTURED[(item.get('source'), item.get('type_title'))], item) for item in answer['answer']['artifacts'] if item['id'] in taken}
    return listed, wanted, artifacts, level


def capture_artifacts(chosen: dict[str, tuple[str, dict]]) -> bool:
    """Each chosen artifact into the stage, by its kind; whether any failed."""
    pages = [uuid for uuid, (kind, _) in chosen.items() if kind == 'page']
    docs = {uuid: item for uuid, (kind, item) in chosen.items() if kind == 'doc'}
    return capture_pages(pages) | capture_docs(docs)


def capture_docs(docs: dict[str, dict]) -> bool:
    """Each Doc's current revision into the stage, exported by a session of the claude CLI that
    the log names; whether any failed."""
    if not docs:
        return False
    from claude import doc
    import account
    root = tier.STAGE_INPUT / account.PLACES['doc']
    RUN['total'] += len(docs)
    failed_any = False
    for uuid, item in docs.items():
        try:
            got = doc.capture(uuid, item, root, (tier.DATA / 'input' / account.PLACES['doc'],))
            RUN['done'] += 1
            if got.written is None:
                emit(facts.phrase('captured {id} {version} - a version held has every tab at that revision, so nothing written; session {session}',
                                  id=uuid, version=got.version, session=got.session))
            else:
                emit(facts.phrase('captured {id} {version} at {path}; session {session}',
                                  id=uuid, version=got.version, path=rel(got.written), session=got.session))
        except (OSError, RuntimeError, KeyError, ValueError, subprocess.TimeoutExpired) as failed:
            failed_any = True
            RUN['failed'].append((uuid, str(failed)))
            emit('FAIL: ' + facts.phrase('{id} not captured - {why}', id=uuid, why=str(failed)))
    return failed_any


def capture_pages(uuids: list[str]) -> bool:
    """Each page's live version into the stage, in the work tab; whether any failed."""
    if not uuids:
        return False
    from claude import page
    import account
    root = tier.STAGE_INPUT / account.PLACES['page']
    RUN['total'] += len(uuids)
    try:
        page.open_page()
    except RuntimeError as failed:
        for uuid in uuids:
            RUN['failed'].append((uuid, str(failed)))
            emit('FAIL: ' + facts.phrase('{id} not captured - {why}', id=uuid, why=str(failed)))
        return True
    failed_any = False
    for uuid in uuids:
        try:
            got = page.capture(uuid, root, (tier.DATA / 'input' / account.PLACES['page'],))
            RUN['done'] += 1
            if got.written is None:
                emit(facts.phrase('captured {id} {live} - a version held is that version, so nothing written', id=uuid, live=got.version))
            else:
                emit(facts.phrase('captured {id} {live} at {path}', id=uuid, live=got.version, path=rel(got.written)))
        except (RuntimeError, KeyError, ValueError) as failed:
            failed_any = True
            RUN['failed'].append((uuid, str(failed)))
            emit('FAIL: ' + facts.phrase('{id} not captured - {why}', id=uuid, why=str(failed)))
    return failed_any


def capture_owed(page: str | None) -> bool:
    """Ask claude.ai after each version a held Claude Code session published that it no longer
    serves - of one page, or of every page - recording each refusal in the session's folder of the
    stage's refusal store (issues/1286, issues/1300); whether any could not be asked."""
    import publish
    owing, _dressed = publish.here()
    owing = [owe for owe in owing if page is None or owe.page == page]
    if not owing:
        return False
    from claude import page as pages
    try:
        pages.open_page()
    except RuntimeError as failed:
        emit('FAIL: ' + facts.phrase('not asked - {why}', why=str(failed)))
        return True
    asked = publish.ask(owing, pages.ask_page, pages.ask_version, time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
    for outcome in ('recorded', 'served', 'unasked'):
        RUN['asked'][outcome] = RUN['asked'].get(outcome, 0) + len(getattr(asked, outcome) or {})
    for line in facts.lines(facts.plain(asked) or {}):
        emit(line)
    return asked.unasked is not None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--provider', choices=sorted(PROVIDERS),
                    help='restrict to one provider (default: every provider)')
    ap.add_argument('--scope', action='store_true',
                    help='print the providers and mechanisms the restrictions select, then stop — '
                         'so a caller reads the scope off the declaration instead of restating it')
    ap.add_argument('--api-capture', default=None,
                    help='API-capture root (default: stage/data/input/<provider>/chat/API-capture - corpus-yoga browser promote reaches data/input)')
    ap.add_argument('--dom-capture', default=None,
                    help='DOM-capture root (default: stage/data/input/<provider>/chat/DOM-capture)')
    ap.add_argument('--id', metavar='ID',
                    help='Capture ONE conversation — in place if the front tab shows it, '
                         'else navigated to in a work tab; default is to discover and capture all')
    ap.add_argument('--files', action='store_true',
                    help='with --id: the files the held record names and nothing holds, alone; the record is not captured again')
    ap.add_argument('--every', action='store_true',
                    help='with no --id: capture everything the account holds, level or not, rather than what is uncaptured')
    ap.add_argument('--artifact', metavar='ID',
                    help='Capture ONE artifact Claude Code published, or ONE Doc, by its id or a prefix of it '
                         '(issues/1264, issues/1276); requires --provider claude')
    ap.add_argument('--mechanism', choices=['API', 'DOM'], default=None,
                    help='restrict to one mechanism (default: every mechanism this provider has)')
    ap.add_argument('--progress', default=None,
                    help='the run log capture.sh names: stdout becomes this file '
                         '(line-buffered), the terminal keeps the anchor, one line per '
                         'conversation, and the verdict (issues/413)')
    args = ap.parse_args()

    # The channel split (issues/413), before any work: the log is opened and anchored
    # first (issues/412 — a wordless log is impossible), the terminal kept for the
    # human-altitude lines via TERM/emit, stderr on both.
    global TERM
    if args.progress:
        # append: browser.sh may have opened this log with the audit preamble
        log_fh = open(args.progress, 'a', buffering=1)
        TERM = sys.stdout
        sys.stdout = log_fh
        sys.stderr = _BothStreams(log_fh, sys.__stderr__)

    # `<provider> <mechanism>+…` per provider the restrictions leave non-empty. The one
    # place the declaration is read by anyone but this file: browser.sh loops over these
    # lines rather than holding a second copy of which provider has what.
    if args.scope:
        for name, cfg in sorted(PROVIDERS.items()):
            if args.provider and name != args.provider:
                continue
            selected = [m for m in cfg['mechanisms']
                        if args.mechanism is None or m == args.mechanism]
            if selected:
                print(f'{name} {"+".join(selected)}')
        return
    if not args.provider:
        ap.error('--provider is required to capture (--scope reports without capturing)')

    cfg = PROVIDERS[args.provider]
    # Two independent restrictions, intersected. Neither one adds: a mechanism the
    # provider does not have cannot be requested into existence, and an unrestricted
    # run is every mechanism it has. Empty is a real answer, and is said, not guessed.
    mechanisms = tuple(m for m in cfg['mechanisms']
                       if args.mechanism is None or m == args.mechanism)
    if not mechanisms:
        print(facts.phrase('{provider} has no {mechanism} mechanism - it has {mechanisms}; nothing to capture',
                             provider=args.provider, mechanism=args.mechanism, mechanisms=', '.join(cfg['mechanisms'])), file=sys.stderr)
        raise SystemExit(1)
    RUN['t0'] = time.time()
    anchor(args.provider, mechanisms, args.id, args.artifact)
    if 'DOM' in mechanisms:
        js_script = SCRIPT_DIR / args.provider / 'dom.js'
        if not js_script.exists():
            print('error: ' + facts.phrase('{path} not found', path=js_script), file=sys.stderr)
            raise SystemExit(1)

    # one root per mechanism in scope; dirs appear only when captured into
    # a capture writes to the room's stage, stage/data/input/..., the address its unit will have
    # under data/input; corpus-yoga browser promote is what reaches shared storage (issues/687)
    api_root = Path(args.api_capture or tier.STAGE_INPUT / args.provider / 'chat' / 'API-capture').resolve()
    dom_root = Path(args.dom_capture or tier.STAGE_INPUT / args.provider / 'chat' / 'DOM-capture').resolve()

    if args.files and (args.provider != 'claude' or not args.id):
        ap.error('--files fetches the files one held claude conversation names: it takes --provider claude and --id')
    if args.artifact:
        if args.provider != 'claude' or args.id:
            ap.error('--artifact names an artifact of the claude.ai listing: it takes --provider claude, and no --id')
        listed = artifacts_listed()
        import publish
        named = sorted(set(listed) | {owe.page for owe in publish.here()[0]})
        full = resolve_id(args.artifact, named)
        if full is None:
            emit('FAIL: ' + facts.phrase('{id} names {n} artifact(s) a capture takes - a prefix names exactly one',
                                         id=args.artifact, n=sum(1 for i in named if i.startswith(args.artifact))))
            raise SystemExit(1)
        if full in listed and listed[full][0] == 'doc':
            failed = capture_artifacts({full: listed[full]})
        else:
            prev_tab = safari_open_work_tab()
            try:
                failed = capture_artifacts({full: listed[full]}) if full in listed else False
                failed = capture_owed(full) or failed
            finally:
                safari_close_work_tab(prev_tab)
    elif args.files:
        import account
        full = resolve_id(args.id, sorted(account.captured('claude')))
        record = account.record_of(full) if full is not None else None
        if full is None or record is None:
            emit('FAIL: ' + facts.phrase('{id} names {n} conversation(s) whose captured record is held - a prefix names exactly one',
                                         id=args.id, n=sum(1 for i in account.captured('claude') if i.startswith(args.id))))
            raise SystemExit(1)
        prev_tab = safari_open_work_tab()
        try:
            failed = capture_all(args.provider, [full], api_root, dom_root, navigate=True, mechanisms=mechanisms, files_alone={full: record})
        finally:
            safari_close_work_tab(prev_tab)
    elif args.id:
        # Single capture. If the front tab already shows the conversation, capture it in
        # place (the capture-what-you're-reading workflow: no navigation, browser untouched);
        # otherwise do exactly what discovery mode does for one id — navigate in a dedicated
        # work tab and restore the front tab — so the audit's remedy runs as printed. Either
        # way the id is verified against the page before filing (wait_for_url on the
        # navigating path), never trusted.
        # The id typed is a full id or a prefix of one (issues/990): resolved to the full id before
        # any navigation - from the front tab's URL where it shows the conversation, else from
        # the listing the discovery reads - and the unit is filed under the full id, which a
        # later sweep overwrites in place. The site resolves no prefix, so none is navigated to.
        front_url = osascript('tell application "Safari" to get URL of front document')
        shown = full_id_in(front_url, args.provider)
        if shown is not None and shown.startswith(args.id):
            failed = capture_all(args.provider, [shown], api_root, dom_root,
                                 navigate=False, mechanisms=mechanisms)
        else:
            prev_tab = safari_open_work_tab()
            try:
                full = args.id if re.fullmatch(registry.conversation_id_shape(args.provider), args.id) else None
                if full is None:
                    listed = ids_from_safari(args.provider, cfg)
                    full = resolve_id(args.id, listed)
                    if full is None:
                        emit('FAIL: ' + facts.phrase('{id} names {n} conversation(s) of the listing - a prefix names exactly one',
                                                     id=args.id, n=sum(1 for i in listed if i.startswith(args.id))))
                        raise SystemExit(1)
                failed = capture_all(args.provider, [full], api_root, dom_root,
                                     navigate=True, mechanisms=mechanisms)
            finally:
                safari_close_work_tab(prev_tab)
    else:
        # Discovery mode navigates through every conversation — do that in a dedicated
        # work tab so the user's front tab survives, and restore it afterwards.
        prev_tab = safari_open_work_tab()
        try:
            try:
                listed_ids, ids, artifacts, files_alone = swept(args.provider, args.every)
            except RuntimeError as unread:
                emit('FAIL: ' + facts.phrase('the {provider} account could not be read, so nothing was captured - {why}', provider=args.provider, why=str(unread)))
                raise SystemExit(1) from unread
            write_ordering(cfg, listed_ids, dom_root)
            failed = capture_all(args.provider, ids, api_root, dom_root,
                                 navigate=True, mechanisms=mechanisms, files_alone=files_alone)
            if args.provider == 'claude' and 'API' in mechanisms:
                failed = capture_artifacts(artifacts) or failed
                failed = capture_owed(None) or failed
        finally:
            safari_close_work_tab(prev_tab)
    footer()
    if failed:
        raise SystemExit(1)


if __name__ == '__main__':
    try:
        main()
    except SendRefused as e:
        # Exit 3, distinct from 1 (captures failed): nothing was attempted, so the run has
        # no result to report -- it was refused before reaching the account.
        print(e, file=sys.stderr)
        raise SystemExit(3)
    except KeyboardInterrupt:
        # A ctrl-C is a verdict the log records, never an eraser (issues/415): the
        # anchor is already down, everything shown is already flushed
        # (line-buffered), and the footer says how far the run got.
        footer(interrupted=True)
        raise SystemExit(130)
