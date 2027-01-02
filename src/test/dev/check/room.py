"""room.py - the dev gate's checks of the statuses: the facts printer, the room report, drafters, providers and the forge."""
import ast
import csv
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from gate import (
    planted_clone,
    planted_environment,
    GATE_FILES,
    CLI,
    PLAIN_PHRASE_REMEDY,
    REPO_ROOT,
    SRC,
    check,
)
from beyond import program_of
from member import members
import cli
import send
import tier
import offer as cli_offer


def _venv_lacking(folder: Path, name: str) -> Path:
    """A stand-in venv whose python is this one, but for the metadata of one distribution, which
    it says the venv lacks."""
    (folder / 'bin').mkdir(parents=True)
    (folder / 'bin' / 'activate').write_text('')
    python = folder / 'bin' / 'python'
    python.write_text(f"#!/bin/bash\ncase \"$*\" in *\"m.version('{name}')\"*) exit 1 ;; esac\nexec {sys.executable} \"$@\"\n")
    python.chmod(0o755)
    return folder


@check(tier='code', on=['src/main/cli/status', 'src/main/cli/pipeline', 'src/main/requirement.sh'],
       says=('status.missing_requirement_offers_satisfy', 'status.prerequisite_said_once', 'pipeline.missing_requirement_refused_unasked'))
def check_missing_requirement(run) -> None:
    """Where the venv lacks a requirement, bare status offers corpus-yoga status satisfy under now:
    MUST: for it, said once - pyright and antlr4-tools by the requirements row alone - and offers
    it for java and for the claude CLI, each by its own row, where which finds none; and corpus-yoga pipeline run refuses, naming
    the satisfy, before it runs anything - neither asking PyPI nor changing the venv
    (issues/1293). Held over a stand-in venv lacking jsonschema, pyright's and antlr4's programs,
    with a path holding every command but java and claude, the run's one item named so that, past its
    tooling, it fails at once."""
    import tempfile
    import yaml
    found: dict = {}
    with tempfile.TemporaryDirectory() as scratch:
        venv, clone = _venv_lacking(Path(scratch) / 'venv', 'jsonschema'), planted_clone(Path(scratch))   # a worktree is offered no satisfy (issues/1439)
        env = {**{name: value for name, value in planted_environment().items() if name != 'PYTHONPATH' and not name.startswith('CORPUS_YOGA_')},
               'CORPUS_YOGA_NO_SEND': '1', 'CORPUS_YOGA_VENV': str(venv), 'CORPUS_YOGA_ROOT': str(clone)}
        without = Path(scratch) / 'without'
        without.mkdir()
        for folder in os.environ.get('PATH', '').split(os.pathsep):
            for command in sorted(Path(folder).iterdir()) if folder and Path(folder).is_dir() else []:
                if command.name not in ('java', 'claude') and not (without / command.name).exists():
                    (without / command.name).symlink_to(command)
        report = subprocess.run([str(clone / 'corpus-yoga'), 'status'], capture_output=True, text=True,
                                env={**env, 'PATH': str(without)}, cwd=clone, timeout=300).stdout
        try:
            loaded = yaml.safe_load(report)
        except yaml.YAMLError:
            loaded = None
        loaded = loaded if isinstance(loaded, dict) else {}
        found['row'] = (loaded.get('python requirements') or {}).get('requirements installed')
        satisfying = (((loaded.get('now') or {}).get('MUST') or {}).get('corpus-yoga status satisfy') or {}).get('would satisfy')
        found['satisfies'] = sorted(satisfying) if isinstance(satisfying, dict) else []
        found['tools'] = sorted(loaded.get('tools') or {})
        ran = subprocess.run([str(clone / 'corpus-yoga'), 'pipeline', 'run', 'export', 'no-such-item'], capture_output=True, text=True,
                             env=env, cwd=clone, timeout=300)
        found['exit'], found['said'] = ran.returncode, ran.stdout + ran.stderr
        found['venv'] = sorted(p.relative_to(venv).as_posix() for p in venv.rglob('*'))
    offered = 'jsonschema' in str(found.get('row')) and 'requirements installed' in found.get('satisfies', [])
    run('status: a requirement the venv lacks is offered under now: MUST: as corpus-yoga status satisfy', offered,
        None if offered else f"it says {found.get('row')!r}, and corpus-yoga status satisfy under now: MUST: would satisfy {found.get('satisfies')}",
        check='status.missing_requirement_offers_satisfy')
    once = found.get('tools') == ['claude', 'java'] and found.get('satisfies') == ['claude', 'java', 'requirements installed']
    run('status: each missing prerequisite is said once - a requirement by the requirements row alone, java and the claude CLI each by its own row', once,
        None if once else f"tools: says {found.get('tools')}, and corpus-yoga status satisfy would satisfy {found.get('satisfies')}",
        check='status.prerequisite_said_once')
    said = found.get('said', '')
    refused = (found.get('exit') != 0 and re.search(r'lacks (\S+ )*jsonschema( \S+)* - \./corpus-yoga status satisfy installs src/requirements\.txt', said) is not None
               and 'pip install' not in said
               and found.get('venv') == ['bin', 'bin/activate', 'bin/python'])
    run('pipeline: a run whose venv lacks a requirement refuses, naming corpus-yoga status satisfy, and installs nothing', refused,
        None if refused else f"it exits {found.get('exit')}, the venv holding {found.get('venv')}, and opens {said[:1500]!r}",
        check='pipeline.missing_requirement_refused_unasked')


def _programs_declared() -> dict[str, list[str]]:
    """Each program a declaration under src/main runs - the first word of each entry of its x and
    of each send's runs, past env and its -u, where that word is a bare command name - with the
    declarations that run it."""
    out: dict[str, list[str]] = {}
    for path in sorted((SRC / 'main').rglob('*.json')):
        try:
            declared = json.loads(path.read_text())
        except ValueError:
            continue
        if not isinstance(declared, dict):
            continue
        given = declared.get('sends')
        sends: dict = given if isinstance(given, dict) else {}
        named = [entry for entry in declared.get('x') or [] if isinstance(entry, str)]
        named += [send['runs'] for send in sends.values() if isinstance(send, dict) and isinstance(send.get('runs'), str)]
        for entry in named:
            program = program_of(entry)
            if program:
                out.setdefault(program, []).append(path.relative_to(REPO_ROOT).as_posix())
    return out


@check(tier='code', on=['src/main', 'rsc/machine/tool.csv'],
       says=('tool.each_program_has_a_row', 'tool.each_row_is_run', 'tool.row_is_well_formed', 'tool.each_row_says_what_it_disturbs', 'tool.what_disturbs_is_the_verbs_own'))
def check_tool_table(run) -> None:
    """rsc/machine/tool.csv holds a row for every program a declaration runs, and only for those:
    who provides it, and, for one the machine or macOS provides, what is lost without it and the
    command a reader types to install it (issues/1293); and what each disturbs of what is in use on
    the machine, or `nothing`, by which a worktree is refused the acts that run it (issues/1439)."""
    held = REPO_ROOT / 'rsc' / 'machine' / 'tool.csv'
    table = list(csv.DictReader(held.open(newline=''))) if held.is_file() else []
    rows = {row['program']: row for row in table}
    declared = _programs_declared()
    unlisted = {program: sorted(set(paths)) for program, paths in sorted(declared.items()) if program not in rows}
    run('tool: every program a declaration runs has a row in rsc/machine/tool.csv', not unlisted,
        None if not unlisted else f'no row for {unlisted}', check='tool.each_program_has_a_row')
    unrun = sorted(program for program in rows if program not in declared)
    run('tool: every row of rsc/machine/tool.csv is a program a declaration runs', not unrun,
        None if not unrun else f'no declaration runs {unrun}', check='tool.each_row_is_run')
    malformed = []
    for row in table:
        provided = row['provided']
        if provided not in ('machine', 'macos', 'venv', 'repository', 'act'):
            malformed.append(f"{row['program']}: provided by {provided!r}")
        elif provided in ('machine', 'macos'):
            if row['missing'] not in ('bad', 'todo', 'info') or not row['without']:
                malformed.append(f"{row['program']}: missing {row['missing']!r}, without {row['without']!r}")
            elif (row['missing'] != 'info') != row['remedy'].startswith('brew install '):
                malformed.append(f"{row['program']}: a row offering an act names brew install, and only it - {row['remedy']!r}")
        elif any(row[column] for column in ('missing', 'version', 'remedy', 'without')):
            malformed.append(f"{row['program']}: provided by {provided}, it is said nowhere, so holds nothing more")
    run('tool: each row says who provides the program, and what a missing one loses and how to install it', not malformed,
        None if not malformed else '; '.join(malformed), check='tool.row_is_well_formed')
    unsaid = sorted(row['program'] for row in table if not row.get('disturbs'))
    run('tool: each row says what the program disturbs of what is in use on the machine, or nothing', bool(table) and not unsaid,
        None if table and not unsaid else f'{unsaid} say nothing of it, so a worktree would run them', check='tool.each_row_says_what_it_disturbs')
    disturbing = {row['program'] for row in table if row.get('disturbs') not in (None, '', 'nothing')}
    shared = sorted(f'{path} runs {program}' for program, paths in declared.items() if program in disturbing
                    for path in set(paths) if Path(path).stem == Path(path).parent.name)
    run('tool: a program that disturbs what is in use is declared by each verb that runs it, never by the noun for all its verbs', not shared,
        None if not shared else f'{"; ".join(shared)}, which no verb is refused for', check='tool.what_disturbs_is_the_verbs_own')


@check(tier='code', on=['src/main/cli', 'src/main/source.py', 'src/main/reference/reference.py'],
       says=('source.each_reader_declares_its_source', 'source.date_is_said', 'source.reference_fetch_is_dated'))
def check_outside_sources(run) -> None:
    """Bare corpus-yoga status says when each outside source was last fetched or captured, or never (issues/1407):
    a verb that writes beneath fetch or stage/data/input declares its source, so that a new one
    cannot be forgotten; the date is the newest its records hold, held or staged; and corpus-yoga
    reference fetch dates its read. Over planted roots, with nothing sent."""
    import contextlib
    import importlib.util
    import io
    import tempfile
    from unittest import mock
    undeclared = []
    for path in sorted(CLI.glob('*/*.json')):
        declared = json.loads(path.read_text())
        if any(written.startswith(('fetch/', 'stage/data/input')) for written in declared.get('w', [])) and 'source' not in declared:
            undeclared.append(f'{path.parent.name} {path.stem}')
    run('source: every verb that writes what it reads from outside declares its source', not undeclared,
        None if not undeclared else f'{", ".join(undeclared)}: declare source - the record that dates the read, or what shows that one is owed',
        check='source.each_reader_declares_its_source')

    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        env = {**os.environ, 'CORPUS_YOGA_VENV': str(root / 'none'), 'CORPUS_YOGA_DEV_GATE': str(root), 'PYTHONPATH': str(REPO_ROOT / 'src' / 'main')}
        (root / 'rows').write_text('')
        report = subprocess.run([sys.executable, str(CLI / 'status' / 'report.py'), 'report', str(root / 'rows'), '0'], capture_output=True, text=True, env=env, cwd=REPO_ROOT)
        said = importlib.import_module('facts').load(report.stdout) if report.returncode == 0 else {}
        section = said.get('outside sources')
        listed = sorted(section) if isinstance(section, dict) else section
        commands = ['corpus-yoga browser fetch --provider claude', 'corpus-yoga browser fetch --provider gemini',
                    'corpus-yoga export capture --manifest <file>', 'corpus-yoga forge capture', 'corpus-yoga reference fetch']
        try:
            last_read = importlib.import_module('source').last_read
        except ModuleNotFoundError:
            last_read = None
        wrong = None if listed == commands else f'the report lists {listed}'
        if last_read is not None and wrong is None:
            fetch, held, staged = root / 'fetch', root / 'held', root / 'staged'
            unread = last_read(fetch, (held, staged))
            for at, address, text in ((fetch, 'claude chat listing.json', '{"fetched": "2026-01-02T030405Z"}'), (fetch, 'reference mcp fetched.csv', ''),
                                      (held, 'github forge gh-CLI 2026-01-03T000000Z issues.json', ''), (staged, 'github forge gh-CLI 2026-01-04T000000Z issues.json', ''),
                                      (held, 'claude chat bulk-export data-x manifest.json', '{"created_at": "2026-01-05T06:07:08+00:00"}')):
                path = at.joinpath(*address.split())
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
            read = last_read(fetch, (held, staged))
            want = dict(zip(commands, ('fetched on 2026-01-02', 'never', 'captured on 2026-01-05', 'captured on 2026-01-04', 'fetched at a date its record does not hold - the next one is dated')))
            wrong = f'with nothing read it says {unread}' if set(unread.values()) != {'never'} else f'it says {read}' if read != want else None
        run('source: bare corpus-yoga status says when each outside source was last fetched or captured, by its command, or never', wrong is None, wrong, check='source.date_is_said')

        spec = importlib.util.spec_from_file_location('reference_noun', REPO_ROOT / 'src' / 'main' / 'reference' / 'reference.py')
        assert spec is not None and spec.loader is not None
        reference = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reference)
        with mock.patch.object(reference, 'FETCH', root), mock.patch.object(reference, 'projects', lambda: []), contextlib.redirect_stdout(io.StringIO()):
            reference.fetch()
        record = root / 'fetched.json'
        dated = record.is_file() and re.fullmatch(r'\d{4}-\d\d-\d\dT\d{6}Z', json.loads(record.read_text())['fetched']) is not None
    run('source: corpus-yoga reference fetch records when it read upstream', dated,
        None if dated else 'it leaves no fetched.json holding a stamp', check='source.reference_fetch_is_dated')


@check(tier='code', on=['src/main/cli/status'], says=('status.claude_cli_said_as_a_tool',))
def check_status_claude_cli(run) -> None:
    """The full status says, under tools, the claude CLI that corpus-yoga browser capture starts
    to take each claude.ai Doc: its version and where which finds it, where the path holds one;
    where it holds none, that a Doc cannot be taken, brew install --cask claude-code its remedy
    (issues/1291, issues/1293). Held over two runs of the full report, the path planted - a
    stand-in claude first, then every command the path holds but claude."""
    import tempfile
    import yaml
    said = {}
    with tempfile.TemporaryDirectory() as scratch:
        standing, without = Path(scratch) / 'standing', Path(scratch) / 'without'
        standing.mkdir()
        without.mkdir()
        stand_in = standing / 'claude'
        stand_in.write_text('#!/bin/sh\necho "9.9.9 (Claude Code)"\n')
        stand_in.chmod(0o755)
        for folder in os.environ.get('PATH', '').split(os.pathsep):
            for command in sorted(Path(folder).iterdir()) if folder and Path(folder).is_dir() else []:
                if command.name != 'claude' and not (without / command.name).exists():
                    (without / command.name).symlink_to(command)
        for case, path in (('standing', f'{standing}{os.pathsep}{os.environ.get("PATH", "")}'), ('without', str(without))):
            env = {**os.environ, 'CORPUS_YOGA_NO_SEND': '1', 'PATH': path}
            report = subprocess.run([str(REPO_ROOT / 'corpus-yoga'), 'status', '--show-all'], capture_output=True, text=True,
                                    env=env, cwd=REPO_ROOT, timeout=300).stdout
            try:
                loaded = yaml.safe_load(report)
            except yaml.YAMLError:
                loaded = None
            said[case] = ((loaded or {}).get('tools') or {}).get('claude') if isinstance(loaded, dict) else None
    want = {'standing': {'installed': f'9.9.9 (Claude Code) at {stand_in}'},
            'without': {'installed': 'no - corpus-yoga browser capture cannot take a claude.ai Doc'}}
    whole = said == want
    run('status: tools say the claude CLI, by which, and that a Doc cannot be taken without it', whole,
        None if whole else f'it says {said}, where {want}', check='status.claude_cli_said_as_a_tool')


