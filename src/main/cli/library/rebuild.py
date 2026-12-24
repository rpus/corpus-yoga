"""
rebuild.py - corpus-yoga browser rebuild: each chat revision claude.ai refused, remade by rerunning
the chat's calls (rerun.py), and each page version claude.ai no longer serves, rebuilt from its
Claude Code session's record (publish.py).
"""
import sys

from declared_parser import verb_parser
import facts
import spell


def main() -> int:
    """corpus-yoga browser rebuild: its folders remade whole from what data/input holds."""
    verb_parser('browser', 'rebuild').parse_args()
    import library
    import publish
    import sandbox
    pages = publish.here()
    tree = library.rebuilds(pages=pages)
    library.write_rebuilds(tree)
    made = [path for path in tree if not path.name.endswith(library.ERROR)]
    named = [path for path in tree if path.name.endswith(library.ERROR)]
    said = facts.phrase('rebuilt {n} page version(s) in {sessions} session(s)', n=len(made), sessions=len({path.parent for path in made}))
    if named:
        said += '; ' + facts.phrase('named {n} the record cannot rebuild, each at its path with {suffix} appended', n=len(named), suffix=library.ERROR)
    if (renamed := library.redress(pages[1], library.rebuilt_root(library.OUTPUT, 'chat'))):
        said += '; ' + facts.phrase("renamed {n} folder(s) to their chats' names", n=renamed)
    if not sandbox.answers():
        said += '; ' + facts.phrase('no rerun - no docker daemon answers here')
    elif not sandbox.stands():
        said += '; ' + facts.phrase('no rerun - the sandbox image is not built here') + ' - ' + spell.line('sandbox', 'build')
    elif not library.rerun_owed(pages[1], sandbox.tag()):
        said += '; ' + facts.phrase('no rerun - each chat folder holds what its last rerun here left')
    else:
        reruns, read_inputs = library.chat_reruns(pages[1], sandbox.rerun_chat, image=sandbox.tag())
        why = library.write_reruns(reruns, read_inputs)
        remade = [path for path in reruns if not path.name.endswith(library.ERROR)]
        said += '; ' + facts.phrase('rerun {n} chat revision(s) in {chats} chat(s) - {remade} remade, {unremade} each at its path with {suffix} appended',
                                    n=len(reruns), chats=len({path.parent for path in reruns}), remade=len(remade),
                                    unremade=len(reruns) - len(remade), suffix=library.ERROR)
        if why:
            other = sorted(f'{name} ({differs})' for name, differs in why.items() if differs is not None)
            said += '; ' + facts.phrase('against what rebuilt/ held, {same} the same up to the declared latitude, {other} other',
                                        same=len(why) - len(other), other=len(other))
            if other:
                said += ' - ' + ', '.join(other)
        against = library.suggested_against(reruns, read_inputs)
        if against:
            apart = sorted(f'{name} ({differs})' for name, differs in against.items() if differs is not None)
            said += '; ' + facts.phrase("against the copies the person saved, {same} the same up to the declared latitude, {other} other",
                                        same=len(against) - len(apart), other=len(apart))
            if apart:
                said += ' - ' + ', '.join(apart)
    facts.report(None, facts.act('browser', 'rebuild') + ': DONE - ' + said)
    return 0


if __name__ == '__main__':
    sys.exit(main())
