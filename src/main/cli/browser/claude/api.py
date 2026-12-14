"""
api.py - the claude mechanism of the browser capture: a conversation's JSON fetched
from the claude.ai API through Safari, and the conversation's record completed with
the files the JSON names (issues/422), deposited into the artifact library. Called by
capture.py for a claude capture; gemini has no API and no counterpart here.
"""
import json
import shutil
import sys
import time
from pathlib import Path

import tier  # the tiers, one home (issues/702)
import facts
import spell
from safari import Refused, safari_fetch_api_json, safari_fetch_asset, process_chain

REPO_DIR = tier.REPO


def rel(path):
    """The repo-relative spelling of a path where one exists (issues/412): logs speak
    the repo's addresses, never a resolved machine path."""
    try:
        return str(Path(path).resolve().relative_to(REPO_DIR))
    except ValueError:
        return str(path)


# The run's own tally, written by capture_all and read by the footer — including
# the interrupted footer, which must say how far the run got (issues/415).

def fetch_api(conv_id, out_dir):
    """Fetch the apiConversation JSON; returns the saved filename, or None on failure."""
    f = safari_fetch_api_json(conv_id)
    if f is None:
        return None
    try:
        shutil.move(str(f), out_dir / f'{conv_id}.json')
    except PermissionError:
        # macOS TCC: reading ~/Downloads needs a per-app grant held by some app
        # in this process's ancestry — print the ancestry so the reader knows
        # which app to grant (Files and Folders only lists apps that have
        # ASKED; Full Disk Access accepts manual additions via its + button).
        print(f'FAIL: macOS denied reading {f} from this process chain:\n'
              f'    {process_chain()}\n'
              '    grant the outermost app Downloads access (System Settings → Privacy & '
              'Security; Full Disk Access takes manual additions where Files and Folders '
              f'shows nothing). The fetched json is stranded in ~/Downloads — move it '
              f'into {out_dir} by hand, or recapture from an already-granted Terminal:\n'
              f'    → run: corpus-yoga browser capture --provider claude --id {conv_id}'
              f'  # first front https://claude.ai/chat/{conv_id} in Safari',
              file=sys.stderr)
        return None
    return f'{conv_id}.json'



def asset_handles(conv_json):
    """The fetchable file handles one API capture names (issues/422): each files[]
    entry's best asset URL — the document original where one exists, else the
    image preview — with its file_name. Attachments carry their text inline
    (extracted_content) and name no asset URL; they are not handles."""
    out = []
    for m in conv_json.get('chat_messages', []):
        for f in (m.get('files') or []):
            url = ((f.get('document_asset') or {}).get('url')
                   or f.get('preview_url')
                   or (f.get('thumbnail_asset') or {}).get('url'))
            name = f.get('file_name')
            if url and name:
                out.append((url, name))
    return out


_LIBRARY = None   # (dir_for, dressing) once per run — set on the first claude capture


def _library():
    """The artifact library face, once per run (issues/421, issues/422): dir_for and the
    corpus dressing map, imported lazily so gemini sweeps never touch it."""
    global _LIBRARY
    if _LIBRARY is None:
        from library import dir_for, migration_note  # one authority (issues/421)
        from markdown_projection import corpus_index
        migration_note()
        dressing = {}
        md_root = tier.DATA / 'output' / 'markdown'
        if md_root.is_dir():
            dressing = {cid: f'{n:03d}-{stem.rsplit("/", 1)[-1].split("-", 1)[-1]}'
                        for n, stem, _title, cid in corpus_index(str(md_root))}
        _LIBRARY = (dir_for, dressing)
    return _LIBRARY


def deposit(url, name, lib_dir, notes):
    """One file fetched in the front claude.ai page and moved into the library directory under
    `name`, never over a file standing there; whether a regular file stands there after - a
    failed asset is a note, never a failed capture."""
    lib_rel = rel(lib_dir)
    print(f'  file: {name} ← {url} → {lib_rel}/')
    got = safari_fetch_asset(url, name)
    if isinstance(got, Refused):
        from library import CLAUDE, refusal_name, refusal_text
        lib_dir.mkdir(parents=True, exist_ok=True)
        (lib_dir / refusal_name(name)).write_text(refusal_text(CLAUDE + url, got.status, got.message,
                                                              time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())))
        notes.append(facts.phrase('file {name} not fetched - claude.ai answered {status} {message}',
                                  name=name, status=got.status, message=got.message or facts.phrase('nothing')))
        return False
    if got is None:
        notes.append(f'file {name}: no completed download arrived — fetch by hand: {url}')
        return False
    if (lib_dir / name).exists():
        notes.append(facts.phrase('file {name} not deposited - {held} stands at its name; the download stands at {download}',
                                  name=name, held=f'{lib_rel}/{name}', download=got))
        return False
    lib_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(got), lib_dir / name)
    # the count states verified deposits: a move that leaves no regular
    # file at the address is a note, never a success
    if (lib_dir / name).is_file():
        return True
    notes.append(f'file {name}: download arrived but no file stands at '
                 f'{lib_rel}/{name} — fetch by hand: {url}')
    return False


def complete_files(conv_id, api_dir):
    """A capture COMPLETES the conversation's record (issues/422): the JSON names the
    conversation's files - uploads, documents and images, and each revision of each file
    Claude handed over (issues/1247) - so the same visit fetches whatever the artifact library
    lacks and deposits it uuid-keyed, a handed-over revision at its own <stem>-v<n><ext>.
    The library gap is the work-list - a complete library costs nothing. Returns
    (fetched, not fetched, notes): a failed asset is a note and a count in the conversation's
    line, not a failed capture - the JSON is the record; the files are its belongings."""
    from library import file_request, handings_of, library_names, organization, placed
    j = api_dir / f'{conv_id}.json'
    if not j.is_file():
        return 0, 0, []
    conversation = json.loads(j.read_text())
    handles = asset_handles(conversation)
    dir_for, dressing = _library()
    lib_dir = dir_for(conv_id, dressing.get(conv_id, ''))
    names = library_names(lib_dir if lib_dir.is_dir() else None)
    lacking = [(placing.own, placing.handing.uuid) for placings in placed(handings_of(conversation, True), names).values()
               for placing in placings if placing.wanted and placing.handing.uuid is not None]
    fetched, asked, notes = 0, 0, []
    for url, name in handles:
        if not (lib_dir / name).exists():
            asked += 1
            fetched += deposit(url, name, lib_dir, notes)
    org = organization() if lacking else None
    if org is None:
        if not lacking:
            return fetched, asked - fetched, notes
        notes.append(facts.phrase('{n} revision(s) handed over not fetched - no fetch has recorded the organization that serves them; {command} records it',
                                  n=len(lacking), command=spell.line('browser', 'fetch', provider='claude')))
        return fetched, asked - fetched + len(lacking), notes
    for own, uuid in lacking:
        asked += 1
        fetched += deposit(file_request(org, uuid), own, lib_dir, notes)
    return fetched, asked - fetched, notes