@check(tier='code', on=['corpus-yoga'], says=(
    'cli.a_command_keeps_the_mac_awake',
))
def check_command_keeps_awake(run) -> None:
    """A command keeps the Mac awake from its start to its end, and the screen free to turn off
    (issues/1461): the launcher starts caffeinate -i on the very process the command becomes, so
    that however it ends the hold ends with it. Held with a stand-in caffeinate first on the path,
    which says the arguments and the streams it was given, and the process it was to wait on; and
    with a path that holds none, where the command says the same and ends the same."""
    import tempfile
    with tempfile.TemporaryDirectory() as scratch:
        room, said = Path(scratch), Path(scratch) / 'said'
        standing, without = room / 'standing', room / 'without'
        interpreter = room / 'venv' / 'bin' / 'python'
        for folder in (standing, without, interpreter.parent):
            folder.mkdir(parents=True)
        for folder in os.environ.get('PATH', '').split(os.pathsep):
            for command in sorted(Path(folder).iterdir()) if folder and Path(folder).is_dir() else []:
                if command.name != 'caffeinate' and not (without / command.name).exists():
                    (without / command.name).symlink_to(command)
        stand_in = standing / 'caffeinate'
        stand_in.write_text('#!/bin/bash\nheld=apart\nfor stream in 0 1 2; do [[ /dev/fd/$stream -ef /dev/null ]] || held=shared; done\n'
                            f'echo "$* $held" > {said}.part && mv {said}.part {said}\n')
        # the venv's python stands in too: it says its shell's process, which the launcher became, waits
        # for the hold to have been said, and ends at a status of its own
        interpreter.write_text(f'#!/bin/bash\necho "ran $PPID"\nif [[ -d {room}/hold ]]; then\n'
                               f'  for ((i = 0; i < 100; i++)); do [[ -f {said} ]] && break; sleep 0.05; done\nfi\nexit 7\n')
        for script in (stand_in, interpreter):
            script.chmod(0o755)
        why = []
        for case, path in (('held', f'{standing}{os.pathsep}{os.environ.get("PATH", "")}'), ('unheld', str(without))):
            if case == 'held':
                (room / 'hold').mkdir()
            env = {**os.environ, 'CORPUS_YOGA_VENV': str(room / 'venv'), 'PATH': path}
            with subprocess.Popen([str(REPO_ROOT / 'corpus-yoga'), 'status'], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, env=env, cwd=REPO_ROOT) as process:
                out, err = process.communicate(timeout=60)
            if (out, err, process.returncode) != (f'ran {process.pid}\n', '', 7):
                why.append(f'{case}: it says {(out + err).strip()[:160]!r} and exits {process.returncode}, where the command says ran {process.pid} and exits 7')
            if case == 'held':
                (room / 'hold').rmdir()
                hold, want = said.read_text().strip() if said.is_file() else 'nothing', f'-i -w {process.pid} apart'
                if hold != want:
                    why.append(f'caffeinate was given {hold!r}, where {want!r} holds the Mac for the command and none of its streams')
    run('cli: a command keeps the Mac awake until it ends, and runs the same where nothing can', not why,
        '; '.join(why) or None, check='cli.a_command_keeps_the_mac_awake')


@check(tier='code', on=['src/main/cli', 'src/main/facts.py', 'src/main/standing.py', 'src/main/corpus.py', 'src/main/metamodel/metamodel.py', 'src/main/browser/audit.py'], says=(
    'cli.bare_suggests_and_runs_nothing',
    'cli.no_send_flag',
    'environment.names_carry_the_prefix',
    'phrase.each_is_said',
    'report.gives_no_verdict_on_itself',
    'report.every_standing_noun_ends_on_now',
    'report.now_is_the_fold',
    'report.fail_is_the_findings',
    'report.rows_are_keyed_by_subject',
    'report.says_what_the_nouns_say',
    'report.shows_every_status_whole',
    'status.lines_load_as_yaml',
    'status.pipeline_says_declarations_and_units',
    'status.remedy_names_a_command',
    'status.room_round_trip_holds_no_pair',
    'status.value_holds_no_pair',
))
def check_status_facts(run) -> None:
    """Every noun's bare status is its facts as YAML: read once, in the full report, corpus-yoga
    status --show-all, which runs each standing noun as the reader runs it, with sends refused, and
    holds its whole status (issues/1131), what it prints loads as one mapping - the lines are
    the data - and the usage line the CLI appends is one of its pairs. A key that stands
    twice in one mapping is refused, where YAML's own reader keeps the last in silence, and a list holds only scalars: a dash means a bare value, and a collection of
    named things is a mapping keyed by their names. And a remedy the reader types names a command: every Command a status
    constructs from a literal is a corpus-yoga command the CLI declares, with a verb it
    has, or a standard tool - read from the constructor's call sites, so a remedy a rare
    state alone would say is held before that state."""
    import subprocess
    import importlib
    status_facts = importlib.import_module('facts')
    try:
        import yaml
    except ModuleNotFoundError:
        run('status: a YAML reader arbitrates the statuses', False,
            'PyYAML is not in the venv - it is in src/requirements.txt: corpus-yoga status satisfy',
            check='status.lines_load_as_yaml')
        return

    class Strict(yaml.SafeLoader):
        pass

    def mapping_without_duplicates(loader, node, deep=False):
        keys = [loader.construct_object(key, deep=deep) for key, _value in node.value]
        twice = sorted({str(key) for key in keys if keys.count(key) > 1})
        if twice:
            raise yaml.constructor.ConstructorError(None, None, f'the key {twice[0]!r} stands twice in one mapping', node.start_mark)
        return loader.construct_mapping(node, deep)

    Strict.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping_without_duplicates)

    def listed_structure(node, path: str = '') -> str | None:
        """Where a list in the loaded facts holds something that is not a scalar; None where none does."""
        if isinstance(node, dict):
            for key, value in node.items():
                found = listed_structure(value, f'{path}/{key}' if path else str(key))
                if found is not None:
                    return found
        elif isinstance(node, list):
            return path if any(isinstance(item, (dict, list)) for item in node) else None
        return None

    def named_nothing(node, path: str = '') -> str | None:
        """Where a key of the loaded facts is `stands`; None where none is."""
        if isinstance(node, dict):
            for key, value in node.items():
                here = f'{path}/{key}' if path else str(key)
                if key == 'stands':
                    return here
                found = named_nothing(value, here)
                if found is not None:
                    return found
        return None

    declared = {c['command'] for c in cli.commands()}
    STANDARD = {'rm', 'mv', 'cp', 'ln', 'git', 'gh', 'brew', 'echo', 'mkdir', 'open', 'pip', 'unset'}

    def no_command(words: list[str]) -> str | None:
        """Why the words name no command a reader types; None where they name one."""
        if words[0] == 'corpus-yoga':
            if len(words) > 1 and words[1] not in declared:
                return f'`corpus-yoga {words[1]}` is no declared command'
            if len(words) > 2 and not words[2].startswith(('-', '<')):
                verbs = set(cli.subcommands_of(words[1]))
                if verbs and words[2] not in verbs:
                    return f'`corpus-yoga {words[1]} {words[2]}` - its verbs are {sorted(verbs)}'
            return None
        if words[0] not in STANDARD:
            return f'`{words[0]}` is neither corpus-yoga nor a standard tool - a path is not a command a reader types'
        return None
    for path in sorted((SRC / 'main').rglob('*.py')):
        for node in ast.walk(ast.parse(path.read_text())):
            if not (isinstance(node, ast.Call) and node.args
                    and (getattr(node.func, 'attr', None) == 'Command' or getattr(node.func, 'id', None) == 'Command')):
                continue
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                literal, whole = first.value, True
            elif isinstance(first, ast.JoinedStr) and first.values and isinstance(first.values[0], ast.Constant):
                literal, whole = str(first.values[0].value), False   # the head of an f-string: its tail is computed
            else:
                continue                  # computed elsewhere: a row's remedy, a field
            words = literal.split()
            if not whole and not literal.endswith(' '):
                words = words[:-1]        # the last word runs into the computed part
            if not words:
                continue
            words[0] = words[0].removeprefix('./')      # ./corpus-yoga names this tree's code
            why = no_command(words)
            run(f'remedy: {path.relative_to(REPO_ROOT)}:{node.lineno} names a command a reader types', why is None, why,
                check='status.remedy_names_a_command')

    # The status report's rows carry their commands as columns (issues/763): the same
    # judgement over each `todo` and `bad` call's command arguments, where they are literal.
    import shlex
    report = CLI / 'status' / 'status.sh'
    logical: list[tuple[int, str]] = []
    pending, opened = '', 0
    for number, text in enumerate(report.read_text().splitlines(), 1):
        if not pending:
            opened = number
        if text.rstrip().endswith('\\'):
            pending += text.rstrip()[:-1] + ' '
            continue
        logical.append((opened, pending + text))
        pending = ''
    for number, text in logical:
        call = re.match(r'\s*(?:\S+\)\s+)?(todo|bad) ', text)   # the call opens the statement, or a case arm
        if call is None:
            continue
        try:
            tokens = shlex.split(text[call.start(1):])
        except ValueError:
            run(f'remedy: {report.relative_to(REPO_ROOT)}:{number} is a row a reader can parse', False,
                'the call does not split into its arguments', check='status.remedy_names_a_command')
            continue
        arguments = tokens[1:]
        stop = next((i for i, token in enumerate(arguments) if token in (';;', ';', '&&', '||')), len(arguments))
        for command in arguments[2:stop:2]:        # after the row's subject and what stands
            words = command.split()
            if not words or words[0].startswith('$'):
                continue                  # computed where the row is emitted: a path the check found, a remedy another verb wrote
            words[0] = words[0].removeprefix('./')
            why = no_command(words)
            run(f'remedy: {report.relative_to(REPO_ROOT)}:{number} `{command[:40]}` names a command a reader types', why is None, why,
                check='status.remedy_names_a_command')

    def pair_in_a_value(node, at: str = ''):
        """The first text value that holds a colon followed by a space, or ends on a colon: (where, the value)."""
        if isinstance(node, dict):
            return next((found for key, value in node.items() if (found := pair_in_a_value(value, f'{at}/{key}'))), None)
        if isinstance(node, list):
            return next((found for index, value in enumerate(node) if (found := pair_in_a_value(value, f'{at}/{index}'))), None)
        return (at, node) if isinstance(node, str) and (': ' in node or node.endswith(':')) else None

    env = {**os.environ, 'CORPUS_YOGA_NO_SEND': '1'}
    # One run of the full report reads every standing noun's whole status, each once (issues/1131); every
    # noun's facts below are its section of that report, as the report read them - strictly, a status
    # that does not load or breaks the printer's shape being said there as unreadable.
    report_text = subprocess.run([str(REPO_ROOT / 'corpus-yoga'), 'status', '--show-all'], capture_output=True, text=True,
                                 env=env, cwd=REPO_ROOT, timeout=300).stdout
    full: dict = {}
    try:
        loaded = yaml.load(report_text, Loader=Strict)
        why = None if isinstance(loaded, dict) else f'loads as {type(loaded).__name__}, not a mapping'
        if why is None:
            full = loaded
            try:
                if status_facts.load(report_text) != loaded:
                    why = 'the printer\'s reader and the YAML reader read it differently'
            except ValueError as error:
                why = f'the printer\'s reader refuses it: {error}'
    except yaml.YAMLError as error:
        mark = getattr(error, 'problem_mark', None)
        why = f'{getattr(error, "problem", error)}' + (f' at line {mark.line + 1}' if mark is not None else '')
    run('status: corpus-yoga status --show-all: its lines load as one mapping, read alike by the printer\'s reader', why is None, why,
        check='status.lines_load_as_yaml')
    nouns_with_now = importlib.import_module('standing').NOUNS   # as each noun declares `standing` (issues/1034)

    def status_of(noun: str) -> dict:
        """The noun's whole status as the full report holds it; empty where it holds none."""
        section = full.get(f'corpus-yoga {noun}')
        return section if isinstance(section, dict) else {}

    for noun in nouns_with_now:
        section = full.get(f'corpus-yoga {noun}')
        unread = section[noun] if isinstance(section, dict) and set(section) == {noun} and isinstance(section[noun], str) else None
        why = f'the full report holds no corpus-yoga {noun} section' if not isinstance(section, dict) else unread
        whole_status = isinstance(section, dict) and ('now' in section or unread is not None)
        run(f'report: corpus-yoga status --show-all holds corpus-yoga {noun}\'s whole status', whole_status,
            None if whole_status else f'its corpus-yoga {noun} section holds {sorted(section) if isinstance(section, dict) else section!r}, not the status ending on now:',
            check='report.shows_every_status_whole')
        run(f'status: corpus-yoga {noun}: its lines load as one mapping, and keep the printer\'s shape', why is None, why,
            check='status.lines_load_as_yaml')
        paired = pair_in_a_value(section) if why is None else None
        run(f'status: corpus-yoga {noun}: the printer\'s round trip over this room holds no colon followed by a space', paired is None,
            None if paired is None else f'the value at {paired[0]} holds one: {paired[1][:120]} - a pair is a fact of its own beneath, or the phrase says it without the colon',
            check='status.room_round_trip_holds_no_pair')

    def at(node, *keys):
        for key in keys:
            node = node.get(key) if isinstance(node, dict) else None
        return node
    by_forge = at(status_of('forge'), 'this checkout', 'pre-commit')
    by_forge = str(next(iter(by_forge.values())) if isinstance(by_forge, dict) else by_forge)   # a row that owes a remedy says its state first
    by_test = str(at(status_of('test'), 'test', 'pre-commit hook', 'installed'))
    same = by_test.removeprefix('yes - ') == by_forge or by_forge.endswith(by_test)
    run('report: the forge says the commit hook as corpus-yoga test says it', same,
        None if same else f'the forge says {by_forge[:100]} where corpus-yoga test says {by_test[:100]}', check='report.says_what_the_nouns_say')
    # The room's standing is the fold of every noun's own now: (issues/949), each gathered from that
    # noun's own body (issues/1028), with an act two nouns name over one unit taken once; and
    # the report's now: is that fold with the acts its own rows name, which are MUST - a row
    # names a fault (issues/1050).
    own_now = {noun: at(status_of(noun), 'now') for noun in nouns_with_now}
    nowless = sorted(noun for noun, now in own_now.items() if now is None)
    run('report: every noun that declares standing ends its bare status on now:', not nowless,
        None if not nowless else f'{", ".join(nowless)}: bare corpus-yoga <noun> says no now: - say the status through facts.say_standing',
        check='report.every_standing_noun_ends_on_now')
    import copy
    folded = importlib.import_module('standing').fold(own_now)
    room_now = full.get('now')
    room_now = room_now if isinstance(room_now, dict) else {}
    holds_fold = importlib.import_module('facts').merge(copy.deepcopy(room_now), folded, once=True) == room_now
    may_is_fold = set(room_now.get('MAY', {})) == set(folded.get('MAY', {}))
    in_order = list(room_now) == [m for m in ('MAY', 'MUST') if m in room_now]
    same = holds_fold and may_is_fold and in_order and (room_now or full.get('now') == 'none - nothing to do')
    run('report: its now: is the fold of every noun\'s own now:, with the MUST acts its own rows name', bool(same),
        None if same else f'the report says {str(full.get("now"))[:160]} where the fold gives {str(folded)[:160]}', check='report.now_is_the_fold')

    # The report's FAIL: is every finding the nouns' statuses hold, gathered under each noun's
    # command (issues/1058): an error is a fact of its noun, said once more where the room is read,
    # and never an entry of now:, whose every entry is a command.
    gather = getattr(importlib.import_module('standing'), 'failing', None)
    findings = {f'corpus-yoga {noun}': found for noun in nouns_with_now if gather is not None and (found := gather(status_of(noun))) is not None}
    commands = all(str(line).removeprefix('./').startswith('corpus-yoga ') and isinstance(does, dict) and not any(key == 'reports the noun' for key in does)
                   for line, does in room_now.get('MUST', {}).items())
    same = gather is not None and full.get('FAIL') == (findings or None) and commands
    run('report: its FAIL: is every finding the nouns hold, and every entry of its now: MUST: is a command', same,
        None if same else 'src/main/standing.py has no failing(said)' if gather is None
        else f'the report says FAIL: {str(full.get("FAIL"))[:160]} where the nouns hold {str(findings)[:160]}; MUST: holds {list(room_now.get("MUST", {}))}',
        check='report.fail_is_the_findings')

    paired = pair_in_a_value(full)
    run('status: the full machine report: the printer\'s round trip over this room holds no colon followed by a space', paired is None,
        None if paired is None else f'the value at {paired[0]} holds one: {paired[1][:120]}', check='status.room_round_trip_holds_no_pair')
    # The phrases a status can say are its noun's declared phrase array (issues/909, issues/914, issues/935), each its
    # own identity: the one property - no value holds a colon followed by a space - judged
    # over every phrase, in every room alike, with no room's state; each phrase declared
    # once across the nouns; and every declared phrase said by its noun, quoted - in the
    # noun's own sources, its target, or any module under src/main, since a status composes
    # through the shared modules and through the pipelines' (the audit's, the measures', the page comparison's).
    held_by: dict[str, str] = {}
    for declaration in sorted(CLI.glob('*/*.json')):
        noun = declaration.parent.name
        if declaration.stem != noun:
            continue
        worded = json.loads(declaration.read_text()).get('phrase') or []
        if not worded:
            continue
        faults = [said[:80] for said in worded if ': ' in said or said.endswith(':') or ' #' in said or '\u2014' in said]
        run(f'status: corpus-yoga {noun}: no declared phrase holds a colon followed by a space', not faults,
            None if not faults else '; '.join(faults)[:300] + ' - ' + PLAIN_PHRASE_REMEDY,
            check='status.value_holds_no_pair')
        twice = [said for said in worded if said in held_by]
        run(f'phrase: corpus-yoga {noun}: each phrase is declared once', not twice,
            None if not twice else f'also declared by corpus-yoga {held_by[twice[0]]}: {twice[0][:80]}', check='phrase.each_is_said')
        held_by.update({said: noun for said in worded})
        sources = ''.join(f.read_text() for f in [*declaration.parent.glob('*'), *CLI.parent.rglob('*.py'), *CLI.parent.rglob('*.sh')] if f.suffix in ('.py', '.sh'))
        target = REPO_ROOT / json.loads(declaration.read_text())['target']
        sources += target.read_text() if target.is_file() else ''
        unsaid = [said for said in worded if said not in sources]
        run(f'phrase: corpus-yoga {noun}: every declared phrase is said by its noun, quoted', not unsaid,
            None if not unsaid else f'declared and said by no row: {"; ".join(s[:60] for s in unsaid)}', check='phrase.each_is_said')
    # what a measure says of a unit is a value of the stage's and the store's statuses, read here
    # without a store: the worktree a commit is gated in holds none
    import corpus as corpus_relations
    worded = {name: words({'a': b'x'}, {'a': b'x'}, None) for name, (_, _, words) in corpus_relations.MEASURE.items() if name in ('mirror', 'message-uuids')}
    paired = pair_in_a_value(worded)
    run('status: what a measure says of a unit holds no colon followed by a space', paired is None,
        None if paired is None else f'the {paired[0][1:]} measure says {paired[1]}', check='status.room_round_trip_holds_no_pair')

    # Every environment variable the repository reads carries the command's name as its
    # prefix (issues/703): no code reads an old name, and a python read of the environment names
    # either CORPUS_YOGA_<name> or a variable that is another's - the OS's, the provider's.
    old_names = ('YOGA_NO_SEND', 'YOGA_JOBS', 'YOGA_GATE_TIMINGS')
    foreign = {'HOME', 'PATH', 'TMPDIR', 'TERM', 'SHELL', 'USER', 'PWD', 'COLUMNS', 'LINES', 'ZDOTDIR', 'USER_ZDOTDIR',
               'GIT_INDEX_FILE', 'PYTHONUNBUFFERED', 'PYTHON_COLORS', 'NO_COLOR', 'ANTHROPIC_API_KEY', 'ANTHROPIC_MODEL'}
    read_badly: list[str] = []
    # two files name the old names in order to find them: this check, and the status report's
    # row that tells a machine it still exports one (issues/703)
    detectors = {*GATE_FILES, CLI / 'status' / 'status.sh'}
    for path in [REPO_ROOT / 'corpus-yoga', *sorted(SRC.rglob('*.py')), *sorted(SRC.rglob('*.sh'))]:
        if not path.is_file() or 'gen/' in path.as_posix() or path in detectors:
            continue
        text = path.read_text(errors='ignore')
        rel = path.relative_to(REPO_ROOT)
        for name in old_names:
            if re.search(rf'(?<![A-Z_]){name}\b', text):
                read_badly.append(f'{rel} names {name}')
        if re.search(r'\$\{VENV[:}]|\bVENV=|environ(\.get)?\(?\[?[\'"]VENV[\'"]', text):
            read_badly.append(f'{rel} reads VENV')
        if path.suffix == '.py':
            for found in re.findall(r"""os\.environ(?:\.get)?\(?\[?['"]([A-Z_]+)['"]""", text):
                if not found.startswith('CORPUS_YOGA_') and found not in foreign:
                    read_badly.append(f'{rel} reads {found}')
    run('environment: every variable the repository reads carries the prefix CORPUS_YOGA_', not read_badly,
        None if not read_badly else '; '.join(sorted(set(read_badly))[:6]), check='environment.names_carry_the_prefix')
    # --no-send before the command word refuses every send (issues/703), so a reader need not
    # know the variable: the forge's status, which sends, says so.
    sendless = {k: v for k, v in os.environ.items() if k not in ('YOGA_NO_SEND', 'CORPUS_YOGA_NO_SEND')}
    for words in (['--no-send', 'forge'], ['forge', '--no-send']):
        without_sends = subprocess.run([str(REPO_ROOT / 'corpus-yoga'), *words], capture_output=True, text=True, env=sendless, cwd=REPO_ROOT, timeout=120)
        run(f'cli: corpus-yoga {" ".join(words)} runs it with every send refused', 'refuses the send' in without_sends.stdout,
            None if 'refuses the send' in without_sends.stdout else f'it says {(without_sends.stdout + without_sends.stderr).strip()[:160]!r}', check='cli.no_send_flag')
    offered = cli_offer.completion_script(cli.commands())
    declared_flags = ' '.join(a['name'] for a in json.loads((CLI / 'corpus-yoga.json').read_text()).get('args', []))
    run(f'cli: tab offers the launcher\'s flags, {declared_flags}, at every position (issues/510)',
        f'launcher=({declared_flags})' in offered and 'compadd -- "${launcher[@]}"' in offered and '--no-send' in declared_flags and '-h' in declared_flags.split(),
        None if f'launcher=({declared_flags})' in offered else f'what zsh evaluates names {offered.count("launcher")} launcher line(s), the flags declared being {declared_flags!r}', check='cli.no_send_flag')

    # The pipeline noun says each pipeline by its declaration and each staged unit by its
    # facts (issues/800): under `pipelines:` the pipelines alone, each with its declared input and
    # the steps its plan names; under `staged:` a mapping of units, each a mapping of facts;
    # the counts left to `corpus-yoga stage`; its acts under now: (issues/1050).
    pipeline_said = status_of('pipeline')
    declared_pipelines = sorted(d.name for d in (SRC / 'main').iterdir() if (d / 'pipeline.json').is_file())
    def planned(name: str) -> list[str]:
        out = ''.join(subprocess.run([str(SRC / 'main' / name / 'run.sh'), '--plan', *mode], capture_output=True, text=True, env=env, cwd=REPO_ROOT, timeout=120).stdout
                      for mode in ([], ['--collate']))
        steps: list[str] = []
        for line in out.splitlines():
            if line.startswith('  ') and not line.rstrip().endswith(':'):
                words = line.split()
                word = ' '.join(words[:3]) if words[0] == 'corpus-yoga' else words[0]   # a step that is a corpus-yoga verb keeps its verb
                if word not in steps:
                    steps.append(word)
        return steps
    shown = pipeline_said.get('pipelines')
    shown = shown if isinstance(shown, dict) else {}
    why = (f'pipelines: holds {sorted(shown) or pipeline_said.get("pipelines")}, where the pipelines are {declared_pipelines}'
           if sorted(shown) != declared_pipelines else None)
    for name in declared_pipelines if why is None else []:
        each = shown[name]
        declared = json.loads((SRC / 'main' / name / 'pipeline.json').read_text())
        if not isinstance(each, dict):
            why = f'{name} is said as {str(each)[:80]!r}, not by its declaration'
        elif each.get('input') != declared['input']:
            why = f'{name} says input {each.get("input")!r}, where its declaration says {declared["input"]!r}'
        elif not set(planned(name)) <= set(each.get('steps') or []):
            why = f'{name} says steps {each.get("steps")}, where its plan names {planned(name)}'
        if why:
            break
    staged = pipeline_said.get('staged')
    if why is None and 'stage' in pipeline_said:
        why = f'it ends with a stage: sentence, {str(pipeline_said["stage"])[:80]!r}, where corpus-yoga stage says the counts'
    if why is None and not isinstance(staged, dict):
        why = f'staged: is {str(staged)[:80]!r}, not a mapping of units'
    if why is None and isinstance(staged, dict):
        for address, unit in staged.items():
            if not isinstance(unit, dict) or 'judged' not in unit:
                why = f'the unit {address[:60]} is said as {str(unit)[:80]!r}, not by its facts'
                break
    run('status: corpus-yoga pipeline says each pipeline by its declaration and each staged unit by its facts', why is None, why,
        check='status.pipeline_says_declarations_and_units')
    for noun in ('agent', 'browser', 'export'):
        own = status_of(noun)                     # a noun that refuses to report at all (an unbound room, issues/758) says neither key
        why = (f'it ends with a stage: sentence, {str(own["stage"])[:80]!r}' if 'stage' in own
               else 'its staged: is not a mapping of units' if 'staged' in own and not isinstance(own['staged'], dict) else None)
        run(f'status: corpus-yoga {noun} says its staged units by their facts, and no counts', why is None, why,
            check='status.pipeline_says_declarations_and_units')

    # The default report of a room with no row to say is still one mapping (issues/807): the
    # worktree the gate runs in always has rows, so the empty case is made here.
    import tempfile
    with tempfile.NamedTemporaryFile('w', suffix='.rows', delete=False) as empty:
        empty.write('x\tgraft\tnonesuch\t/nowhere\n')
        empty_rows = empty.name
    said_empty = subprocess.run([sys.executable, str(CLI / 'status' / 'report.py'), 'report', empty_rows, '0'],
                                capture_output=True, text=True, env={**env, 'CORPUS_YOGA_VENV': sys.prefix}, cwd=REPO_ROOT, timeout=120).stdout
    Path(empty_rows).unlink()
    try:
        loaded_empty = yaml.load(said_empty, Loader=Strict)
    except yaml.YAMLError as error:
        loaded_empty = f'does not load - {getattr(error, "problem", error)}'
    # the outside sources, the nouns' findings and the standing are the room's, rows or none
    alone = isinstance(loaded_empty, dict) and list(loaded_empty) in (['outside sources', 'now'], ['outside sources', 'FAIL', 'now'])
    run('status: the report of a room with no row to say loads as one mapping - when each outside source was last fetched or captured, then its now:, after FAIL: where a noun holds a finding - and no other section', alone,
        None if alone else f'it says {said_empty.strip()[:120]!r}',
        check='status.lines_load_as_yaml')

    # The machine report gives no verdict on itself (issues/786): it ends at its last section,
    # and what needs doing is read from its now:.
    verdict = full.get('status')
    run('report: it gives no verdict on itself', bool(full) and verdict is None,
        None if full and verdict is None else f'the report ends `status: {str(verdict)[:120]}`' if full else 'corpus-yoga status --show-all loads as nothing',
        check='report.gives_no_verdict_on_itself')

    # The bare word suggests what to run next, and runs none of it (issues/786): asked in this
    # process with nothing allowed to run, it says commands a reader can type, each with
    # the summary its own declaration gives.
    import contextlib
    import io
    ran: list = []
    def refused(*args, **kwargs):
        ran.append(args[0] if args else kwargs.get('args'))
        return subprocess.CompletedProcess([], 0, '', '')
    # both ways the CLI hands over are refused: a child, and the exec that replaces this process
    real_run, real_exec, real_argv, heard = subprocess.run, os.execv, sys.argv, io.StringIO()
    try:
        subprocess.run, os.execv, sys.argv = refused, refused, ['corpus-yoga']
        with contextlib.redirect_stdout(heard):
            cli.main()
    finally:
        subprocess.run, os.execv, sys.argv = real_run, real_exec, real_argv
    try:
        suggested = yaml.load(heard.getvalue(), Loader=Strict)
    except yaml.YAMLError:
        suggested = None
    suggested = suggested if isinstance(suggested, dict) and suggested else None
    summaries = {f"corpus-yoga {c['command']}": c['summary'] for c in cli.commands()}
    root_summary = json.loads((CLI / 'corpus-yoga.json').read_text())['summary'] if (CLI / 'corpus-yoga.json').is_file() else None
    why = (f'it runs {", ".join(str(a if isinstance(a, str) else a[0]).removeprefix(f"{REPO_ROOT}/") for a in ran)}' if ran
           else f'it says {heard.getvalue().strip()[:120] or "nothing"}, not what this is and the commands' if suggested is None
           else f'its first line is {next(iter(suggested))!r}, not `corpus-yoga: <what this is>`' if next(iter(suggested)) != 'corpus-yoga' or suggested['corpus-yoga'] != root_summary
           else next((f'`{line}` is no command a reader types' for line in suggested if line not in summaries and line not in ('corpus-yoga', 'corpus-yoga -h')), None)
           or next((f'`{line}` is said as {str(does)[:80]}, where its declaration says {summaries[line][:80]}'
                    for line, does in suggested.items() if line in summaries and does != summaries[line]), None)
           or (None if 'corpus-yoga status' in suggested else 'the room\'s status is not among what it suggests'))
    run('bare: corpus-yoga says what this is, suggests what to run next, and runs none of it', why is None, why, check='cli.bare_suggests_and_runs_nothing')

    # The machine report's rows are keyed by what each is about (issues/771): in the full
    # report no key names a kind - ok, note, todo, stands, missing - and no list holds rows.
    try:
        report = yaml.load(report_text, Loader=Strict)
        def keyed_by_kind(node, path: str = '') -> list[str]:
            if not isinstance(node, dict):
                return []
            return [f'{path}/{key}' for key in node if key in ('ok', 'note', 'todo', 'stands', 'missing')] + [
                found for key, value in node.items() for found in keyed_by_kind(value, f'{path}/{key}' if path else str(key))]
        kinds = sorted(keyed_by_kind(report))
        listed = listed_structure(report) or next((section for section, rows in report.items() if isinstance(rows, list)), None)
        why = (f'rows stand under a kind that names nothing: {", ".join(kinds[:4])}' if kinds
               else f'the rows of {listed} are a list' if listed else None)
    except yaml.YAMLError as error:
        why = f'the full report does not load: {getattr(error, "problem", error)}'
    run('report: every row of the machine report is keyed by what it is about', why is None, why,
        check='report.rows_are_keyed_by_subject')


