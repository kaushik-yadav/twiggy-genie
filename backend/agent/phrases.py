import re

from backend.services.words import split_words

# Every sentence Genie says from code, in English and in Hinglish.
PHRASES = {
    "order_placed": (
        "Done! Your order from {restaurant} is placed.",
        "Ho gaya! {restaurant} se aapka order place ho gaya.",
    ),
    "order_cancelled": ("Your order is cancelled.", "Aapka order cancel ho gaya."),
    "cart_cleared": ("Your cart is empty now.", "Aapka cart ab khaali hai."),
    "cart_now": ("Your cart now has {items}.", "Aapke cart mein ab {items} hai."),
    "above_limit": (
        "That is {total}, above your limit of {limit}, so it cannot be ordered yet.",
        "Yeh {total} hai, aapki {limit} ki limit se zyada, isliye abhi order nahi ho sakta.",
    ),
    "what_instead": ("What would you like instead?", "Iske badle kya chahiye?"),
    "none_of_those": (
        "Okay, none of those. What would you like instead?",
        "Theek hai, inmein se kuch nahi. Phir kya chahiye?",
    ),
    "no_to_place_order": (
        "Okay, I have not ordered anything. Your cart is still here.",
        "Theek hai, kuch order nahi kiya. Aapka cart waisa hi hai.",
    ),
    "no_to_cancel_order": ("Okay, your order stays.", "Theek hai, aapka order chalu rahega."),
    "no_to_clear_cart": (
        "Okay, your cart stays as it is.",
        "Theek hai, aapka cart waisa hi rahega.",
    ),
    "no_to_remove_allergy": (
        "Okay, I will keep avoiding it.",
        "Theek hai, main use avoid karta rahunga.",
    ),
    "no_to_add_to_cart": (
        "Okay, your cart stays as it is.",
        "Theek hai, aapka cart waisa hi rahega.",
    ),
    "ask_order": (
        "The total is {total}. Reply yes to place this order.",
        "Total {total} hai. Order karne ke liye haan boliye.",
    ),
    "ask_order_again": (
        "Nothing is ordered yet. This order costs {total}. Are you sure? Reply yes again.",
        "Abhi kuch order nahi hua. Yeh order {total} ka hai. Pakka? Ek baar phir haan boliye.",
    ),
    "ask_remove_allergy": (
        "Should I stop avoiding {foods} in this chat?{kept} Your cart stays. "
        "Reply yes to allow it.",
        "Kya main is chat mein {foods} avoid karna band kar doon?{kept} "
        "Aapka cart waisa hi rahega. Allow karne ke liye haan boliye.",
    ),
    "still_avoided": (
        " I will still avoid {foods}.",
        " {foods} main phir bhi avoid karunga.",
    ),
    "ask_cancel": (
        "Reply yes to cancel your {total} order from {restaurant}.",
        "{restaurant} ka {total} wala order cancel karne ke liye haan boliye.",
    ),
}
HINGLISH_WORDS = {
    "aaj", "aap", "aur", "batao", "bhai", "bhi", "chahiye", "dena", "dikhao", "haan", "hai", "hain",
    "hoon", "hun", "kahan", "kar", "kardo", "karo", "kaunsa", "khana", "khaana", "kitna", "kitne",
    "kuch", "kya", "liye", "mangwa", "mangwao", "mein", "meetha", "mera", "meri", "mere", "mujhe",
    "nahi", "nahin", "sirf", "teekha", "tikha", "wala", "wale", "wali", "yaar", "yeh",
}  # fmt: skip


def is_hinglish(messages: list[str]) -> bool:
    """The newest message long enough to tell decides, so a plain yes keeps the language."""
    for message in reversed(messages):
        words = split_words(message.lower())
        has_hindi_letters = re.search(r"[\u0900-\u097f]", message)
        if has_hindi_letters or len(HINGLISH_WORDS & set(words)) >= 2:
            return True
        if len(words) >= 3:
            return False
    return False


class Phrases:
    def __init__(self, hinglish: bool = False):
        self.hinglish = hinglish

    def get(self, name: str, **values: str) -> str:
        english, hinglish = PHRASES[name]
        return (hinglish if self.hinglish else english).format(**values)
