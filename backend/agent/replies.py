import re
import unicodedata
from typing import Literal

YES_PHRASES = [
    "yes", "yess", "yep", "yeah", "yup", "yes thanks", "yes thank you",
    "ok", "okay", "sure", "confirm", "confirmed", "i confirm", "go ahead", "do it",
    "yes do", "yes do it", "yes do that", "absolutely", "of course", "definitely",
    "haan", "haa", "han", "haanji", "theek hai", "thik hai", "kar do", "kardo", "karo", "kar de",
    "kar dijiye", "kar dijie", "kardijiye", "bilkul", "pakka",
    "हाँ", "हां", "ठीक है", "कर दो", "कर दे", "करो", "कर दीजिए", "कर दीजिये", "बिल्कुल",
    "बिलकुल", "पक्का", "येस", "यस", "ओके",
]  # fmt: skip
# Said to anything, so on their own they never spend money.
WEAK_YES_PHRASES = ["ok", "okay", "sure", "theek hai", "thik hai", "ठीक है", "ओके"]
# Fine alone, but 'yeah, sure...' can be sarcasm.
WEAK_WITH_OTHERS = [*WEAK_YES_PHRASES, "yeah"]
# Clear after a yes, as in 'yes, that works', but too vague to spend money on their own.
AGREEING_PHRASES = [
    "that works", "that works for me", "works for me", "sounds good", "that sounds good",
    "looks good", "that looks good", "thats right", "thats correct", "thats fine",
]  # fmt: skip
NO_PHRASES = [
    "no", "nope", "nah", "wait", "actually no", "no thanks", "not now", "stop", "leave it",
    "dont", "do not", "dont do it", "nahi", "nahin", "nai", "mat karo", "rehne do", "abhi nahi",
    "नहीं", "मत करो", "मत कीजिए", "रहने दो", "रहने दीजिए", "अभी नहीं", "नो",
]  # fmt: skip
ORDER_PHRASES = [
    "place it", "place order", "place the order", "place my order", "order", "order it",
    "order now", "you can order", "you can order it", "you can place it",
    "you can place the order", "you can place my order", "go ahead and order",
    "go ahead and order it", "go ahead and place it", "go ahead and place the order",
    "lets order", "lets order it", "confirm order", "confirm the order", "confirm my order",
    "order kar do", "order kardo", "order karo", "order kar de", "order kar dijiye", "mangwa do",
    "manga do", "mangwa dijiye",
    "ऑर्डर कर दो", "ऑर्डर कर दीजिए", "ऑर्डर कर दीजिये", "ऑर्डर करो", "आर्डर कर दो",
    "आर्डर कर दीजिए", "मंगवा दो", "मंगवा दीजिए", "मँगवा दो", "मंगा दो",
]  # fmt: skip
CANCEL_PHRASES = [
    "cancel", "cancel it", "cancel order", "cancel the order", "cancel my order", "cancel kar do",
    "cancel kardo", "cancel karo", "cancel kar dijiye", "कैंसल कर दो", "कैंसिल कर दो",
    "कैंसल कर दीजिए", "कैंसिल कर दीजिए", "रद्द कर दो",
]  # fmt: skip
CLEAR_PHRASES = [
    "clear it", "clear cart", "clear the cart", "clear my cart", "empty it", "start over",
    "khali kar do", "खाली कर दो",
]  # fmt: skip
ALLOW_PHRASES = ["allow it", "remove it", "remove that", "stop avoiding it"]
REPLACE_PHRASES = [
    "replace it", "replace cart", "replace the cart", "replace my cart", "badal do", "badal dijiye",
    "बदल दो", "बदल दीजिए", "बदल दीजिये",
]  # fmt: skip
KEEP_PHRASES = ["keep it", "dont cancel", "dont cancel it", "dont clear it", "dont replace it"]
KEEP_CART = [*KEEP_PHRASES, "cancel", "cancel it"]
REFUSE_ORDER = [*CANCEL_PHRASES, "dont order", "dont order it", "do not order", "dont place it"]

