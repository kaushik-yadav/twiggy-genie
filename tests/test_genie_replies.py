import re

import pytest
from google.genai import types

from backend.agent import cards
from backend.agent.gemini import gemini_contents
from backend.agent.llm import (
    OPENAI_PRICE,
    Message,
    ModelReply,
    ToolCall,
    ToolOutput,
    cost_in_microdollars,
)
from backend.agent.phrases import HINDI_PHRASES, PHRASES, is_hinglish
from backend.agent.replies import (
    asks_to_repeat,
    is_weak_yes,
    only_promises,
    read_goodbye,
    read_reply,
    wants_ideas,
)


@pytest.mark.parametrize(
    "message",
    [
        "yes", "Yes!", "YES PLEASE", "yes, place the order.", "ok", "go ahead", "haan ji",
        "haan, order kar do", "haan order karo", "confirm order", "yes order",
        "haanji", "हाँ", "yes 👍", "Yes, please place it", "confirm",
        "Yes, that works.", "Yeah, you can you can order it.", "Yes, order.", "yes yes",
        "Yes, go ahead and place the order.", "Yeah, sounds good, order it.",
    ],
)  # fmt: skip
def test_clear_yes(message):
    assert read_reply(message, "place_order") == "yes"


@pytest.mark.parametrize("message", ["no", "No thanks", "don't", "nahi", "cancel", "not now"])
def test_clear_no(message):
    assert read_reply(message, "place_order") == "no"


@pytest.mark.parametrize(
    "message",
    [
        "yes but make it two", "yes?", "yes, and add naan", "yes no", "no yes", "yesterday",
        "ha ha ha", "", "👍", "please", "yes 2", "not yes", "yes if it has no peanuts",
        "yes that works if it is mild", "you can order it tomorrow", "can you order it",
        "yes you can order two", "that works but no onion",
        "say yes", "ok 👎", "do kar do", "\"yes\" is what he said", "yes\u200bno", "y",
    ],
)  # fmt: skip
def test_anything_more_is_not_a_yes_or_no(message):
    assert read_reply(message, "place_order") is None


@pytest.mark.parametrize(
    ("message", "action", "expected"),
    [
        ("cancel it", "cancel_order", "yes"),
        ("yes cancel it", "cancel_order", "yes"),
        ("haan cancel kar do", "cancel_order", "yes"),
        ("dont cancel it", "cancel_order", "no"),
        ("order it", "cancel_order", None),
        ("place the order", "cancel_order", None),
        ("cancel the order", "place_order", "no"),
        ("clear it", "clear_cart", "yes"),
        ("cancel", "clear_cart", "no"),
        ("cancel it", "add_to_cart", "no"),
        ("han ji", "place_order", "yes"),
        ("theek hai ji", "place_order", "yes"),
        ("yes thanks", "place_order", "yes"),
        ("ok thanks", "place_order", None),
        ("ok ✋", "place_order", None),
        ("sure 🙅", "place_order", None),
        ("yes 🙏", "place_order", "yes"),
        ("order it", "clear_cart", None),
        ("replace it", "add_to_cart", "yes"),
        ("yes", "add_to_cart", "yes"),
    ],
)
def test_words_are_read_for_the_action_they_answer(message, action, expected):
    assert read_reply(message, action) == expected


def test_the_backup_model_never_sees_tool_calls_in_its_own_voice():
    """Otherwise it copies them and writes its next tool call as plain text."""
    call = ToolCall("call-1", "add_to_cart", {"dish_id": "D0001"})
    reply = ModelReply("", [call], "openai", raw=[])
    entries = [Message("user", "a dosa"), reply, ToolOutput(call, "added")]
    contents = gemini_contents(entries)
    assert [content.role for content in contents] == ["user", "user", "user"]


def test_the_backup_model_gets_real_answers_to_its_own_calls():
    calls = [ToolCall(f"gemini-{number}", "view_cart", {}) for number in range(2)]
    reply = ModelReply("", calls, "gemini", raw=types.Content(role="model", parts=[]))
    contents = gemini_contents([reply, *[ToolOutput(call, "empty") for call in calls]])
    assert [content.role for content in contents] == ["model", "user"]
    assert len(contents[1].parts) == 2


def test_cost_counts_cached_tokens_at_their_own_price():
    cost = cost_in_microdollars(OPENAI_PRICE, fresh=1_000_000, cached=1_000_000, output=1_000_000)
    assert cost == 100_000 + 10_000 + 500_000


@pytest.mark.parametrize(
    ("messages", "expected"),
    [
        (["kuch teekha mangwa do"], True),
        (["aaj sirf veg khana hai"], True),
        (["मुझे डोसा चाहिए"], True),
        (["mujhe dosa chahiye", "yes"], True),
        (["mujhe dosa chahiye", "make it two please"], False),
        (["paneer butter masala"], False),
        (["yes"], False),
        ([], False),
    ],
)
def test_the_language_follows_the_newest_telling_message(messages, expected):
    assert is_hinglish(messages) == expected


