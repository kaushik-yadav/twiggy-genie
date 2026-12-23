import re
import unicodedata

# Vowel signs and accents belong to the letter before them, as in Hindi.
MARK_CATEGORIES = {"Mn", "Mc"}
EMOJI_CATEGORY = "So"

# Plurals and spellings that the rule for 'curries' would get wrong.
IRREGULAR_WORDS = {
    "brownies": "brownie",
    "cookies": "cookie",
    "smoothies": "smoothie",
    "veggies": "veggie",
    "chillies": "chilli",
    "chilies": "chilli",
    "chili": "chilli",
    "chilly": "chilli",
}


def tokenise(text: str, kept_punctuation: str = "") -> list[str]:
    """Split text in any script into lower-case words. Each emoji is a word of its own."""
    spaced = []
    for character in unicodedata.normalize("NFKC", text).lower():
        category = unicodedata.category(character)
        if character.isalnum() or category in MARK_CATEGORIES:
            spaced.append(character)
        elif category == EMOJI_CATEGORY or character in kept_punctuation:
            spaced.append(f" {character} ")
        else:
            spaced.append(" ")
    words = "".join(spaced).split()
    # An emoji can leave an invisible mark behind, which is not a word.
    return [word for word in words if unicodedata.category(word[0]) not in MARK_CATEGORIES]


def is_word(token: str) -> bool:
    """False for an emoji or a punctuation mark."""
    return any(character.isalnum() for character in token)


def singular(word: str) -> str:
    """Remove a plural ending: lemons to lemon, curries to curry."""
    if word in IRREGULAR_WORDS:
        return IRREGULAR_WORDS[word]
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("oes", "shes", "ches", "sses", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us")):
        return word[:-1]
    return word


def split_words(text: str) -> list[str]:
    """Lower-case words in singular form."""
    return [singular(word) for word in re.findall(r"\w+", text.lower())]
