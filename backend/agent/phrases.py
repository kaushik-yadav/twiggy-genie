import re
from functools import lru_cache
from typing import Literal

from backend.services.words import split_words

Script = Literal["hinglish", "hindi"]
Language = Literal["english", "hinglish", "hindi"]

# Every sentence Genie says from code, in English and in Hinglish.
PHRASES = {
    "only_food": (
        "I only do food orders here. What do you feel like eating?",
        "Main sirf khane ke order mein madad karta hoon. Kya khana chahenge?",
    ),
    "rest_left_out": (
        "I only do food orders, so I left the rest out.",
        "Baaki chhod diya, yahan sirf khane ka order hota hai.",
    ),
    "kept_to_be_safe": (
        "To be safe, I will keep to this: {limits}. Tell me if that is wrong.",
        "Safety ke liye main yeh dhyan rakhunga: {limits}. Galat ho to bata dijiye.",
    ),
    "ask_a_doctor": (
        "Please ask your doctor which food is safe for a health condition.",
        "Bimari mein kya khana theek hai, yeh doctor se poochh lijiye.",
    ),
    "only_dish": (
        "Only {dish} fits this search with your limits: {limits}.",
        "Aapki limits ke saath sirf {dish} mila: {limits}.",
    ),
    "too_much_to_add": (
        "With {dish} the total would be {total}, above your limit of {limit}, so I did not add it. "
        "Raise the limit or take something out first.",
        "{dish} ke saath total {total} ho jayega, jo aapki {limit} ki limit se zyada hai, isliye "
        "maine add nahi kiya. Pehle limit badhaiye ya cart se kuch hataiye.",
    ),
    "added": ("Good choice.", "Badhiya choice."),
    "some_options": ("Here are some options.", "Yeh kuch options hain."),
    "close_options": (
        "I couldn't find exactly that for you, but these come close.",
        "Bilkul wahi aapke liye nahi mila, par yeh kareeb hain.",
    ),
    "close_and_safe": (
        "I couldn't find that with your limits ({limits}), but these fit you.",
        "Aapki limits ({limits}) ke saath woh nahi mila, par yeh aapke liye theek hain.",
    ),
    "no_such_place": (
        "I couldn't find a restaurant with that name.",
        "Is naam ka restaurant nahi mila.",
    ),
    "good_match": ("This one looks good.", "Yeh wala badhiya rahega."),
    "which_one": ("Which one?", "Kaunsa wala?"),
    "which_one_or_none": (
        "Tap the one you want or say its name. If you want none of them, say no.",
        "Jo chahiye use tap kijiye ya uska naam boliye. Koi nahi chahiye to nahi boliye.",
    ),
    "total_went_up": (
        "The total goes up from {old} to {new}.",
        "Total {old} se badhkar {new} ho jayega.",
    ),
    "one_restaurant": (
        "One order comes from one restaurant, so a dish from another one replaces your cart from "
        "{old}. I will ask you first.",
        "Ek order ek hi restaurant se hota hai, isliye doosre restaurant ki dish aapke {old} wale "
        "cart ki jagah aayegi. Pehle main aapse poochhunga.",
    ),
    "only_elsewhere": (
        "{dish} is not at {old}, and one order comes from one restaurant. Pick it if you want to "
        "replace your cart. I will ask you first.",
        "{dish} {old} mein nahi hai, aur ek order ek hi restaurant se hota hai. Cart badalna ho to "
        "ise chuniye. Pehle main aapse poochhunga.",
    ),
    "cannot_think": (
        "I cannot think right now. Please try again in a moment.",
        "Abhi main soch nahi pa raha. Thodi der mein phir koshish kijiye.",
    ),
    "could_not_finish": (
        "Sorry, I could not finish that. Could you say it another way?",
        "Maaf kijiye, yeh nahi ho paya. Doosre tarike se bolenge?",
    ),
    "what_to_eat": ("What do you feel like eating?", "Kya khana chahenge?"),
    "order_placed": (
        "Done! Your order from {restaurant} is placed.",
        "Ho gaya! {restaurant} se aapka order place ho gaya.",
    ),
    "anything_else": ("Anything else?", "Aur kuch chahiye?"),
    "bye_after_order": ("Enjoy your food. Bye!", "Mazze se khaiye. Bye!"),
    "bye_with_cart": (
        "Nothing is ordered yet, and your cart is still here. Bye!",
        "Abhi kuch order nahi hua, aur aapka cart yahin hai. Bye!",
    ),
    "bye": ("Okay, bye! Come back when you are hungry.", "Theek hai, bye! Bhook lage to aaiyega."),
    "say_yes_clearly": (
        "Just to be sure: say yes, or tap the button, and I will place this order.",
        "Ek baar pakka kar lein: haan boliye ya button dabaiye, tab main order karunga.",
    ),
    "not_sent_again": (
        "Okay, I will not send it again. Please check Orders to see if it went through the "
        "first time.",
        "Theek hai, main dobara nahi bhejunga. Pehli baar order hua ya nahi, yeh Orders mein "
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
# The same sentences in Hindi letters, for people who switch to them.
HINDI_PHRASES = {
    "only_food": "मैं यहाँ सिर्फ़ खाने के ऑर्डर में मदद करता हूँ। क्या खाना चाहेंगे?",
    "rest_left_out": "बाकी छोड़ दिया, यहाँ सिर्फ़ खाने का ऑर्डर होता है।",
    "kept_to_be_safe": "सुरक्षा के लिए मैं यह ध्यान रखूँगा: {limits}। गलत हो तो बता दीजिए।",
    "ask_a_doctor": "बीमारी में क्या खाना ठीक है, यह डॉक्टर से पूछ लीजिए।",
    "too_much_to_add": "{dish} के साथ कुल {total} हो जाएगा, जो आपकी {limit} की लिमिट से ज़्यादा है, "
    "इसलिए मैंने इसे नहीं जोड़ा। पहले लिमिट बढ़ाइए या कार्ट से कुछ हटाइए।",
    "only_dish": "आपकी लिमिट के साथ सिर्फ़ {dish} मिला: {limits}।",
    "added": "बढ़िया चुनाव।",
    "some_options": "ये कुछ ऑप्शन हैं।",
    "close_options": "बिल्कुल वही आपके लिए नहीं मिला, पर ये उसके करीब हैं।",
    "close_and_safe": "आपकी लिमिट ({limits}) के साथ वह नहीं मिला, पर ये आपके लिए ठीक हैं।",
    "no_such_place": "इस नाम का रेस्टोरेंट नहीं मिला।",
    "good_match": "यह वाला बढ़िया रहेगा।",
    "which_one": "कौन सा वाला?",
    "which_one_or_none": "जो चाहिए उसे टैप कीजिए या उसका नाम बोलिए। कोई नहीं चाहिए तो नहीं बोलिए।",
    "total_went_up": "टोटल {old} से बढ़कर {new} हो जाएगा।",
    "one_restaurant": "एक ऑर्डर एक ही रेस्टोरेंट से होता है, इसलिए दूसरे रेस्टोरेंट की डिश आपके "
    "{old} वाले कार्ट की जगह आएगी। पहले मैं आपसे पूछूँगा।",
    "only_elsewhere": "{dish} {old} में नहीं है, और एक ऑर्डर एक ही रेस्टोरेंट से होता है। कार्ट "
    "बदलना हो तो इसे चुनिए। पहले मैं आपसे पूछूँगा।",
    "cannot_think": "अभी मैं सोच नहीं पा रहा। थोड़ी देर में फिर कोशिश कीजिए।",
    "could_not_finish": "माफ़ कीजिए, यह नहीं हो पाया। दूसरे तरीके से बोलेंगे?",
    "what_to_eat": "क्या खाना चाहेंगे?",
    "order_placed": "हो गया! {restaurant} से आपका ऑर्डर प्लेस हो गया।",
    "anything_else": "और कुछ चाहिए?",
    "bye_after_order": "मज़े से खाइए। बाय!",
    "bye_with_cart": "अभी कुछ ऑर्डर नहीं हुआ, और आपका कार्ट यहीं है। बाय!",
    "bye": "ठीक है, बाय! भूख लगे तो आइएगा।",
    "say_yes_clearly": "एक बार पक्का कर लें: हाँ बोलिए या बटन दबाइए, तब मैं ऑर्डर करूँगा।",
    "not_sent_again": "ठीक है, मैं दोबारा नहीं भेजूँगा। पहली बार ऑर्डर हुआ या नहीं, यह Orders में देख लीजिए।",
    "order_unsure": (
        "Twiggy ने जवाब नहीं दिया, इसलिए पता नहीं ऑर्डर हुआ या नहीं। फिर से चेक करने "
        "के लिए हाँ बोलिए। ऑर्डर दो बार नहीं होगा।"
    ),
    "order_changed": (
        "ऑर्डर बदल गया या पुराना हो गया, इसलिए अभी कुछ ऑर्डर नहीं हुआ। एक बार फिर देख लीजिए।"
    ),
    "already_delivered": "आपका पिछला ऑर्डर डिलीवर हो चुका है, इसलिए कैंसल नहीं हो सकता।",
    "already_cancelled": "आपका पिछला ऑर्डर पहले ही कैंसल हो चुका है।",
    "too_late_to_cancel": "किचन ने काम शुरू कर दिया है, इसलिए अब यह कैंसल नहीं हो सकता।",
    "allergy_removed": "ठीक है, {foods} अब फिर से चलेगा।",
    "ask_clear": (
        "इससे आपका कार्ट खाली हो जाएगा, और इस चैट की डाइट और प्राइस लिमिट हट जाएगी। "
        "एलर्जी वैसी ही रहेंगी। क्लियर करने के लिए हाँ बोलिए।"
    ),
    "ask_replace": (
        "आपके कार्ट में {old} की डिश हैं, और एक ऑर्डर एक ही रेस्टोरेंट से हो सकता है। "
        "उनकी जगह {dish} रख दूँ? बदलने के लिए हाँ बोलिए।"
    ),
    "dish_from": "{restaurant} से {dish}",
    "new_dish": "नई डिश",
    "old_restaurant": "दूसरे रेस्टोरेंट",
    "arrives_in": "यह लगभग {minutes} मिनट में आएगा।",
    "order_cancelled": "आपका ऑर्डर कैंसल हो गया।",
    "cart_cleared": "आपका कार्ट अब खाली है।",
    "cart_now": "आपके कार्ट में अब {items} है।",
    "above_limit": ("यह {total} है, आपकी {limit} की लिमिट से ज़्यादा, इसलिए अभी ऑर्डर नहीं हो सकता।"),
    "what_instead": "इसके बदले क्या चाहिए?",
    "none_of_those": "ठीक है, इनमें से कुछ नहीं। फिर क्या चाहिए?",
    "no_to_place_order": "ठीक है, कुछ ऑर्डर नहीं किया। आपका कार्ट वैसा ही है।",
    "no_to_cancel_order": "ठीक है, आपका ऑर्डर चालू रहेगा।",
    "no_to_clear_cart": "ठीक है, आपका कार्ट वैसा ही रहेगा।",
    "no_to_remove_allergy": "ठीक है, मैं इसे अवॉइड करता रहूँगा।",
    "no_to_add_to_cart": "ठीक है, आपका कार्ट वैसा ही रहेगा।",
    "ask_order": "टोटल {total} है। ऑर्डर करने के लिए हाँ बोलिए।",
    "ask_order_again": ("अभी कुछ ऑर्डर नहीं हुआ। यह ऑर्डर {total} का है। पक्का? एक बार फिर हाँ बोलिए।"),
    "ask_remove_allergy": (
        "क्या मैं इस चैट में {foods} अवॉइड करना बंद कर दूँ?{kept} आपका कार्ट वैसा ही "
        "रहेगा। इसकी इजाज़त देने के लिए हाँ बोलिए।"
    ),
    "still_avoided": " {foods} मैं फिर भी अवॉइड करूँगा।",
    "ask_cancel": "{restaurant} का {total} वाला ऑर्डर कैंसल करने के लिए हाँ बोलिए।",
}
# Spoken from recordings in a call, so they are heard at once. evals/record.py makes them.
RECORDED = [
    "only_food", "rest_left_out", "added", "some_options", "good_match", "what_to_eat",
    "order_placed", "anything_else", "bye_after_order", "bye_with_cart", "bye",
    "say_yes_clearly", "allergy_removed", "order_cancelled", "cart_cleared", "what_instead",
    "none_of_those", "no_to_place_order", "no_to_cancel_order", "no_to_clear_cart",
    "no_to_remove_allergy", "no_to_add_to_cart",
]  # fmt: skip
# Clear enough on their own. Words that English has too are in the next list.
HINGLISH_WORDS = {
    "aaj", "aap", "abhi", "accha", "aur", "badal", "batao", "bhai", "bhi", "chahiye", "dena",
    "dikhao", "dusra", "ek", "haan", "hai", "hain", "hoon", "hun", "kahan", "kar", "kardo",
    "karo", "kaunsa", "khana", "khaana", "kitna", "kitne", "kuch", "kya", "liye", "mangwa",
    "mangwao", "mein", "meetha", "mera", "meri", "mere", "mujhe", "nahi", "nahin", "pehla",
    "phir", "sirf", "theek", "thik", "teekha", "tikha", "wala", "wale", "wali", "yaar", "yeh",
    "achha", "bas", "chalega", "dikha", "dijiye", "dono", "dedo", "gaya", "hata", "hatao",
    "hoga", "isko", "iska", "iski", "itna", "kam", "karna", "kijiye", "kitni", "koi",
    "lao", "manga", "mangao", "milega", "paisa", "rehne", "rakho", "sab", "sasta",
    "sasti", "saste", "thoda", "thodi", "usko", "uska", "uski", "woh", "zyada", "zyaada", "chalo",
}  # fmt: skip
# Hinglish only beside a clear word, as in 'paneer hata do'.
SHARED_WORDS = {"do", "hi", "se", "ko", "ka", "ki", "ke", "toh", "par", "na", "ho", "le"}
ENGLISH_WORDS = {
    "a", "an", "and", "are", "can", "for", "i", "in", "is", "it", "my", "of", "please", "that",
    "the", "this", "want", "what", "with", "you", "add", "from", "make", "not", "some",
}  # fmt: skip


def is_hinglish(messages: list[str]) -> bool:
    """The newest message long enough to tell decides, so a plain yes keeps the language."""
    for message in reversed(messages):
        words = split_words(message.lower())
        has_hindi_letters = re.search(r"[\u0900-\u097f]", message)
        clear = HINGLISH_WORDS & set(words)
        shared = SHARED_WORDS & set(words) if clear else set()
        if has_hindi_letters or len(clear | shared) >= 2:
            return True
        # 'Order cancel karo' has one, and nothing that only English has.
        if clear and not ENGLISH_WORDS & set(words):
            return True
        if len(words) >= 3 and not clear:
            return False
    return False


def find_language(messages: list[str], script: Script) -> Language:
    """English stays English. Hindi is written in the letters the user picked."""
    return script if is_hinglish(messages) else "english"


def translate(name: str) -> dict[Language, str]:
    english, hinglish = PHRASES[name]
    return {"english": english, "hinglish": hinglish, "hindi": HINDI_PHRASES[name]}


def split_sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.!?।])\s+", text)


@lru_cache
def list_clips() -> dict[str, str]:
    """The recording of each fixed sentence. One with a name or a price in it has none."""
    clips = {}
    for name in RECORDED:
        for language, text in translate(name).items():
            for number, sentence in enumerate(split_sentences(text)):
                if "{" not in sentence:
                    clips.setdefault(sentence, f"{language}-{name.replace('_', '-')}-{number}")
    return clips


class Phrases:
    def __init__(self, language: Language = "english"):
        self.language = language

    def get(self, name: str, **values: str) -> str:
        return translate(name)[self.language].format(**values)
