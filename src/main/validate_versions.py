"""
Validate one JSON file against versioned schemas, one log and one verdict record per
datum-version pair. The record (src/main/validation_verdict.py, issues/701) is what every reader reads - the
skip path here, the matrix, the audit, the stage's survey; the log is the inspection's
grist and no reader parses it.

Two faces:
  <input_file> <schema_dir> <log_dir> <label>          every version in the
      directory, then the family roll-up: status summary and matrix.md.
  --pair <input_file> <schema_file> <log_dir> <label>  exactly one pair — the
      dispatchable atom (issues/395): quiet, writes (or skips) that pair's log only.
"""

import glob
import re
import hashlib
import os
import sys
from datetime import datetime
from pathlib import Path

from validate import fault, lines
from validate_inspection import inspect_failure
from validation_matrix import family_root, write_matrix
import validation_verdict as verdict
import tier  # the repository root, which corpus-yoga hands every run (issues/1173)

REPO = tier.REPO


def _digest(path):
    """sha256 of the file's bytes — the content key (issues/367): identical bytes are
    current from any tree; clocks are labels, never ordering."""
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _record_current(log_out, input_digest, schema_digest):
    """True iff the verdict record beside the log judges exactly this datum × schema BY
    CONTENT: its two digests. No clock is consulted, so a fresh worktree's birth-mtimes
    cannot fake staleness (issues/367). A log with no record - one written before issues/701 - is
    not current and revalidates once, the stated migration cost. The record IS the
    memoisation."""
    log_dir, version = os.path.dirname(log_out), os.path.splitext(os.path.basename(log_out))[0]
    return verdict.current(verdict.read(verdict.path_for(log_dir, version)), input_digest, schema_digest)


def _validate_one(input_file, schema_path, log_out, input_digest):
    """Validate the pair and write its log; returns the verdict record. The log's
    first lines are the contract every reader relies on: stamp, datum line and
    schema line (each ending 'sha256 <digest>'), then the verdict."""
    input_bytes = os.path.getsize(input_file)
    schema_bytes = os.path.getsize(schema_path)
    schema_digest = _digest(schema_path)

    with open(input_file, 'rb') as fh:
        input_lines = fh.read().count(b'\n')

    found = fault(input_file, schema_path)
    result = lines(found)
    body = list(result)
    if result[0] != 'Valid!':
        # The failure inspection is part of the log, one author (issues/396); an
        # inspection crash must not cost the verdict already in hand.
        try:
            body += inspect_failure(input_file, schema_path, result)
        except Exception as e:  # noqa: BLE001 — any inspection failure is non-fatal
            body.append(f'(inspection failed: {e})')

    at = datetime.now().astimezone().replace(microsecond=0).isoformat()
    with open(log_out, 'w') as f:
        f.write(at + '\n')
        f.write(f'{input_file}: {input_lines} lines, {input_bytes} bytes · sha256 {input_digest}\n')
        f.write(f'{schema_path}: {schema_bytes} bytes · sha256 {schema_digest}\n')
        for line in body:
            f.write(line + '\n')
    # the verdict as data, beside the log, the one thing a reader reads (issues/701)
    written = verdict.write(os.path.dirname(log_out), os.path.splitext(os.path.basename(log_out))[0],
                            os.path.realpath(input_file), input_digest, input_bytes, input_lines,   # the file, not a link to it
                            schema_path, schema_digest, found is None, result[0], at,
                            found['path'] if found else None, found['schema'] if found else None, found['rule'] if found else None,
                            found['holds'] if found else None)
    record = verdict.read(written)
    assert record is not None, written
    return record


def validate_pair(input_file, schema_path, log_dir, label):
    """The single-pair face (issues/395): one datum, one schema version, one log —
    the dispatchable atom. Quiet: a current log is a task already done, and
    every verdict is stated by the family roll-up (directory face) afterwards.
    label is carried for the contract's symmetry; the log needs no label."""
    del label
    os.makedirs(log_dir, exist_ok=True)
    version = os.path.splitext(os.path.basename(schema_path))[0]
    log_out = os.path.join(log_dir, f'{version}.log')
    input_digest = _digest(input_file)
    if _record_current(log_out, input_digest, _digest(schema_path)):
        return
    _validate_one(input_file, schema_path, log_out, input_digest)


