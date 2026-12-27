import re
from difflib import get_close_matches

from backend.services.words import tokenise

# Allergens the dataset can answer for. Meat is known from the dish type, the rest from labels.
TRACKED_ALLERGENS = {"peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish", "meat"}

# Everyday words for each allergen, in singular form and without spaces.
WORDS_BY_ALLERGEN = {
    "peanut": "peanut groundnut monkeynut peanutbutter moongphali moongfali mungfali mungphali "
    "singdana singhdana shengdana verkadalai palli arachis satay मूंगफली 🥜",
    "tree_nut": "treenut cashew cashewnut kaju almond badam walnut akhrot pistachio pista hazelnut "
    "pecan macadamia brazilnut pinenut chestnut marzipan dryfruit kajoo caju mewa "
    "काजू बादाम अखरोट मेवा 🌰",
    "dairy": "dairy milk lactose cheese paneer panner butter ghee curd dahi yogurt yoghurt cream "
    "malai khoya mawa whey casein buttermilk chaas lassi doodh dudh diary panir lactos kefir "
    "डेयरी दूध पनीर घी दही 🥛 🧀 🧈",
    "gluten": "gluten wheat maida atta suji sooji rava semolina barley rye bread roti flour "
    "seitan spelt bulgur couscous durum dalia gehu celiac coeliac ग्लूटेन गेहूं मैदा 🌾",
    "soy": "soy soya soja soybean soyabean soysauce tofu edamame miso tempeh tamari सोया सोयाबीन",
    "egg": "egg anda ande omelette omelet mayonnaise mayo meringue albumen albumin अंडा अंडे 🥚",
    "shellfish": "shellfish prawn shrimp crab lobster crustacean mollusc mollusk clam oyster squid "
    "calamari octopus cuttlefish mussel scallop cockle crawfish crayfish langoustine scampi "
    "jhinga chingri kolambi झींगा 🦐 🦀 🦞",
    "fish": "fish salmon tuna anchovy anchovie sardine mackerel pomfret surmai rohu hilsa "
    "machli machhli machhi मछली 🐟",
    # The dataset has no labels for these. They are saved, and the user is told so.
    "sesame": "sesame til tahini gingelly तिल",
    "mustard": "mustard sarson rai सरसों",
    "garlic": "garlic lehsun lahsun lasun लहसुन",
    "onion": "onion pyaz pyaaz kanda प्याज प्याज़",
    "mushroom": "mushroom khumb khumbi मशरूम",
    "coconut": "coconut nariyal नारियल",
    "corn": "corn maize makai makka मक्का",
    "msg": "msg ajinomoto monosodium glutamate",
    "celery": "celery celeriac",
    "lupin": "lupin lupine",
    "sulphite": "sulphite sulfite sulphur",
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
    "like put use anaphylactic anaphylaxis dietary restriction preference requirement".split()
)

SPELLING_MATCH_SCORE = 0.8
# Everyday words that look like a misspelled allergen, such as 'salty' and 'satay'.
NOT_MISSPELLED = set(
    "attach badal batter better bitter board bored break broad butternut chaat claim corner "
    "custard finish flavour floor ground hakka handle kadai khana makhani mangwa manner pasta "
    "read ready salty spell".split()
)
# Too short to compare letter by letter, or also close to another allergen.
SHORT_TYPOS = {
    "eg": "egg", "egs": "egg", "ege": "egg", "eeg": "egg", "agg": "egg", "fsh": "fish",
    "fihs": "fish", "pnut": "peanut", "pinut": "peanut", "penut": "peanut",
    "ghii": "dairy", "gee": "dairy", "mlk": "dairy", "mik": "dairy",
    "tofoo": "soy", "soi": "soy", "wht": "gluten",
}  # fmt: skip
# Foods with a name close to an allergen, which mean only themselves.
OTHER_FOODS = set(
    "burger chana chawal curry cutlery dhania halwa kaddu kesar lauki mango matar milet millet "
    "palak peach pizza ragi rajma salad shell sushi sweet tamarind tamato".split()
)
# They stand before 'allergy' without naming a food.
ALLERGY_ADJECTIVES = set(
    "bad serious strong mild kid family friend any known other major terrible huge slight".split()
)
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


def is_another_food(word: str) -> bool:
    return word in NOT_MISSPELLED or word in OTHER_FOODS