BYE_PHRASES = [
    "bye", "bye bye", "goodbye", "good bye", "see you", "alvida", "hang up", "end the call",
    "end call", "cut the call", "call cut karo", "call cut kar do", "call kaat do",
    "call band karo", "call end karo", "call end kar do", "phone rakh do", "phone rakho", "बाय",
    "बाय बाय", "अलविदा", "कॉल काट दो", "कॉल कट कर दो", "कॉल एंड कर दो", "कॉल बंद करो",
    "फोन रख दो", "फ़ोन रख दो",
]  # fmt: skip
ENOUGH_PHRASES = [
    "thats all", "that is all", "thats it", "that will be all", "nothing", "nothing else",
    "nothing more", "no more", "im done", "i am done", "all done", "bas", "bas itna hi",
    "bas yahi", "itna hi", "kuch nahi", "aur kuch nahi", "aur nahi", "bas ho gaya", "ho gaya",
    "बस", "बस इतना ही", "बस यही", "इतना ही", "कुछ नहीं", "और कुछ नहीं", "और नहीं", "बस हो गया",
    "हो गया",
]  # fmt: skip
THANKS_PHRASES = [
    "thanks", "thanks a lot", "thank you", "thank you so much", "thank you very much", "shukriya",
    "dhanyavaad", "dhanyavad", "थैंक यू", "थैंक्यू", "थैंक यू सो मच", "थैंक्स", "शुक्रिया", "धन्यवाद",
]  # fmt: skip
# These end the talk only when an order has just been placed.
PLEASED_PHRASES = [
    "great", "perfect", "cool", "nice", "good", "awesome", "accha", "acha", "badhiya",
    "bahut badhiya", "अच्छा", "बढ़िया", "बहुत बढ़िया", "परफेक्ट", "no", "nope", "nah",
    "all good", "im good", "i am good", "we are good", "im fine", "i am fine", "thats fine",
    "all set", "im all set", "not really", "no need", "sab theek", "sab theek hai", "sab badhiya",
    "सब ठीक", "सब ठीक है", "no thanks", "not now", "nahi",
    "nahin", "nai", "abhi nahi", "नहीं", "नो", "अभी नहीं",
]  # fmt: skip
# "Yeah, you can end the call now", in whatever words, but not "don't end the call".
ENDS_CALL = re.compile(
    r"\b(?:end|cut|close|disconnect|finish|stop|drop) (?:the |this |my )?(?:call|phone)\b"
    r"|\bhang up\b|\b(?:call|phone) (?:ko )?(?:cut|end|band|kaat|kat|rakh|disconnect)\b"
    r"|(?:कॉल|फोन|फ़ोन) (?:को )?(?:कट|काट|एंड|बंद|रख)"
)
KEEPS_CALL = re.compile(r"\b(?:dont|not|never|wait|before|mat|nahi)\b|मत|नहीं|रुको")
LONGEST_END_OF_CALL = 9
Goodbye = Literal["bye", "enough", "thanks", "pleased"]