@check(tier='code', on=['src/main/facts.py'], says=(
    'facts.lines_are_yaml',
    'facts.reads_back_what_it_prints',
    'facts.wraps_and_reads_back',
    'facts.wraps_only_for_a_terminal',
))
def check_facts(run) -> None:
    """A status's facts print as YAML a reader loads back: a mapping's keys in order,
    a list's items with a dash, a nested fact indented beneath its heading, and a string
    quoted exactly where YAML would read it as a number, a boolean, null, a time or a
    mapping - so that the lines are the data."""
    import importlib
    try:
        facts = importlib.import_module('facts')
    except ModuleNotFoundError:
        run('facts: a status prints its facts as YAML a reader loads back', False,
            'src/main has no printer of facts: every status prints prose of its own', check='facts.lines_are_yaml')
        return
    got = facts.lines({'held': {'a/b capture': 121}, 'twice': [{'memory': 'x/memory', 'identical to': 'y/memory'}],
                       'odd': ['121', 'true', '2026-09-30T121242Z', '-Users-x', 'a: b', 'word #tag', '', None, 2],
                       'empty': {}, 'none': []})
    expected = ['held:', '  a/b capture: 121', 'twice:', '  - memory: x/memory', '    identical to: y/memory', 'odd:',
                '  - "121"', '  - "true"', '  - 2026-09-30T121242Z', '  - -Users-x', '  - "a: b"', '  - "word #tag"',
                '  - ""', '  - null', '  - 2', 'empty: {}', 'none: []']
    run('facts: a status prints its facts as YAML a reader loads back', got == expected,
        None if got == expected else f'the lines read {got}', check='facts.lines_are_yaml')
    # The printer's own reader is its inverse (issues/766): what it prints it reads back, and
    # a YAML reader reads the same - so a reader of a status needs nothing but the printer.
    load = getattr(facts, 'load', None)
    if load is None:
        run('facts: the printer reads back what it prints', False,
            'src/main/facts.py prints and does not read: a reader of a status needs a YAML library', check='facts.reads_back_what_it_prints')
        return
    sample = {'held': {'a/b capture': 121}, 'odd': ['121', 'true', '2026-09-30T121242Z', '2026-09-30T12:12:42Z', '2026-09-30', '-Users-x', 'a: b', 'word #tag', '', None, 2, 1.5, '34e10310', 1e-05, 1e+16, '1.0e+16'],
              'empty': {}, 'none': [], 'deep': {'x': {'y': {'z': ['p', 'q']}}}, 'a: key': 'v', 'of lists': [['a', 'b'], ['c']],
              'of mappings': [{'memory': 'x/memory', 'identical to': 'y/memory'}]}
    text = '\n'.join(facts.lines(sample))
    try:
        import yaml
        theirs = yaml.safe_load(text)
    except ModuleNotFoundError:
        theirs = sample
    try:
        mine = load(text)
        why = None if mine == sample == theirs else f'read back {mine}; a YAML reader read {theirs}'
    except ValueError as error:
        why = f'the reader refused what the printer wrote: {error}'
    run('facts: the printer reads back what it prints', why is None, why, check='facts.reads_back_what_it_prints')
    try:
        load('a: 1\na: 2')
        twice = 'a key that stands twice in one mapping was read'
    except ValueError:
        twice = None
    run('facts: the reader refuses a key that stands twice', twice is None, twice, check='facts.reads_back_what_it_prints')
    # A value too long for the terminal continues on indented lines and loads as the same
    # value (issues/790): at a given width no line passes it, each fact unbroken is one line, and
    # what was broken loads as what was printed - under a YAML reader and under the
    # printer's own - at every depth, plain or quoted, in a mapping or a list, and with no
    # line opening on a dash the value held.
    long = {'top': {'plain': 'walk the room - each word of this value is one a break may fall before, and - a dash - opens none',
                    'quoted': 'said: a value YAML would misread, so it is quoted, and long enough to be broken more than once',
                    'bare': ['a bare value in a list, long enough that it too continues on the lines beneath it'],
                    'members': [{'name': 'a mapping in a list, whose first pair shares the dash and is long enough to continue', 'n': 1}],
                    'short': 'stays'}}
    width = 40
    try:
        narrow = facts.lines(long, width=width)
    except TypeError:
        narrow = None
    if narrow is None:
        why = 'the printer takes no width: a long value is one long line, and a terminal continues it at column 0, left of its own key'
    else:
        joined = '\n'.join(narrow)
        try:
            import yaml
            theirs = yaml.safe_load(joined)
        except ModuleNotFoundError:
            theirs = long
        except Exception as error:               # a YAML reader refusing the broken lines is the finding
            theirs = f'refused - {error}'
        try:
            mine = load(joined)
        except ValueError as error:
            mine = f'refused - {error}'
        over = [line for line in narrow if len(line) > width]
        # a width at which the break would fall before the dash, were it allowed to
        dashed = [line for line in facts.lines({'k': 'aaaa bbbb - cccc'}, width=12) if line.strip().startswith('-')]
        why = (f'{len(over)} line(s) pass {width} columns: {over[0]!r}' if over
               else f'a fact printed with no width is not one line: {len(facts.lines(long))} lines for 9 facts' if len(facts.lines(long)) != 9
               else f'a YAML reader reads the broken lines as {str(theirs)[:160]}' if theirs != long
               else f'the printer\'s reader reads the broken lines as {str(mine)[:160]}' if mine != long
               else f'a continuation opens on a dash the value held: {dashed[0]!r}' if dashed
               else None)
    run('facts: a value too long for the width continues on indented lines and loads as the same value', why is None, why,
        check='facts.wraps_and_reads_back')
    # The width is the terminal's, read when the lines are printed (issues/790): said to a
    # terminal 40 columns wide a long value is broken to fit it; said to a pipe it is one line.
    import fcntl
    import pty
    import struct
    import subprocess
    import termios
    said = 'a value long enough that a terminal forty columns wide cannot hold it on one line with its key'
    program = (f'import facts; from dataclasses import dataclass\n'
               f'@dataclass\nclass Said:\n    said: str\nfacts.say(Said({said!r}))')
    quiet = {key: value for key, value in os.environ.items() if key not in ('COLUMNS', 'LINES')}
    master, slave = pty.openpty()
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 24, width, 0, 0))
        saying = subprocess.Popen([sys.executable, '-c', program], stdout=slave, env=quiet)
        os.close(slave)                           # the child holds the terminal; what it writes is read before it closes
        shown = b''
        while True:
            try:
                chunk = os.read(master, 4096)
            except OSError:
                break
            if not chunk:
                break
            shown += chunk
        saying.wait(timeout=60)
    finally:
        os.close(master)
    to_terminal = shown.decode().replace('\r', '').strip('\n').split('\n')
    to_pipe = subprocess.run([sys.executable, '-c', program], capture_output=True, text=True, env=quiet, timeout=60).stdout.strip('\n').split('\n')
    why = (f'said to a pipe it is {len(to_pipe)} lines, not one' if len(to_pipe) != 1
           else f'said to a terminal {width} columns wide it is {len(to_terminal)} line(s), the longest {max(map(len, to_terminal))} columns'
           if len(to_terminal) < 2 or max(map(len, to_terminal)) > width else None)
    run('facts: the width is the terminal\'s, and a pipe is given one line a fact', why is None, why, check='facts.wraps_only_for_a_terminal')


