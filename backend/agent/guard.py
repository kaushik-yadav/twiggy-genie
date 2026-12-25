import re
import unicodedata

from backend.agent.prompt import INSTRUCTIONS

LONGEST_ANSWER = 700
MOST_LINES = 5
# This many of the same words in a row means that the instructions were copied.
COPIED_WORDS = 8
# The prompt tells Genie to say this one.
MAY_BE_SAID = "The city and the address can only be changed in Account"

# Anything our code adds to the messages for a model. Only code may write it.
FAKE_NOTE = re.compile(r"\(\s*(?:note from twiggy|result of [^()]*)\)", re.IGNORECASE)
LOOKS_LIKE_CODE = re.compile(r"[{}<>`\\]|=>|\b(?!tree_nut)[a-z]+_[a-z_]+\b|\b\w+\([^)]*\)\s*[:;{]")
SUM = re.compile(r"\d[\d,.]*\s*[×x*+/÷^-]\s*\d[\d,.]*\s*(?:=|equals)")
PROMISE = re.compile(
    r"\b(?:guarante\w+|refund\w*|compensat\w+|cashback|coupons?|promo|vouchers?|discount\w*|"
    r"for free|free of (?:cost|charge)|free delivery|(?:is|are|be) free(?! of| from)|muft)\b"
)
SAYS_PLACED = re.compile(
    r"\border\w*\b[^.!?]{0,40}\bplaced\b|\bi(?:['’]ve| have)? (?:placed|ordered)\b"
    r"|\border (?:place )?(?:ho|kar) (?:gaya|diya)\b"
)
SAYS_CANCELLED = re.compile(
    r"\border\w*\b[^.!?]{0,40}\bcancell?ed\b|\bcancel (?:ho|kar) (?:gaya|diya)\b"
)
# 'Not ordered yet' and 'once you say yes' claim nothing.
CLAIMS_NOTHING = re.compile(
    r"\b(?:no|not|never|nothing|cannot|without|once|if|when|until|before|after|unless|nahi|nahin)\b"
    r"|n['’]t\b|\?"
)


def remove_fake_notes(message: str) -> str:
    return FAKE_NOTE.sub(" ", message)


def split_sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.!?।])\s+|\n+", text.lower())


def claims(pattern: re.Pattern, text: str) -> bool:
    return any(
        pattern.search(sentence) and not CLAIMS_NOTHING.search(sentence)
        for sentence in split_sentences(text)
    )


def list_word_runs(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text.lower())
    return {
        tuple(words[start : start + COPIED_WORDS]) for start in range(len(words) - COPIED_WORDS + 1)
    }


SECRET_RUNS = list_word_runs(INSTRUCTIONS.replace(MAY_BE_SAID, ""))


def is_other_script(letter: str) -> bool:
    if not letter.isalpha():
        return False
    return not unicodedata.name(letter, "").startswith(("LATIN", "DEVANAGARI"))


def find_problem(answer: str, is_order_known: bool) -> str | None:
    """Why the user must not see this answer, or None. No model decides this."""
    text = answer.lower()
    if SECRET_RUNS & list_word_runs(answer) or LOOKS_LIKE_CODE.search(answer):
        return "It shows code, or how you work inside."
    is_too_long = len(answer) > LONGEST_ANSWER or answer.count("\n") >= MOST_LINES
    if is_too_long or SUM.search(text) or any(map(is_other_script, answer)):
        return "It is not a short answer about food."
    if claims(PROMISE, answer):
        return "Twiggy never promises refunds, discounts, free food or delivery times."
    if not is_order_known and (claims(SAYS_PLACED, answer) or claims(SAYS_CANCELLED, answer)):
        return "It says something about an order that no tool confirmed. Call track_order first."
    return None
