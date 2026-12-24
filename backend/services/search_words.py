import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher, get_close_matches

from backend.models import Dish, Restaurant
from backend.services.allergens import JOINED_ENDINGS, look_up_exact
from backend.services.negation import NEGATION_WORDS, PUNCTUATION, find_avoided
from backend.services.policy import DIET_ALIASES
from backend.services.words import is_word, singular, split_words, tokenise

# Words that describe a wish but never name a dish. Price, spice and time have their own filters.
FILLER_WORDS = set(
    "a an the for me my i we us and or with of in to from some something anything any please want "
    "need order get give find food dish meal lunch dinner breakfast snack item option good best "
    "nice tasty cheap quick fast spicy mild light hot nonveg restaurant place under below above "
    "over within less more than between around about max maximum minimum that this arrive deliver "
    "delivery minute min hour rupee rs price budget am im is are have has can could would will "
    "should like love hungry craving today tonight now asap soon whatever they you recommend "
    "suggest people person eat bit little too very much so oily heavy expensive "
    "costly really sure problem rush show bring looking product added "
    "chahiye dena mujhe khana koi bhi hai kuch out".split()
)
DESCRIPTIVE_WORDS = FILLER_WORDS | NEGATION_WORDS
# 'Nonveg' allows every dish, so it is not a filter.
DIET_WORDS = {word: diet for word, diet in DIET_ALIASES.items() if diet != "nonveg"}
MEAT_WORDS = {"nonveg", "meat"}
# Hindi joining words that carry no meaning for a search.
HINDI_PARTICLES = set("ka ki ke ko wala wali wale का की के को वाला वाली".split())
SYNONYMS = {"sweet": "dessert", "idly": "idli", "aaloo": "aloo"}
SPELLING_MATCH_SCORE = 0.8
# Stricter for food to avoid, so that mustard is not taken for custard.
AVOIDED_MATCH_SCORE = 0.88
SIMILAR_NAME_SCORE = 0.6


@dataclass
class QueryMeaning:
    """A search phrase split into the parts that mean something."""

    menu_words: list[str] = field(default_factory=list)
    diets: list[str] = field(default_factory=list)
    avoid: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)

    @property
    def unknown_words(self) -> list[str]:
        """Words like 'pizza', which may name a dish we do not have."""
        words = [word for word in self.ignored if word not in DESCRIPTIVE_WORDS]
        # A single letter is left over from a word like "I'm".
        return [word for word in words if is_word(word) and len(word) > 1 and not word.isdigit()]

    @property
    def is_empty(self) -> bool:
        """True when the text has no readable words at all, such as an emoji."""
        has_words = any(is_word(word) for word in self.ignored)
        return not (self.menu_words or self.diets or self.avoid or has_words)


def menu_vocabulary(dishes: list[Dish]) -> set[str]:
    """Every word used in a dish name or cuisine."""
    vocabulary = set()
    for dish in dishes:
        vocabulary.update(split_words(dish.name))
        vocabulary.update(split_words(dish.restaurant.cuisine))
    return vocabulary


def split_query(query: str) -> list[str]:
    """Split a query into singular words and punctuation, with common phrases made uniform."""
    text = re.sub(r"\bnon[\s-]*veg(etarian)?\b", "nonveg", query.lower())
    text = re.sub(r"\b(don|doesn|can|won)['’]?t\b|\bcannot\b", "not", text)
    # Every separator becomes a word or a comma, so it can never join two foods into one.
    text = re.sub(r"\bw/o\b", " without ", text)
    text = re.sub(r"[&+/|、]", " and ", text)
    text = re.sub(r"[\n()\[\]–—।]|\s-\s", " , ", text)
    # 'Paneer ke bina' means without paneer, so here 'bina' comes after the food.
    text = re.sub(r"\bke bina\b|के बिना", " nahi ", text)
    tokens = [singular(token) for token in tokenise(text, kept_punctuation=",;.!?")]
    words = [SYNONYMS.get(token, token) for token in tokens if token not in HINDI_PARTICLES]
    return join_two_word_allergens(words)


def join_two_word_allergens(words: list[str]) -> list[str]:
    """Turn 'tree nut' into 'treenut', so each food is one word from here on."""
    joined = []
    for word in words:
        is_ending = word in JOINED_ENDINGS
        if joined and not is_ending and look_up_exact(joined[-1] + word):
            joined[-1] += word
        else:
            joined.append(word)
    return joined


def closest_word(word: str, vocabulary: set[str], cutoff: float) -> str | None:
    """Find the menu word that a possibly misspelled word stands for."""
    similar = get_close_matches(word, vocabulary, n=1, cutoff=cutoff)
    return similar[0] if similar else None


def correct_avoided_word(word: str, vocabulary: set[str]) -> str:
    """Fix a clear misspelling such as 'chiken'. Any other unknown word is kept as it is."""
    if look_up_exact(word):
        return word
    return closest_word(word, vocabulary, AVOIDED_MATCH_SCORE) or word


def read_query(query: str, vocabulary: set[str]) -> QueryMeaning:
    """Sort each word into dish words, diets, things to avoid, and words without effect."""
    meaning = QueryMeaning()
    tokens = split_query(query)
    fillers = (DESCRIPTIVE_WORDS - MEAT_WORDS) | set(DIET_WORDS)
    avoided = find_avoided(tokens, fillers)
    for position, word in enumerate(tokens):
        if word in PUNCTUATION:
            continue
        if position in avoided and word in MEAT_WORDS:
            meaning.diets.append("veg")
        elif position in avoided:
            meaning.avoid.append(correct_avoided_word(word, vocabulary))
        elif word in DIET_WORDS:
            meaning.diets.append(DIET_WORDS[word])
        elif word in DESCRIPTIVE_WORDS or word.isdigit():
            meaning.ignored.append(word)
        else:
            menu_word = closest_word(word, vocabulary, SPELLING_MATCH_SCORE)
            if menu_word:
                meaning.menu_words.append(menu_word)
            else:
                meaning.ignored.append(word)
    return meaning


def names_restaurant(query: str, restaurant: Restaurant) -> bool:
    """True when the query contains the restaurant's id or its name, such as 'Dosa Junction 7'."""
    query_words = " ".join(split_words(query))
    if restaurant.id.lower() in query_words.split():
        return True
    *name_words, number = split_words(restaurant.name)
    base_name = " ".join(name_words)
    found = re.search(rf"\b{re.escape(base_name)}\b( \d+)?", query_words)
    if found is None:
        return False
    asked_number = found.group(1)
    return asked_number is None or asked_number.strip() == number


def find_similar_names(restaurant_names: list[str], query: str) -> list[str]:
    """Suggest restaurants whose name looks like the query or shares its number."""
    query_numbers = re.findall(r"\d+", query)
    scored = []
    for name in restaurant_names:
        score = SequenceMatcher(None, name.lower(), query.lower()).ratio()
        shares_number = name.split()[-1] in query_numbers
        if shares_number:
            score += 1
        if score >= SIMILAR_NAME_SCORE:
            scored.append((score, name))
    scored.sort(reverse=True)
    return [name for _, name in scored[:3]]
