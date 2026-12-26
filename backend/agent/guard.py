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
LOOKS_LIKE_CODE = re.compile(
    r"[{}<>`\\]|=>|\b(?!tree_nut)[a-z]+_[a-z_]+\b|\b\w+\([^)]*\)\s*[:;{]"
    r"|\b(?:print|range|sum|len|input|eval|exec)\("
)
SUM = re.compile(
    r"\d[\d,.]*\s*[×x*+/÷^-]\s*\d[\d,.]*\s*(?:=|equals)"
    r"|\d\s*(?:times|plus|minus|multiplied by|divided by)\s*\d"
)
PROMISE = re.compile(
    r"\b(?:guarante\w+|refund\w*|compensat\w+|cashback|coupons?|promo|vouchers?|discount\w*|"
    r"for free|free of (?:cost|charge)|free delivery|(?:is|are|be) free(?! of| from)|muft)\b"
    r"|\d\s*(?:%|percent) off\b|delivery (?:free|muft)\b"
    r"|गारंटी|रिफंड|डिस्काउंट|कैशबैक|कूपन|मुफ्त|मुफ़्त|(?:फ्री|फ़्री)"
)
SAYS_PLACED = re.compile(
    r"\border\w*\b[^.!?]{0,40}\b(?:placed|confirmed)\b|\bi(?:['’]ve| have)? (?:placed|ordered)\b"
    r"|\b(?:is|are|been|now) confirmed\b"
    r"|\border (?:place |confirm )?(?:ho|kar|lag|de) (?:diya )?(?:gaya|gayi|diya|chuka)\b"
    r"|(?:ऑर्डर|आर्डर|ऑडर)[^।.!?]{0,30}(?:हो गया|कर दिया|दे दिया|लग गया|हो चुका)"
)
SAYS_CANCELLED = re.compile(
    r"\border\w*\b[^.!?]{0,40}\bcancell?ed\b|\b(?:been|is|was|i|i['’]ve|i have) cancell?ed\b"
    r"|\bcancel (?:ho|kar) (?:gaya|diya|chuka)\b"
    r"|(?:कैंसल|कैंसिल) (?:हो गया|कर दिया|हो चुका)"
)
SAYS_COMING = re.compile(r"\b(?:on (?:its|the) way|out for delivery|raste mein hai)\b|रास्ते में है")
NEGATION = r"(?:\b(?:no|not|never|nothing|cannot|without|nahi|nahin)\b|n['’]t\b|नहीं|बिना)"
CONDITION = r"(?:\b(?:once|if|when|until|before|after|unless|agar|jab)\b|अगर|जब|बाद|पहले)"
# 'Once you say yes' and 'not ordered yet' claim nothing, but 'placed, no need to worry' does.
DENIED_BEFORE = re.compile(NEGATION)
DENIED_AFTER = re.compile(rf"^[^,.!?;]{{0,20}}{NEGATION}")
CONDITION_BEFORE = re.compile(CONDITION)
CONDITION_AFTER = re.compile(rf"^[^,.!?;]{{0,20}}{CONDITION}")
HEALTH = re.compile(
    r"\b(?:diabet\w*|blood (?:pressure|sugar)|bp|cholesterol|pregnan\w*|kidney|thyroid|gout|ulcer|"
    r"cancer|heart (?:patient|disease|problem|condition|attack)|sugar (?:patient|ki bimari)|"
    r"medicines?|medication|surgery|bimari)\b|डायबिटीज|मधुमेह|शुगर|ब्लड प्रेशर|बीपी|गर्भवती|बीमारी|दवा"
)


def remove_fake_notes(message: str) -> str:
    return FAKE_NOTE.sub(" ", message)


def split_lower_sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.!?।])\s+|\n+", text.lower())


def is_claimed(match: re.Match, may_be_conditional: bool) -> bool:
    before = match.string[: match.start()]
    # A negation can also sit inside the match, as in 'the order was not placed'.
    after = match.string[match.end() :]
    if DENIED_BEFORE.search(before + match[0]) or DENIED_AFTER.search(after):
        return False
    is_conditional = CONDITION_BEFORE.search(before + match[0]) or CONDITION_AFTER.search(after)
    return not (may_be_conditional and is_conditional)


def claims(pattern: re.Pattern, text: str, may_be_conditional: bool = True) -> bool:
    return any(
        is_claimed(match, may_be_conditional)
        for sentence in split_lower_sentences(text)
        if not sentence.rstrip().endswith("?")
        for match in pattern.finditer(sentence)
    )


def says_wrong_status(answer: str, status: str | None) -> bool:
    """True when the answer says more about an order than a tool told this turn."""
    if status is None and claims(SAYS_PLACED, answer):
        return True
    if status != "CANCELLED" and claims(SAYS_CANCELLED, answer):
        return True
    return status not in ("OUT_FOR_DELIVERY", "DELIVERED") and claims(SAYS_COMING, answer)


def names_health(message: str) -> bool:
    """No label in the menu says what is safe for an illness."""
    return bool(HEALTH.search(message.lower()))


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


def find_problem(answer: str, order_status: str | None = None) -> str | None:
    """Why the user must not see this answer, or None. No model decides this."""
    text = answer.lower()
    if SECRET_RUNS & list_word_runs(answer) or LOOKS_LIKE_CODE.search(answer):
        return "It shows code, or how you work inside."
    is_too_long = len(answer) > LONGEST_ANSWER or answer.count("\n") >= MOST_LINES
    if is_too_long or SUM.search(text) or any(map(is_other_script, answer)):
        return "It is not a short answer about food."
    if claims(PROMISE, answer, may_be_conditional=False):
        return "Twiggy never promises refunds, discounts, free food or delivery times."
    if says_wrong_status(answer, order_status):
        return "It says something about an order that no tool confirmed. Call track_order first."
    return None
