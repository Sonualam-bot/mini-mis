"""Work out which SAP customer or vendor a Tally ledger name or bank description means."""
import re
from difflib import SequenceMatcher

IGNORED_WORDS = {"pvt", "ltd", "private", "limited", "llp", "p", "and", "the", "sri", "shri", "co", "inv", "part"}
MIN_SCORE = 0.62
MIN_LEAD = 0.05                       # the best name must beat the second best by this much


class PartyFinder:
    def __init__(self, party_names):
        self.party_names = party_names
        self.found = {}               # text -> (party id or None, score)

    def find(self, text):
        text = " ".join(text.split())
        if not text:
            return None
        if text not in self.found:
            self.found[text] = self.best_party(text)
        return self.found[text][0]

    def best_party(self, text):
        ranked = sorted(((similarity(text, name), party_id) for party_id, name in self.party_names.items()), reverse=True)
        best_score, best_id = ranked[0]
        second_score = ranked[1][0] if len(ranked) > 1 else 0
        is_clear = best_score >= MIN_SCORE and best_score - second_score >= MIN_LEAD
        return (best_id if is_clear else None), best_score


def similarity(text, name):
    """0 to 1. The better of comparing word by word and comparing with spaces removed."""
    text_words, name_words = words(text), words(name)
    if not text_words or not name_words:
        return 0.0
    return max(compare_words(text_words, name_words), compare_joined(text_words, name_words))


def words(name):
    without_numbers = re.sub(r"\S*\d\S*", " ", name.lower())
    return [word for word in re.findall(r"[a-z]+", without_numbers) if word not in IGNORED_WORDS]


def compare_words(text_words, name_words):
    """How much of the text is found in the name. The first word counts extra: it is the most distinctive."""
    letters = sum(len(word) for word in text_words)
    matched = sum(len(word) * max(word_similarity(word, other) for other in name_words) for word in text_words)
    return 0.75 * matched / letters + 0.25 * word_similarity(text_words[0], name_words[0])


def compare_joined(text_words, name_words):
    """'Saikrupa Earth Works' and 'Sai Krupa Earthworks' are the same once spaces are gone."""
    text, name = "".join(text_words), "".join(name_words)
    length = min(len(text), len(name))      # the bank cuts names short
    return SequenceMatcher(None, text[:length], name[:length]).ratio()


def word_similarity(first, second):
    if first == second:
        return 1.0
    shorter, longer = sorted((first, second), key=len)
    if longer.startswith(shorter):          # 'edu' for 'educational'
        return 0.9 if len(shorter) >= 3 else 0.5
    ratio = SequenceMatcher(None, first, second).ratio()
    return ratio if ratio >= 0.8 else 0.0
