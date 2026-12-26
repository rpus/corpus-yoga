"""parse_argv.py — a verb's argv, answered by the declaration's own parser (issues/474).

The python face of parse_argv.sh: a bash target has no parser to answer
`corpus-yoga <command> <verb> -h`, so `-h` used to land in the verb's own argv — an
ENACTING verb could receive a flag-shaped token as its argument and start its
chain (logs/forge/flip/2026-08-13T083136Z.log is the fixture). This face
builds the verb's parser from its declaration (declared_parser.verb_parser) and
hands it the argv: argparse itself answers -h, refuses what the declaration
does not express, and words both from the declared rows — one engine, one
voice, the same shape a python target's own parser speaks.

Invocation: parse_argv.py <command> <verb> [argv...]. A word that is no verb of the
command's is refused by the command's own parser, which says the words it takes. The
verdict is the exit code:

    0, empty stdout   argv is valid — the caller proceeds with it unchanged
    0, help on stdout a -h/--help token — the caller prints and exits 0
    2                  refused — argparse already wrote usage + error to stderr
    anything else      this face itself failed (a wiring bug, never the user)

STDLIB-ONLY, like cli.py: the venv supplies the interpreter, never imports
(issues/478).
"""
import sys
from pathlib import Path
import cli  # the one reader of src/main/cli/
from declared_parser import command_parser, verb_parser  # the declaration's parser generator



def main() -> int:
    command, verb, argv = sys.argv[1], sys.argv[2], sys.argv[3:]
    if verb not in cli.subcommands_of(command):
        command_parser(command).parse_args([verb])
        print(f'parse_argv.py: {command} declares no verb {verb!r}', file=sys.stderr)
        return 70
    verb_parser(command, verb).parse_args(argv)
    return 0


if __name__ == '__main__':
    sys.exit(main())
