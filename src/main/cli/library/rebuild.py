"""
rebuild.py - corpus-yoga browser rebuild: each chat revision claude.ai refused, remade by rerunning
the chat's calls (rerun.py), each page version claude.ai no longer serves, rebuilt from its
Claude Code session's record (publish.py), and the history of each file a chat handed over (history.py).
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
    image: str | None = None
    if not sandbox.answers():
        said += '; ' + facts.phrase('no rerun - no docker daemon answers here')
    elif not sandbox.stands():
        said += '; ' + facts.phrase('no rerun - the sandbox image is not built here') + ' - ' + spell.line('sandbox', 'build')
    elif not library.rerun_owed(pages[1], image := sandbox.tag()):
        said += '; ' + facts.phrase('no rerun - each chat folder holds what its last rerun here left')
    else:
        reruns, read_inputs = library.chat_reruns(pages[1], sandbox.rerun_chat, image=image, vet_chat=sandbox.vet_chat)
        why = library.write_reruns(reruns, read_inputs)
        revisions = [path for path in reruns if not path.name.endswith((library.SUGGESTION, library.WORKING))]
        remade = [path for path in revisions if not path.name.endswith(library.ERROR)]
        said += '; ' + facts.phrase('rerun {n} chat revision(s) in {chats} chat(s) - {remade} remade, {unremade} each at its path with {suffix} appended',
                                    n=len(revisions), chats=len({path.parent for path in revisions}), remade=len(remade),
                                    unremade=len(revisions) - len(remade), suffix=library.ERROR)
        resting = [path for path in reruns if path.name.endswith(library.WORKING)]
        if resting:
            said += '; ' + facts.phrase('{n} remade by undoing what a command that failed in the chat did here, each explained at its path with {suffix} appended',
                                        n=len(resting), suffix=library.WORKING)
        if why:
            other = sorted(f'{name} ({differs})' for name, differs in why.items() if differs is not None)
            said += '; ' + facts.phrase('against what rebuilt/ held, {same} the same up to the declared latitude, {other} other',
                                        same=len(why) - len(other), other=len(other))
            if other:
                said += ' - ' + ', '.join(other)
        verdicts = {f'{uuid}/{name}': verdict for uuid, read in sorted(read_inputs.items()) for name, verdict in sorted(read.verdicts.items())}
        if verdicts:
            said += '; ' + facts.phrase('of the revisions the person suggested, {accepted} accepted, {rejected} rejected, each said at its path with {suffix} appended',
                                        accepted=sum(verdict.accepted for verdict in verdicts.values()),
                                        rejected=sum(not verdict.accepted for verdict in verdicts.values()), suffix=library.SUGGESTION)
            said += ' - ' + ', '.join(f'{name} ({verdict.why})' for name, verdict in verdicts.items())
            defects = [name for name, verdict in verdicts.items() if verdict.defect]
            if defects:
                said += '; ' + facts.phrase('a defect of the acceptance - two candidates that differ are both consistent with the record') + ' - ' + ', '.join(defects)
    histories, gaps = library.file_histories(pages[1], image)
    said += '; ' + facts.phrase('{n} history(ies) of the files the chats handed over, {written} written', n=len(histories), written=library.write_histories(histories))
    if gaps:
        said += '; ' + facts.phrase('{n} possible gap(s) in what the chats record, each said in the history of its file', n=sum(map(len, gaps.values())))
        said += ' - ' + ', '.join(f'{path.parent.name}/{path.name} ({", ".join(met)})' for path, met in sorted(gaps.items()))
    facts.report(None, facts.act('browser', 'rebuild') + ': DONE - ' + said)
    return 0


if __name__ == '__main__':
    sys.exit(main())
