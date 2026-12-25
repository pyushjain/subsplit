# SubSplit API

[Judge walkthrough](../README.md#judge-walkthrough) · [Local setup](../README.md#run-locally) · [Interactive API reference](http://localhost:8000/docs)

FastAPI coordinates four money agents, a local merchant and a Supabase ledger. Run commands on this page from `backend/`. After configuring [.env.example](.env.example) as `.env`, start the development server with `uv run backend`. It listens on `127.0.0.1:8000`.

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
| `POST /orders/run` | Submit JSON with `prompt` and optional order settings. |
| `POST /orders/voice` | Multipart `file` with WebM, WAV, Ogg, MP4, MP3 or FLAC audio. |
| `POST /orders/receipt` | Multipart `file` with JPEG, PNG, WebP or PDF data. Both upload routes accept up to 10 MiB. |
| `PATCH /agents/{agent_id}/mandate` | Update `max_auto_paise`, `daily_cap_paise`, `blocked_categories`, `frozen` (agent), `is_frozen` (card) or `is_shared_with_group`. Use the agent UUID. |
| `POST /splits/{split_id}/confirm` | Acknowledge the share. Add `?settle=true` to record repayment. |
| `GET /agents/{slug}/.well-known/agent.json` | Discover a profile's JSON-RPC endpoint and skills. |
| `POST /a2a` | Send a JSON-RPC request with `id`, `method` and `params`. |
| `DELETE` room root | Permanently remove the room. |

The order options are `requested_by_slug` (default `you`), `participant_slugs`, `idempotency_key` and `include_audio` (default true). Explicit participants override the parsed list. Use an array in JSON or repeat `participant_slugs` in a multipart form.

## How approval works

The [seed data](src/backend/services/orchestrator.py) and [merchant rules](../mcp/zomato_offers/server.py) define these fictional offers. The offer ceiling limits the discount. The auto-pay limit applies to the whole discounted charge when paying and to the individual amount when reviewing a share.

| Profile | Card code | Discount | Auto-pay limit | Spoken summary |
| --- | --- | --- | --- | --- |
| You | `SBI_SIMPLYCLICK` | 5% up to ₹100 | ₹2,000 | English |
| Bobby | `HDFC_SWIGGY` | 15% up to ₹300 | ₹2,500 | Hindi |
| Priya | `AXIS_ACE` | 10% up to ₹200 | ₹1,500 | Telugu |
| Arjun | `KIWI_UPI` | 5% up to ₹100 | ₹500 | English |

1. The [Sarvam adapter](src/backend/services/sarvam.py) validates intent, including one explicit numeric price. Receipt extraction uses the final payable amount. A service charge is never added a second time.
2. The merchant rounds discounts down to whole paise. The orchestrator ranks shared offers by discount. The receiver checks availability, card capacity, blocked categories, automatic approval limits and daily spend. Alcohol is blocked by default. Each profile starts with a ₹5,000 daily limit and a ₹5,000 monthly card cap, measured in India time.
3. A hard violation overrides any [Prism](https://docs.sarvam.ai/api/token-factory/decisions-api) decision. If Prism is unavailable and local rules pass, the sandbox approves with `source=local` and null confidence. A payer verdict of `FLAGGED` or `DISPUTED` tries the next candidate. If all fail, the API returns `REFUSED` with trace events and no transaction.
4. An approval creates a `PENDING` reservation and saves its plan. Only the selected payer opens the [vault](src/backend/services/vault.py). The merchant returns a repeatable receipt. The [ledger](src/backend/services/ledger.py) allocates leftover paise in You, Bobby, Priya, Arjun order among participants.
5. Agents review shares concurrently. Approved shares start as `CONFIRMED`. Other shares stay `PENDING` for manual review. Once checkout is `PAID`, both kinds count toward balances. `SETTLED` removes a share from the calculation. The ledger offsets debts across bills and chooses a minimum set of transfers for this four-person group.

### Recovery and boundaries

- Send a unique retry key per new bill. For an interrupted request, reuse the key, route, requester, exact prompt or file bytes, participants in the same order and any JSON-RPC target. You can change `include_audio`. A different bill with a reserved key returns HTTP 409.
- Use one API worker. A process-local room lock serializes changes. Supabase writes span multiple requests. The stored reservation, stable receipt, unique room/key pair and unique transaction/participant pair support retries. Finish pending work before changing mandates.
- The vault uses AES-256-GCM with a fresh nonce and binds each sandbox secret to its owner, card ID and card code. The payer's token is scoped to the room, transaction, merchant and net amount. The MCP client signs checkout arguments for that session.
- This demo uses the room UUID for access and local spending rules inspired by AP2. Production would require user authentication, database access policies, signed mandates, a payment provider and coordination across workers.

### Add a merchant

Place a trusted `mcp/<merchant>_offers/server.py` beside the [Zomato example](../mcp/zomato_offers/server.py). The [registry](src/backend/services/mcp_client.py) discovers it and launches it via the backend Python interpreter over stdio. Keep the repository layout intact.

Implement the two structured MCP tools. Have `get_offers` return `{"offers":{"CARD_CODE":10000}}` with discounts in paise. In `sandbox_checkout`, verify the quote and session proof, then return a repeatable `receipt_ref` and matching `net_paise`. Extend the fallback parser's merchant list and the web input controls for a new merchant.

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
| 502 on a voice clip or receipt | Check the Sarvam key and service availability. For a new bill, try **Amount**. For merchant errors, verify the adjacent `mcp/` directory. |
| Old cards fail after restart | Restore the original `VAULT_MASTER_KEY`. If the old key was ephemeral, use a new disposable room. |
