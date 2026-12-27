# Twiggy Genie — AI food ordering + MCP

A runnable starter implementation for the Twiggy challenge. It includes the supplied 120-restaurant / 3,000-dish dataset, a FastAPI commerce API, an authenticated Streamable HTTP MCP server, a lightweight Genie web UI, and a reproducible backend safety smoke-evaluation.

> **Scope honesty:** The commerce API, per-user bearer tokens, safety checks, confirmation lifecycle, MCP tool definitions and starter UI are implemented. The included Genie UI uses deterministic search and explicit `add` → `preview` → `yes` commands; it is **not yet an LLM-powered streaming agent**. The evaluation script is a backend contract/safety smoke-eval, not the full 25-intent agent-quality evaluation required for final submission. Configure an LLM agent, implement robust natural-language multi-turn state and expand the eval before claiming M4/M6 complete.

## Requirements

- Python 3.10+
- PowerShell (Windows) or a Unix shell
- Git

## Run locally (Windows PowerShell)

```powershell
cd TWIGGY-GENIE
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000
```

The API seeds SQLite from `dataset/restaurants.json` and `dataset/dishes.json` on first startup. Database file `twiggy.db` is created in the project root.

Open `http://127.0.0.1:8000/docs` for interactive API documentation. Open `genie/index.html` in a browser for the starter Genie interface (API CORS is enabled).

## Get a test token

Required evaluation contract:

```powershell
$body = @{ diet = 'veg'; allergens = @('peanut'); city = 'Chennai'; budget = 500 } | ConvertTo-Json
$result = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token -ContentType 'application/json' -Body $body
$token = $result.token
```

Use `$token` as the MCP/API bearer token. Every call is scoped to the user created by this request. Supported diets: `veg`, `jain`, `eggetarian`, `nonveg`.

## MCP server

In a second terminal, activate the same virtual environment and run:

```powershell
python -m mcp_server.server
```

Streamable HTTP endpoint: `http://127.0.0.1:8001/mcp`.

The server exposes: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`. Each tool accepts the user's `token` argument and forwards it as a bearer token to the Commerce API. For production-grade MCP auth, move the token from tool arguments to validated HTTP Authorization headers / per-session context in the MCP transport; never expose long-lived credentials in model-visible tool arguments.

Connect with MCP Inspector using the Streamable HTTP transport and the endpoint above. Ensure the API is running first.

## Key API routes

- `POST /api/eval/token` — automated test token contract.
- `POST /api/auth/signup`, `POST /api/auth/login`, `GET /api/profile`.
- `POST /api/restaurants/search`, `GET /api/restaurants/{id}/menu`.
- `POST /api/cart/items`, `GET /api/cart`, `DELETE /api/cart`.
- `POST /api/orders/preview`, `POST /api/orders/place?confirmation_id=...`.
- `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`.

## Safety and order confirmation

- Diet and allergen checks run in backend `compatible()` and are rechecked at cart-add, preview and place-order time.
- Restaurant descriptions are returned as data only; no application code interprets them as instructions.
- Closed restaurants are rejected at add-to-cart and checkout.
- `preview_order` creates a random, user-bound, five-minute confirmation record with a fingerprint of the current cart.
- `place_order` requires that exact ID, rejects expired/used/foreign IDs, rejects a changed cart and rechecks safety and restaurant availability.
- Orders above ₹2,000 are blocked by the backend. The production agent must ask for an explicit second confirmation and implement a separately scoped high-value authorization flow; this starter deliberately fails closed rather than silently bypassing the threshold.

## ETA model

ETA is `prep_minutes` plus a deterministic travel estimate using Haversine distance from a city-centre coordinate to the restaurant coordinate and an assumed average travel speed. This is a transparent local approximation, not a live maps/routing ETA. Replace with a routing provider and user address geocoding for production.

## Order simulator

Order status advances deterministically every 15 seconds when `track_order` is called: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`. Cancellation is allowed only while status is `PLACED` or `ACCEPTED`.

## Evaluation

Run the API, then from the project root:

```powershell
python evaluations/evaluate.py
```

The script executes the first 25 supplied sample profiles against token creation, profile retrieval and safe restaurant search, checks returned dishes against diet/allergen constraints, and writes `evaluations/latest-results.json`. Its metrics are explicitly labelled as a backend smoke-evaluation; they do **not** establish natural-language task success, average LLM tool calls or model cost. Do not present these as completed M6 results.

## GitHub upload

Create a new **public** repository after the challenge unlock. From this folder:

```powershell
git init
git add .
git commit -m "Initial Twiggy Genie implementation"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
git push -u origin main
```

Do not commit `.env`, API keys, access tokens, or the local SQLite database.
