"""
api.py - the claude mechanism of the browser capture: a conversation's JSON fetched
from the claude.ai API through Safari, and the conversation's record completed with
the files the JSON names (issues/422), deposited into the stage beside it (issues/1300). Called by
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



def deposit(url, name, lib_dir, refused_dir, notes, size=None):
    """One file fetched in the front claude.ai page and moved into the conversation's staged
    directory of its species under `name`, never over a file standing there, or claude.ai's
    refusal of it written into the conversation's staged refusal directory where the refusal is an answer
    that settles it; whether a regular file
    stands there after - a failed asset is a note, never a failed capture. Where the record gives the
    file's `size`, a file of another is not it, and is kept out as a refusal is (issues/1274); a
    name ending in .preview takes the format its bytes declare, and is asked for under the upload's own:
    Safari may add a format to a name that ends in none."""
    from library import PREVIEW, SETTLING, image_format
    lib_rel = rel(lib_dir)
    print(f'  file: {name} ← {url} → {lib_rel}/')
    got = safari_fetch_asset(url, name.removesuffix(PREVIEW))
    if isinstance(got, Refused) and got.status not in SETTLING:
        notes.append(facts.phrase('file {name} not fetched - claude.ai answered {status} {message}, which may pass; the next capture asks again',
                                  name=name, status=got.status, message=got.message or facts.phrase('nothing')))
        return False
    if isinstance(got, Refused):
        from library import CLAUDE, refusal_file, refusal_text
        refused_dir.mkdir(parents=True, exist_ok=True)
        (refused_dir / refusal_file(name)).write_text(refusal_text(CLAUDE + url, got.status, got.message,
                                                                   time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())))
        notes.append(facts.phrase('file {name} not fetched - claude.ai answered {status} {message}',
                                  name=name, status=got.status, message=got.message or facts.phrase('nothing')))
        return False
    if got is None:
        notes.append(f'file {name}: no completed download arrived — fetch by hand: {url}')
        return False
    served = got.stat().st_size
    if size is not None and served != size:
        from library import CLAUDE, refusal_file, refusal_text
        refused_dir.mkdir(parents=True, exist_ok=True)
        answered = facts.phrase('a file of {served} bytes, where the record says {size}', served=served, size=size)
        (refused_dir / refusal_file(name)).write_text(refusal_text(CLAUDE + url, 200, answered, time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())))
        notes.append(facts.phrase('file {name} not deposited - {url} served {answered}; the download stands at {download}',
                                  name=name, url=url, answered=answered, download=got))
        return False
    if name.endswith(PREVIEW):
        name += image_format(got.read_bytes())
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
    Claude handed over (issues/1247) - so the same visit fetches whatever the stores and the stage
    lack and deposits it in the stage, in the store of its species, uuid-keyed - an upload under
    uploaded-file, its preview where claude.ai does not serve the original (issues/1274), a revision Claude presented under presented-file at its own <stem>-v<n><ext>,
    claude.ai's answer to a refused one under download-refusal - for corpus-yoga browser promote to take
    into data/input (issues/1300). library.fetches is the work-list, the one the capture's offer
    names - a complete store costs nothing, and an upload the record gives no route to is a note.
    Returns (fetched, not fetched, notes): a failed asset is a note and a count in the
    conversation's line, not a failed capture - the JSON is the record; the files are its
    belongings."""
    from library import INPUT, PREVIEW, REFUSED, UPLOADED, fetches, handings_of, organization, reading, refusal_file, species_dir
    j = api_dir / f'{conv_id}.json'
    if not j.is_file():
        return 0, 0, []
    conversation = json.loads(j.read_text())
    read = reading(conv_id, '', handings_of(conversation, True), captured=INPUT, staged=tier.STAGE_INPUT, record=conversation)
    unaddressed = [placing for placing in read.wanted() if placing.handing.uuid is not None]
    org = organization() if unaddressed or any(upload.served for upload in read.uploads_lacking()) else None
    refused_dir = species_dir(read.staged, REFUSED, conv_id)
    notes: list[str] = []
    work = fetches(read, org)
    uploads = {upload.name: upload for upload in read.uploads_lacking()}
    fetched = 0
    for url, name, directory in work:
        upload = uploads.get(name) if directory.parent.name == UPLOADED else None
        done = deposit(url, name, directory, refused_dir, notes, upload.size if upload is not None and upload.preview else None)
        fetched += done
        # an original claude.ai does not serve: its preview, under a name that says it is one, unless held
        if not done and upload is not None and upload.preview and read.preview_held(upload) is None and (refused_dir / refusal_file(name)).is_file():
            deposit(upload.preview, name + PREVIEW, directory, refused_dir, notes)
    missed = len(work) - fetched
    for upload in read.uploads_unrouted():
        notes.append(facts.phrase('upload {name} not fetched - the record gives no route to it', name=upload.name))
        missed += 1
    unserved = [upload for upload in read.uploads_lacking() if upload.routed and upload.address(org) is None]
    if unserved:
        notes.append(facts.phrase('{n} upload(s) not fetched - no fetch has recorded the organization that serves them; {command} records it',
                                  n=len(unserved), command=spell.line('browser', 'fetch', provider='claude')))
        missed += len(unserved)
    if org is None and unaddressed:
        notes.append(facts.phrase('{n} revision(s) handed over not fetched - no fetch has recorded the organization that serves them; {command} records it',
                                  n=len(unaddressed), command=spell.line('browser', 'fetch', provider='claude')))
        missed += len(unaddressed)
    return fetched, missed, notes