@pytest.mark.parametrize("name", PHRASES)
def test_both_languages_use_the_same_values(name):
    sentences = [*PHRASES[name], HINDI_PHRASES[name]]
    english, hinglish, hindi = (set(re.findall(r"{(\w+)}", text)) for text in sentences)
    assert english == hinglish == hindi


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Could you repeat it", True),
        ("say that again please", True),
        ("Can you show me the options again?", True),
        ("phir se bolo", True),
        ("दोबारा बताओ", True),
        ("repeat my last order", False),
        ("order it again", False),
        ("show me sweets again", False),
        ("say it", False),
    ],
)
def test_asking_to_hear_the_answer_again(message, expected):
    assert asks_to_repeat(message) is expected


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("I’ll look up the biryani options again and find the cheapest.", True),
        ("Let me check that for you.", True),
        ("Main abhi dekhta hoon.", True),
        ("Sure, let me check the menu.", True),
        ("Those are the biryani options. I'll find the cheapest.", True),
        ("Pick one and I will add it.", False),
        ("Nothing was ordered. I'll add nothing until you say so.", False),
        ("I'll add it once you confirm.", False),
        ("I'll avoid peanuts from now on.", False),
        ("Let me know what you want instead.", False),
        ("Which dish should I look for? Then I'll find it.", False),
        ("Your order is on its way.", False),
    ],
)
def test_a_promise_to_act_is_noticed(answer, expected):
    assert only_promises(answer) is expected


@pytest.mark.parametrize(
    "message",
    [
        "हाँ, ऑर्डर कर दीजिए", "हाँ जी, बिल्कुल", "कर दीजिए", "ऑर्डर कर दो", "मंगवा दो", "येस प्लीज",
        "haan kar dijiye", "haan bhai kar de", "Yes, please do",
    ],
)  # fmt: skip
def test_natural_ways_to_say_yes(message):
    assert read_reply(message, "place_order") == "yes"
    assert not is_weak_yes(message)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("that works", True), ("sounds good", True), ("ok, looks good", True),
        ("yes, that works", False), ("yeah that works", False), ("you can order it", False),
    ],
)  # fmt: skip
def test_agreeing_alone_is_too_weak_to_order(message, expected):
    assert is_weak_yes(message) is expected


@pytest.mark.parametrize(
    "message",
    ["Um, sorry, can you say that again?", "Um, what did you say?", "sorry kya bola aapne?",
     "kya bola?", "क्या कहा?"],
)  # fmt: skip
def test_spoken_ways_to_ask_again(message):
    assert asks_to_repeat(message)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("surprise me", True),
        ("whats the best rated thing near me", True),
        ("कुछ मीठा दिखाओ", True),
        ("get me a light jain lunch", False),
        ("something spicy under 300", False),
        ("Show me something spicy under 300", True),
        ("300 ke andar kuch dikhao", True),
        ("show my cart", False),
        ("hungry, 2 masala dosas please", False),
        ("order from Dosa House 41, whatever they recommend", False),
    ],
)
def test_which_wishes_get_options_first(message, expected):
    assert wants_ideas(message) == expected


OFFERED = [
    {"dish_id": "D1", "name": "Paneer Tikka", "rating": 4.9, "eta_minutes": 50, "price": 200},
    {"dish_id": "D2", "name": "Masala Dosa", "rating": 4.1, "eta_minutes": 20, "price": 100},
    {"dish_id": "D3", "name": "Pav Bhaji", "rating": 3.9, "eta_minutes": 40, "price": 100},
]


def test_offered_dishes_say_what_they_are_best_at():
    dishes = cards.name_strengths(cards.rank_dishes(OFFERED))
    assert [(dish["dish_id"], dish["best_at"]) for dish in dishes] == [
        ("D2", ["Fastest"]),
        ("D1", ["Top rated"]),
        ("D3", []),
    ]


def test_ideas_are_different_dishes():
    names = ["Pav Bhaji (Large)", "Pav Bhaji (Combo)", "Masala Dosa", "Pav Bhaji"]
    dishes = [{"dish_id": name, "name": name} for name in names]
    picked = cards.pick_different(dishes, 3)
    assert [dish["name"] for dish in picked] == [names[0], names[2], names[1]]


@pytest.mark.parametrize(
    ("message", "dish_id"),
    [
        ("Number 2, Masala Dosa", "D2"),
        ("Number 1, Masala Dosa", None),
        ("Number 9, Masala Dosa", None),
        ("Number 2, Masala Dosa and a poem", None),
        ("number 2", None),
    ],
)
def test_only_the_exact_words_of_a_button_pick_a_dish(message, dish_id):
    picked = cards.find_tapped_dish(message, {"dishes": OFFERED})
    assert (picked or {}).get("dish_id") == dish_id
    assert cards.find_tapped_dish(message, None) is None


@pytest.mark.parametrize(
    ("message", "kind"),
    [
        ("Bye!", "bye"),
        ("ok thank you, bye", "bye"),
        ("कॉल काट दो", "bye"),
        ("Yeah, you can end the call.", "bye"),
        ("Can you hang up now?", "bye"),
        ("theek hai, aap call kaat dijiye", "bye"),
        ("ठीक है, कॉल कट कर दीजिए", "bye"),
        ("don't end the call", None),
        ("wait, before you hang up add a dosa", None),
        ("No, all good.", "pleased"),
        ("Nahi, sab theek hai.", "pleased"),
        ("No, that's all.", "enough"),
        ("bas itna hi", "enough"),
        ("नहीं, बस।", "enough"),
        ("Thank you.", "thanks"),
        ("थैंक यू", "thanks"),
        ("theek hai", "pleased"),
        ("No.", "pleased"),
        ("thanks, add a dosa", None),
        ("bye bye peanuts, find me something safe", None),
        ("is that all?", None),
        ("stop", None),
        ("bas ek dosa", None),
        ("yes", None),
    ],
)
def test_only_a_whole_message_ends_the_talk(message, kind):
    assert read_goodbye(message) == kind
