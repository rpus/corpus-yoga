"""
Literal word frequency extraction from conversations.json.
Run locally: python word_freq_literal.py conversations.json > literal_freq.json

Produces the page's table of words, word_table's: a row per provider, channel, side and word.
"""
import sys
import json
import re
from collections import Counter

STOPS = {
    'the','and','with','that','for','this','from','they','their','than','rather',
    'through','both','across','between','one','into','about','all','are','not',
    'then','which','but','what','how','them','also','each','several','more',
    'its','only','where','these','any','being','via','would','two','three','four',
    'his','her','was','were','had','has','have','been','will','can','may','could',
    'should','did','does','within','without','before','after','over','under','very',
    'when','while','here','there','thus','such','some','most','other','same',
    'just','like','even','well','use','used','using','you','your','our','we',
    'it','at','an','or','so','do','be','by','up','out','on','in','of','to',
    'a','i','is','as','am','get','got','let','see','now','too','yes','no',
    'ok','yeah','sure','think','know','want','need','make','made','take','takes',
    'give','gives','look','looks','come','goes','say','says','said','tell','told',
    'ask','asked','try','tried','work','works','something','anything','everything',
    'nothing','someone','anyone','everyone','actually','really','quite','already',
    'always','never','often','still','might','much','many','few','lot','bit',
    'way','thing','things','time','times',
    # meta / UI
    'redacted','claude','message','conversation','chat','response','user','assistant',
}

BOTH = 'both'   # a selector's choice of every value, as the page names it
PROVIDERS, CHANNELS, SIDES = ('claude', 'gemini'), ('chat', 'code'), ('human', 'assistant')   # the page's selectors, and its literal cloud's
SHOWN = 120     # words a cloud holds


def words_from(text):
    return re.findall(r"[a-z][a-z''\-]{2,}", text.lower())

def filtered(words):
    return [w for w in words if w not in STOPS and len(w) > 2]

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

    said = {'human': [], 'assistant': []}

    for conv in data:
        for msg in conv['chat_messages']:
            text = ' '.join(
                b['text'] for b in msg['content']
                if b.get('type') == 'text' and b.get('text')
            )
            said['human' if msg['sender'] == 'human' else 'assistant'] += filtered(words_from(text))

    print(json.dumps(word_table({('claude', 'chat'): said}), indent=2))   # an export holds claude's chats alone


if __name__ == '__main__':
    main()