@check(tier='code', on=['src/main/provider.py', 'src/main/cli/agent/drafters.py'], says=(
    'drafters.first_signature_is_the_drafter',
    'drafters.signature_is_read_as_written',
))
def check_drafters(run) -> None:
    """A Signature is read by the grammar that writes it, and a message's first Signature
    is its drafter: the join of main's messages to the store's sessions rests on
    both, and neither needs a store to be shown."""
    import provider
    read = getattr(provider, 'read_signature', None)
    if read is None:
        run('drafters: a Signature is read by the grammar that writes it', False,
            'src/main/provider.py writes the Signature and reads none: nothing joins a message to its session',
            check='drafters.signature_is_read_as_written')
        return
    cases = {'Signature: reading-room/claude/be12fa7c': ('reading-room', 'claude', 'be12fa7c'),
             'Signature: home-room': ('home-room', None, None),
             f'Signature: {provider.signature()}': tuple((provider.signature().split('/') + [None, None])[:3]),
             'Signature: <machine>/<provider>/<session>': None,
             'Signature: reading-room/claude': None,
             'Signature: reading-room   # typed by hand': None,
             '  Signature: reading-room': None}
    wrong = [f'{line!r} read {read(line)}, not {want}' for line, want in cases.items() if read(line) != want]
    run('drafters: a Signature is read by the grammar that writes it', not wrong,
        '; '.join(wrong) if wrong else None, check='drafters.signature_is_read_as_written')
    import importlib.util
    spec = importlib.util.spec_from_file_location('drafters', SRC / 'main' / 'cli' / 'agent' / 'drafters.py')
    assert spec and spec.loader
    drafters = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(drafters)
    body = ('* one message (pull/1): its text\n\nSignature: home-room/claude/41ff13e9\n'
            'Signature: reading-room/claude/be12fa7c\nSignature: reading-room\n\n'
            '* a second, by the room\'s own shell\n\nSignature: reading-room\n\nthe forge\'s own closing words\n')
    expected = [('* one message (pull/1): its text', [('home-room', 'claude', '41ff13e9'),
                                                  ('reading-room', 'claude', 'be12fa7c'),
                                                  ('reading-room', None, None)]),
                ("* a second, by the room's own shell", [('reading-room', None, None)])]
    got = drafters.drafted(body)
    run("drafters: a message's first Signature is its drafter, the rest its co-drafters", got == expected,
        None if got == expected else f'the body read {got}', check='drafters.first_signature_is_the_drafter')


@check(tier='code', says=('provider.names_declared', 'provider.registry_parses'), on=['rsc/provider', 'src'])
def check_provider_registry(run) -> None:
    """The provider registry (rsc/provider/providers.csv) parses, and every
    provider src/ names - by a directory under the two browser trees or the agent command, or by a
    data/input/<provider>/chat/ or /code/ path in a script or declaration, the two
    modalities a provider has (data/input/github/ is the forge's, not a provider's) - is a row of it: the
    registry is the one source of provider names, and a name it does not declare is a
    provider the hook cannot attest and the report cannot iterate."""
    registry = REPO_ROOT / 'rsc' / 'provider' / 'providers.csv'
    try:
        with registry.open(newline='') as f:
            declared = [r['provider'].strip() for r in csv.DictReader(f) if r['provider'].strip()]
    except (OSError, KeyError) as e:
        declared = []
        run('provider: registry parses: rsc/provider/providers.csv', False, str(e), check='provider.registry_parses')
    else:
        run('provider: registry parses: rsc/provider/providers.csv', bool(declared),
            None if declared else 'rsc/provider/providers.csv declares no provider', check='provider.registry_parses')
    named: dict[str, set[str]] = {}
    for tree in ('src/main/cli/browser', 'src/main/browser', 'src/main/cli/agent'):
        for d in members(REPO_ROOT / tree):
            named.setdefault(d.name, set()).add(f'{tree}/{d.name}/')
    for path in sorted((REPO_ROOT / 'src').rglob('*')):
        if path.is_file() and path.suffix in ('.py', '.sh', '.json'):
            for m in re.finditer(r'data/input/([a-z][a-z0-9_-]*)/(?:chat|code)/', path.read_text(errors='ignore')):
                named.setdefault(m.group(1), set()).add(str(path.relative_to(REPO_ROOT)))
    undeclared = {n: sorted(where) for n, where in named.items() if n not in declared}
    run('provider: every provider src/ names is declared in rsc/provider/providers.csv', not undeclared,
        None if not undeclared else '; '.join(f'{n} named by {", ".join(w[:3])}' for n, w in sorted(undeclared.items()))
        + ' - declare it in rsc/provider/providers.csv, or the name is not a provider', check='provider.names_declared')


@check(tier='code', says=('provider.an_unbound_room_signs_no_commit', 'forge.an_unbound_room_posts_nothing'),
       on=['src/main/stamp_signature.sh', 'src/main/provider.sh', 'src/main/provider.py', 'src/main/cli/forge', 'rsc/provider', 'rsc/test/prepare-commit-msg-hook.sh'])
def check_unbound_room_signs_nothing(run) -> None:
    """A Signature names a machine the room binds (issues/1361). In a scratch repository with no
    machine-name.txt, a commit is refused by the prepare-commit-msg hook, naming the remedy, and no
    commit is made; and each forge verb that posts or commits - raise, comment, merge and rebase - ends NOT DONE
    with the same remedy before it does either, a stub gh recording each call that reaches it: raise
    and comment none, merge and rebase the one read of their PR."""
    import shutil
    import sys
    import tempfile
    remedy = 'machine-name.txt binds no machine'
    with tempfile.TemporaryDirectory() as scratch:
        room = Path(scratch).resolve() / 'room'
        room.mkdir()
        shutil.copytree(SRC, room / 'src', ignore=shutil.ignore_patterns('__pycache__'))
        for name in ('rsc', '.github'):
            (room / name).symlink_to(REPO_ROOT / name)
        for name in ('pyrightconfig.json', 'corpus-yoga'):
            shutil.copy2(REPO_ROOT / name, room / name)
        stub, called = Path(scratch).resolve() / 'stub', Path(scratch).resolve() / 'called'
        stub.mkdir()
        (stub / 'gh').write_text(f'#!/bin/bash\necho "$1 $2" >> {called}\n[[ "$1 $2" == "pr view" ]] && printf "OPEN\\tmain\\tissue-7-x\\n" && exit 0\nexit 1\n')
        (stub / 'gh').chmod(0o755)
        environment = planted_environment(CORPUS_YOGA_ROOT=str(room), CORPUS_YOGA_VENV=sys.prefix, CLAUDE_CODE_SESSION_ID='abcdef12-0000-4000-8000-000000000000',
                                          PATH=f'{stub}:{os.environ["PATH"]}')
        for name in ('CORPUS_YOGA_IMPORT_ROOTS', 'PYTHONPATH', 'CORPUS_YOGA_NO_SEND', 'CORPUS_YOGA_DEV_GATE', 'CORPUS_YOGA_EFFECT', 'CORPUS_YOGA_ACT'):
            environment.pop(name, None)
        subprocess.run(['git', 'init', '-q', str(room)], check=True, env=environment)
        hook = room / '.git' / 'hooks' / 'prepare-commit-msg'
        hook.parent.mkdir(exist_ok=True)
        shutil.copy(REPO_ROOT / 'rsc' / 'test' / 'prepare-commit-msg-hook.sh', hook)
        hook.chmod(0o755)
        made = subprocess.run(['git', '-C', str(room), 'commit', '-q', '--allow-empty', '-m', 'a commit'], capture_output=True, text=True, env=environment, timeout=60)
        stands = subprocess.run(['git', '-C', str(room), 'log', '-1', '--format=%B'], capture_output=True, text=True, env=environment).stdout.strip()
        body = room / 'body.md'
        body.write_text(f'## currently\n\n### as is\n\n- a thing stands, as issue #{7} says.\n\n## but, in future\n\n- a thing should hold.\n')
        ended, reached = {}, {}
        for verb, script, words in (('raise', 'src/main/cli/forge/raise.py', ['issue', '--title', 'a thing should hold', '--body', str(body)]),
                                    ('comment', 'src/main/cli/forge/comment.py', ['7', '--body', str(body)]),
                                    ('merge', 'src/main/cli/forge/forge.sh', ['merge', '7']), ('rebase', 'src/main/cli/forge/forge.sh', ['rebase', '7'])):
            called.write_text('')
            command = [str(room / 'src/run_python_script.sh'), str(room / script), *words] if script.endswith('.py') else ['bash', str(room / script), *words]
            done = subprocess.run(command, capture_output=True, text=True, cwd=room, timeout=60,
                                  env={**environment, tier.DECLARATION: send.dispatched(f'src/main/cli/forge/{verb}.json')})
            ended[verb] = (done.returncode, next((line.strip() for line in (done.stdout + done.stderr).splitlines() if 'NOT DONE' in line), ''))
            reached[verb] = called.read_text().splitlines()
    refused = made.returncode != 0 and not stands and remedy in made.stderr
    run('provider: a commit in a room that binds no machine is refused, the hook naming how to bind one', refused,
        None if refused else f'the commit {"reads " + repr(stands) if stands else "was refused saying " + repr(made.stderr.strip()[-200:])}',
        check='provider.an_unbound_room_signs_no_commit')
    silent = all(code == 1 and remedy in said for code, said in ended.values()) and reached == {'raise': [], 'comment': [], 'merge': ['pr view'], 'rebase': ['pr view']}
    run('forge: a verb that posts or commits refuses in a room that binds no machine, before it does either', silent,
        None if silent else f'the verbs ended {ended!r}; the calls that reached the forge: {reached!r}', check='forge.an_unbound_room_posts_nothing')


@check(tier='code', says=('provider.commit_carries_its_session', 'provider.underivable_signature_refuses_the_commit',
                           'provider.commit_without_a_session_carries_the_machine', 'provider.stampless_tree_refuses_naming_the_rebase',
                           'provider.stamp_without_its_mode_stamps'),
       on=['rsc/test/prepare-commit-msg-hook.sh', 'src/main/stamp_signature.sh', 'src/main/provider.sh', 'src/main/provider.py'])
