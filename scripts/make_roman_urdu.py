# make_roman_urdu.py - build ccgen/assets/roman_urdu.json.gz, how Urdu is spelled in Roman letters
#
#   python scripts/make_roman_urdu.py <folder with the Urdu files of the Dakshina dataset>
#
# People's own spellings of about 25,000 words and 4,800 sentences teach two things, in each
# direction: the usual spelling of a word, and for other words, how a letter is spelled between the
# letters around it. Letters are matched to spellings by expectation maximization. A word whose
# letters give its usual spelling anyway is left out of the list.
#
# Dakshina (Google Research, https://github.com/google-research-datasets/dakshina) is licensed under
# CC BY-SA 4.0, and so is the file made here. Its test files are never read, so they can measure it.

import argparse
import gzip
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ccgen.engines.transliteration.urdu_roman_map import (  # noqa: E402
    EDGE,
    WINDOWS,
    by_rules,
    context_key,
    plain_urdu,
    spell_by_rules,
)

OUTPUT = Path(__file__).resolve().parent.parent / "ccgen" / "assets" / "roman_urdu.json.gz"
_LEXICON = "ur.translit.sampled.train.tsv"
_SENTENCES = ("ur.romanized.rejoined.dev.native.txt", "ur.romanized.rejoined.dev.roman.txt")
_URDU_WORD = re.compile(r"[\u0620-\u064a\u066e-\u06d3\u06d5\u06ee\u06ef\u06fa-\u06ff]+")
_ROMAN_WORD = re.compile(r"[a-z]+(?:['-][a-z]+)*")
_PUNCTUATION = "۔،؟!؛:.,?\"'()[]"
# A letter stands for at most this many of the other script's.
_LONGEST_SPELLING = 3
_SAMPLE = 12_000
_ROUNDS = 5
# A rule needs this many people's spellings behind it.
_MIN_VOTES = 3
_RARE = 1e-6

Pairs = Counter[tuple[str, str]]


def read_pairs(folder: Path) -> Pairs:
    """How often each Urdu word was spelled each way, in the word list and in the sentences."""
    pairs: Pairs = Counter()
    for line in (folder / _LEXICON).read_text(encoding="utf-8").splitlines():
        urdu, roman, votes = line.split("\t")
        _count(pairs, urdu, roman, int(votes))
    native, latin = ((folder / name).read_text(encoding="utf-8").splitlines() for name in _SENTENCES)
    for urdu_line, roman_line in zip(native, latin, strict=True):
        urdu_words, roman_words = urdu_line.split(), roman_line.split()
        if len(urdu_words) == len(roman_words):
            for urdu, roman in zip(urdu_words, roman_words):
                _count(pairs, urdu, roman, 1)
    return pairs


def _count(pairs: Pairs, urdu: str, roman: str, votes: int) -> None:
    urdu, roman = plain_urdu(urdu.strip(_PUNCTUATION)), roman.lower().strip(_PUNCTUATION)
    if _URDU_WORD.fullmatch(urdu) and _ROMAN_WORD.fullmatch(roman) and len(roman) <= _LONGEST_SPELLING * len(urdu):
        pairs[urdu, roman] += votes


