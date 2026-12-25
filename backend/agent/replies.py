import re
import unicodedata
from typing import Literal

YES_PHRASES = [
    "yes", "yess", "yep", "yeah", "yup", "yes thanks", "yes thank you",
    "ok", "okay", "sure", "confirm", "confirmed", "i confirm", "go ahead", "do it",
    "haan", "haa", "han", "haanji",
    "theek hai", "thik hai", "kar do", "kardo", "karo", "हाँ", "हां", "जी", "ठीक है", "कर दो",
]  # fmt: skip
NO_PHRASES = [
    "no", "nope", "nah", "wait", "actually no", "no thanks", "not now", "stop", "leave it",
    "dont", "do not", "dont do it", "nahi", "nahin", "nai", "mat karo", "rehne do", "नहीं", "मत करो",
]  # fmt: skip
ORDER_PHRASES = [
    "place it", "place order", "place the order", "place my order", "order", "order it",
    "order now", "confirm order", "confirm the order", "confirm my order", "order kar do",
    "order kardo", "order karo",
]  # fmt: skip
CANCEL_PHRASES = [
    "cancel", "cancel it", "cancel order", "cancel the order", "cancel my order", "cancel kar do",
    "cancel kardo", "cancel karo",
]  # fmt: skip
CLEAR_PHRASES = [
    "clear it", "clear cart", "clear the cart", "clear my cart", "empty it", "start over",
]  # fmt: skip
ALLOW_PHRASES = ["allow it", "remove it", "remove that", "stop avoiding it"]
REPLACE_PHRASES = ["replace it", "replace cart", "replace the cart", "replace my cart"]
KEEP_PHRASES = ["keep it", "dont cancel", "dont cancel it", "dont clear it", "dont replace it"]
KEEP_CART = [*KEEP_PHRASES, "cancel", "cancel it"]
REFUSE_ORDER = [*CANCEL_PHRASES, "dont order", "dont order it", "do not order", "dont place it"]

# "Cancel it" says no to an order, but yes to cancelling one.
EXTRA_YES = {
    "place_order": ORDER_PHRASES,
    "cancel_order": CANCEL_PHRASES,
    "clear_cart": CLEAR_PHRASES,
    "remove_allergy": ALLOW_PHRASES,
    "add_to_cart": REPLACE_PHRASES,
    "offer": [],
}
EXTRA_NO = {
    "place_order": REFUSE_ORDER,
    "cancel_order": KEEP_PHRASES,
    "clear_cart": KEEP_CART,
    "remove_allergy": ["keep it", "keep avoiding it", "dont remove it", "cancel"],
    "add_to_cart": KEEP_CART,
    "offer": ["none", "none of these", "none of them", "neither"],
}
POLITE_WORDS = {"please", "pls", "plz", "ji", "genie", "bhai", "yaar"}
# "Say it again", but not "order it again".
REPEAT_REQUEST = re.compile(
    r"(?:(?:sorry|pardon) )?(?:(?:can|could|will|would) you )?"
    r"(?:repeat(?: (?:it|that|this|them|those|the options))?(?: again| once more)?"
    r"|(?:say|read|tell me|show me)(?: (?:it|that|this|them|those|the options))? "
    r"(?:again|once more|one more time)"
    r"|what did you say|come again|pardon"
    r"|(?:phir se|fir se|dobara|ek baar phir) (?:bolo|boliye|batao|bataiye|dikhao)"
    r"|(?:फिर से|दोबारा) (?:बोलो|बोलिए|बताओ|बताइए|दिखाओ))"
)
# "I'll look that up" at the end of a reply is a promise that nobody keeps.
PROMISE = re.compile(
    r"(?:(?:sure|ok|okay|got it|alright|great|no problem)\W+)?"
    r"(?:(?:i['’]?ll|i will|let me|i['’]?m going to|i am going to) (?:now |just |quickly |first )?"
    r"(?:look|find|search|check|get|pick|add|show|see|compare|update|change)\b"
    r"|(?:\w+ ){0,3}(?:dekh|dhoondh|dhundh|check kar|search kar)(?:ta|ti) (?:hoon|hun)\b)"
)
# "I'll add it once you confirm" rightly waits for the user.
WAITS_FOR_USER = re.compile(r"\b(?:if|once|when|until|after you|unless|nothing)\b")
CLEAR_EMOJI = set("👍👌✅✔🙏😊😀😃😄😋🤤🎉")


def exact_words(message: str) -> list[str]:
    """Lower-case words without punctuation or emoji. Hindi vowel signs are kept."""
    text = unicodedata.normalize("NFC", message.lower()).replace("'", "").replace("’", "")
    kept = [char if unicodedata.category(char)[0] in "LMN" else " " for char in text]
    return "".join(kept).split()


def has_doubt(message: str) -> bool:
    """A question, or any emoji that is not clearly positive, may change what the words mean."""
    emoji = {char for char in message if unicodedata.category(char) == "So"}
    return "?" in message or not emoji <= CLEAR_EMOJI


def contains_only(words: list[str], phrases: list[str]) -> bool:
    """True when the words are one or more of these phrases and nothing else."""
    longest_first = sorted(phrases, key=len, reverse=True)
    choices = "|".join(re.escape(phrase) for phrase in longest_first)
    return bool(re.fullmatch(f"(?:(?:{choices})(?: |$))+", " ".join(words)))


def read_reply(message: str, action: str) -> Literal["yes", "no"] | None:
    """Decide if a whole message is a clear yes or no to one action. The model gets the rest."""
    if has_doubt(message):
        return None
    words = [word for word in exact_words(message) if word not in POLITE_WORDS]
    if contains_only(words, YES_PHRASES + EXTRA_YES[action]):
        return "yes"
    if contains_only(words, NO_PHRASES + EXTRA_NO[action]):
        return "no"
    return None


def asks_to_repeat(message: str) -> bool:
    words = [word for word in exact_words(message) if word not in POLITE_WORDS]
    return bool(REPEAT_REQUEST.fullmatch(" ".join(words)))


def only_promises(answer: str) -> bool:
    """True when an answer says what Genie will do next. A question may wait for the user."""
    if "?" in answer:
        return False
    sentences = re.split(r"(?<=[.!])\s+|\n+", answer.lower().strip())
    return any(PROMISE.match(part) and not WAITS_FOR_USER.search(part) for part in sentences)
