import re
from difflib import get_close_matches

from backend.services.words import tokenise

TRACKED_ALLERGENS = {"peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"}

# Everyday words for each allergen, in singular form and without spaces.
WORDS_BY_ALLERGEN = {
    "peanut": "peanut groundnut monkeynut peanutbutter moongphali moongfali mungfali mungphali "
    "singdana मूंगफली 🥜",
    "tree_nut": "treenut cashew cashewnut kaju almond badam walnut akhrot pistachio pista hazelnut "
    "pecan macadamia brazilnut pinenut dryfruit काजू बादाम 🌰",
    "dairy": "dairy milk lactose cheese paneer panner butter ghee curd dahi yogurt yoghurt cream "
    "malai khoya mawa whey casein buttermilk lassi doodh दूध पनीर घी दही 🥛 🧀 🧈",
    "gluten": "gluten wheat maida atta suji sooji rava semolina barley rye gehu celiac coeliac "
    "गेहूं मैदा 🌾",
    "soy": "soy soya soybean soyabean soysauce tofu edamame सोया",
    "egg": "egg anda ande mayonnaise mayo अंडा अंडे 🥚",
    "shellfish": "shellfish prawn shrimp crab lobster crustacean mollusc clam oyster squid jhinga "
    "झींगा 🦐 🦀 🦞",
    "fish": "fish machli machhli machhi मछली 🐟",
}

# Words that stand for more than one allergen.
GROUP_WORDS = {
    "nut": ["peanut", "tree_nut"],
    "seafood": ["fish", "shellfish"],
}

# Words that carry no allergen, so 'no allergies' or 'allergic to eggs' are read correctly.
CONNECTING_WORDS = set(
    "a an the and or to of no not non any all with without free from am is i im my me have has "
    "allergy allergic allergen intolerance intolerant sensitive disease product item food "
    "none nil nothing na n known cow please severe very strictly cannot cant dont do does can eat "
    "take only just also but if it that this they he she child kid son daughter wife husband "
    "anything everything containing contain avoid avoiding exclude excluding give want "
    "like put use".split()
)

SPELLING_MATCH_SCORE = 0.84
# Endings that name what is left out, such as 'glutenfree' and 'eggless'.
JOINED_ENDINGS = ("free", "less")


def build_word_index() -> dict[str, list[str]]:
    index = dict(GROUP_WORDS)
    for allergen, words in WORDS_BY_ALLERGEN.items():
        for word in words.split():
            index[word] = [allergen]
    return index


WORD_INDEX = build_word_index()


def look_up_exact(word: str) -> list[str]:
    """Find a word's allergens, allowing plurals and joined endings such as 'eggless'."""
    for candidate in (word, *(word.removesuffix(ending) for ending in JOINED_ENDINGS)):
        for ending in ("", "s", "es"):
            singular = candidate.removesuffix(ending)
            if singular in WORD_INDEX:
                return WORD_INDEX[singular]
    return []


def look_up_misspelled(word: str) -> list[str]:
    singular = word.removesuffix("free").removesuffix("s")
    if len(singular) < 5:
        return []
    similar = get_close_matches(singular, WORD_INDEX, n=1, cutoff=SPELLING_MATCH_SCORE)
    return WORD_INDEX[similar[0]] if similar else []


def is_connecting_word(word: str) -> bool:
    singular = word.removesuffix("s")
    return word in CONNECTING_WORDS or singular in CONNECTING_WORDS or word == "allergies"


def parse_allergen_text(text: str) -> set[str]:
    """Read every allergen in a text. Words we do not know are kept, never dropped."""
    # Drops words like can't and the end of cow's, but keeps a quoted 'peanut'.
    plain_text = re.sub(r"\w+n['’]t\b|(?<=\w)['’](?:s|m|d|re|ve|ll)\b", " ", text.lower())
    found = set()
    # Split first, so that 'shell, fish' is not read as shellfish.
    for phrase in re.split(r"[,;&/|\n，、]", plain_text):
        found.update(parse_phrase(tokenise(phrase)))
    return found


def parse_phrase(words: list[str]) -> set[str]:
    """Look up each word, trying it joined with the next one first, as in 'tree nut'."""
    found = set()
    position = 0
    while position < len(words):
        has_next_word = position + 1 < len(words)
        pair = "".join(words[position : position + 2])
        if has_next_word and look_up_exact(pair):
            found.update(look_up_exact(pair))
            position += 2
            continue
        word = words[position]
        if not is_connecting_word(word):
            found.update(look_up_exact(word) or look_up_misspelled(word) or [word])
        position += 1
    return found


def normalise_allergens(names: list[str]) -> list[str]:
    """Turn user wording such as 'Tree nuts' or 'fish and milk' into allergen names."""
    result = set()
    for name in names:
        result.update(parse_allergen_text(name))
    return sorted(result)


def untracked_allergens(allergens: list[str]) -> list[str]:
    """Allergens the dataset has no labels for, so safety cannot be promised."""
    return [name for name in allergens if name not in TRACKED_ALLERGENS]
