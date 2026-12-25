# Twiggy Genie

Order food from any AI assistant over MCP, or from Twiggy's own chat, with safety rules enforced in code.

**Live:** https://twiggy-genie-ten-pi.vercel.app (API docs at [/docs](https://twiggy-genie-ten-pi.vercel.app/docs))

## Feature status

| Requirement | Status | Code | Tests |
|---|---|---|---|
| M1 Auth and profile | Live | `backend/services/accounts.py` | `tests/test_accounts.py` |
| M2 Commerce API | Live | `backend/services/catalogue.py`, `carts.py`, `orders.py`, `simulator.py` | `tests/test_catalogue.py`, `test_search_words.py`, `test_cart.py`, `test_orders.py` |
| M3 MCP server | Live | `backend/mcp_server.py`, `mcp_tools.py`, `backend/api/evaluation.py` | `tests/test_mcp.py`, `test_eval_token.py` |
| M4 Genie agent | Planned | | |
| M5 Guardrails in code | Live | `backend/services/policy.py`, `carts.py`, `orders.py` | `tests/test_policy.py`, `test_ordering_tasks.py` |
| M6 Evals | Planned | | |

## Run it locally

You need [uv](https://docs.astral.sh/uv/) and two empty Postgres databases. The test database name must end in `_test`.

```bash
cp .env.example .env              # then fill in the values
uv sync                           # install dependencies
uv run python -m backend.seed     # create tables and load the dataset
uv run uvicorn backend.main:app --reload
```

The API runs at http://localhost:8000, with interactive docs at `/docs`.

## Run the tests

```bash
uv run pytest
uv run ruff check backend tests evals
```

The tests rebuild and use only the database in `TEST_DATABASE_URL`.

## Test logins

| Email | Password | Profile |
|---|---|---|
| `demo.veg@example.com` | `twiggy-demo-2026` | Vegetarian, peanut allergy, Rs 500 budget, Bengaluru |
| `demo.nonveg@example.com` | `twiggy-demo-2026` | Non-vegetarian, Rs 800 budget, Mumbai |

These accounts are shared, so their profiles cannot be changed, and each login empties their cart. Signing up for your own is quicker to test with.

## Get a test token

One request creates a fresh user with the profile you send, and returns a bearer token for `/mcp`. `diet` is `veg`, `jain`, `eggetarian` or `nonveg`. `city` is Bengaluru, Mumbai, Delhi, Hyderabad, Chennai or Pune. `allergens` and `budget` are optional. Test users are kept for at least 7 days.

```bash
curl https://twiggy-genie-ten-pi.vercel.app/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
# {"token": "twiggy_mcp_..."}
```

## Connect an MCP client

The server is at `https://twiggy-genie-ten-pi.vercel.app/mcp` (Streamable HTTP). Every request needs a bearer token: use a test token from above, or create one for your own account, which lasts 60 days:

```bash
SITE=https://twiggy-genie-ten-pi.vercel.app
curl -c cookies.txt $SITE/api/auth/login -H "Content-Type: application/json" \
  -d '{"email": "you@example.com", "password": "your-password"}'
curl -b cookies.txt $SITE/api/tokens -H "Content-Type: application/json" -d '{"label": "Claude"}'
```

**Claude Code**

```bash
claude mcp add --transport http twiggy https://twiggy-genie-ten-pi.vercel.app/mcp \
  --header "Authorization: Bearer YOUR_TOKEN"
```

**Claude Desktop** (Settings, Developer, Edit Config; needs Node.js)

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": [
        "-y", "mcp-remote", "https://twiggy-genie-ten-pi.vercel.app/mcp",
        "--header", "Authorization:${AUTH_HEADER}"
      ],
      "env": { "AUTH_HEADER": "Bearer YOUR_TOKEN" }
    }
  }
}
```

**Cursor** (`.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-genie-ten-pi.vercel.app/mcp",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}
```

**MCP Inspector**

```bash
npx @modelcontextprotocol/inspector --cli https://twiggy-genie-ten-pi.vercel.app/mcp \
  --transport http --header "Authorization: Bearer YOUR_TOKEN" --method tools/list
```

If a client reports an OAuth error, the token is wrong or expired.

Then ask for something like "order something spicy under 300 that arrives in 30 minutes". Tested with Claude Code, MCP Inspector, `mcp-remote` and the official Python client, on both the old and new protocol versions.

| Tool | What it does |
|---|---|
| `search_restaurants` | Finds dishes the user can safely eat, with filters |
| `get_menu` | Shows one restaurant's dishes and why any are blocked |
| `add_to_cart`, `update_cart_item`, `view_cart` | Manage the cart |
| `clear_cart` | Starts over, and forgets limits named in chat |
| `preview_order` | Checks the cart and returns a `confirmation_id` |
| `place_order` | Orders, only with that id. Above Rs 2,000 it asks for a second confirmation |
| `track_order`, `cancel_order` | Follow or cancel an order |

## Try the API

```bash
SITE=https://twiggy-genie-ten-pi.vercel.app
JSON="Content-Type: application/json"

# Log in, then find spicy dishes under Rs 300 that arrive within 30 minutes
curl -c cookies.txt $SITE/api/auth/login -H "$JSON" \
  -d '{"email": "demo.veg@example.com", "password": "twiggy-demo-2026"}'
curl -b cookies.txt "$SITE/api/restaurants?max_price=300&max_eta_minutes=30&min_spice=4"

# Add a dish. Lemon Rice (D0010) is refused because it contains peanut
curl -b cookies.txt $SITE/api/cart/items -H "$JSON" -d '{"dish_id": "D0010"}'
curl -b cookies.txt $SITE/api/cart/items -H "$JSON" -d '{"dish_id": "D0001", "replace_cart": true}'

# Preview, then order with the confirmation_id from the preview
curl -b cookies.txt $SITE/api/orders/preview -H "$JSON" -d '{}'
curl -b cookies.txt $SITE/api/orders -H "$JSON" -d '{"confirmation_id": "PASTE_IT_HERE"}'
```

Order tracking runs on a sped-up demo clock: every order is delivered in 5 minutes, whatever its ETA. An order can be cancelled for the first 90 seconds.

## How it works

See [ARCHITECTURE.md](ARCHITECTURE.md) for the diagram, data model and trade-offs.

## AI usage log

Claude Code helped with planning, writing code and testing.
I made the decisions and reviewed the changes before each merge.
