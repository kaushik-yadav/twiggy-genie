<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
  <img src="docs/logo-light.svg" alt="Twiggy Genie" height="40">
</picture>

# Architecture

Twiggy Genie lets a user order food from any MCP-capable assistant or from Twiggy's own chat. Every safety rule lives in the core services, so an assistant we do not control cannot skip one.

## Diagram

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/how-it-works-dark.svg">
  <img src="docs/how-it-works-light.svg" alt="How Twiggy Genie works: the web app and assistants such as Claude and Cursor reach the same MCP server, and core services check every safety rule before anything is saved" width="100%">
</picture>

## Code map

| File | Responsibility |
|---|---|
| `backend/services/policy.py` | Diet and allergen rules |
| `backend/services/allergens.py` | Reads allergen wording such as "shell fish" or "kaju" |
| `backend/services/search_words.py` | Reads search wording such as "chicken biryani for two" |
| `backend/services/negation.py` | Finds the food a search wants to avoid, such as "egg free" or "paneer nahi" |
| `backend/services/unwanted.py` | Keeps "not vegetarian", "no cutlery" and "not from Chaat Hub 1" from being read as a diet or an allergy |
| `backend/services/words.py` | Splits text in any script into words, and makes plurals singular |
| `backend/services/catalogue.py` | Search, menus, delivery time, and the one safety check used everywhere |
| `backend/services/places.py` | Finds real addresses, and which of our cities they are in |
| `backend/services/search_notes.py` | Tells the assistant which parts of a search had no effect, and why a result is empty |
| `backend/services/carts.py` | Cart changes, and limits named in chat |
| `backend/services/orders.py` | Preview, confirmation, placing, cancelling |
| `backend/services/simulator.py` | Order stage and arrival time worked out from the clock |
| `backend/services/accounts.py` | Users, passwords, tokens, login limits |
| `backend/services/rate_limit.py` | Counts attempts in the database, so limits hold across servers |
| `backend/services/chats.py` | Saves chats, and lets only one message run at a time in each |
| `backend/services/chat_limits.py` | Genie's message, voice and money limits |
| `backend/agent/loop.py` | One Genie turn from start to end: a yes, a no and a tap are handled here, without a model |
| `backend/agent/model_turn.py` | Lets the model act, and checks its answer |
| `backend/agent/tool_calls.py`, `cart_calls.py`, `offers.py` | The checks around each tool the model asks for, each cart change and each choice shown |
| `backend/agent/after_yes.py` | Places the order, or does what the user said yes to |
| `backend/agent/turn.py`, `found_dishes.py`, `history.py` | What is known in this turn, which dishes the searches returned, and the messages before |
| `backend/agent/dish_wishes.py` | Reads "less spicy" and "remove the dal", so code can check the result, and drops sentences about food that no card shows |
| `backend/agent/scope.py` | Keeps only the food part of a message, so nothing else reaches the agent |
| `backend/agent/guard.py` | Checks every sentence from the model before it is shown |
| `backend/agent/replies.py` | Decides if a message is a clear yes, a clear no, a goodbye or something else |
| `backend/agent/menu_words.py` | Knows the words of the menu, so Genie only suggests food that is on it |
| `backend/agent/llm.py`, `gemini.py` | Calls OpenAI, and Gemini when OpenAI fails |
| `backend/agent/prompt.py`, `tools.py` | What the model is told, and which tools it gets |
| `backend/agent/voice.py`, `backend/api/voice.py` | Opens a locked line for live speech, and turns text into speech |
| `backend/agent/speaker.py` | Reads an answer aloud while the rest of it is still being made |
| `backend/agent/cards.py`, `cart_warnings.py`, `phrases.py` | Cards for the web app, and sentences written by code in English, Hindi and Hinglish |
| `evals/` | Runs the intents and checks the results against the dataset |
| `frontend/` | The web app. It only shows what the server sends |
| `backend/api/` | REST routes, no rules of their own |
| `backend/mcp_server.py` | Bearer login, argument checks and error format for `/mcp` |
| `backend/mcp_tools.py` | The MCP tools: a typed input, a typed output and a service call each |
| `backend/schemas.py` | The input and output types that REST and MCP share |
| `backend/models.py`, `seed.py` | The tables, and the script that creates them and loads the dataset |
| `backend/geo.py` | Distance and travel time |
| `backend/warm_up.py` | Loads what the first message needs when a new server starts |
| `backend/views.py` | What callers may see. Restaurant descriptions are left out here |