def look_up_misspelled(word: str) -> set[str]:
    """Find every allergen a word may stand for: 'almon' is as close to salmon as to almond."""
    singular = word.removesuffix("free").removesuffix("s")
    if len(singular) < 5 or is_another_food(singular):
        return set()
    if singular in SHORT_TYPOS:
        return {SHORT_TYPOS[singular]}
    similar = get_close_matches(singular, WORD_INDEX, n=3, cutoff=SPELLING_MATCH_SCORE)
    return {allergen for match in similar for allergen in WORD_INDEX[match]}


def count_typos(first: str, second: str) -> int:
    """Letters added, missing, wrong or swapped with the next one."""
    before_last: list[int] = []
    last = list(range(len(second) + 1))
    for row, letter in enumerate(first, 1):
        current = [row]
        for column, other in enumerate(second, 1):
            typos = min(last[column] + 1, current[-1] + 1, last[column - 1] + (letter != other))
            swapped = other + second[column - 2]
            if row > 1 and column > 1 and first[row - 2 : row] == swapped:
                typos = min(typos, before_last[column - 2] + 1)
            current.append(typos)
        before_last, last = last, current
    return last[-1]


def look_up_typo(word: str) -> set[str]:
    """Only for a list of foods to avoid, where 'pinuts' and 'mlik' can mean nothing else."""
    singular = word.removesuffix("free").removesuffix("s")
    short = SHORT_TYPOS.get(word) or SHORT_TYPOS.get(singular)
    if short:
        return {short}
    if len(singular) < 4 or is_another_food(singular):
        return set()
    typos = {
        known: count_typos(singular, known)
        for known in WORD_INDEX
        if len(known) > 2 and known[0] == singular[0]
    }
    fewest = min(typos.values(), default=9)
    if fewest > (1 if len(singular) == 4 else 2):
        return set()
    closest = [known for known, count in typos.items() if count == fewest]
    return {allergen for known in closest for allergen in WORD_INDEX[known]}


def is_connecting_word(word: str) -> bool:
    singular = word.removesuffix("s")
    return word in CONNECTING_WORDS or singular in CONNECTING_WORDS or word == "allergies"


def parse_allergen_text(text: str, is_food_list: bool) -> set[str]:
    """Read every allergen in a text. Words we do not know are kept, never dropped."""
    # Drops words like can't and the end of cow's, but keeps a quoted 'peanut'.
    plain_text = re.sub(r"\w+n['’]t\b|(?<=\w)['’](?:s|m|d|re|ve|ll)\b", " ", text.lower())
    # Before splitting into words, or "avoid non-veg" would be read as "avoid veg".
    plain_text = re.sub(r"\bnon[\s-]*veg(etarian)?\b", "meat", plain_text)
    plain_text = re.sub(r"\bpure[\s-]*veg(etarian)?\b", "meat egg", plain_text)
    found = set()
    # Split first, so that 'shell, fish' is not read as shellfish.
    for phrase in re.split(r"[,;&/|\n，、]", plain_text):
        found.update(parse_phrase(tokenise(phrase), is_food_list))
    return found


def parse_phrase(words: list[str], is_food_list: bool) -> set[str]:
    """Look up each word, trying it joined with the next one first, as in 'tree nut'."""
    found = set()
    position = 0
    while position < len(words):
        next_two = words[position : position + 2]
        pair = "".join(next_two)
        # 'One dosa and a coke' must not become 'anda', the Hindi word for egg.
        can_join = len(next_two) == 2 and not all(is_connecting_word(word) for word in next_two)
        if can_join and look_up_exact(pair):
            found.update(look_up_exact(pair))
            position += 2
            continue
        word = words[position]
        if not is_connecting_word(word):
            # A misspelled word is kept beside the guess, so a wrong guess never hides a food.
            typos = look_up_typo(word) if is_food_list else set()
            found.update(look_up_exact(word) or {word, *look_up_misspelled(word), *typos})
        position += 1
    return found


def normalise_allergens(names: list[str]) -> list[str]:
    """Turn user wording such as 'Tree nuts' or 'fish and milk' into allergen names."""
    result = set()
    for name in names:
        result.update(parse_allergen_text(name, is_food_list=True))
    return sorted(result)


def find_allergens(text: str) -> list[str]:
    """The allergens a whole message names. Here 'plain' or 'cheap' must not become a typo."""
    return sorted(parse_allergen_text(text, is_food_list=False) & WORDS_BY_ALLERGEN.keys())


