# SubSplit

**Sarvam AI Year-End Hackathon · Track 03 · Save More Money**

Four friends share a Zomato order. Their money agents compare card offers, choose
an authorized payer, verify individual shares and simplify what everyone owes.
Checkout is a local sandbox. It generates a receipt without moving money or
placing an order with Zomato.

## Run locally

Use Python 3.12+, uv, Node.js 22+ and npm. Keep the repository layout intact.
The backend finds the merchant programs in the adjacent [mcp directory](mcp/).

1. Use the existing Supabase tables. For an empty project, run
   [supabase/schema.sql](supabase/schema.sql) once in the SQL editor.
   This script creates six tables and is **not safe to rerun** over an existing
   schema. Restrict table access to the backend service role in your project.
2. Supply the backend settings below through the process environment or a
   private `backend/.env`. Generate a persistent master key with
   `openssl rand -hex 32`. Keep both keys and the master key out of Git.
3. Start the API and web app in separate terminals from the repo root.

| Setting | Purpose |
| --- | --- |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_SERVICE_KEY` | Backend-only service role credential |
| `VAULT_MASTER_KEY` | Persistent high-entropy key for the vaults |
| `SARVAM_API_KEY` | Enables all live Sarvam features |
| `CORS_ORIGINS` | JSON array, default `["http://localhost:3000"]` |
| `API_PREFIX` | Keep the default `/api` for this app |
| `NEXT_PUBLIC_API_URL` | Frontend origin of the API, default `http://localhost:8000`, without `/api` |

Start the API with one worker.

```bash
cd backend
uv sync --locked
uv run backend
```

Start the web app. Set the public API origin before building or starting Next.js.
The app serves its illustrations and Geist font locally.

```bash
cd frontend
npm ci
npm run dev
```

