import re

from backend.services.words import split_words

# Every sentence Genie says from code, in English and in Hinglish.
PHRASES = {
    "only_food": (
        "I only do food orders here. What do you feel like eating?",
        "Main sirf khane ke order mein madad karta hoon. Kya khana chahenge?",
    ),
    "rest_left_out": (
        "I only do food orders, so I left the rest out.",
        "Main sirf khane ke order karta hoon, isliye baaki chhod diya.",
    ),
    "some_options": ("Here are some options.", "Yeh kuch options hain."),
    "what_to_eat": ("What do you feel like eating?", "Kya khana chahenge?"),
    "order_placed": (
        "Done! Your order from {restaurant} is placed.",
        "Ho gaya! {restaurant} se aapka order place ho gaya.",
    ),
    "say_yes_clearly": (
        "Just to be sure: say yes, or tap the button, and I will place this order.",
        "Ek baar pakka kar lein: haan boliye ya button dabaiye, tab main order karunga.",
    ),
    "not_sent_again": (
        "Okay, I will not send it again. Please check Past orders to see if it went through the "
        "first time.",
        "Theek hai, main dobara nahi bhejunga. Pehli baar order hua ya nahi, yeh Past orders mein "
        "dekh lijiye.",
    ),
    "order_unsure": (
        "Twiggy did not answer, so I am not sure the order went through. Reply yes to check "
        "again. It cannot be ordered twice.",
        "Twiggy ne jawab nahi diya, isliye pata nahi order hua ya nahi. Phir se check karne ke "
        "liye haan boliye. Order do baar nahi hoga.",
    ),
    "order_changed": (
        "The order changed or the preview expired, so nothing is ordered yet. Please check it "
        "again.",
        "Order badal gaya ya purana ho gaya, isliye abhi kuch order nahi hua. Ek baar phir dekh "
        "lijiye.",
    ),
    "already_delivered": (
        "Your last order is already delivered, so it cannot be cancelled.",
        "Aapka pichhla order deliver ho chuka hai, isliye cancel nahi ho sakta.",
    ),
    "already_cancelled": (
        "Your last order is already cancelled.",
        "Aapka pichhla order pehle hi cancel ho chuka hai.",
    ),
    "too_late_to_cancel": (
        "The kitchen has already started on it, so it can no longer be cancelled.",
        "Kitchen ne kaam shuru kar diya hai, isliye ab yeh cancel nahi ho sakta.",
    ),
    "allergy_removed": (
        "Okay, {foods} is allowed again.",
        "Theek hai, {foods} ab phir se allowed hai.",
    ),
    "ask_clear": (
        "This empties your cart and forgets the diet and price limit named in this chat. Your "
        "allergies stay on. Reply yes to clear it.",
        "Isse aapka cart khaali ho jayega, aur is chat ki diet aur price limit hat jayegi. "
        "Allergies waisi hi rahengi. Clear karne ke liye haan boliye.",
    ),
    "ask_replace": (
        "Your cart has dishes from {old}, and one order can only come from one restaurant. "
        "Should I replace them with {dish}? Reply yes to replace.",
        "Aapke cart mein {old} ki dishes hain, aur ek order ek hi restaurant se ho sakta hai. "
        "Unki jagah {dish} rakh doon? Badalne ke liye haan boliye.",
    ),
    "dish_from": ("{dish} from {restaurant}", "{restaurant} se {dish}"),
    "new_dish": ("the new dish", "nayi dish"),
    "old_restaurant": ("another restaurant", "doosre restaurant"),
    "arrives_in": (
        "It arrives in about {minutes} minutes.",
        "Yeh lagbhag {minutes} minute mein aayega.",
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
    "aaj", "aap", "abhi", "accha", "aur", "badal", "batao", "bhai", "bhi", "chahiye", "dena",
    "dikhao", "dusra", "ek", "haan", "hai", "hain", "hoon", "hun", "kahan", "kar", "kardo",
    "karo", "kaunsa", "khana", "khaana", "kitna", "kitne", "kuch", "kya", "liye", "mangwa",
    "mangwao", "mein", "meetha", "mera", "meri", "mere", "mujhe", "nahi", "nahin", "pehla",
    "phir", "sirf", "theek", "thik", "teekha", "tikha", "wala", "wale", "wali", "yaar", "yeh",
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