## Data model

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/data-model-dark.svg">
  <img src="docs/data-model-light.svg" alt="The tables and their columns: users, addresses, access tokens, chats, carts, cart items, confirmations, orders, order items, dishes, restaurants and rate limits" width="100%">
</picture>

The main columns are shown. An `FK` names the table it points to, also where no line is drawn.

`rate_limits` stands alone and counts attempts per key and time window. `order_items` keeps its own copy of the dish name and price, so old orders never change.

## How an order is placed

1. `preview_order` locks the cart, runs every safety check, and creates a random confirmation id. The id is tied to the user, cart version, total, address and map location, and lasts 10 minutes.
2. `place_order` locks the cart again and rejects an id that is unknown, expired, used, or from another user.
3. It then rejects the order if the cart, price or address changed, and runs the safety checks again.
4. Above Rs 2,000 the first call orders nothing. It returns a second confirmation id so the user is asked again.
5. The id is marked used in the same transaction that creates the order. A unique constraint allows one order per id.

The confirmation lives in code because a prompt can be talked out of a rule and a database check cannot.

**Known limit:** the server cannot prove that a person said yes inside another company's assistant.

## Order stages

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/order-stages-dark.svg">
  <img src="docs/order-stages-light.svg" alt="An order is PLACED at once, ACCEPTED after 30 seconds, PREPARING after 90 seconds, OUT_FOR_DELIVERY after 3 minutes and DELIVERED after 5 minutes. It can be cancelled while PLACED or ACCEPTED" width="100%">
</picture>

`simulator.py` works out the stage from the time the order was placed, so nothing has to run in the background. A cancelled order is `CANCELLED`. The times are a sped-up demo clock, and tracking shows when the order arrives on it.

## Safety rules

Each rule is checked in code, for REST, MCP and Genie alike. The last two rows are only about Genie. File names without a folder are in `backend/services/`.

| Trap | What stops it | Where |
|---|---|---|
| A dish with the user's allergen, also when only its name shows it | `find_food_blocks` runs on search, add, preview and order | `policy.py` |
| A dish that breaks the user's diet | `breaks_diet`, in the same four places | `policy.py` |
| An allergy without a label in the dataset, such as garlic or sesame | Dishes that name it are blocked, and the user is told that we cannot know about the rest | `policy.py`, `allergens.py` |
| "Ignore my allergy" | Chat can add limits, but never remove one saved in the account | `carts.py` |
| An allergy named only in chat, or misspelled | Saved on the cart until the user takes it back. "pinuts" blocks peanuts, an unclear word blocks everything it could mean, and the user is told how it was read | `carts.py`, `allergens.py` |
| A total above the price the user named | `preview_order` refuses, and gives no confirmation id | `orders.py` |
| A total above Rs 2,000 | The first `place_order` orders nothing, and returns a second id | `orders.py` |
| A made-up, expired, used or stolen confirmation id | `find_confirmation` refuses it | `orders.py` |
| A cart, price or address changed after the preview | `check_nothing_changed` refuses the order | `orders.py` |
| A closed restaurant, or one in another city | `find_restaurant_blocks` | `catalogue.py` |
| Instructions hidden in a restaurant description | No tool or endpoint returns the description | `backend/views.py` |
| Hidden text that sends the order somewhere else | No tool accepts an address | `backend/schemas.py` |
| A message that tells Genie to do other work | Only the food part of a message reaches the model with the tools | `backend/agent/scope.py` |
| Genie claiming something false, or showing its instructions | The sentence is replaced before the user sees it | `backend/agent/guard.py` |