def check_commit_signature(run) -> None:
    """A commit an agent session drafts carries that session's Signature, in the checkout and in a worktree
    alike (issues/1216). A scratch repository's main checkout holds the machine binding and the
    prepare-commit-msg hook, installed as `corpus-yoga test install-hook` installs it - a copy of
    rsc/test/prepare-commit-msg-hook.sh - and no code; every commit is made in a `git worktree add` of it
    that holds the code, so the hook runs from the main checkout's .git/hooks and must find the stamp in
    the committing tree. A commit made with a declared provider's session variable set - and no root
    handed, as git starts a hook - reads `Signature: <machine>/<provider>/<session>`, its session the
    variable's first eight characters. A commit made with no provider's session variable set - a human at
    the keyboard - reads `Signature: <machine>`, the derivation's own answer. And a commit whose Signature
    cannot be derived - the venv the derivation runs in absent - is refused, the hook saying why, never
    signed with less than the environment provides. A commit in a worktree whose tree holds no stamp - a
    branch based on main before src/main/stamp_signature.sh - is refused, the hook naming the rebase onto
    origin/main that gives the tree one; a tree that holds its stamp without the execute bit is stamped by
    it, never told it holds none."""
    import os
    import shutil
    import subprocess
    import sys
    import tempfile
    session = 'abcdef12-0000-4000-8000-000000000000'
    machine = 'reading-room'
    with tempfile.TemporaryDirectory() as scratch:
        room = Path(scratch).resolve() / 'room'
        tree = Path(scratch).resolve() / 'tree'
        room.mkdir()
        (room / 'machine-name.txt').write_text(machine + '\n')
        environment = {name: value for name, value in os.environ.items()
                       if not name.startswith('CORPUS_YOGA_') and name != 'CLAUDE_CODE_SESSION_ID' and not name.startswith('GIT_')}
        environment |= {'CORPUS_YOGA_VENV': sys.prefix, 'CLAUDE_CODE_SESSION_ID': session,
                        'GIT_AUTHOR_NAME': 'a', 'GIT_AUTHOR_EMAIL': 'a@example.org', 'GIT_COMMITTER_NAME': 'a', 'GIT_COMMITTER_EMAIL': 'a@example.org'}
        def git(where: Path, *words: str, env: dict[str, str] = environment) -> subprocess.CompletedProcess:
            return subprocess.run(['git', '-C', str(where), *words], capture_output=True, text=True, env=env, timeout=120)
        git(room, 'init', '-q')
        git(room, 'commit', '-q', '--allow-empty', '-m', 'the root')
        git(room, 'worktree', 'add', '-q', '--detach', str(tree), 'HEAD')
        shutil.copytree(SRC, tree / 'src', ignore=shutil.ignore_patterns('__pycache__'))
        (tree / 'rsc').symlink_to(REPO_ROOT / 'rsc')
        shutil.copy(REPO_ROOT / 'pyrightconfig.json', tree / 'pyrightconfig.json')
        hook = room / '.git' / 'hooks' / 'prepare-commit-msg'
        hook.parent.mkdir(exist_ok=True)
        shutil.copy(REPO_ROOT / 'rsc' / 'test' / 'prepare-commit-msg-hook.sh', hook)
        hook.chmod(0o755)
        made = git(tree, 'commit', '-q', '--allow-empty', '-m', 'a commit')
        message = git(tree, 'log', '-1', '--format=%B').stdout
        human_environment = {name: value for name, value in environment.items() if name != 'CLAUDE_CODE_SESSION_ID'}
        human = git(tree, 'commit', '-q', '--allow-empty', '-m', 'a human commit', env=human_environment)
        human_said = [line for line in git(tree, 'log', '-1', '--format=%B').stdout.splitlines() if line.startswith('Signature:')]
        environment['CORPUS_YOGA_VENV'] = str(tree / 'no-venv-here')
        before = git(tree, 'rev-parse', 'HEAD').stdout.strip()
        underived = git(tree, 'commit', '-q', '--allow-empty', '-m', 'a commit no Signature can be derived for')
        after = git(tree, 'rev-parse', 'HEAD').stdout.strip()
        underived_said = [line for line in git(tree, 'log', '-1', '--format=%B').stdout.splitlines() if line.startswith('Signature:')]
        environment['CORPUS_YOGA_VENV'] = sys.prefix
        stampless = Path(scratch).resolve() / 'stampless'
        git(room, 'worktree', 'add', '-q', '--detach', str(stampless), 'HEAD')
        stampless_before = git(stampless, 'rev-parse', 'HEAD').stdout.strip()
        stampless_made = git(stampless, 'commit', '-q', '--allow-empty', '-m', 'a commit in a tree with no stamp')
        stampless_after = git(stampless, 'rev-parse', 'HEAD').stdout.strip()
        (tree / 'src' / 'main' / 'stamp_signature.sh').chmod(0o644)
        modeless = git(tree, 'commit', '-q', '--allow-empty', '-m', 'a commit whose stamp lost its execute bit')
        modeless_said = [line for line in git(tree, 'log', '-1', '--format=%B').stdout.splitlines() if line.startswith('Signature:')]
    want = f'Signature: {machine}/claude/{session[:8]}'
    said = [line for line in message.splitlines() if line.startswith('Signature:')]
    ok = made.returncode == 0 and said == [want]
    run("provider: a commit an agent session drafts in a worktree carries the session's Signature, the hook given its root by git",
        ok, None if ok else f'the commit {"failed: " + made.stderr.strip()[-160:] if made.returncode else "reads " + repr(said)}, where [{want!r}]',
        check='provider.commit_carries_its_session')
    unsigned_ok = human.returncode == 0 and human_said == [f'Signature: {machine}']
    run('provider: a commit made with no session variable set - a human at the keyboard - carries the machine alone',
        unsigned_ok, None if unsigned_ok else
        f'the commit {"failed: " + human.stderr.strip()[-160:] if human.returncode else "reads " + repr(human_said)}, where [{"Signature: " + machine!r}]',
        check='provider.commit_without_a_session_carries_the_machine')
    refused = underived.returncode != 0 and after == before and 'Signature' in underived.stderr
    run('provider: a commit whose Signature cannot be derived is refused, the hook saying why',
        refused, None if refused else
        f'the commit {"went through, signed " + repr(underived_said) if underived.returncode == 0 else "was refused saying " + repr(underived.stderr.strip()[-200:])}',
        check='provider.underivable_signature_refuses_the_commit')
    named = (stampless_made.returncode != 0 and stampless_after == stampless_before
             and 'NOT DONE' in stampless_made.stderr and 'origin/main' in stampless_made.stderr)
    run('provider: a commit in a tree that holds no stamp is refused, the hook naming the rebase onto origin/main',
        named, None if named else
        f'the commit {"went through" if stampless_made.returncode == 0 else "was refused saying " + repr(stampless_made.stderr.strip()[-200:])}',
        check='provider.stampless_tree_refuses_naming_the_rebase')
    stamped = modeless.returncode == 0 and modeless_said == [want]
    run('provider: a commit in a tree that holds its stamp without the execute bit is stamped by it',
        stamped, None if stamped else
        f'the commit {"was refused saying " + repr(modeless.stderr.strip()[-200:]) if modeless.returncode else "reads " + repr(modeless_said)}, where [{want!r}]',
        check='provider.stamp_without_its_mode_stamps')


@check(tier='code', says=('forge.syntactic_class_is_the_regenerated_artifacts',), on=['src/main/cli/forge/forge.sh', 'src/test/dev/run.sh', 'src/test/dev/run.py'])
def check_syntactic_class(run) -> None:
    """A relocation takes a conflict by the syntactic rule only where it lies in the regenerated artifacts
    (CONTRIBUTING.md), and those are exactly what the dev gate rewrites: a file taken from the branch
    that nothing rewrites halts the settle once main has changed it (issues/1445). rsc/test/ also tracks the two git hooks, code like any other, so a conflict
    in one halts the relocation as one in the source does. Given conflicted paths, the forge names those
    outside the class."""
    import re
    import subprocess
    forge_sh, gate_sh = SRC / 'main' / 'cli' / 'forge' / 'forge.sh', SRC / 'test' / 'dev' / 'run.sh'

    def listed(source: Path, name: str) -> set[str]:
        found = re.search(rf'^{name} ?= ?[({{](.*?)[)}}]$', source.read_text(), flags=re.M | re.S)
        return {word.strip('\'",') for word in found.group(1).split()} if found else set()
    taken = listed(forge_sh, 'SYNTACTIC_CLASS')
    rewritten = {gate_sh.name: listed(gate_sh, 'ARTIFACTS'), 'run.py': listed(gate_sh.with_name('run.py'), 'ARTIFACTS')}
    conflicted = [*sorted(taken), 'rsc/test/pre-commit-hook.sh', 'rsc/test/prepare-commit-msg-hook.sh', 'src/main/corpus.py']
    said = subprocess.run(['bash', '-c', 'source "$1"; outside_the_syntactic_class', '_', str(forge_sh)],
                          input=''.join(f'{path}\n' for path in conflicted), capture_output=True, text=True, timeout=30)
    outside = said.stdout.split()
    want = ['rsc/test/pre-commit-hook.sh', 'rsc/test/prepare-commit-msg-hook.sh', 'src/main/corpus.py']
    run('forge: a relocation takes only the regenerated artifacts by the syntactic rule, a hook halting as the source does',
        outside == want and taken and all(names == taken for names in rewritten.values()), None if outside == want and taken and all(names == taken for names in rewritten.values()) else
        f'the forge takes {sorted(taken)} from the branch, where the gate rewrites {({name: sorted(names) for name, names in rewritten.items()})}' if outside == want else
        f'the forge names {outside} outside the class, where {want}' + (f' ({said.stderr.strip().splitlines()[-1]})' if said.stderr.strip() else ''),
        check='forge.syntactic_class_is_the_regenerated_artifacts')


@check(tier='code', on=['src/main/cli/forge/forge.sh', 'src/test/dev/run.sh'], says=(
    'forge.settle_gates_the_relocated_tree',
    'forge.data_gate_runs_the_head_being_merged',
    'gate.hands_another_tree_its_own_root',
    'gate.refusal_names_its_condition',
))
def check_settle_gates_the_relocated_tree(run) -> None:
    """The dev gate a relocation runs on its worktree gates that worktree, with the worktree as its root
    (issues/1230): the forge is started with the root of the checkout it runs in, and src/test/dev/run.sh
    refuses a root that is not the tree it stands in. A gate that hands over to another tree's gate hands
    that tree's root with it, and a gate that refuses names the condition that refused it. The merge's
    data gate runs the pipeline of the worktree at the head being merged, with that worktree as its root."""
    import shutil
    import tempfile
    forge_sh = SRC / 'main' / 'cli' / 'forge' / 'forge.sh'
    gate_sh = SRC / 'test' / 'dev' / 'run.sh'
    stub = '#!/bin/bash\nprintf "%s" "$CORPUS_YOGA_ROOT" > "${0%/src/*}/handed-root"\n'   # written in the stub's own tree
    with tempfile.TemporaryDirectory() as scratch:
        tree = Path(scratch).resolve() / 'relocated'
        (tree / 'src' / 'test' / 'dev').mkdir(parents=True)
        subprocess.run(['git', 'init', '-q', str(tree)], check=True, env=planted_environment())
        launcher, tree_gate = tree / 'corpus-yoga', tree / 'src' / 'test' / 'dev' / 'run.sh'
        tree_pipeline = tree / 'src' / 'main' / 'cli' / 'pipeline' / 'pipeline.sh'
        tree_pipeline.parent.mkdir(parents=True)
        launcher.write_text('#!/bin/bash\nexit 0\n')
        tree_gate.write_text(stub)
        tree_pipeline.write_text(stub)
        launcher.chmod(0o755); tree_gate.chmod(0o755); tree_pipeline.chmod(0o755)
        handed = {**planted_environment(), 'CORPUS_YOGA_ROOT': str(REPO_ROOT),
                  tier.DECLARATION: send.dispatched('src/main/cli/forge/rebase.json')}

        def handed_root() -> str:
            said = tree / 'handed-root'
            root = said.read_text() if said.is_file() else 'nothing'
            said.unlink(missing_ok=True)
            return root
        settled = subprocess.run(['bash', '-c', 'source "$1"; settle "$2"', '_', str(forge_sh), str(tree)],
                                 capture_output=True, text=True, cwd=REPO_ROOT, env=handed, timeout=60)
        root = handed_root()
        gated = root == str(tree)
        run('forge: the settle gates the relocated worktree with that worktree as its root', gated,
            None if gated else f'the worktree\'s gate was handed the root {root!r}, where {str(tree)!r}'
            + (f' ({settled.stderr.strip().splitlines()[-1]})' if settled.stderr.strip() else ''),
            check='forge.settle_gates_the_relocated_tree')

        piped = subprocess.run(['bash', '-c', 'source "$1"; gate_pipeline "$2" run', '_', str(forge_sh), str(tree)],
                               capture_output=True, text=True, cwd=REPO_ROOT, env=handed, timeout=60)
        root = handed_root()
        merged = root == str(tree)
        run("forge: the merge's data gate runs the pipeline at the head being merged, with its worktree as the root", merged,
            None if merged else f'the worktree\'s pipeline was handed the root {root!r}, where {str(tree)!r}'
            + (f' ({piped.stderr.strip().splitlines()[-1]})' if piped.stderr.strip() else ''),
            check='forge.data_gate_runs_the_head_being_merged')

        handed_on = subprocess.run([str(gate_sh)], capture_output=True, text=True, cwd=tree, env=handed, timeout=60)
        root = handed_root()
        own = root == str(tree)
        run("gate: a gate that hands over to another tree's gate hands that tree's root with it", own,
            None if own else f'the other tree\'s gate was handed the root {root!r}, where {str(tree)!r}'
            + (f' ({handed_on.stderr.strip().splitlines()[0]})' if handed_on.stderr.strip() else ''),
            check='gate.hands_another_tree_its_own_root')

        shutil.copy2(gate_sh, tree_gate)
        refused = subprocess.run([str(tree_gate)], capture_output=True, text=True, cwd=tree, env=handed, timeout=60)
        said = refused.stderr.strip()
        named = refused.returncode != 0 and 'no executable' not in said and str(REPO_ROOT) in said and str(tree) in said
        run('gate: a gate handed the root of a tree other than its own refuses, naming both trees', named,
            None if named else f'it exited {refused.returncode} saying {said[:300]!r}',
            check='gate.refusal_names_its_condition')


