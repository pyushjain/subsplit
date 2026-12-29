# SubSplit API

[Judge walkthrough](../README.md#judge-walkthrough) · [Interactive API reference](http://localhost:8000/docs)

FastAPI coordinates four money agents, five sandbox merchants and a Supabase ledger. Run commands on this page from `backend/`. After configuring [.env.example](.env.example) as `.env`, start the development server with `uv run backend`. It listens on `127.0.0.1:8000`.

## First launch

Use Python 3.12+ and run `uv sync --locked` here. In a private Supabase test project, apply [schema.sql](../supabase/schema.sql) once and restrict table access to the backend service role. For an existing six-table installation, apply [marketplace.sql](../supabase/marketplace.sql) instead.

Copy `.env.example` to `.env`. Set `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` and a stable `VAULT_MASTER_KEY` generated with `openssl rand -hex 32`. Add `SARVAM_API_KEY` for live model calls. Keep these values on the server. Run `uv run backend`, then follow the [web app guide](../frontend/README.md#start-the-app).

## Reproduce a split

Use Bash, curl and jq against your local API. This creates a new room independent of the browser demo. Leave the Sarvam key empty for a repeatable local policy result. With a key, `include_audio: false` skips speech generation only.

```bash
api=http://localhost:8000/api
room=$(curl -fsS -X POST "$api/rooms" | jq -er '.room.id')
base="$api/rooms/$room"
payload='{"prompt":"Zomato ₹2,000 for all 4","idempotency_key":"dinner-1","include_audio":false}'

curl -fsS "$base/orders/run" -H 'Content-Type: application/json' -d "$payload" |
  jq '{status, summary, shares: [.splits[].share_paise], balances}'
```

Expect `PAID`, a ₹1,700 net bill, four shares of `42500` paise and three transfers to Bobby. Repeating the same request should leave **one** paid transaction. The room snapshot also contains the trace shown in the UI.

```bash
curl -fsS "$base/orders/run" -H 'Content-Type: application/json' -d "$payload" |
  jq '.transaction | {id, receipt_ref, discount_paise, net_paise}'
curl -fsS "$base" | jq '{bills: (.transactions | length), shares: (.splits | length)}'
```

### Inspect an agent

The [HTTP gateway](src/backend/api/routes/a2a.py) exposes three custom JSON-RPC 2.0 methods. The [internal agents](src/backend/services/a2a.py) exchange serialized messages in the same process.

```bash
curl -fsS "$base/agents/bobby/.well-known/agent.json" | jq '.skills[].id'
curl -fsS "$base/a2a" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"query_perks","params":{"slug":"bobby"}}' |
  jq '.result.perks'
```

| Method | Parameters and effect |
| --- | --- |
| `query_perks` | `slug` returns the bank code, card code, label and remaining monthly capacity. A private card returns an empty list. |
| `verify_split` | `slug`, `share_paise` and optional `category` request a decision without recording a split. |
| `delegate_checkout` | `slug` and text order fields request a sandbox payment by one agent. The server re-quotes the bill and checks the target. Use `/orders/run` to try all eligible agents. |

After inspecting the result, remove **only the disposable room created above**. This cascades to all its data.

```bash
curl -fsS -X DELETE "$api/rooms/${room:?Create a test room first}"
```

## Endpoint reference

`POST /api/rooms` seeds a room. Paths below are relative to `/api/rooms/{room_id}`. See [request and response models](src/backend/models/schemas.py) for validation rules. Monetary fields ending in `_paise` use integers. ₹1 equals 100 paise.

| Method and path | Purpose |
| --- | --- |
| `GET` room root | Read profiles, transactions, shares, trace events and simplified balances. |
| `GET /mcp` | List installed merchants, transports, health, capabilities, widgets, deals and remaining stock. |
| `POST /mcp` | Toggle `{"merchant":"swiggy","enabled":false}` or connect `{"url":"https://example.com/mcp"}`. |
| `PATCH /mcp/{merchant}/stock/{sku}` | Set available units with `{"stock":12}`. The server protects reserved seats. |
| `GET /mcp/{merchant}/widget/{resource_name}` | Read listed HTML using the resource key returned by `GET /mcp`. |
| `POST /chat/stream` | Stream a chat turn. The default mode previews purchases, asks for missing details or opens a catalog on request. |
| `POST /chat/stream/voice` and `POST /chat/stream/receipt` | Preview a multipart `file` using Dictate or Document AI. |
| `POST /orders/stream` | Stream the same checkout as `/orders/run`. Use `?mode=preview` to quote only. |
| `POST /orders/preview` | Check stock, get quotes and evaluate local eligibility without calling checkout or reserving inventory. |
| `POST /orders/run` | Submit JSON with `prompt` and optional order settings. |
| `POST /orders/voice` | Multipart `file` with WebM, WAV, Ogg, MP4, MP3 or FLAC audio. |
| `POST /orders/receipt` | Multipart `file` with JPEG, PNG, WebP or PDF data. Both upload routes accept up to 10 MiB. |
| `PATCH /agents/{agent_id}/mandate` | Update `max_auto_paise`, `daily_cap_paise`, `blocked_categories`, `frozen` (agent), `is_frozen` (card) or `is_shared_with_group`. Use the agent UUID. |
| `POST /splits/{split_id}/confirm` | Acknowledge the share. Add `?settle=true` to record repayment. |
| `GET /agents/{slug}/.well-known/agent.json` | Discover a profile's JSON-RPC endpoint and skills. |
| `POST /a2a` | Send a JSON-RPC request with `id`, `method` and `params`. |
| `DELETE` room root | Permanently remove the room. |

The order options are `requested_by_slug` (default `you`), `participant_slugs`, `idempotency_key` and `include_audio` (default true). Explicit participants override the parsed list. Use an array in JSON or repeat `participant_slugs` in a multipart form.

### Stream a turn

Use the room URL from [Reproduce a split](#reproduce-a-split) before deleting the room.

```bash
curl -N "$base/chat/stream" -H 'Content-Type: application/json' \
  -d '{"mode":"preview","message":"Zomato ₹2,000","requested_by_slug":"you","participant_slugs":["you","bobby"],"custom_shares_paise":{"you":70000,"bobby":100000}}'
```

- Chat uses `message`, `active_merchant` and `cart` for the order fields `prompt`, `merchant` and `items`. Use `mode: "chat"` for browsing, `"preview"` for a quote or `"checkout"` to pay. Media turns return the resolved message in `side_panel`. Pass the selected SKUs, quantities, seats and participants for follow-up turns.
- When `side_panel.follow_up` is present, display the question from `assistant_delta` and pass the draft as `context` alongside the next chat message. For voice replies, serialize it as a JSON form field. A clarification ends with `PREVIEW` and creates no reservation. Clear the draft on a new chat or profile change. Preview and checkout modes ignore this field.
- The [chat interpreter](src/backend/services/dialogue.py) sends the current request, draft, group slugs and enabled local catalog data to Sarvam for structured guidance. It checks suggested SKUs against current room inventory. Local matching handles common requests when the model is unavailable. Prices, availability and offer comparisons come from the merchant tools.
- JSON previews and orders accept `custom_shares_paise`. Supply every participant exactly once with nonnegative integer amounts totaling the eligible net price. Omitting this map gives the deterministic even split. Checkout rechecks shares before reservation, including after a payer fallback.
- The [SSE route](src/backend/api/routes/stream.py) emits named JSON events. Merge `step` by ID, append `assistant_delta.text`, render [typed cards](src/backend/models/stream.py) from `ui_block.type` and use `mcp_widget.resource` for the room widget URL. Replace the order context on `side_panel`. A paid `receipt_card.result` includes the order, split verdicts and optional WAV audio. If Sarvam is unavailable, the API uses a summary from the actual quote or receipt.
- Request schema or file errors use HTTP status codes before streaming. During a stream, handle `error` followed by `done`. Final statuses are `PREVIEW`, `PAID`, `REFUSED` and `ERROR`. A disconnected checkout may still complete. Retry with the same key and payload.

## How approval works

These examples use the [seed data](src/backend/services/orchestrator.py) and [Zomato rates](../mcp/_shared/offers.py) for a ₹2,000 food bill. The offer ceiling limits the discount. The auto-pay limit applies to the whole discounted charge when paying and to the individual amount when reviewing a share.

| Profile | Card code | Discount | Auto-pay limit | Spoken summary |
| --- | --- | --- | --- | --- |
| You | `SBI_SIMPLYCLICK` | 5% up to ₹100 | ₹2,000 | English |
| Bobby | `HDFC_SWIGGY` | 15% up to ₹300 | ₹2,500 | Hindi |
| Priya | `AXIS_ACE` | 10% up to ₹200 | ₹1,500 | Telugu |
| Arjun | `KIWI_UPI` | 5% up to ₹100 | ₹500 | English |

1. For a bill, the [Sarvam adapter](src/backend/services/sarvam.py) validates one explicit numeric price. For a new booking, the [catalog resolver](src/backend/services/shopping.py) prices selected products in integer paise. Receipt extraction uses the final payable amount. A service charge is never added a second time.
2. The merchant rounds discounts down to whole paise. The orchestrator ranks each merchant’s best coupon for each shared card by net cost. The receiver checks availability, card capacity, blocked categories, automatic approval limits and daily spend. New groups block alcohol and tobacco by default. Existing mandates stay unchanged. Each profile starts with a ₹5,000 daily limit and a ₹5,000 monthly card cap, measured in India time.
3. A hard violation overrides any [Prism](https://docs.sarvam.ai/api/token-factory/decisions-api) decision. If Prism is unavailable and local rules pass, the sandbox approves with `source=local` and null confidence. A payer verdict of `FLAGGED` or `DISPUTED` tries the next candidate. If all fail, the API returns `REFUSED` with trace events and no transaction.
4. An approval creates a `PENDING` reservation and saves its plan. Only the selected payer opens the [vault](src/backend/services/vault.py). The merchant returns a repeatable receipt. The [ledger](src/backend/services/ledger.py) allocates leftover paise in You, Bobby, Priya, Arjun order among participants.
5. Agents review shares concurrently. Approved shares start as `CONFIRMED`. Other shares stay `PENDING` for manual review. Once checkout is `PAID`, both kinds count toward balances. `SETTLED` removes a share from the calculation. The ledger offsets debts across bills and chooses a minimum set of transfers for this four-person group.

### Recovery and boundaries

- Send a unique retry key per new bill. For an interrupted request, reuse the key, route, requester, exact prompt or file bytes, participants in the same order, marketplace fields and any JSON-RPC target. You can change `include_audio`. A different bill with a reserved key returns HTTP 409.
- Use one API worker. A process-local room lock serializes changes. Supabase writes span multiple requests. The stored reservation, stable receipt, unique room/key pair and unique transaction/participant pair support retries. Finish pending work before changing mandates.
- The vault uses AES-256-GCM with a fresh nonce and binds each sandbox secret to its owner, card ID and card code. The payer's token is scoped to the room, transaction, merchant and net amount. The MCP client signs checkout arguments for that session.
- This demo uses the room UUID for access and local spending rules inspired by AP2. Production would require user authentication, database access policies, signed mandates, a payment provider and coordination across workers.

### Marketplace contract

For upgrades run [marketplace.sql](../supabase/marketplace.sql) in the Supabase SQL editor. Fresh installs already have the columns in [schema.sql](../supabase/schema.sql). The API stores room settings and remote registrations in `rooms.marketplace`. Each transaction’s `purchase` records its item prices, quantities, seats, coupon and comparisons. Remaining stock comes from the room capacity minus pending and paid purchases. Run one API worker so the same room lock covers inventory edits, checkout and recovery.

Use the same JSON shape for preview and checkout. The API accepts a prompt alone, or a structured basket with `merchant` and `items`. Use `best` for comparable Zomato and Swiggy products. Prices and discounts come from the servers. For a specific seat selection, send the same seat IDs during checkout. The optional `max_net_paise` prevents a more expensive fallback. A preview never holds seats. Checkout repeats availability, pricing and approval checks.

```json
{
  "prompt": "Book Dune for 3 members",
  "merchant": "district",
  "items": [{"sku":"film-0-classic","quantity":3,"seats":["A1","A2","A3"]}],
  "participant_slugs": ["you","bobby","priya"],
  "max_net_paise": 70000,
  "idempotency_key": "movie-1",
  "include_audio": false
}
```

FastAPI serves stateless Streamable HTTP at `/mcp/zomato`, `/mcp/swiggy`, `/mcp/blinkit`, `/mcp/district` and `/mcp/travel` outside the room API prefix. Set `PUBLIC_API_URL` to the externally reachable API origin and include trusted browser origins in `CORS_ORIGINS`. Public clients can discover tools, read resources and request quotes. Checkout requires an internal signed capability.

The [registry](src/backend/services/mcp_client.py) opens in-memory MCP sessions with the same persistent servers. The standalone scripts still support stdio and `--http PORT`. The [shared implementation](../mcp/_shared/server.py) exposes three tools linked by `_meta.ui.resourceUri` to `text/html;profile=mcp-app` resources.

| Tool | Result |
| --- | --- |
| `search_catalog(query, category)` | Products, stock, seats and deal terms. The backend caches these public manifests for five minutes and overlays room reservations at read time. |
| `get_offers(gross_paise, category, items)` | All applicable exclusive coupons plus the best discount and coupon by card. A priced basket must match its SKU prices and seat tier. |
| `sandbox_checkout(...)` | Rechecks the quote and signed checkout arguments, then returns the repeatable receipt. The API records the booking in the group ledger. |

Each merchant ships a cart, basket, tickets or booking resource, plus `offer-card` and `receipt-card`. Local widgets can suggest basket selections. The API validates the selections again. To add inventory or change discounts, edit the [catalog](../mcp/_shared/catalog.py) or [offers](../mcp/_shared/offers.py) and restart the API. Only reuse a SKU across merchants for equivalent products.

Remote connections are read-only. The API lists tools and reads listed HTML resources, with no vault or payment access. Use public HTTPS endpoints without authentication, query strings or fragments. The client pins a checked address per session, rejects redirects and limits response sizes. The UI runs inline scripts in a sandboxed iframe. Apps requiring external assets, OAuth, host tool calls or network access need additional integration.

To test Streamable HTTP locally, run this from `backend/` in a second terminal.

```bash
uv run python ../mcp/swiggy_offers/server.py --http 8101
```

Set `MCP_LOCAL_BRIDGE=http://127.0.0.1:8101/mcp` in the local backend environment, restart the API, then paste that exact URL under **MCP Servers**. Leave the setting empty on a hosted API. The built-in Swiggy adapter remains responsible for payments.

## Verification

These checks use no service credentials. The tests cover fallback, refusal, privacy, rounding, netting, interrupted writes, the Sarvam adapters and the real stdio merchant.

```bash
uv run --locked ruff check . ../mcp
uv run --locked ruff format --check . ../mcp
uv run --locked pytest -q
```

The optional [smoke test](scripts/smoke.py) uses the configured Supabase project and can consume Sarvam credits. It creates a disposable room in an in-process API, submits a synthetic order, checks totals and replay, then attempts to delete that room. Check the reported sources and audio flag separately. A passing smoke test can use local fallbacks.

```bash
uv run --locked python scripts/smoke.py
```

## Troubleshooting

| Symptom | Check |
| --- | --- |
| The app can't load a group | `GET /healthz` checks the process only. Check Supabase credentials, the six [tables](../supabase/schema.sql), service role access and the browser origin. |
| `GET /api/health/stack` returns 503 | Inspect `supabase` and `sarvam` in the response. This probes the REST endpoint and a chat request. It does not test all tables or media APIs. |
| 409 during checkout | Retry the pending bill with its original inputs and key. |
| 413, 415 or 422 | Check file size, MIME type, participants and the total. For text, try `Zomato ₹2,000 for all 4`. |
| 502 on a voice clip or receipt | Check the Sarvam key and service availability. For a new bill, type the amount in **Chat**. For merchant errors, verify the adjacent `mcp/` directory. |
| Old cards fail after restart | Restore the original `VAULT_MASTER_KEY`. If the old key was ephemeral, use a new disposable room. |