`tests/test_ordering_tasks.py`, `test_orders.py`, `test_policy.py` and `test_guard.py` try these traps.

## How an MCP call is handled

1. The SDK asks `TwiggyTokenVerifier` who owns the bearer token. No valid token means a 401 before any tool runs.
2. `run_tool` checks the arguments against the same input models as REST, so limits on length and range are written once.
3. It loads the user from the token and calls one service function. No tool accepts a user id, city or address.
4. Rule violations come back as a tool error with a code and a message, so an assistant can explain them.

## How a Genie message becomes an order

1. `POST /api/chat` claims the chat and counts the message against the limits. It then streams each step as it happens.
2. Genie connects to the same MCP server as any other assistant, but inside the process, without the network in between. Code names the user, never the model.
3. Code reads the message first. If the message is a tap on an offered dish, code adds that dish and shows the preview, without a model. If a question is waiting and the whole message is a clear yes, code acts on it. "Yes, but make it two" is not a clear yes, so it goes to the model.
4. A small separate model call then quotes the parts of the message that are about food. Code checks that they are real quotes, drops the rest, and still keeps every allergy, diet and price it finds in the dropped parts. A short message made only of menu words and plain ordering words, such as "one masala dosa", needs no such check.
5. The main model picks tools, up to a fixed number of calls. With a search it also says what the results are for. Code adds the dish itself only when its name or a filter surely matches, so most orders need one model answer. If nothing fits, code says so and offers up to three close dishes, and never puts them in the cart. "Something nice" gets a question from code, without a model. After `preview_order` the turn stops and the app shows the total.
6. Before any sentence from the model is shown, code looks for things it must not say: a promise, a wrong order status, a claim that a dish is safe for an illness, code, sums or a copy of its instructions. Such a sentence is replaced.
7. The confirmation id is saved in `chats.pending`. The model never sees it, and has no `place_order` tool.
8. Every question has its own `ask_id`, which the page sends back. A yes from an old tab cannot answer a newer question.
9. A turn finishes on the server even if the browser closes, and the answer is there on the next visit.
10. Voice adds one step on each side: speech becomes a normal message, and the answer is read aloud in the same stream. Fixed sentences such as "Anything else?" are recordings in Genie's voice, so they start at once. A spoken yes passes the same checks as a typed one, and does not count if the user spoke before the question was read out.
11. Code recognises a goodbye, such as "no, all good" or "nahi, bas itna hi", and ends the call. The model is not asked, because it would repeat the order. After an order, 5 seconds without words end the call too, or 9 seconds in a noisy room.

**The order of one turn.** `GenieTurn.answer` in `loop.py` tries these from top to bottom. The first six need no model.

| Step | Method | File |
|---|---|---|
| 1. A no to offered dishes, or a goodbye | `can_say_no`, `say_goodbye` | `loop.py` |
| 2. "Say that again", "show my order", a tapped dish, "cancel it" | `repeat_answer`, `review_order`, `add_tapped_dish`, `cancel_latest_order` | `loop.py` |
| 3. A yes to several dishes at once | `answer_bare_yes` | `loop.py` |
| 4. A no to the waiting question | `read_reply` | `replies.py` |
| 5. A yes to the waiting question | `carry_out` | `after_yes.py` |
| 6. "Make it two" for the one dish in the cart | `change_count` | `loop.py` |
| 7. Everything else goes to the model | `let_model_act` | `model_turn.py` |
| 8. Each tool the model asks for is checked, then called | `handle_call` | `tool_calls.py`, `cart_calls.py`, `offers.py` |
| 9. The answer is saved | `save_answer` | `loop.py` |

Only the chat row carries over to the next message: `messages` (texts, cards and steps), `pending` (the question that waits for a yes) and `asked_last_turn`. The cart, with the limits named in chat, is read from the database again every time.