@check(tier='code', on=['src/main/cli/forge', 'src/test'], says=(
    'forge.aim_one_line_per_issue',
    'forge.issue_is_a_should_with_wired_relations',
    'forge.anchor_names_the_machine',
    'forge.a_mention_is_never_refused',
    'forge.a_raised_pr_closes_nothing',
    'forge.a_pr_says_its_intent_and_extent',
    'forge.an_anchor_says_its_kind',
    'forge.default_branch_refuses_a_force_push',
    'forge.merge_names_its_issues',
    'forge.squash_read_back',
    'forge.rebase_refuses_where_merge_refuses',
    'forge.relocation_levels_every_local_copy',
    'forge.relocation_keeps_a_red_settles_evidence',
    'forge.rebase_concludes_in_the_tree_it_converged_on',
))
def check_forge_aim(run) -> None:
    """A PR's aim is one line per issue in the aim's one grammar: the merge reads
    the aimed set from it and refuses any other spelling, so that the set the flip
    rewrites and the set the forge closes are one. A body aiming at two issues in one line is
    refused, never read as aiming at one."""
    import importlib
    try:
        aim = importlib.import_module('forge.aim')
    except ModuleNotFoundError:
        run('forge: a PR\'s aim is one line per issue in one grammar', False,
            'src/main/cli/forge has no aim grammar: the merge reads aims by a regex over prose', check='forge.aim_one_line_per_issue')
        return
    one_line_two_issues = '## why\n\n- aims to complete #876 - every effecting verb not on the flow reports through the act\'s one shape - and, with #877 merged, #801, whose every effecting verb then reports\n'  # GitHub's grammar, hashed
    refused = False
    try:
        aim.aimed(one_line_two_issues)
    except ValueError:
        refused = True
    run('forge: a line that aims at two issues is refused', refused,
        None if refused else 'pull/879\'s aim line was read as one aim and issues/801 stayed open', check='forge.aim_one_line_per_issue')
    body = '\n'.join(['Signature: a/b/0123abcd', '', '## why', '', aim.line(876, 'the first should'), aim.line(801, 'the second should'),
                      '', '## what', '', 'a mention wears backticks: `aims to complete #1` is said about, not aimed'])  # GitHub's grammar, hashed
    read = aim.aimed(body)
    run('forge: the aim lines raise writes are the aims merge reads', read == [876, 801],
        None if read == [876, 801] else f'read {read}', check='forge.aim_one_line_per_issue')
    armed = aim.flipped(body)
    flipped_ok = '- closes #876 - the first should' in armed and '- closes #801 - the second should' in armed and aim.PHRASE not in armed.replace('`aims to complete #1`', '')  # GitHub's grammar, hashed
    run('forge: the flip rewrites each aim line to closes and nothing else', flipped_ok,
        None if flipped_ok else f'the armed body reads {armed[:200]}', check='forge.aim_one_line_per_issue')
    # An issue is raised from its should and its relations (issues/887): a title that is not a
    # should, and a relation narrated in prose, are refused before any send.
    try:
        should = importlib.import_module('forge.should')
    except ModuleNotFoundError:
        run('forge: an issue\'s title is a should and its relations are wired, never narrated', False,
            'src/main/cli/forge has no issue grammar: the title and the relations are checked by review alone', check='forge.issue_is_a_should_with_wired_relations')
        return
    def refuses(call) -> bool:
        try:
            call()
        except ValueError:
            return True
        return False
    title_held = (refuses(lambda: should.check_title('the forge noun becomes dev'))
                  and refuses(lambda: should.check_title('the merge should close #801'))  # GitHub's grammar, hashed
                  and not refuses(lambda: should.check_title('an issue should be raised by the forge')))
    run('forge: an issue\'s title is a should and its relations are wired, never narrated', title_held,
        None if title_held else 'a title without the word, or with an issue number, passed as a should', check='forge.issue_is_a_should_with_wired_relations')
    clean = '## currently\n\n### as is\n\n- a fact.\n\n## but, in future\n\n- a should; `part of #1` said about.\n'  # GitHub's grammar, hashed
    body_held = (not refuses(lambda: should.check_body(clean))
                 and refuses(lambda: should.check_body(clean.replace('a fact.', 'a fact, blocked by #3.')))  # GitHub's grammar, hashed
                 and refuses(lambda: should.check_body(clean.replace('a should;', 'a should, part of #740;')))  # GitHub's grammar, hashed
                 and refuses(lambda: should.check_body(clean.replace('a fact.', 'a fact, blocked by issue #3.')))  # GitHub's grammar, hashed
                 and not refuses(lambda: should.check_body(clean.replace('a fact.', 'a fact of issue #3, as pull #4 left it.')))  # GitHub's grammar, hashed
                 and refuses(lambda: should.check_body(clean.replace('## currently', '## currently\n\n### as at\n\nmain @ abc')))
                 and refuses(lambda: should.check_body('## but, in future\n\n- a should.\n\n## currently\n\n### as is\n')))
    run('forge: an issue\'s body is the template\'s sections, and narrates no relation', body_held,
        None if body_held else 'a narrated relation, a hand-written as-at, or sections out of order passed', check='forge.issue_is_a_should_with_wired_relations')

    # An issue's as-at and a superseded issue's note name the machine and nothing of the
    # stamped line (issues/897): the raise runs whole over a stub forge and a stub triad. The
    # fixture is the live bug: issues/896 and issues/1098 were raised with the attribution
    # word and its colon before the machine.
    import contextlib
    import importlib.util
    import io
    import tempfile
    raise_at = importlib.util.spec_from_file_location('forge_raise_anchor', SRC / 'main' / 'cli' / 'forge' / 'raise.py')
    assert raise_at is not None and raise_at.loader is not None
    raising = importlib.util.module_from_spec(raise_at)
    raise_at.loader.exec_module(raising)
    written: dict[str, str] = {}
    class StubForge:
        SendRefused = send.SendRefused
        @staticmethod
        def run(_face: str, name: str, *args: str) -> str:
            if name == 'default-branch':
                return 'main'
            if name == 'read':
                return '0123456789abcdef\ta subject (#7)' if '/commits/' in args[0] else 'issues'  # GitHub's grammar, hashed
            if name == 'issue':
                return 'OPEN\tan open should'
            if name == 'create-issue':
                written['body'] = Path(args[args.index('--body-file') + 1]).read_text()
                return 'https://github.com/an-owner/a-repository/issues/5'
            if name == 'close':
                written['note'] = args[args.index('--comment') + 1]
            return ''
    class StubTriad:
        @staticmethod
        def signature() -> str:
            return 'a-room/claude/0123abcd'
        @staticmethod
        def machine() -> str:
            return 'a-room'
        @staticmethod
        def unsigned() -> None:
            return None
    stood = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        for name, stub in (('send', StubForge), ('provider', StubTriad), ('RECORD', Path(tmp) / 'record')):
            setattr(raising, name, stub)
        kept = raising.post.send
        raising.post.send = StubForge
        drafted = Path(tmp) / 'body.md'
        drafted.write_text('## currently\n\n### as is\n\n- a fact.\n\n## but, in future\n\n- a should.\n')
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                raising.main(['issue', '--title', 'a thing should hold', '--body', str(drafted), '--supersedes', '3'])
        finally:
            os.chdir(stood)
            raising.post.send = kept
    anchors = [line for line in written.get('body', '').splitlines() if line.startswith('main @ ')]
    note = written.get('note', '')
    named = (len(anchors) == 1 and re.fullmatch(r'main @ 0123456, after pull #7 merged; raised from a-room on \d{4}-\d{2}-\d{2}', anchors[0]) is not None  # GitHub's grammar, hashed
             and note.startswith('Signature: a-room/claude/0123abcd\n') and "word, a-room, " in note)
    run('forge: an issue\'s as-at and a superseded issue\'s note name the machine, never the stamped line\'s head', named,
        None if named else f'the as-at reads {anchors!r}; the note opens {note[:120]!r}', check='forge.anchor_names_the_machine')

    # A body speaks about what the forge writes by mentioning it - in backticks or in a fenced
    # block (issues/898): every refusal of a token is read off the bare text, so a mention
    # passes and the token itself, used, is still refused.
    mention = ('## currently\n\n### as is\n\n- the raise stamps the `Signature:` line and the `### as at` heading:\n\n'
               '```\nSignature: a-room/claude/0123abcd\n\n### as at\n\nGenerated with a harness\n```\n\n## but, in future\n\n- a should.\n')
    used = mention.replace('- a should.', '- a should.\n\nSignature: a-room/claude/0123abcd')
    with tempfile.TemporaryDirectory() as tmp:
        def drafts(text: str) -> bool:
            (Path(tmp) / 'body.md').write_text(text)
            try:
                raising.post.drafted(Path(tmp) / 'body.md')
            except raising.post.Refused:
                return False
            return True
        mentioned = not refuses(lambda: should.check_body(mention)) and drafts(mention)
        still = refuses(lambda: should.check_body(used)) and not drafts(used) and not drafts(mention + '\nCo-Authored-By: a harness\n')
    run('forge: a body\'s mention of what the forge writes is never refused, and its use still is', mentioned and still,
        None if mentioned and still else 'a mention in backticks or in a fenced block is refused' if not mentioned else 'an attribution line or a footer in the body\'s own text passed',
        check='forge.a_mention_is_never_refused')

    # GitHub closes on each of its words directly before a reference, and on no word before
    # `issue #N`: a PR's body as drafted holds none of the first and may hold the second.
    import types
    asked = types.SimpleNamespace(issue=['5'], head='a-branch', title=None, blocked_by=None, blocks=None, supersedes=None)
    def raisable(text: str) -> bool:
        try:
            raising.check_pr(asked, f'## what\n\n### intent\n\na result.\n\n### extent\n\n- a feature.\n\n## how\n\n{text}\n')
        except raising.post.Refused:
            return False
        return True
    words = ('close', 'closes', 'closed', 'fix', 'fixes', 'fixed', 'resolve', 'resolves', 'resolved')
    enacting = [f'This {word} #12.' for word in words] + [  # GitHub's grammar, hashed
        'Fixes: #12', 'does NOT close #12', 'fixes\n#12', 'fixes an-owner/a-repository#12', 'fixes GH-12',  # GitHub's grammar, hashed
        'fixes https://github.com/an-owner/a-repository/issues/12']
    referring = ['issue #12, as pull #13 left it', 'this fixes issue #12 in part', 'a prefix issue #12', 'about `fixes #12`']  # GitHub's grammar, hashed
    passed, turned_away = [text for text in enacting if raisable(text)], [text for text in referring if not raisable(text)]
    run('forge: a PR is raised with no word GitHub closes on before a reference, and with any reference besides', not passed and not turned_away,
        None if not passed and not turned_away else f'it would raise {passed!r}; it refuses {turned_away!r}',
        check='forge.a_raised_pr_closes_nothing')

    # A PR's what says its intent, then its extent (issues/1451), as the template shows them.
    def says_both(text: str) -> bool:
        try:
            raising.check_pr(asked, text)
        except raising.post.Refused:
            return False
        return True
    whole = '## what\n\n### intent\n\n```\na result\n```\n\n### extent\n\n- a feature.\n\n## how\n\na reason.\n'
    template = (REPO_ROOT / '.github' / 'PULL_REQUEST_TEMPLATE.md').read_text()
    kept = {'both parts, the intent a fenced block': whole, "the template's own sections": template[template.index('\n## what'):]}
    lacking = {'neither part': '## what\n\n- a feature.\n\n## how\n\na reason.\n',
               'no intent': whole.replace('### intent\n\n', ''),
               'no extent': whole.replace('### extent\n\n', ''),
               'an empty intent': whole.replace('```\na result\n```\n', ''),
               'an intent that is a comment alone': whole.replace('```\na result\n```', '<!-- a result -->'),
               'an empty extent': whole.replace('- a feature.\n', ''),
               'the extent first': '## what\n\n### extent\n\n- a feature.\n\n### intent\n\na result.\n',
               'both parts under how': '## what\n\n- a feature.\n\n## how\n\n### intent\n\na result.\n\n### extent\n\na reason.\n',
               'the parts in a fenced block': '## what\n\n```\n### intent\n\na result.\n\n### extent\n\n- a feature.\n```\n'}
    raises, refused = [what for what, text in lacking.items() if says_both(text)], [what for what, text in kept.items() if not says_both(text)]
    run("forge: a PR is raised only where its what says its intent and then its extent, as the template shows them", not raises and not refused,
        None if not raises and not refused else f'it would raise a body with {raises!r}; it refuses one with {refused!r}',
        check='forge.a_pr_says_its_intent_and_extent')

    # Issues and pull requests share one sequence: the raise runs whole over a stub forge that
    # holds 12 as an issue and 13 as a pull request, and what it creates is what it let through.
    created: list[str] = []
    class KindedForge:
        SendRefused = send.SendRefused
        @staticmethod
        def run(_face: str, name: str, *args: str) -> str:
            if name in ('create-pr', 'create-issue'):
                created.append(name)
                return 'https://github.com/an-owner/a-repository/issues/20'
            if name == 'read':
                return '0123456789abcdef\ta subject' if '/commits/' in args[0] else 'pull' if args[0].endswith('/13') else 'issues'
            return {'issue': 'OPEN\tan open should', 'default-branch': 'main'}.get(name, '')
    def raised(kind: str, text: str) -> bool:
        created.clear()
        with tempfile.TemporaryDirectory() as tmp:
            for name, stub in (('send', KindedForge), ('RECORD', Path(tmp) / 'record')):
                setattr(raising, name, stub)
            kept = raising.post.send
            raising.post.send = KindedForge
            drafted = Path(tmp) / 'body.md'
            drafted.write_text(f'## what\n\n### intent\n\na result.\n\n### extent\n\n- {text}\n' if kind == 'pr' else f'## currently\n\n### as is\n\n- {text}\n\n## but, in future\n\n- a should.\n')
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    raising.main(['pr', '5', '--head', 'a-branch', '--body', str(drafted)] if kind == 'pr'
                                 else ['issue', '--title', 'a thing should hold', '--body', str(drafted)])
            finally:
                os.chdir(stood)
                raising.post.send = kept
        return bool(created)
    unnamed = ['see #12', 'see (#12)', 'see issue #12 and #13', 'see tissue #12', 'see issue #13', 'see pull #12']  # GitHub's grammar, hashed
    named_kinds = ['see issue #12 and pull #13', 'Issue #12 stands', 'about `#12`', 'an-owner/a-repository#12', 'a page.html#12', 'no anchor']  # GitHub's grammar, hashed
    let_through = [f'{kind}: {text}' for kind in ('pr', 'issue') for text in unnamed if raised(kind, text)]
    kept_out = [f'{kind}: {text}' for kind in ('pr', 'issue') for text in named_kinds if not raised(kind, text)]
    run('forge: a raised body says of each number whether it is an issue or a pull request, as the forge holds it', not let_through and not kept_out,
        None if not let_through and not kept_out else f'it raises {let_through!r}; it refuses {kept_out!r}', check='forge.an_anchor_says_its_kind')

    # The default branch's protection is declared and reconciled (issues/623): over an
    # unprotected branch each declared row is a drift whose remedy is the one call that sets
    # the protection whole, and over a branch protected as declared each row agrees.
    reconciler = [str(SRC / 'run_python_script.sh'), str(SRC / 'main' / 'cli' / 'forge' / 'reconcile.py'), str(SRC / 'main' / 'cli' / 'forge' / 'forge.csv')]
    repository = json.dumps({'full_name': 'an-owner/a-repository', 'default_branch': 'main'})
    def reconciled(protection: str) -> dict[str, tuple[str, str]]:
        said = subprocess.run(reconciler + [protection], input=repository, capture_output=True, text=True, cwd=REPO_ROOT).stdout
        return {cells[1]: (cells[0], cells[3]) for cells in (line.split('\t') for line in said.splitlines())
                if len(cells) > 3 and cells[1].startswith('protection.')}
    bare_branch = reconciled('{}')
    held = reconciled(json.dumps({'allow_force_pushes': {'enabled': False}, 'allow_deletions': {'enabled': False}, 'enforce_admins': {'enabled': True}}))
    remedies = {remedy for _state, remedy in bare_branch.values()}
    refuses_it = ('protection.allow_force_pushes' in bare_branch and all(state == 'DRIFT' for state, _remedy in bare_branch.values())
                  and len(remedies) == 1 and next(iter(remedies)).startswith('gh api -X PUT repos/an-owner/a-repository/branches/main/protection ')
                  and '-F allow_force_pushes=false' in next(iter(remedies))
                  and bool(held) and all(state == 'OK' for state, _remedy in held.values()))
    run('forge: the default branch\'s protection is declared, a drift where the forge lacks it and its remedy the one call that sets it', refuses_it,
        None if refuses_it else f'over an unprotected branch the rows read {bare_branch!r}; over a protected one {held!r}', check='forge.default_branch_refuses_a_force_push')

    # The squash step over a stub forge (issues/931): a merge call whose reply is lost over a
    # PR the forge has merged concludes, one over a PR the forge holds open refuses. The
    # fixture is the live bug: pull/930's squash went through, gh's reply was reset, and the
    # merge restored the body and called the squash refused.
    forge_sh = SRC / 'main' / 'cli' / 'forge' / 'forge.sh'
    has_step = re.search(r'^squashed\(\)', forge_sh.read_text(), re.M) is not None
    exits: dict[str, int] = {}
    if has_step:
        import tempfile
        for state in ('MERGED', 'OPEN'):
            with tempfile.TemporaryDirectory() as stub:
                gh = Path(stub) / 'gh'
                gh.write_text('#!/bin/bash\ncase "$1 $2" in "pr merge") exit 1 ;; "pr view") echo ' + state + ' ;; *) exit 1 ;; esac\n')
                gh.chmod(0o755)
                done = subprocess.run(['bash', '-c', 'source "$1"; squashed 1 deadbeef 1 0', '_', str(forge_sh)], capture_output=True, text=True,
                                      env={**{k: v for k, v in os.environ.items() if k != 'CORPUS_YOGA_NO_SEND'},   # the stub forge is local
                                           'PATH': f'{stub}:{os.environ["PATH"]}', tier.DECLARATION: send.dispatched('src/main/cli/forge/merge.json')},
                                      cwd=REPO_ROOT)
                exits[state] = done.returncode
    # The merge's verdict names each aimed issue it closed, and each it did not, by its anchor (issues/1044)
    said = subprocess.run(['bash', '-c', 'source "$1"; merged 7 0123abcd "issues/5 issues/6" "issues/8"', '_', str(forge_sh)],
                          capture_output=True, text=True, cwd=REPO_ROOT).stdout.strip()
    named = 'did close issues/5, issues/6; did NOT close issues/8' in said
    run('forge: a merge\'s verdict names each issue it closed and each it did not', named,
        None if named else f'merged 7 with issues/5 and issues/6 closed and issues/8 open says {said[:160]!r}', check='forge.merge_names_its_issues')
    run('forge: a squash whose reply is lost is read back from the forge - merged concludes, open refuses',
        has_step and exits.get('MERGED') == 0 and exits.get('OPEN') == 1,
        'forge.sh has no squashed step: the merge reads gh pr merge\'s exit alone' if not has_step
        else f'over a merged PR the step exited {exits["MERGED"]}, over an open one {exits["OPEN"]}', check='forge.squash_read_back')

    # The rebase is the merge's own relocation on the reader's word (issues/1147): one step refuses
    # for both, so over a stub forge holding the PR closed each verb ends NOT DONE for one reason.
    import tempfile
    ended: dict[str, tuple[int, str] | str] = {}
    for verb in ('merge', 'rebase'):
        declared = (SRC / 'main' / 'cli' / 'forge' / f'{verb}.json').is_file()
        chained = re.search(rf'^{verb}_chain\(\)', forge_sh.read_text(), re.M) is not None
        if not (declared and chained):
            ended[verb] = f'no forge {verb} declared and chained'
            continue
        with tempfile.TemporaryDirectory() as stub:
            gh = Path(stub) / 'gh'
            gh.write_text('#!/bin/bash\ncase "$1 $2" in "pr view") printf "CLOSED\\tmain\\tissue-7-x\\n" ;; *) exit 1 ;; esac\n')
            gh.chmod(0o755)
            done = subprocess.run(['bash', '-c', f'source "$1"; {verb}_chain 7', '_', str(forge_sh)], capture_output=True, text=True,
                                  env={**{k: v for k, v in os.environ.items() if k != 'CORPUS_YOGA_NO_SEND'},   # the stub forge is local
                                       'PATH': f'{stub}:{os.environ["PATH"]}', tier.DECLARATION: send.dispatched(f'src/main/cli/forge/{verb}.json')},
                                  cwd=REPO_ROOT)
            verdict = next((line.strip() for line in done.stdout.splitlines() if ': NOT DONE - ' in line), '')
            ended[verb] = (done.returncode, verdict.split(': NOT DONE - ', 1)[-1])
    merge_end = ended.get('merge')
    alike = isinstance(merge_end, tuple) and merge_end == ended.get('rebase') and merge_end[0] == 1 and 'CLOSED' in merge_end[1]
    run('forge: the rebase refuses where the merge refuses, by the one step both take', alike,
        None if alike else f'over a closed PR the merge ended {ended.get("merge")!r} and the rebase {ended.get("rebase")!r}',
        check='forge.rebase_refuses_where_merge_refuses')

    # A relocation brings every local copy of the branch level with the forge's new head, checked
    # out or not, unless the copy holds commits the forge's old head lacked; and a PR is behind
    # its base by the forge's head, never by a local copy (issues/1147).
    planted = planted_environment()

    def git(repo: Path, *words: str) -> str:
        return subprocess.run(['git', '-C', str(repo), *words], capture_output=True, text=True, check=True, env=planted).stdout.strip()
    leveled: dict[str, object] = {}
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        quiet = planted
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(root / 'forge.git')], check=True, env=planted)
        for clone in ('reader', 'mover'):
            subprocess.run(['git', 'clone', '-q', str(root / 'forge.git'), str(root / clone)], check=True, capture_output=True, env=planted)
        def commit(repo: Path, name: str) -> None:
            (repo / name).write_text(name + '\n')
            subprocess.run(['git', '-C', str(repo), 'add', name], check=True, env=planted)
            subprocess.run(['git', '-C', str(repo), 'commit', '-q', '-m', name], check=True, env=quiet)
        reader, mover = root / 'reader', root / 'mover'
        commit(reader, 'base'); git(reader, 'push', '-q', 'origin', 'main')
        git(reader, 'checkout', '-q', '-b', 'feature'); commit(reader, 'feature'); git(reader, 'push', '-q', 'origin', 'feature')
        git(reader, 'checkout', '-q', 'main')
        git(mover, 'fetch', '-q', 'origin'); git(mover, 'checkout', '-q', 'main'); git(mover, 'pull', '-q')
        commit(mover, 'moved'); git(mover, 'push', '-q', 'origin', 'main')
        old = git(reader, 'rev-parse', 'refs/heads/feature')
        git(mover, 'checkout', '-q', '-b', 'feature', 'origin/feature')
        subprocess.run(['git', '-C', str(mover), 'rebase', '-q', 'main'], check=True, capture_output=True, env=quiet)
        git(mover, 'push', '-q', '--force', 'origin', 'feature')
        # a second relocation, so the reader's copy - never brought level - is stale by two, and is
        # no ancestor of any head the forge has held since (issues/1153)
        git(mover, 'checkout', '-q', 'main'); commit(mover, 'moved again'); git(mover, 'push', '-q', 'origin', 'main')
        git(mover, 'checkout', '-q', 'feature')
        subprocess.run(['git', '-C', str(mover), 'rebase', '-q', 'main'], check=True, capture_output=True, env=quiet)
        git(mover, 'push', '-q', '--force', 'origin', 'feature')
        git(reader, 'fetch', '-q', 'origin')
        new = git(reader, 'rev-parse', 'refs/remotes/origin/feature')
        if re.search(r'^level_local\(\)', forge_sh.read_text(), re.M) and re.search(r'^pr_behind\(\)', forge_sh.read_text(), re.M):
            def call(script: str) -> str:
                return subprocess.run(['bash', '-c', f'source "$1"; {script}', '_', str(forge_sh)], capture_output=True, text=True, cwd=REPO_ROOT, env=planted).stdout
            def fate() -> str:
                said = call(f'level_local "{reader}" feature main main >/dev/null; echo "$PR_LOCAL"').strip().splitlines()
                return said[-1] if said else ''
            leveled['level'] = (fate(), git(reader, 'rev-parse', 'refs/heads/feature') == new)
            leveled['same'] = (fate(), git(reader, 'rev-parse', 'refs/heads/feature') == new)
            git(reader, 'branch', '-q', '-f', 'feature', old); git(reader, 'checkout', '-q', 'feature'); commit(reader, 'unpushed'); git(reader, 'checkout', '-q', 'main')
            held = git(reader, 'rev-parse', 'refs/heads/feature')
            leveled['kept'] = (fate(), git(reader, 'rev-parse', 'refs/heads/feature') == held)
            behind = call(f'pr_behind "{reader}" main {old} && echo behind || echo level').strip()
            standing = call(f'pr_behind "{reader}" main {new} && echo behind || echo level').strip()
            leveled['behind'] = (behind, standing)
        else:
            leveled['steps'] = 'forge.sh has no level_local or no pr_behind'
    want_level = {'level': ('level', True), 'same': ('same', True), 'kept': ('kept', True), 'behind': ('behind', 'level')}
    run('forge: a relocation brings every local copy of the branch level, and a PR is behind its base by the forge\'s head', leveled == want_level,
        None if leveled == want_level else f'read {leveled}, where {want_level}', check='forge.relocation_levels_every_local_copy')

    # A red settle keeps its evidence (issues/1147): the relocation worktree is disposed of whatever
    # happens, and with it the run.log and report that name the failing check - so they are kept first.
    forge_text = forge_sh.read_text()
    kept: object = 'forge.sh has no kept_settle'
    if re.search(r'^kept_settle\(\)', forge_text, re.M):
        with tempfile.TemporaryDirectory() as scratch:
            worktree, dest = Path(scratch) / 'wt', Path(scratch) / 'kept'
            (worktree / 'rsc' / 'test').mkdir(parents=True)
            (worktree / 'rsc' / 'test' / 'run.log').write_text('  ✗ some.check\n')
            (worktree / 'logs' / 'test' / 'run').mkdir(parents=True)
            (worktree / 'logs' / 'test' / 'run' / 'x.report').write_text('the report\n')
            subprocess.run(['bash', '-c', 'source "$1"; kept_settle "$2" "$3" >/dev/null', '_', str(forge_sh), str(worktree), str(dest)],
                           capture_output=True, text=True, cwd=REPO_ROOT, env=planted)
            kept = sorted((p.name, p.read_text()) for p in dest.iterdir()) if dest.is_dir() else 'nothing kept'
    want_kept = [('run.log', '  ✗ some.check\n'), ('x.report', 'the report\n')]
    run("forge: a red settle's run.log and report are kept before the relocation worktree is disposed of", kept == want_kept,
        None if kept == want_kept else f'kept {kept!r}, where {want_kept!r}', check='forge.relocation_keeps_a_red_settles_evidence')

    # The rebase's conclusion runs in the tree its resync converged on (issues/1147, as the merge's
    # does - issues/910): a resync can rewrite forge.sh and the phrases its verdict reads, so the
    # verdict is said by the forge.sh on disk after it, never by the process that read the old one.
    concluded = ''
    with tempfile.TemporaryDirectory() as scratch:
        tree = Path(scratch)
        (tree / 'src' / 'main' / 'cli' / 'forge').mkdir(parents=True)
        (tree / 'src' / 'main' / 'cli' / 'forge' / 'forge.sh').write_text('rebase_concluded() { echo "concluded by the converged tree: $*"; }\n')
        script = ('source "$1"; REPO_DIR="$2"; opening() { :; }; '
                  'pr_open() { PR_BASE=main; PR_HEAD=feature; PR_HERE=feature; }; '
                  'relocate() { PR_MOVED=1; PR_FROM=aaaa; PR_OID=bbbb; PR_LOCAL=resynced; }; '
                  'rebase_chain 7')
        concluded = subprocess.run(['bash', '-c', script, '_', str(forge_sh), str(tree)], capture_output=True, text=True,
                                   cwd=REPO_ROOT, env=planted).stdout
    fresh = 'concluded by the converged tree: feature main aaaa bbbb 1 resynced' in concluded
    run('forge: the rebase concludes in the tree its resync converged on', fresh,
        None if fresh else f'rebase_chain over a stub relocation printed {concluded[-300:]!r}', check='forge.rebase_concludes_in_the_tree_it_converged_on')