class Aligner:
    """Splits a word's spelling among its letters."""

    def __init__(self, pairs: Pairs) -> None:
        self._chance: dict[tuple[str, str], float] = {}
        sample = sorted(pairs)
        random.Random(1).shuffle(sample)
        for _ in range(_ROUNDS):
            seen: Counter[tuple[str, str]] = Counter()
            letters: Counter[str] = Counter()
            for word, spelling in sample[:_SAMPLE]:
                for letter, part in self.align(word, spelling):
                    seen[letter, part] += pairs[word, spelling]
                    letters[letter] += pairs[word, spelling]
            self._chance = {key: votes / letters[key[0]] for key, votes in seen.items()}

    def align(self, word: str, spelling: str) -> list[tuple[str, str]]:
        """Each letter of `word` with its part of `spelling`; empty when they can't be matched."""
        best = [{0: (0.0, 0)}]  # per letter: reached place in the spelling -> (score, length of the last part)
        for letter in word:
            reached: dict[int, tuple[float, int]] = {}
            for place, (score, _) in best[-1].items():
                for length in range(min(_LONGEST_SPELLING, len(spelling) - place) + 1):
                    total = score + self._score(letter, spelling[place: place + length])
                    if place + length not in reached or total > reached[place + length][0]:
                        reached[place + length] = (total, length)
            best.append(reached)
        place, parts = len(spelling), []
        if place not in best[-1]:
            return []
        for letter, reached in zip(reversed(word), reversed(best)):
            length = reached[place][1]
            parts.append((letter, spelling[place - length: place]))
            place -= length
        return parts[::-1]

    def _score(self, letter: str, part: str) -> float:
        if not self._chance:  # the first round: about one letter each
            return -abs(len(part) - 1.0)
        return math.log(self._chance.get((letter, part), _RARE))


def learn_rules(pairs: Pairs) -> dict[str, str]:
    """The usual spelling of a letter between its neighbours, kept where fewer neighbours say otherwise."""
    aligner = Aligner(pairs)
    votes: list[defaultdict[str, Counter[str]]] = [defaultdict(Counter) for _ in WINDOWS]
    for (word, spelling), count in pairs.items():
        padded = EDGE + word + EDGE
        for index, (_, part) in enumerate(aligner.align(word, spelling)):
            for window, seen in zip(WINDOWS, votes):
                seen[context_key(padded, index + len(EDGE), window)][part] += count
    rules: dict[str, str] = {}
    for window, seen in zip(WINDOWS, votes):
        found = {}
        for key, parts in sorted(seen.items()):
            part, count = parts.most_common(1)[0]
            context = key[2:]
            if (count >= _MIN_VOTES or window == WINDOWS[0]) and spell_by_rules(rules, context, window[0]) != part:
                found[key] = part
        rules.update(found)
    return rules


def learn(pairs: Pairs) -> dict[str, dict[str, str]]:
    """One direction: rules, and the usual spelling of the words they get wrong."""
    rules = learn_rules(pairs)
    spellings: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for (word, spelling), votes in pairs.items():
        spellings[word][spelling] += votes
    words = {}
    for word, votes in spellings.items():
        ruled = by_rules(rules, word)
        spelling = usual(votes, ruled)
        if spelling != ruled:
            words[word] = spelling
    return {"words": words, "rules": rules}


def usual(votes: Counter[str], ruled: str) -> str:
    """The spelling at least half of the people gave. Where they differ more, the one nearest to them
    all, so that an odd spelling can't win; the rules' is in the running too, and wins a tie."""
    spelling, count = votes.most_common(1)[0]
    if 2 * count >= votes.total() and count > 1:
        return spelling

    def distance(spelling: str) -> int:
        return sum(count * _edits(spelling, other) for other, count in votes.items())

    return min({ruled, *votes}, key=lambda spelling: (distance(spelling), spelling != ruled, spelling))


def _edits(one: str, other: str) -> int:
    """How many letters to add, drop, or change to turn one spelling into the other."""
    row = list(range(len(other) + 1))
    for i, letter in enumerate(one, 1):
        before, row[0] = row[0], i
        for j, wanted in enumerate(other, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (letter != wanted))
    return row[-1]


def main() -> None:
    """Build the file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    pairs = read_pairs(parser.parse_args().folder)
    back: Pairs = Counter()
    for (urdu, roman), votes in pairs.items():
        back[roman, urdu] += votes
    learned = {"to_roman": learn(pairs), "to_urdu": learn(back)}
    text = json.dumps(learned, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    OUTPUT.write_bytes(gzip.compress(text.encode("utf-8"), mtime=0))
    for name, part in learned.items():
        print(f"{name}: {len(part['words'])} words, {len(part['rules'])} rules")
    print(f"{OUTPUT}: {OUTPUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
