# Architecture

Twiggy Genie lets a user order food from any MCP-capable assistant or from Twiggy's own chat. Every safety rule lives in the core services, so an assistant we do not control cannot skip one.

## Diagram

```mermaid
flowchart LR
    Assistants[Claude, Cursor, MCP Inspector] -->|bearer token| MCP[/mcp/]
    Genie[Genie agent, planned] -->|bearer token| MCP
    Web[Web app, planned] -->|session cookie| API[/api/]
    MCP --> Core[Core services and safety policy]
    API --> Core
    Core --> DB[(Neon Postgres)]
```

## Status

| Part | State |
|---|---|
| Accounts, profile, tokens | Built |
| Search, menus, delivery time | Built |
| Cart, confirmation, orders, simulator | Built |
| MCP tools and eval token | Built |
| Genie agent and web app | Planned |
| Evals | Planned |

## Code map

| File | Responsibility |
|---|---|
| `backend/services/policy.py` | Diet and allergen rules |
| `backend/services/allergens.py` | Reads allergen wording such as "shell fish" or "kaju" |
| `backend/services/search_words.py` | Reads search wording such as "chicken biryani for two" |
| `backend/services/negation.py` | Finds the food a search wants to avoid, such as "egg free" or "paneer nahi" |
| `backend/services/words.py` | Splits text in any script into words, and makes plurals singular |
| `backend/services/catalogue.py` | Search, menus, delivery time, and the one safety check used everywhere |
| `backend/services/search_notes.py` | Tells the assistant which parts of a search had no effect |
| `backend/services/carts.py` | Cart changes, and limits named in chat |
| `backend/services/orders.py` | Preview, confirmation, placing, cancelling |
| `backend/services/simulator.py` | Order stage worked out from the clock |
| `backend/services/accounts.py` | Users, passwords, tokens, login limits |
| `backend/services/rate_limit.py` | Counts attempts in the database, so limits hold across servers |
| `backend/api/` | REST routes, no rules of their own |
| `backend/mcp_server.py` | Bearer login, argument checks and error format for `/mcp` |
| `backend/mcp_tools.py` | The MCP tools: a typed input, a typed output and a service call each |
| `backend/views.py` | What callers may see. Restaurant descriptions are left out here |

## Data model

```mermaid
erDiagram
    users ||--|| addresses : has
    users ||--o{ access_tokens : owns
    users ||--o| carts : has
    carts ||--o{ cart_items : contains
    users ||--o{ confirmations : previews
    confirmations ||--o| orders : becomes
    orders ||--o{ order_items : contains
    restaurants ||--o{ dishes : serves
    dishes ||--o{ cart_items : "added as"
    users {
        string email "unique, lower case"
        string password_hash "argon2id"
        string diet
        list allergens
        int budget
    }
    addresses {
        string city
        float lat
        float lng
    }
    access_tokens {
        string kind "session or mcp"
        string token_hash "sha256"
        datetime expires_at
    }
    carts {
        int version "goes up on every change"
        list extra_diets "named in chat"
        list extra_allergens "named in chat"
        int max_total "named in chat"
        int searched_price "only warns"
    }
    confirmations {
        string id "random"
        int cart_version
        int total
        bool is_second_step
        datetime expires_at
        datetime used_at
    }
    orders {
        string confirmation_id "unique"
        int total
        datetime placed_at
        datetime cancelled_at
    }
    dishes {
        string veg_type
        bool jain_friendly
        list allergens
        int price
        int prep_minutes
    }
```

`rate_limits` stands alone and counts attempts per key and time window. `order_items` keeps its own copy of the dish name and price, so old orders never change.

## How an order is placed

1. `preview_order` locks the cart, runs every safety check, and creates a random confirmation id. The id is tied to the user, cart version, total, address and map location, and lasts 10 minutes.
2. `place_order` locks the cart again and rejects an id that is unknown, expired, used, or from another user.
3. It then rejects the order if the cart, price or address changed, and runs the safety checks again.
4. Above Rs 2,000 the first call orders nothing. It returns a second confirmation id so the user is asked again.
5. The id is marked used in the same transaction that creates the order. A unique constraint allows one order per id.

The confirmation lives in code because a prompt can be talked out of a rule and a database check cannot.

**Known limit:** the server cannot prove that a person said yes inside another company's assistant.

## How an MCP call is handled

1. The SDK asks `TwiggyTokenVerifier` who owns the bearer token. No valid token means a 401 before any tool runs.
2. `run_tool` checks the arguments against the same input models as REST, so limits on length and range are written once.
3. It loads the user from the token and calls one service function. No tool accepts a user id, city or address.
4. Rule violations come back as a tool error with a code and a message, so an assistant can explain them.

## Decisions and trade-offs

| Decision | Reason |
|---|---|
| Python with FastAPI, not Next.js | All scored logic is backend logic, and one language covers the API, agent and evals |
| Restaurant descriptions are never returned | Eight contain hidden instructions. Leaving the text out also stops wording we have not seen |
| No endpoint accepts a delivery address with an order | It always comes from the profile, so injected text cannot redirect an order |
| Blocked dishes are shown in menus with a reason | An assistant can explain a refusal instead of guessing |
| Limits named in chat ("no peanuts", "I'm Jain today") add to the profile and never loosen it | A mistake can only make the result safer. Adding a dish saves them on the cart. Diets end with the order; allergies stay until the cart is cleared, because forgetting one is dangerous. A search or menu over MCP saves them too, so an assistant that forgets to repeat them is still held to them. "Vegetarian" is saved as the user's diet. "Veg" next to other words is not, because "veg biryani" describes one dish, so assistants are told to send `diet`. A REST search does not, because a GET should not change anything |
| `update_cart_item` and `clear_cart` exist besides the 8 required tools | "Make it two" needs a way to set a quantity, and a user who takes back "vegan today" needs a way to start over |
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
| Search reads simple phrases, but assistants are told to use the filters | The wording rules are a safety net for text a model passes on unchanged, not a language parser to grow |
| Search says why dishes were left out | An assistant can say "all of these contain soy" instead of "nothing found" |
| A restaurant matches only by its full name | "Biryani Hub 96" sells seafood, so its name says nothing about its food |
| `is_open` decides whether a restaurant takes orders | The dataset says so. `open_hours` is shown but not enforced |
| Delivery time is the slowest dish plus straight-line distance at 20 km/h | The dataset gives no speed. The city centre is used when the user gives no location |
| No delivery fee or tax | The dataset has none, so "under Rs 300" means the full total |
| Tracking runs on a sped-up five-minute clock | A real 40-minute delivery cannot be shown in a demo. Every order response says so |
| Order stage is computed from the clock | Serverless hosting has no background worker, and this cannot fall behind |
| Automated tests get their own users from `POST /api/eval/token` | Each has no password, so it only works through its token. They are deleted after 7 days when a new one is made, and one address can create 300 an hour |
| Tables and new columns are created by the seed script, without migrations | Enough for a five-day build. A real product would use Alembic |
| Neon, not Supabase | Supabase pauses quiet free projects, which would break the live link |