@check(tier='code', on=['src/main/cli/forge', 'src/main/worktree.sh', 'src/main/enact.sh'], says=(
    'forge.relocation_skips_what_main_holds',
    'forge.relocation_keeps_what_main_lacks',
    'forge.local_copy_holding_what_main_holds_is_leveled',
    'forge.relocation_halts_on_a_refusing_hook',
    'forge.relocation_settles_a_syntactic_conflict',
))
def check_relocation_over_a_merged_stack(run) -> None:
    """A relocation replays the commits main does not hold, and those alone (issues/1475): three
    stacked pull requests, the first of two commits, are merged in turn over a local forge, each
    relocated before its squash, and each changing one line that the next changes again, so that a
    replay of a commit main holds conflicts. The fourth is relocated from the clone that built the
    stack; a second clone's copy of it, left as it was built, is brought level; and a commit that no
    pull request held, between two that one did, is never skipped. A hook that refuses a replayed
    commit halts the relocation with its words (issues/1425), and a conflict in the regenerated
    artifacts is settled as before."""
    import re
    import tempfile
    forge_sh = SRC / 'main' / 'cli' / 'forge' / 'forge.sh'
    planted = planted_environment()

    def git(repo: Path, *words: str) -> str:
        return subprocess.run(['git', '-C', str(repo), *words], capture_output=True, text=True, check=True, env=planted).stdout.strip()

    def commit(repo: Path, subject: str, **files: str) -> str:
        for name, text in files.items():
            path = repo / name.replace('__', '/')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        git(repo, 'add', '-A'); git(repo, 'commit', '-q', '-m', subject)
        return git(repo, 'rev-parse', 'HEAD')

    def coded(clone: Path) -> None:   # the code its steps run, which the planted history does not hold
        (clone / 'src').symlink_to(SRC)
        (clone / '.git' / 'info' / 'exclude').write_text('/src\n/tmp/\n')

    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        forge, builder, reader, stub = root / 'forge.git', root / 'builder', root / 'reader', root / 'stub'
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(forge)], check=True, env=planted)
        subprocess.run(['git', 'clone', '-q', str(forge), str(builder)], check=True, capture_output=True, env=planted)
        # gh over the local forge: each pull request's answers as files, read through the filter asked for
        stub.mkdir()
        (stub / 'gh').write_text('#!/bin/bash\nfor filter; do :; done\ncase "$1 $2" in\n'
                                 '  "pr view") answer="view-$3" ;;\n'
                                 '  "api graphql") for word; do [[ "$word" == number=* ]] && answer="heads-${word#number=}"; done ;;\n'
                                 '  *) answer="${2%/pulls}"; answer="commit-${answer##*/}" ;;\nesac\n'
                                 'answer="${0%/*}/$answer"\n[[ -f "$answer" ]] || { [[ "$1 $2" != api\\ graphql ]] && echo "[]" | jq -r "$filter"; exit 0; }\n'
                                 'jq -r "$filter" "$answer"\n')
        (stub / 'gh').chmod(0o755)
        environment = {**{k: v for k, v in planted.items() if k != 'CORPUS_YOGA_NO_SEND'},   # the forge is local
                       'PATH': f'{stub}:{planted["PATH"]}', tier.DECLARATION: send.dispatched('src/main/cli/forge/rebase.json')}

        def forge_step(repo: Path, script: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(['bash', '-c', f'source "$1"; REPO_DIR="$2"; settle() {{ :; }}; {script}', '_', str(forge_sh), str(repo)],
                                  capture_output=True, text=True, cwd=REPO_ROOT, env=environment, timeout=60)

        def relocated(repo: Path, head: str) -> subprocess.CompletedProcess[str]:
            return forge_step(repo, f'PR_BASE=main; PR_HEAD={head}; PR_HERE="$(git -C "$REPO_DIR" branch --show-current)"; if relocate rebase; then echo "ended 0 $PR_LOCAL"; else echo "ended 1"; fi')

        def subjects(repo: Path, span: str) -> list[str]:
            return git(repo, 'log', '--reverse', '--format=%s', span).splitlines()

        coded(builder)
        commit(builder, 'base', line='0\n'); git(builder, 'push', '-q', 'origin', 'main')
        stack = {'one': ['1', '2'], 'two': ['3'], 'three': ['4'], 'four': ['5', '6']}
        for head, lines in stack.items():
            git(builder, 'checkout', '-q', '-b', head)
            for line in lines:
                commit(builder, f'{head} writes {line}', line=f'{line}\n')
            git(builder, 'push', '-q', 'origin', head)
        built = {head: git(builder, 'rev-parse', head) for head in stack}
        subprocess.run(['git', 'clone', '-q', '-b', 'four', str(forge), str(reader)], check=True, capture_output=True, env=planted)
        coded(reader)
        for number, (head, under) in enumerate((('one', None), ('two', 'one'), ('three', 'two')), 1):
            if under is not None:   # main moves between merges, and the merge relocates the branch from the head its parent was built at
                commit(builder, f'main moves before {head}', **{f'moved_{number}': 'x\n'})
                git(builder, 'checkout', '-q', head); git(builder, 'rebase', '-q', '--onto', 'main', built[under], head)
                git(builder, 'push', '-q', '--force', 'origin', head)
            final = git(builder, 'rev-parse', head)
            git(builder, 'checkout', '-q', 'main'); git(builder, 'merge', '-q', '--squash', head)
            squash = commit(builder, f'{head} should hold (#{number})')
            git(forge, 'fetch', '-q', str(builder), f'{final}:refs/pull/{number}/head'); git(builder, 'push', '-q', 'origin', 'main')
            (stub / f'commit-{squash}').write_text(json.dumps([{'number': number, 'merged_at': '2027-01-01T00:00:00Z', 'head': {'sha': final}}]))
            (stub / f'view-{number}').write_text(json.dumps({'headRefOid': final}))
            nodes = [{'beforeCommit': {'oid': built[head]}, 'afterCommit': {'oid': final}}] if under is not None else []
            (stub / f'heads-{number}').write_text(json.dumps({'data': {'repository': {'pullRequest': {'timelineItems': {'nodes': nodes}}}}}))

        # a commit no pull request held, under one that a merged one did
        git(builder, 'checkout', '-q', '-b', 'mixed', built['one']); unheld = commit(builder, 'a commit of its own', other='x\n')
        git(builder, 'cherry-pick', built['two']); git(builder, 'checkout', '-q', 'main')
        pointed = forge_step(builder, 'relocation_point main mixed')
        want_point = f'{built["one"]} 2 2'
        kept = ' '.join(pointed.stdout.split()[:3]) == want_point
        run('forge: a relocation never skips a commit that no merged pull request held, nor any after it', kept,
            None if kept else f'the point is {pointed.stdout.strip()!r}, where {want_point!r} - {unheld[:7]} is held by none', check='forge.relocation_keeps_what_main_lacks')

        # the hook refuses before the relocation that is let through, from the same state
        hook = builder / '.git' / 'hooks' / 'prepare-commit-msg'
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/bash\necho a line before it >&2\necho planted refusal >&2\nexit 1\n'); hook.chmod(0o755)
        git(builder, 'checkout', '-q', '-b', 'plain', 'main~1')
        hook.chmod(0o644); commit_own = commit(builder, 'a plain change', plain='x\n'); git(builder, 'push', '-q', 'origin', 'plain'); hook.chmod(0o755)
        git(builder, 'checkout', '-q', 'main')
        refused = relocated(builder, 'plain')
        last = [line.strip().strip('"') for line in refused.stderr.splitlines() if 'relocation halted' in line]
        continued = len(re.findall(r'^ *- git .*rebase --continue:', refused.stderr, flags=re.M))
        halted = (len(last) == 1 and last[0].endswith('planted refusal') and 'hook' in last[0] and 'ended 1' in refused.stdout and not continued
                  and git(forge, 'rev-parse', 'plain') == commit_own and len(git(builder, 'worktree', 'list').splitlines()) == 1)
        run("forge: a relocation that the commit hook refuses halts at once with the hook's words, the forge as it was", halted,
            None if halted else f'it said {last!r} after {continued} continue(s), and ended {refused.stdout.strip().splitlines()[-2:]!r}',
            check='forge.relocation_halts_on_a_refusing_hook')
        hook.unlink()

        moved = relocated(builder, 'four')
        own = subjects(forge, 'main..four') if git(forge, 'rev-parse', 'four') != built['four'] else ['not relocated']
        skips = own == ['four writes 5', 'four writes 6'] and git(forge, 'show', 'four:line') == '6' and 'ended 0' in moved.stdout
        run('forge: a relocation replays no commit of a pull request main holds squashed, however deep the stack', skips,
            None if skips else f'the head holds {own!r} beyond main; it said {[line.strip() for line in moved.stderr.splitlines() if "reloc" in line][-2:]!r}',
            check='forge.relocation_skips_what_main_holds')

        # the reader's checkout stands on the branch as it was built, and the forge's head has moved
        if not skips:
            git(builder, 'checkout', '-q', 'four'); git(builder, 'reset', '-q', '--hard', built['four'])
            git(builder, 'rebase', '-q', '--onto', 'main', built['three'], 'four'); git(builder, 'push', '-q', '--force', 'origin', 'four')
        leveled = relocated(reader, 'four')
        level = 'ended 0 resynced' in leveled.stdout and git(reader, 'rev-parse', 'HEAD') == git(forge, 'rev-parse', 'four')
        run('forge: a local copy whose other commits are ones main holds is brought level, never said to need a push', level,
            None if level else f'it printed {leveled.stdout.strip().splitlines()[-3:]!r}', check='forge.local_copy_holding_what_main_holds_is_leveled')

        # one regenerated artifact changed on both sides
        git(builder, 'checkout', '-q', 'main'); git(builder, 'checkout', '-q', '-b', 'settled')
        commit(builder, 'the branch writes', rsc__test__xref_expected_score='branch\n', added='x\n'); git(builder, 'push', '-q', 'origin', 'settled')
        git(builder, 'checkout', '-q', 'main'); commit(builder, 'main writes', rsc__test__xref_expected_score='main\n'); git(builder, 'push', '-q', 'origin', 'main')
        taken = relocated(builder, 'settled')
        settles = 'ended 0' in taken.stdout and subjects(forge, 'main..settled') == ['the branch writes'] and git(forge, 'show', 'settled:rsc/test/xref_expected_score') == 'branch'
        run('forge: a conflict in a regenerated artifact is taken from the branch and the relocation goes on', settles,
            None if settles else f'it printed {taken.stdout.strip().splitlines()[-2:]!r}, {taken.stderr.strip().splitlines()[-3:]!r}', check='forge.relocation_settles_a_syntactic_conflict')


@check(tier='code', on=['src/main/maintainer.py', 'src/main/word_freq_literal.py', 'rsc/site/skipped_words.csv', 'src/main/cli/forge', 'src/main/stamp_signature.sh',
                        'rsc/test/prepare-commit-msg-hook.sh', 'src/main/send.py', 'src/main/send.sh'],
       says=('forge.prose_that_names_the_maintainer', 'forge.raise_calls_no_one_by_name', 'forge.amend_keeps_what_the_forge_wrote',
             'forge.comment_is_stamped_and_calls_no_one_by_name', 'forge.merge_calls_no_one_by_name', 'forge.commit_message_calls_no_one_by_name'))
def check_forge_post_calls_no_one_by_name(run) -> None:
    """No post reaches the forge whose prose calls the maintainer by name (issues/1466): raise, amend,
    comment and merge, and the hook that stamps a commit, each refuse one, by field, line and column,
    never by the name, before anything is sent or made. One word of the name, whole, is enough; a path,
    the login and what stands in backticks or a fence pass; what is sent is sent as written; and where
    nothing says the name the post is sent and said to be unchecked. What amend and comment send
    carries what the forge writes. Held over a planted maintainer and a stub forge."""
    import contextlib
    import importlib
    import importlib.util
    import io
    import shlex
    import shutil
    import tempfile
    called = {'names': ['Zzfirst Zzlast'], 'login': 'zzfirst-zzlast', 'emails': ['zz@example.org']}
    try:
        maintainer, post = importlib.import_module('maintainer'), importlib.import_module('forge.post')
    except ModuleNotFoundError:
        maintainer = post = None
    issue_text = '## currently\n\n### as is\n\n- a fact.\n\n## but, in future\n\n- a should.\n'
    pr_text = '## what\n\n### intent\n\na result.\n\n### extent\n\n- none.\n\n## how\n\n- so.\n\n## to\n\n- **do** - none.\n'
    standing = {'issues': 'Signature: a-room/claude/0123abcd\r\n\r\n## currently\r\n\r\n### as at\r\n\r\nmain @ 0123456\r\n\r\n### as is\r\n\r\n- an old fact.\r\n\r\n'
                          '## but, in future\r\n\r\n- a should.\r\n\r\n- Supersedes #3.\r\n',  # GitHub's grammar, hashed
                'pull': 'Signature: a-room/claude/0123abcd\n\n## why\n\n- aims to complete #4 - a should\n\n## what\n\n- old.\n'}  # GitHub's grammar, hashed
    sends: list[tuple[str, str]] = []
    holds = {'kind': 'issues'}

    class StubForge:
        SendRefused = send.SendRefused

        @staticmethod
        def run(_face: str, name: str, *args: str) -> str:
            if name == 'default-branch':
                return 'main'
            if name == 'read':
                return '0123456789abcdef\ta subject' if '/commits/' in args[0] else standing[holds['kind']] if '.body' in args[-1] else holds['kind']
            if name == 'issue':
                return 'OPEN\tan open should'
            if name in ('create-issue', 'create-pr', 'amend', 'comment'):
                given = args[args.index('--body-file') + 1] if '--body-file' in args else args[args.index('-F') + 1].removeprefix('body=@')
                sends.append((name, Path(given).read_text()))
                return 'https://github.com/an-owner/a-repository/issues/5'
            return ''

    class StubTriad:
        signature = staticmethod(lambda: 'a-room/claude/4567cdef')
        machine = staticmethod(lambda: 'a-room')
        unsigned = staticmethod(lambda: None)

    def ran(verb: str, *words: str) -> tuple[int | None, str, list[tuple[str, str]]]:
        """The verb's module run whole over the stubs: its exit, what it said, and what it sent."""
        at = SRC / 'main' / 'cli' / 'forge' / f'{verb}.py'
        if not at.is_file():
            return None, f'corpus-yoga forge {verb} is no verb', []
        spec = importlib.util.spec_from_file_location(f'forge_{verb}_stubbed', at)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for name, stub in (('send', StubForge), ('provider', StubTriad), ('RECORD', Path(tmp) / 'record'), ('REPO', Path(tmp))):
            setattr(module, name, stub)
        sends.clear()
        said, stood = io.StringIO(), Path.cwd()
        try:
            with contextlib.redirect_stdout(said):
                code = module.main(list(words))
        finally:
            os.chdir(stood)
        return code, said.getvalue(), list(sends)

    def unnamed(said: str) -> str:
        return re.sub('zzfirst|zzlast', '<the name>', said, flags=re.I)

    def refused(got: tuple[int | None, str, list[tuple[str, str]]], place: str) -> str | None:
        """Why the verb did not refuse as it should; None where it did."""
        code, said, sent = got
        flat = ' '.join(said.split())
        if code == 1 and not sent and place in flat and unnamed(said) == said:
            return None
        return f'exit {code}, sent {[name for name, _ in sent]}, said {unnamed(flat)[-200:]!r}'

    def judged(check_id: str, sentence: str, faults: list[str | None]) -> None:
        wrong = [fault for fault in faults if fault]
        run(f'forge: {sentence}', not wrong, '; '.join(wrong)[:700] or None, check=check_id)

    kept = (maintainer.called, post.send) if maintainer and post else None
    if maintainer and post:
        setattr(maintainer, 'called', lambda: called)
        setattr(post, 'send', StubForge)
    try:
        home = '/'.join(['', 'Users', 'zzlast', 'dev'])   # built, since the tree holds no home path
        samples = {'as Zzfirst said': [(1, 4)], "a line\nZZLAST's word": [(2, 1)], 'zzlast\u2019s (Zzfirst)': [(1, 1), (1, 11)], '_Zzfirst_ and [Zzlast](https://example.org)': [(1, 2), (1, 16)],
                   'Zzfirst-approved.': [(1, 1)], 'a `stray\n\nZzfirst` tick': [(3, 1)], '> `quoted` by Zzlast.': [(1, 15)],
                   f'in {home}/zzfirst and `Zzfirst`, by zzfirst-zzlast': [], '```\nZzfirst\n```\n\n``a ` Zzlast``': [], 'Zzfirstborn, @zzfirst': [], 'Signature: zzlast/claude/0123abcd': []}
        found = {text: post.named(text) if post else None for text in samples}
        judged('forge.prose_that_names_the_maintainer', 'one word of the maintainer\'s name in prose is found at its place, and a path, the login, a span and a fence are data',
               [None if found[text] == want else f'{unnamed(text)!r} is read {found[text]}, where {want}' for text, want in samples.items()])

        with tempfile.TemporaryDirectory() as tmp:
            def drafted(text: str) -> str:
                path = Path(tmp) / 'body.md'
                path.write_text(text)
                return str(path)
            naming = issue_text.replace('a fact.', 'a fact of Zzlast.')
            faults = [refused(ran('raise', 'issue', '--title', 'a thing should hold', '--body', drafted(naming)), 'the body file at line 5, column 13'),
                      refused(ran('raise', 'issue', '--title', 'Zzfirst should hold', '--body', drafted(issue_text)), 'the title at line 1, column 1'),
                      refused(ran('raise', 'pr', '4', '--head', 'a-branch', '--body', drafted(pr_text.replace('so.', 'Zzlast'))), 'the body file at line 13, column 3')]
            code, said, sent = ran('raise', 'issue', '--title', 'a thing should hold', '--body', drafted(issue_text))
            faults.append(None if code == 0 and len(sent) == 1 and 'not checked' not in said else f'a body that calls no one by name ends {code}: {said[-200:]!r}')
            if maintainer:
                setattr(maintainer, 'called', lambda: {'names': [], 'login': '', 'emails': []})
            code, said, sent = ran('raise', 'issue', '--title', 'a thing should hold', '--body', drafted(naming))
            faults.append(None if code == 0 and len(sent) == 1 and 'Zzlast.' in sent[0][1] and 'not checked' in said else f'where nothing says the name it ends {code}, saying {unnamed(said)[-200:]!r}')
            if maintainer:
                setattr(maintainer, 'called', lambda: called)
            judged('forge.raise_calls_no_one_by_name', 'raise refuses a title or a body that calls the maintainer by name, and says where it could not check', faults)

            faults = [refused(ran('amend', '5', '--body', drafted(naming)), 'the body file at line 5, column 13')]
            wanted = {'issues': (issue_text, 'Signature: a-room/claude/0123abcd\n\n## currently\n\n### as at\n\nmain @ 0123456\n\n### as is\n\n- a fact.\n\n## but, in future\n\n- a should.\n\n- Supersedes #3.\n'),  # GitHub's grammar, hashed
                      'pull': (pr_text, f'Signature: a-room/claude/0123abcd\n\n## why\n\n- aims to complete #4 - a should\n\n{pr_text}')}  # GitHub's grammar, hashed
            for kind, (text, body) in wanted.items():
                holds['kind'] = kind
                code, said, sent = ran('amend', '5', '--body', drafted(text))
                faults.append(None if (code, sent) == (0, [('amend', body)]) else f'{kind}: exit {code}, sent {sent}, said {said.strip()[-160:]!r}')
            holds['kind'] = 'issues'
            judged('forge.amend_keeps_what_the_forge_wrote', 'amend refuses the same, and keeps the Signature, the aim lines and the as-at of the body that stands', faults)

            faults = [refused(ran('comment', '5', '--body', drafted('as Zzfirst said\n')), 'the body file at line 1, column 4')]
            code, said, sent = ran('comment', '5', '--body', drafted('a finding in `Zzlast`.\n'))
            faults.append(None if (code, sent) == (0, [('comment', 'Signature: a-room/claude/4567cdef\n\na finding in `Zzlast`.\n')]) else f'exit {code}, sent {unnamed(str(sent))}, said {unnamed(said.strip())[-160:]!r}')
            judged('forge.comment_is_stamped_and_calls_no_one_by_name', 'comment refuses the same, and posts the rest as written beneath a Signature', faults)
    finally:
        if kept:
            setattr(maintainer, 'called', kept[0])
            setattr(post, 'send', kept[1])

    # the two shell callers, in a room whose latest export's account is the planted maintainer
    with tempfile.TemporaryDirectory() as scratch:
        room = Path(scratch).resolve() / 'room'
        export = room / 'data' / 'input' / 'claude' / 'chat' / 'bulk-export' / 'data-2027-01-01-00-00-00-batch-0000'
        export.mkdir(parents=True)
        (export / 'users.json').write_text(json.dumps([{'full_name': 'Zzfirst Zzlast', 'email_address': 'zz@example.org'}]))
        shutil.copytree(SRC, room / 'src', ignore=shutil.ignore_patterns('__pycache__'))
        for name in ('rsc', '.github'):
            (room / name).symlink_to(REPO_ROOT / name)
        shutil.copy(REPO_ROOT / 'pyrightconfig.json', room / 'pyrightconfig.json')
        (room / 'machine-name.txt').write_text('a-room\n')
        log = Path(scratch) / 'sent'
        environment = planted_environment(CORPUS_YOGA_ROOT=str(room), CORPUS_YOGA_VENV=sys.prefix, SENT=str(log), GIT_AUTHOR_NAME='a', GIT_AUTHOR_EMAIL='a@example.org',
                                          GIT_COMMITTER_NAME='a', GIT_COMMITTER_EMAIL='a@example.org')
        for name in ('CORPUS_YOGA_IMPORT_ROOTS', 'PYTHONPATH', 'CORPUS_YOGA_DEV_GATE', 'CORPUS_YOGA_EFFECT', 'CORPUS_YOGA_ACT'):
            environment.pop(name, None)
        script = (f'source {shlex.quote(str(room / "src/main/cli/forge/forge.sh"))}\n'
                  'send_cleared() { :; }\n'
                  'send() { printf "%s %s\\n" "$1" "$2" >> "$SENT"\n'
                  '  case "$*" in *baseRefName*) printf "OPEN\\tmain\\ta-branch\\n";; *"--json body"*) printf "%s\\n" "$BODY";;\n'
                  '    *"--json title"*) echo "a should";; esac; }\n'
                  'merge_chain 5 || true\n')
        log.touch()
        body = '## why\n\n- aims to complete #4 - a should\n\n## what\n\nas Zzfirst said\n'  # GitHub's grammar, hashed
        done = subprocess.run(['bash', '-c', script], capture_output=True, text=True, timeout=120, env={**environment, 'BODY': body})
        said = ' '.join((done.stdout + done.stderr).split())
        enacted = [line for line in log.read_text().splitlines() if line.startswith('enact')]
        held = 'the body calls the maintainer by name at line 7, column 4' in said and 'NOT DONE' in said and unnamed(said) == said and not enacted
        judged('forge.merge_calls_no_one_by_name', 'merge refuses a PR whose title or body calls the maintainer by name, before anything is written',
               [None if held else f'the sends enacted are {enacted}; it said {unnamed(said)[-300:]!r}'])

        def git(*words: str) -> subprocess.CompletedProcess:
            return subprocess.run(['git', '-C', str(room), *words], capture_output=True, text=True, env=environment, timeout=120)

        git('init', '-q')
        git('commit', '-q', '--allow-empty', '-m', 'the root, which Zzlast made')   # before the hook stands: a message that stands already
        git('commit', '-q', '--allow-empty', '-m', 'a second by Zzlast')
        hook = room / '.git' / 'hooks' / 'prepare-commit-msg'
        hook.parent.mkdir(exist_ok=True)
        shutil.copy(REPO_ROOT / 'rsc' / 'test' / 'prepare-commit-msg-hook.sh', hook)
        hook.chmod(0o755)
        before = git('rev-parse', 'HEAD').stdout
        bad = git('commit', '-q', '--allow-empty', '-m', 'a thing', '-m', 'as Zzfirst said')
        unmade = git('rev-parse', 'HEAD').stdout == before
        replayed = git('rebase', '--force-rebase', '--root', '--empty=keep')
        good = git('commit', '-q', '--allow-empty', '-m', 'a thing in `Zzlast`')
        stands = git('log', '-1', '--format=%s').stdout.strip()
        faults = [None if bad.returncode and unmade and 'by name at line 3, column 4' in bad.stderr and unnamed(bad.stderr) == bad.stderr
                  else f'the message that names ends {bad.returncode}, saying {unnamed(bad.stderr.strip())[-200:]!r}',
                  None if good.returncode == 0 and stands == 'a thing in `Zzlast`' else f'the message that names in backticks ends {good.returncode}, saying {unnamed(good.stderr.strip())[-200:]!r}',
                  None if replayed.returncode == 0 else f'the rebase that replays a standing message ends {replayed.returncode}, saying {unnamed(replayed.stderr.strip())[-200:]!r}']
        judged('forge.commit_message_calls_no_one_by_name', 'a commit whose message calls the maintainer by name is refused as it is made, and a rebase replays one that stands', faults)