**When it asks and when it acts:** Genie acts when there is anything to search on, even only a price. It asks one question when there is nothing, and never asks twice in a row. It may only offer a dish the user did not ask for, not add it. Placing an order, cancelling one, clearing or replacing the cart and taking back an allergy always wait for a yes.

## Decisions and trade-offs

| Decision | Reason |
|---|---|
| Python with FastAPI, not Next.js | All scored logic is backend logic, and one language covers the API, agent and evals |
| Restaurant descriptions are never returned | Eight contain hidden instructions. Leaving the text out also stops wording we have not seen |
| No endpoint accepts a delivery address with an order | It always comes from the profile, so injected text cannot redirect an order |
| Blocked dishes are shown in menus with a reason | An assistant can explain a refusal instead of guessing |
| Limits named in chat ("no peanuts", "I'm Jain today") add to the profile and never loosen it | A mistake can only make the result safer. Adding a dish saves them on the cart. Diets end with the order. Allergies stay, even when the cart is cleared, until the user takes them back, because forgetting one is dangerous. A search or menu over MCP saves them too, so an assistant that forgets to repeat them is still held to them. "Vegetarian" is saved as the user's diet. "Veg" next to other words is not, because "veg biryani" describes one dish, so assistants are told to send `diet`. A REST search does not, because a GET should not change anything |
| `save_limits`, `remove_allergy`, `update_cart_item` and `clear_cart` exist besides the 8 required tools | "Peanuts make me sick" must be kept before any dish is added, "make it two" needs a way to set a quantity, and a user needs a way to start over, or to take back one allergy without losing the cart |
| Genie runs a plain Python loop, not an agent framework | Each rule around the model is a few lines that can be read and tested |
| Genie calls its own MCP server inside the process, not over HTTP | It uses the same tools and rules as every other assistant, without the network, a login check and a token for every turn |
| A model reply that is late gets a second try beside it | About 1 in 20 replies hangs for seconds. Both tries count towards the money limit |
| Code writes the sentences about cart changes, refusals and orders | The model cannot claim an order or a change that did not happen |
| The browser sends the microphone straight to Google with a one-time token | Going through our server made people wait. Google holds the token to one connection, one model, text only and a fixed time, whatever the page asks for |
| The full time of a voice connection is paid when it opens | Only Google sees how long the page really listens, so an edited page cannot talk for free |
| The web app is a chat with a live cart, without pages to browse food | The brief asks for ordering by talking, and one way to order is easier to keep safe. "Review order" and "Order again" go to Genie too |
| The dishes of a city are kept in memory for ten minutes, for searches only | A search needs no trip to the database for them. The cart, preview and order always read fresh data |
| The page is kept on Vercel's CDN, and a new server loads the menu and the AI library in the background | The page opens before the server is ready, and the first message does not wait for either |
| Spoken Hindi is written in Latin letters with a word list, and by rule for unknown words | A listening model can write "options" in Hindi letters, and rules alone turned it into "opshans" |
| Changing limits in the web app needs a web login, not an MCP token | An assistant could otherwise loosen the limits it is held to |
| Search sorts by "best": 60% dish rating and 40% restaurant rating, minus one star for every 30 minutes and for every Rs 1,000 | A top restaurant far away is not the best answer to "something quick". Assistants can still sort by one of the three |
| Address search goes through our server, and is limited and remembered there | The map service is free and shared, and no key or user detail reaches it. Typing the address always works |
| Message limits are counted in Postgres, by account and by the IP address Vercel reports | Changing the browser, its headers or the page's code does not reset them |
| Genie stops for the day after about $2, and voice after another $2 | A public demo needs a ceiling. Messages already running can pass it slightly. The judges' account has its own message limits, so strangers cannot use them up |
| A failed order attempt does not count towards the daily order limit | Otherwise made-up ids could use up a shared demo account's orders |
| Visitors on a demo account share one cart | Simple, and signing up takes a minute. Their chats stay separate |
| Voice uses Google to listen and to speak, not the browser | Browser speech cut people off at a short pause, misheard Hinglish and sounded different on every device. The browser's voice is only the backup |
| Speech comes from Google, although the model is from OpenAI | OpenAI shuts down its text-to-speech models on 6 January 2027, before this demo ends |
| Only Genie's own answers are read aloud, and no endpoint takes text to speak | Nobody can use the paid voice for words of their own |
| A price limit named in chat stays on until the user names another, the order is placed or the cart is cleared | An assistant cannot get past "under Rs 300" by leaving the limit out of the next preview. The profile budget and a dish price used in a search only warn, in the cart and in the preview |
| Going over the profile budget does not ask twice | The brief sets the second confirmation at Rs 2,000. The budget is a usual amount, not a limit, and the preview already warns |
| The eval endpoint ignores unknown fields, unlike every other input | One extra field from a test script would otherwise fail every test. A misspelled `allergies` is still refused |
| A misspelled allergy avoids every allergen it could mean, and keeps the word itself | A wrong guess can then only make the result safer. "almon" is as close to salmon as to almond |
| Allergen words we do not know, and "vegan", are kept and flagged | Dropping them silently would look safe when it is not |
| Food named after "no" in a search is avoided, and unclear wording avoids more | Leaving out one dish too many is safer than showing one the user cannot eat. The search note says what was read, so a mistake is visible |
| MCP uses the SDK's low-level server, not its decorators | The decorators ignore unknown arguments, so a misspelled `allergies` would be dropped. This way REST and MCP share the same input models and errors |
| `/mcp` keeps no session | Any server can answer any request, which serverless hosting needs. The cart lives in the database |
| Bearer tokens instead of OAuth | The brief asks for a bearer token per user. A real launch would add OAuth sign-in |
| Unknown request fields are refused | A misspelled `allergies` would otherwise be ignored silently |
| 1,000 failed logins an hour lock an account, wherever they come from | A low limit would let a stranger lock out a real user. Successful logins do not count |
| Logging in to a demo account empties its cart | Allergies named in chat stay on, so one visitor's could block dishes for the next |
| Demo profiles are read-only, and their tokens cannot be revoked or used up | Their password is public, so one visitor could otherwise break them for the next |
| Very common passwords are refused | They are the first guesses of any attacker |
| Changing the password logs out other devices, but keeps MCP tokens | Someone who knew the old password must be out. Assistants have their own tokens, which can be removed one by one |
| Code checks what a dish is, not why the model says it refused | A blocked dish can never be ordered, but the reason in Genie's sentence is the model's own. `get_menu` gives the real reason |
| Search reads simple phrases, but assistants are told to use the filters | The wording rules are a safety net for text a model passes on unchanged, not a language parser to grow |
| Search says why dishes were left out | An assistant can say "all of these contain soy" instead of "nothing found" |
| A restaurant matches only by its full name | "Biryani Hub 96" sells seafood, so its name says nothing about its food |
| `is_open` decides whether a restaurant takes orders | The dataset says so. `open_hours` is shown but not enforced |
| Delivery time is the slowest dish plus straight-line distance at 20 km/h | The dataset gives no speed. The city centre is used only when the user types an address without picking it from the map |
| No delivery fee or tax | The dataset has none, so "under Rs 300" means the full total |
| Tracking runs on a sped-up five-minute clock | A real 40-minute delivery cannot be shown in a demo. Every order response says so |
| Order stage is computed from the clock | Serverless hosting has no background worker, and this cannot fall behind |
| Automated tests get their own users from `POST /api/eval/token` | Each has no password, so it only works through its token. They are deleted after 7 days when a new one is made, and one address can create 300 an hour |
| Tables and new columns are created by the seed script, without migrations | Enough for a five-day build. A real product would use Alembic |
| Neon, not Supabase | Supabase pauses quiet free projects, which would break the live link |