Open [SubSplit](http://localhost:3000). It creates a group and stores the room
UUID in local storage. The profile menu selects the requester and spoken language.
Choose **Split a bill**, enter the total and tap the friends who are sharing.
**My bills** shows receipts, savings and balances. Open a bill to review a share
or mark it paid back. **My group** holds card settings and spending limits.
**Reset group** deletes the room, including its orders, vaults and history.
The [OpenAPI UI](http://localhost:8000/docs) describes the REST endpoints.
`GET /healthz` checks liveness. `GET /api/health/stack` calls Supabase and Sarvam.

## Try the waterfall

| Friend | Card code | Offer | Auto limit | Speech |
| --- | --- | --- | --- | --- |
| You | SBI_SIMPLYCLICK | 5% up to ₹100 | ₹2,000 | en-IN |
| Bobby | HDFC_SWIGGY | 15% up to ₹300 | ₹2,500 | hi-IN |
| Priya | AXIS_ACE | 10% up to ₹200 | ₹1,500 | te-IN |
| Arjun | KIWI_UPI | 5% up to ₹100 | ₹500 | en-IN |

Start each independent example in a new room. Live Prism decisions can vary.

- **Zomato ₹2,000 for all 4** gives Bobby a ₹300 discount. The group pays
  ₹1,700, with four shares of ₹425. Each other friend owes Bobby ₹425.
- **Fallback** works with Bobby's card frozen. Priya's ₹1,800 net exceeds her
  default limit, so You are next at ₹1,900. To see Priya win, set her auto-pay
  limit to ₹1,800 in **My group** before splitting the bill. On the receipt,
  expand **How we split this bill** and then **Technical details** to see the
  FALLBACK steps.
- **Zomato ₹3,400 for all 4** exceeds every default mandate. The refusal
  includes the reasons. No checkout or split is recorded.
- **Zomato ₹1,200 for You, Bobby, Priya** divides evenly into three ₹340 shares.
  Try **₹1,200.01** for shares of ₹340.01, ₹340 and ₹340.
- **Voice** records a short microphone clip on localhost or HTTPS.
  **Upload** accepts JPEG, PNG, WebP and PDF. Choose **Split bill** to submit
  the recording or receipt. Use only synthetic data suitable for sending to Sarvam.

## Architecture

1. The [Next.js app](frontend/src/app/page.tsx) sends text or multipart
   input to [FastAPI](backend/src/backend/api/routes/rooms.py). The backend
   checks room membership and idempotency before processing an order.
2. [Sarvam adapters](backend/src/backend/services/sarvam.py) turn input into a
   validated intent. Prices come from explicit digits. Discounts use integer
   division. No model calculates discounts, shares or balances.
3. The [MCP registry](backend/src/backend/services/mcp_client.py) starts the
   [Zomato server](mcp/zomato_offers/server.py) with the backend interpreter
   over MCP stdio. MCP 2.4.1 calls FastMCP `MCPServer`. Each tool has a timeout.
4. The [agent mesh](backend/src/backend/services/a2a.py) exchanges JSON-RPC 2.0
   messages in process and exposes the custom methods over HTTP. The requester
   queries all four agents. A shared perk contains only bank code, card code,
   label and remaining monthly cap. A private card returns no perks.
5. The [orchestrator](backend/src/backend/services/orchestrator.py) ranks by
   savings. A receiving agent checks the card, monthly capacity, frozen state,
   blocked categories, auto limit, daily spend and Prism verdict. Only
   AUTO_APPROVED can proceed. A rejection tries the next candidate.
6. A successful delegation reserves a PENDING transaction and saves its plan.
   Only the payer opens their [vault](backend/src/backend/services/vault.py).
   AES-256-GCM uses SHA-256 of the master key, a fresh 96-bit nonce and
   authenticated owner, card ID and card code. The random sandbox secret
   produces a token scoped to room, transaction, merchant and amount. The MCP
   client signs the checkout arguments for the local server session.
7. The deterministic merchant receipt is stored before split processing.
   [Ledger math](backend/src/backend/services/ledger.py) distributes leftover
   paise in You, Bobby, Priya, Arjun order among participants. Split reviews
   run concurrently. The backend stores one split per friend and transaction,
   updates the card's reserved usage and marks the transaction PAID.
8. Netting offsets unpaid shares across paid orders and minimizes transfers
   among the four friends. Pending reviews count as outstanding. Confirming a
   share acknowledges it. Settling it removes it from the balance.

### Sarvam features

| Stage | Integration | Failure behavior |
| --- | --- | --- |
| Intent | `sarvam-105b` with a strict JSON schema | Regex parser for explicit orders |
| Review | [Prism](https://docs.sarvam.ai/api/token-factory/decisions-api) with three fixed choices | Local mandate checks, null confidence |
| Speech input | Dictate with custom vocabulary and clean transliteration | Retry or type the order |
| Bill input | [Vision](https://docs.sarvam.ai/api/api-guides-tutorials/models/sarvam-vision) via Doc AI extract and bounded polling | Reject incomplete or unclear bills |
| Confirmation | `mayura:v1` to native Hindi or Telugu, then [Bulbul v4 Flash](https://docs.sarvam.ai/api/api-guides-tutorials/models/bulbul) to base64 WAV | Text summary remains available |

English goes directly to Bulbul. Both payer and split checks use
`sarvam-prism`. A hard mandate violation always wins. Trace latency is elapsed
wall time rounded to milliseconds, so a local call may show zero. No fixed
Prism latency is assumed. A missing master key produces a warning and an
ephemeral development key. Those cards cannot be reopened after a restart.

### API examples

Use the returned room UUID for subsequent requests. Preserve the same key,
requester, participant list and input bytes when retrying a submission.

```bash
api=http://localhost:8000/api
room=$(curl -fsS -X POST "$api/rooms" | jq -r '.room.id')
base="$api/rooms/$room"
curl -fsS "$base/orders/run" -H 'Content-Type: application/json' \
  -d '{"prompt":"Zomato ₹2,000 for all 4","idempotency_key":"demo1","include_audio":false}'
curl -fsS "$base" | jq '.balances'
curl -fsS "$base/agents/bobby/.well-known/agent.json"
curl -fsS "$base/a2a" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"query_perks","params":{"slug":"bobby"}}'
```

All paths below are relative to `/api/rooms/{room_id}`.

| Method and path | Input |
| --- | --- |
| POST `/orders/run` | JSON prompt, optional requested_by_slug, participant_slugs, idempotency_key, include_audio |
| POST `/orders/voice`, `/orders/receipt` | Multipart file up to 10 MiB, optional order fields, repeated participant_slugs |
| PATCH `/agents/{agent_id}/mandate` | Any of max_auto_paise, daily_cap_paise, frozen, blocked_categories, is_frozen, is_shared_with_group |
| POST `/splits/{split_id}/confirm` | Append `?settle=true` to mark paid back |
| POST `/a2a` | JSON-RPC with id, method and params |
| DELETE room root | Cascading reset |

For JSON-RPC, `verify_split` accepts slug, share_paise and optional category.
External `delegate_checkout` takes the target slug and the text order fields.
It re-quotes and checks the target through the same authorized checkout path.
The ordinary order endpoint runs the full waterfall.

### Add a merchant

Add a trusted `mcp/<merchant>_offers/server.py` implementing
`CommerceMCPAdapter` with structured MCP results. Return
`{"offers":{"CARD_CODE":discount_paise}}` from `get_offers`. Verify the quoted
discount and session proof in `sandbox_checkout` and return a repeatable
receipt_ref and net_paise. See the Zomato implementation for token framing.
The registry discovers the directory automatically. Extend the offline
parser's merchant names for additional no-key demos.

## Verification

Backend tests mock Supabase and Sarvam, and run the real stdio merchant in
integration tests. The live smoke script uses configured credentials, sends a
synthetic order, checks replay and deletes its own room.

```bash
cd backend
uv run ruff check . ../mcp
uv run pytest -v
uv run python scripts/smoke.py
```

Run frontend verification from the repository root.

```bash
cd frontend
npm run lint
npm run build
```

## Sandbox boundaries

Use a single API worker and a private test database. This demo treats room IDs
as capabilities and lets the operator switch personas. It implements the
hackathon's JSON-RPC skills and AP2 spending rules locally. Production use
would require authenticated users, database access policies, signed payment
mandates, a real merchant integration and distributed transaction coordination.

Supabase writes use several REST requests. The unique room/key constraint,
room lock, saved checkout plan, repeatable receipt and split uniqueness
support same-key recovery after interrupted writes. Complete an interrupted
order before changing mandates or starting another. A different order with
an already reserved key returns HTTP 409. Daily spend and monthly card limits
use India time.