def read_typo(allergen: str) -> list[str]:
    """What a word we have no labels for was read as, such as 'pinuts'."""
    if allergen in WORDS_BY_ALLERGEN or look_up_exact(allergen):
        return []
    return sorted(look_up_misspelled(allergen) | look_up_typo(allergen))


# "No peanut allergy" denies one, but "no im allergic to peanuts" does not.
DENIES_ALLERGY = re.compile(
    r"\b(no|not|without|koi)\s+"
    r"((?!(?:i|im|iam|we|he|she|they|other|more|further)\b)\w+\s+)?(allerg|intoleran)"
)


def drop_denials(text: str) -> str:
    """'Not lactose intolerant, but allergic to peanuts' denies only its first part."""
    parts = re.split(r"[,.;:!?\n]|\bbut\b|\band (?=i\b|im\b)", text.lower())
    return ", ".join(part for part in parts if not DENIES_ALLERGY.search(part))


def read_taken_back(names: list[str], avoided: list[str]) -> list[str] | None:
    """The allergens a user takes back. None when a word is unclear, so nothing is guessed."""
    named = normalise_allergens(names)
    unclear = [name for name in named if name not in WORDS_BY_ALLERGEN and name not in avoided]
    return None if unclear else named


def find_missed_allergies(
    text: str, already_avoided: list[str], dish_words: list[str]
) -> list[str]:
    """A safety net for wording such as 'peanuts, I'm allergic', which the search reader misses."""
    text = drop_denials(text)
    if not re.search(r"allerg|intoleran|coeliac|celiac|एलर्ज", text):
        return []
    missed = set(find_allergens(text))
    if any(name in WORDS_BY_ALLERGEN for name in already_avoided):
        # In 'paneer, allergic to peanuts' the allergy is known, and paneer is the wanted dish.
        missed -= set(normalise_allergens(dish_words))
    return sorted(missed - set(already_avoided))


def is_named_as_allergy(food: str, text: str) -> bool:
    """'Kiwi allergy' names a food we have no word for. 'A bad allergy' names none."""
    if len(food) < 3 or food in ALLERGY_ADJECTIVES:
        return False
    text = drop_denials(text)
    after_to = re.findall(r"(?:allerg|intoleran)\w* to ([^.;!?\n]+)", text)
    named = [re.split(r"\b(?:but|no|without|with)\b", part)[0] for part in after_to]
    is_before = re.search(rf"\b{re.escape(food)}\w*(?: se| से)? (?:allerg|intoleran|एलर्ज)", text)
    return bool(is_before) or any(food in part for part in named)


# Words that show a food must be left out, in English, Hindi and Hinglish.
AVOID_SIGN = re.compile(
    r"allerg|intoleran|c(?:o)?eliac|sensitiv|anaphyla|\b(?:sick|ill|avoid|without|except|no|not|"
    r"never|cannot|cant|dont|free|hate|bina|nahi|nahin|nai|mat)\b|n['’]t\b|less\b|free\b|"
    r"rash|swell|swollen|hives|react|vomit|एलर्ज|बिना|नहीं|मत|ना\b"
)
NEXT_WISH = r"[,.;:!?\n]|\b(?:but|so|get|give|show|order|want|add|need|then)\b"


def is_said_to_avoid(allergen: str, messages: list[str]) -> bool:
    """True when the user's own words say so, not only name the food as something they want."""
    for message in messages:
        text = drop_denials(message)
        # 'Peanuts, I'm allergic' has no 'to', so the food can be anywhere in the message.
        parts = re.split(NEXT_WISH, text) if re.search(r"allerg\w+ to\b", text) else [text]
        for part in parts:
            if AVOID_SIGN.search(part) and allergen in normalise_allergens([part]):
                return True
    return False


def find_named_allergies(text: str) -> list[str]:
    """What follows 'allergic to', so this one wording never depends on the model."""
    named = re.findall(r"allerg(?:ic|y) to ([^.,;:!?\n]+)", drop_denials(text))
    foods = [re.split(r"\b(?:but|so|please|can|give|get|order|want)\b", part)[0] for part in named]
    return [name for name in normalise_allergens(foods) if name in WORDS_BY_ALLERGEN]


def untracked_allergens(allergens: list[str]) -> list[str]:
    """Allergens the dataset has no labels for, so safety cannot be promised."""
    return [name for name in allergens if name not in TRACKED_ALLERGENS]