# "Cancel it" says no to an order, but yes to cancelling one.
EXTRA_YES = {
    "place_order": ORDER_PHRASES + AGREEING_PHRASES,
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
# 'जी' alone is often only 'pardon?', so it is polite and not a yes.
POLITE_WORDS = {
    "please", "pls", "plz", "ji", "जी", "genie", "bhai", "yaar", "प्लीज", "प्लीज़", "कृपया"
}  # fmt: skip
# Sounds and words people start with, mostly when they speak.
OPENING_WORDS = {"um", "umm", "uh", "uhh", "er", "hmm", "oh", "hey", "sorry", "excuse", "me"}
REPEATED_WORDS = re.compile(r"(?<!\S)(\S+(?: \S+){0,2})(?: \1)+(?!\S)")
# "Say it again", but not "order it again".
REPEAT_REQUEST = re.compile(
    r"(?:pardon )?(?:(?:can|could|will|would) you )?"
    r"(?:repeat(?: (?:it|that|this|them|those|the options))?(?: again| once more)?"
    r"|(?:say|read|tell me|show me)(?: (?:it|that|this|them|those|the options))? "
    r"(?:again|once more|one more time)"
    r"|what did you (?:just )?say|what was that|come again|pardon"
    r"|(?:kya|क्या) (?:bola|bole|boli|kaha|बोला|बोले|कहा)"
    r"(?: (?:aapne|tumne|tune|आपने|तुमने))?(?: abhi| अभी)?"
    r"|(?:aapne|tumne|आपने|तुमने) (?:kya|क्या) (?:bola|kaha|बोला|कहा)"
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
# "Here are some options" with no dishes under it.
CLAIMS_OPTIONS = re.compile(
    r"\b(?:here (?:are|is)|i(?: have|['’]ve)? (?:found|picked)|these are)\b"
    r"[^.!?]{0,60}\b(?:options?|dishes|choices|picks|ideas|alternatives)\b"
    r"|\b(?:yeh|ye|yahan)\b[^.!?]{0,40}\boptions?\b[^.!?]{0,20}\bhain\b"
    r"|\bi can (?:offer|suggest|show)\b"
)
# "Did you mean one of these?" with nothing to choose from.
POINTS_AT_CHOICES = re.compile(
    r"\b(?:one|which|any|either) (?:one )?of (?:these|those|them|the following)\b"
    r"|\b(?:in|un)\s?mein se\b|(?:इन|उन)में से"
)
# "What would you like to eat?" cannot be answered with yes.
OPEN_QUESTION = re.compile(
    r"\b(?:what|which|where|how many|how much|kya|kaun\w*|kitn\w*|kahan)\b|क्या|कौन|कितन|कहाँ"
)
WANTS_ANOTHER = re.compile(
    r"\b(?:something|anything|some|any|kuch|koi) (?:else|other|different|aur|alag)\b"
    r"|\banother (?:one|dish|option|idea)\b|\bdifferent (?:one|dish|option)s?\b"
    r"|\bother (?:options?|dish(?:es)?|ones?)\b|\b(?:dusra|doosra|dusri|doosri)\b"
    r"|\baur (?:kuch|dikhao|batao)\b|कुछ और|दूसर"
)
# Wishes that name nothing to search on. The user should see options before the cart changes.
WANTS_IDEAS = re.compile(
    r"\b(?:hungry|bhook\w*|surprise me|show|suggest|ideas?|options|choices|dikha\w*)\b"
    r"|\b(?:best|top|highest)[ -]rated\b|\bsomething (?:light|heavy|filling)\b"
    r"|\bkuch (?:halka|light)\b|भूख|दिखा|हल्का"
)
# These ask to see dishes even when a price is named.
ASKS_TO_SEE = re.compile(r"\b(?:show|suggest|ideas?|options|choices|dikha\w*)\b|दिखा")
ASKS_TO_ORDER = re.compile(r"\border\b|\badd\b|\bmy usual\b|\bcart\b|ऑर्डर")
ASKS_TO_REMOVE = re.compile(
    r"\b(?:remove|delete|take (?:\w+ ){0,4}(?:out|off)|hata\w*|nikal\w*)\b|हटा|निकाल"
)
# "How long will it take?" or "hmm, not sure" leaves an order waiting.
SIDE_QUESTION = re.compile(
    r"\?|^(?:how|what|when|where|which|who|why|is|are|does|will|kya|kitn\w+|kab|kaun\w*)\b"
    r"|\b(?:hmm+|not sure|let me think|one (?:sec|second|minute)|soch\w*)\b|कितन|कब|क्या|सोच"
)
ASKS_FOR_CHANGE = re.compile(
    r"\b(?:add|change|swap|replace|remove|instead|want|get|give|order|make|show|cancel|cheaper|"
    r"chahiye|hata\w*|badal\w*|dikha\w*)\b|चाहिए|हटा|बदल|दिखा"
)
CLEAR_EMOJI = set("👍👌✅✔🙏😊😀😃😄😋🤤🎉🏻🏼🏽🏾🏿")
# With the two invisible characters that join Hindi letters.
CLEAR_MARKS = set(" \n.,!।'’-\u200c\u200d") | CLEAR_EMOJI
SMILEY = re.compile(r"[:;]-?\)")


def exact_words(message: str) -> list[str]:
    """Lower-case words without punctuation or emoji. Hindi vowel signs are kept."""
    text = unicodedata.normalize("NFC", message.lower()).replace("'", "").replace("’", "")
    kept = [char if unicodedata.category(char)[0] in "LMN" else " " for char in text]
    return "".join(kept).split()


def has_doubt(message: str) -> bool:
    """Any other mark, such as '?', '¬' or a quote, may change what the words mean."""
    text = SMILEY.sub("", unicodedata.normalize("NFKC", message))
    marks = {char for char in text if unicodedata.category(char)[0] not in "LMN"}
    # A yes in quotes, '!yes' and 'yes...' may be about the word or may not be finished.
    is_odd = re.search(r"^\s*[.,!।'’-]|\.\s*\.|['’-]\s*$", text)
    return bool(is_odd) or not marks <= CLEAR_MARKS


def contains_only(words: list[str], phrases: list[str]) -> bool:
    """True when the words are one or more of these phrases and nothing else."""
    longest_first = sorted(phrases, key=len, reverse=True)
    choices = "|".join(re.escape(phrase) for phrase in longest_first)
    return bool(re.fullmatch(f"(?:(?:{choices})(?: |$))+", " ".join(words)))


def drop_repeats(words: list[str]) -> list[str]:
    """'You can you can order it', as people say it aloud, becomes 'you can order it'."""
    return REPEATED_WORDS.sub(r"\1", " ".join(words)).split()


def read_reply(message: str, action: str) -> Literal["yes", "no"] | None:
    """Decide if a whole message is a clear yes or no to one action. The model gets the rest."""
    if has_doubt(message):
        return None
    words = drop_repeats([word for word in exact_words(message) if word not in POLITE_WORDS])
    if contains_only(words, YES_PHRASES + EXTRA_YES[action]):
        return "yes"
    if contains_only(words, NO_PHRASES + EXTRA_NO[action]):
        return "no"
    return None


def is_weak_yes(message: str) -> bool:
    """'Ok' may only mean 'I see', so it is not enough to place an order."""
    words = [word for word in exact_words(message) if word not in POLITE_WORDS]
    if contains_only(words, WEAK_YES_PHRASES + AGREEING_PHRASES):
        return True
    return words != ["yeah"] and contains_only(words, WEAK_WITH_OTHERS)


def asks_to_end_call(words: list[str]) -> bool:
    said = " ".join(words)
    is_short = len(words) <= LONGEST_END_OF_CALL
    return is_short and bool(ENDS_CALL.search(said)) and not KEEPS_CALL.search(said)


def read_goodbye(message: str) -> Goodbye | None:
    """Decide if a whole message only ends the talk. The model gets everything else."""
    words = [word for word in exact_words(message) if word not in POLITE_WORDS]
    if asks_to_end_call(words):
        return "bye"
    if has_doubt(message):
        return None
    others = PLEASED_PHRASES + WEAK_YES_PHRASES
    if not contains_only(words, BYE_PHRASES + ENOUGH_PHRASES + THANKS_PHRASES + others):
        return None
    said = " ".join(words)
    kinds = {"bye": BYE_PHRASES, "enough": ENOUGH_PHRASES, "thanks": THANKS_PHRASES}
    for kind, phrases in kinds.items():
        if any(re.search(rf"(?:^| ){re.escape(phrase)}(?: |$)", said) for phrase in phrases):
            return kind
    return "pleased"


def begins_with_no(message: str) -> bool:
    """'Nahi, bas itna hi' turns the question down and ends the talk."""
    words = [word for word in exact_words(message) if word not in POLITE_WORDS]
    return bool(words) and words[0] in ("no", "nope", "nah", "nahi", "nahin", "nai", "नहीं", "नो")


def asks_to_repeat(message: str) -> bool:
    words = [word for word in exact_words(message) if word not in POLITE_WORDS]
    while words and words[0] in OPENING_WORDS:
        words = words[1:]
    return bool(REPEAT_REQUEST.fullmatch(" ".join(words)))


def only_clears(message: str) -> bool:
    """'Nahi, cancel kar do' wants an empty cart and nothing after it."""
    words = [word for word in exact_words(message) if word not in POLITE_WORDS]
    return contains_only(words, NO_PHRASES + CANCEL_PHRASES + CLEAR_PHRASES)


VAGUE_WISHES = set(
    "something food khana nice good tasty yummy delicious accha acha achha badhiya mazedaar "
    "hungry bhook खाना अच्छा बढ़िया स्वादिष्ट भूख".split()
)
VAGUE_FILLERS = set(
    "i im am a the some to eat want need would like get order me for kuch sa si chahiye khaana "
    "mujhe do de lagi hai mangwa mangao khilao khila khilado give send bring please can "
    "could you u we us really very so today tonight now have hi hii hey hello yo namaste genie "
    "good morning evening afternoon bhai yaar ji main hum aaj abhi na re arre bas ek one meal "
    "कुछ मुझे चाहिए लगी है सा दो".split()
)


# 'Make it two' needs something before it that 'it' can mean.
POINTING_WORDS = set(
    "make it this that these those them the same again double two three four one more of 2 3 4 x "
    "isko ise yeh wahi do teen kar karo dono और दो इसे".split()
)


def asks_for_review(message: str) -> bool:
    """The 'Review order' button in the cart sends these words."""
    return " ".join(exact_words(message)) in ("review my order", "review order")


def asks_to_cancel(message: str) -> bool:
    words = [word for word in exact_words(message) if word not in POLITE_WORDS]
    return contains_only(words, CANCEL_PHRASES)


def is_side_question(message: str) -> bool:
    text = message.lower().strip()
    return bool(SIDE_QUESTION.search(text)) and not ASKS_FOR_CHANGE.search(text)


def wants_another(message: str) -> bool:
    return bool(WANTS_ANOTHER.search(message.lower()))


def is_vague(message: str) -> bool:
    """'Something nice' has nothing to search on. 'You choose' does want an answer."""
    words = set(exact_words(message)) - POLITE_WORDS
    return bool(words & VAGUE_WISHES) and words <= VAGUE_WISHES | VAGUE_FILLERS


COUNTS = {
    "two": 2, "2": 2, "do": 2, "dono": 2, "दो": 2, "three": 3, "3": 3, "teen": 3,
    "तीन": 3, "four": 4, "4": 4, "chaar": 4, "char": 4, "चार": 4,
}  # fmt: skip
# 'Isko do kar do' is 'make it two'. In 'isko kar do' the 'do' only means 'please'.
NEW_COUNT = re.compile(
    r"\b(?:make|do) (?:it|this|that|them) (?P<english>\w+)"
    r"|(?:\b(?:isko|ise|inko|usko|yeh|ye|wo|woh) )?\b(?P<hinglish>\w+) (?:kar|karo|kardo|bana)\b"
    r"|(?P<hindi>दो|तीन|चार) (?:कर|बना)"
)


def read_new_count(message: str) -> int | None:
    """How many they want now of the one dish in the cart."""
    match = NEW_COUNT.search(" ".join(exact_words(message)))
    word = next((word for word in match.groups() if word), "") if match else ""
    return COUNTS.get(word)


def only_points_back(message: str) -> bool:
    words = set(exact_words(message)) - POLITE_WORDS
    return bool(words) and words <= POINTING_WORDS


def wants_ideas(message: str) -> bool:
    text = message.lower()
    if not WANTS_IDEAS.search(text) or ASKS_TO_ORDER.search(text):
        return False
    return bool(ASKS_TO_SEE.search(text)) or not re.search(r"\d", text)


def asks_to_remove(message: str) -> bool:
    return bool(ASKS_TO_REMOVE.search(message.lower()))


def claims_options(answer: str) -> bool:
    return bool(CLAIMS_OPTIONS.search(answer.lower()))


def points_at_choices(answer: str) -> bool:
    return bool(POINTS_AT_CHOICES.search(answer.lower()))


def asks_open_question(answer: str) -> bool:
    """True for 'What would you like?', but not for 'Should I add it?'."""
    questions = re.findall(r"[^.!?।]*\?", answer.lower())
    return bool(questions) and bool(OPEN_QUESTION.search(questions[-1]))


def suggests_more(answer: str) -> bool:
    """'I can swap it for a pizza instead' waits for an answer, also without a question mark."""
    words = r"can|could|shall|should|would|want|instead|let me know|chahein|sakta|sakte"
    return bool(re.search(rf"\b(?:{words})\b|सकता|सकते|चाहें", answer.lower()))


def only_promises(answer: str) -> bool:
    """True when an answer says what Genie will do next. A question may wait for the user."""
    if "?" in answer:
        return False
    sentences = re.split(r"(?<=[.!])\s+|\n+", answer.lower().strip())
    return any(PROMISE.match(part) and not WAITS_FOR_USER.search(part) for part in sentences)
