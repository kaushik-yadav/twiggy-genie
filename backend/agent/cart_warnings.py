import re

from backend.agent.phrases import Language

# The warnings of the cart service, for people who write Hinglish or Hindi.
TRANSLATIONS = [
    (
        r"The total of Rs (\d+) is above your usual budget of Rs (\d+)\.",
        r"Total Rs \1 hai, jo aapke usual budget Rs \2 se zyada hai.",
        r"टोटल Rs \1 है, जो आपके आम बजट Rs \2 से ज़्यादा है।",
    ),
    (
        r"The total of Rs (\d+) is above the Rs (\d+) limit used in the search\. .+",
        r"Total Rs \1 hai, jo search wali Rs \2 ki limit se zyada hai. Dekh lijiye, kya woh limit "
        r"poore order ke liye thi.",
        r"टोटल Rs \1 है, जो सर्च वाली Rs \2 की लिमिट से ज़्यादा है। देख लीजिए, क्या वह लिमिट पूरे "
        r"ऑर्डर के लिए थी।",
    ),
    (
        r"The total is above Rs (\d+), so you will be asked twice\.",
        r"Total Rs \1 se zyada hai, isliye do baar poocha jayega.",
        r"टोटल Rs \1 से ज़्यादा है, इसलिए दो बार पूछा जाएगा।",
    ),
    (
        r"Twiggy has no (.+) labels\. Please check with the restaurant\.",
        r"Twiggy ke paas \1 ki jaankari nahi hai. Restaurant se pakka kar lijiye.",
        r"Twiggy के पास \1 की जानकारी नहीं है। रेस्टोरेंट से पक्का कर लीजिए।",
    ),
    (
        r"Twiggy has no (.+) labels\. Only Jain-friendly dishes are allowed.+",
        r"Twiggy ke paas \1 ki jaankari nahi hai. Isliye sirf Jain-friendly dishes milengi, jo "
        r"iske bina banti hain.",
        r"Twiggy के पास \1 की जानकारी नहीं है। इसलिए सिर्फ़ Jain-friendly डिश मिलेंगी, जो इसके बिना "
        r"बनती हैं।",
    ),
    (
        r"'(.+)' was read as (.+)\. Please check that this is right\.",
        r"'\1' ko \2 samjha gaya. Dekh lijiye, kya yeh sahi hai.",
        r"'\1' को \2 समझा गया। देख लीजिए, क्या यह सही है।",
    ),
    (
        r"Twiggy has no vegan labels\. .+",
        r"Twiggy ke paas vegan ki jaankari nahi hai. Bina dairy wali vegetarian dishes dikha raha "
        r"hoon, ek baar pakka kar lijiye.",
        r"Twiggy के पास vegan की जानकारी नहीं है। बिना डेयरी वाली शाकाहारी डिश दिखा रहा हूँ, एक बार "
        r"पक्का कर लीजिए।",
    ),
]


def translate_warning(warning: str, language: Language) -> str:
    """A warning we do not know stays in English, because it must never get lost."""
    if language == "english":
        return warning
    for english, hinglish, hindi in TRANSLATIONS:
        if re.fullmatch(english, warning):
            return re.sub(english, hinglish if language == "hinglish" else hindi, warning)
    return warning