def validate_versions(input_file, schema_dir, log_dir, label):
    """The directory face: the datum against its family's LATEST version - the
    latest version is the schema, the rest is history (issues/557) - one log, one verdict.
    Older vN.log files a previous run left beside it are history too: nothing
    here reads or writes them."""
    os.makedirs(log_dir, exist_ok=True)
    schemas = sorted(glob.glob(os.path.join(schema_dir, 'v*.json')),
                     key=lambda f: [int(x) for x in re.findall(r'\d+', os.path.basename(f))])
    if not schemas:
        print(f'  {label}: no versioned schemas found in {schema_dir}', file=sys.stderr)
        return
    schema_path = schemas[-1]
    version = os.path.splitext(os.path.basename(schema_path))[0]
    family = os.path.basename(os.path.normpath(schema_dir))   # each line names it: one datum is judged by several (issues/1277)
    log_out = os.path.join(log_dir, f'{version}.log')
    input_digest = _digest(input_file)
    ran = False
    if _record_current(log_out, input_digest, _digest(schema_path)):
        record = _record(log_out)      # current: the digests agree and the fault's fields are held
        note = ' (current - skipped)'
    else:
        record = _validate_one(input_file, schema_path, log_out, input_digest)
        ran = True
        note = ''
    superseding = None
    if record['verdict'] != 'valid':
        import corpus   # the held item's standing; read only where its held copy fails
        held = corpus.held_unit(Path(input_file))
        superseding = corpus.superseded(held) if held is not None else None
    if record['verdict'] == 'valid':
        print(f'  {label}: {family} validates at {version}{note}')
    else:
        # the atom names the fault (issues/952): its subject first, then the fault's path, the
        # rule it fails, what the datum held there (issues/1141), the schema node and the log
        # that holds the whole, each a fact beneath. A held copy a passing staged copy supersedes
        # fails as its own, and its item stands valid: no atom (issues/1233).
        if superseding is None:
            print(f'  FAIL: {label}: {family} does not validate at latest {version}{note}')
        else:
            print(f'  {label}: {family} does not validate at latest {version}{note} - superseded by its staged copy: {superseding}')
        for key, said in (('path', 'path'), ('rule', 'rule'), ('holds', 'holds'), ('schema_path', 'schema')):
            if record.get(key):
                print(f'    {said}: {record[key]}')
        print(f'    log: {_said(log_out)}')

    # Validation owns the datum's machine-local matrix: re-render matrix.md from the
    # records just written, so it can never lag them. The datum dir is the parent of the
    # 'validation' component of log_dir (which may nest further, e.g. projects/<uuid>).
    # Announce it only when something was (re)validated — an all-current datum's
    # matrix is unchanged and its path is not news.
    p = Path(log_dir).resolve()
    while p.name != 'validation' and p != p.parent:
        p = p.parent
    if p.name == 'validation':
        mfile = write_matrix(p.parent, family_root(Path(schema_dir).resolve()))
        if mfile and ran:
            print(f'  matrix: {os.path.relpath(mfile)}')


def _record(log_out):
    """The current record beside the log."""
    log_dir, version = os.path.dirname(log_out), os.path.splitext(os.path.basename(log_out))[0]
    record = verdict.read(verdict.path_for(log_dir, version))
    assert record is not None, log_out   # current implies a record
    return record


def _said(log_out) -> str:
    """The log's path as an atom says it: relative to the repository where it lies within it."""
    repo = str(REPO)
    whole = os.path.abspath(log_out)
    return os.path.relpath(whole, repo) if whole.startswith(repo + os.sep) else log_out


if __name__ == '__main__':
    if len(sys.argv) == 6 and sys.argv[1] == '--pair':
        validate_pair(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
    elif len(sys.argv) == 5 and sys.argv[1] != '--pair':
        validate_versions(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        print(f'Usage: {sys.argv[0]} <input_file> <schema_dir> <log_dir> <label>')
        print(f'       {sys.argv[0]} --pair <input_file> <schema_file> <log_dir> <label>')
        sys.exit(1)
