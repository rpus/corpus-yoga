"""
Literal word frequency extraction from conversations.json.
Run locally: python word_freq_literal.py conversations.json > literal_freq.json

Produces the page's table of words, word_table's: a row per provider, channel, side and word.
"""
import csv
import json
import re
import sys
from collections import Counter
import maintainer
import tier

SKIPPED = tier.REPO / 'rsc' / 'site' / 'skipped_words.csv'   # a word per row, and its kind


def _skipped() -> tuple[frozenset[str], frozenset[str]]:
    """The words that say nothing of a conversation, and the folders a path begins at."""
    with SKIPPED.open(encoding='utf-8') as table:
        rows = list(csv.DictReader(table))
    return (frozenset(row['word'] for row in rows if row['kind'] != 'folder'),
            frozenset(row['word'] for row in rows if row['kind'] == 'folder'))


STOPS, FOLDERS = _skipped()
BOTH = 'both'   # a selector's choice of every value, as the page names it
PROVIDERS, CHANNELS, SIDES = ('claude', 'gemini'), ('chat', 'code'), ('human', 'assistant')   # the page's selectors, and its literal cloud's
SHOWN = 120     # words a cloud holds


RUN = re.compile(r'''[^\s`"'<>()\[\]{}|,;*]+''')   # what stands between spaces, quotes and brackets
SESSION_FOLDER = re.compile(r'-?(?:Users|home|private|var)-\w[\w.]*-\S+')   # a path as Claude Code names a folder for it


def names_a_place(run: str) -> bool:
    """Whether a run of text is a path, a web address, an email address or a session's folder name,
    rather than words: and/or is two words, where src/main is a path, src being a folder one begins at."""
    run = run.strip('.:!?')
    if '@' in run or '://' in run or SESSION_FOLDER.fullmatch(run):
        return True
    parts = [part for part in run.split('/') if part]
    return '/' in run and bool(parts) and (run[0] in '/~' or run[-1] == '/' or bool(re.search(r'[._~$=\d]', run)) or parts[0].lower() in FOLDERS)


def words_from(text):
    kept = RUN.sub(lambda run: ' ' if names_a_place(run[0]) else run[0], text.replace('\u2019', "'"))
    return re.findall(r"[a-z][a-z'\-]{2,}", kept.lower())


def filtered(words, own=frozenset()):
    """The words that say something: none skipped for being everywhere, and none that holds a word
    of `own`, what the maintainer is called."""
    return [w for w in words if w not in STOPS and own.isdisjoint(part.removesuffix("'s").strip("'") for part in w.split('-'))]

Spoken = dict[tuple[str, str], dict[str, list[str]]]   # {(provider, channel): {'human' | 'assistant': words}}


def word_table(spoken: Spoken) -> dict:
    """The page's table of words: for each choice its two selectors offer - a provider or both, a
    channel or both - and each side or both, the commonest words of the conversations chosen, with
    their counts there. Each choice is counted from every word of its conversations, since the
    commonest of all do not hold the commonest of a part (issues/1465)."""
    rows = []
    for provider in (*PROVIDERS, BOTH):
        for channel in (*CHANNELS, BOTH):
            counts = {side: Counter(word for (of, through), said in spoken.items()
                                    if provider in (of, BOTH) and channel in (through, BOTH) for word in said[side]) for side in SIDES}
            for side, counted in (*counts.items(), (BOTH, counts['human'] + counts['assistant'])):
                rows += [[provider, channel, side, word, count] for word, count in counted.most_common(SHOWN)]
    return {'columns': ['provider', 'channel', 'side', 'word', 'count'], 'rows': rows}


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else 'conversations.json'
    data = json.load(open(path))
    own = maintainer.words(**maintainer.called())

    said = {'human': [], 'assistant': []}

    for conv in data:
        for msg in conv['chat_messages']:
            text = ' '.join(
                b['text'] for b in msg['content']
                if b.get('type') == 'text' and b.get('text')
            )
            said['human' if msg['sender'] == 'human' else 'assistant'] += filtered(words_from(text), own)

    print(json.dumps(word_table({('claude', 'chat'): said}), indent=2))   # an export holds claude's chats alone


if __name__ == '__main__':
    main()
