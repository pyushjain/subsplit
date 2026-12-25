# SubSplit

**[Try the live demo](https://subsplit-kappa.vercel.app/) · [Sample receipt](docs/sample-bill.pdf) · [Run locally](#run-locally) · [API guide](backend/README.md)**

[Sarvam AI Year-End Hackathon](https://www.sarvam.ai/year-end-hackathon) · Resolution 03 · **Save More Money**

Four friends are about to split a ₹2,000 dinner. Paying with your own card would save ₹100. Bobby's card could save ₹300, but can his agent approve the whole payment? SubSplit checks the group's shared offers and spending limits **before checkout**, then splits the discounted total and tracks repayments.

In this example, picking Bobby saves the group **an extra ₹200** over your card. Each friend owes ₹425 for dinner instead of ₹475.

> **Sandbox only.** The four profiles, card offers and Zomato checkout are simulated. No money moves and no food is ordered. Use fictional details only. The live app can send text, audio and receipts to Sarvam.

## Judge walkthrough

1. [Open SubSplit](https://subsplit-kappa.vercel.app/) in a fresh browser profile. It creates **Hyderabad Squad** automatically. Stay on **You**. No sign-in or API key is needed for the hosted demo.
2. Choose **Split a bill → Amount**. Leave **₹2,000** and all four people selected, then press **Split ₹2,000**.
3. Check **Bill details**. With the default limits and an approval, **Bobby** pays **₹1,700** after a **₹300** discount. All four shares are **₹425**. Bobby covers his own share, so only three friends owe him money.
4. Open **How we split this bill → Technical details**. Follow the four `QUERY_PERKS` events, the payer's `DELEGATE_CHECKOUT`, one `SANDBOX_CHECKOUT` and a `VERIFY_SPLIT` for each participant. The trace shows sources, decisions and timings.
5. Close the receipt and open **View bills**. Under **Who owes what**, check the three ₹425 balances. Reopen the bill and choose **Settle → Mark paid back** next to Priya. Two balances remain and **Saved together** stays at ₹300.

<p align="center">
  <img src="docs/amount.jpg" width="31%" alt="Amount tab with the ₹2,000 preset and all four friends selected">
  <img src="docs/receipt.jpg" width="31%" alt="Bobby paid ₹1,700 after saving ₹300, with four ₹425 shares">
  <img src="docs/balance.jpg" width="31%" alt="The You profile owes Bobby ₹425 and the group has saved ₹300">
</p>

The screenshots show the local policy path. Live Prism decisions can vary. If a share says **Review**, choose **Review → Confirm** to accept the amount. It stays outstanding until you mark it paid back.

## Try a different outcome

Use **New bill** after the first split. On mobile, **My group** and **My bills** are in the menu. Each row below starts from the default group. Prior payments consume daily and monthly limits.

| What to test | What to do | What to look for |
| --- | --- | --- |
| Best card is frozen | In **My group → Bobby**, enable **Freeze card**. Split ₹2,000 four ways. | Bobby is skipped. Priya's ₹1,800 charge exceeds her ₹1,500 limit. **You** pay ₹1,900. Look for two `FALLBACK` events. |
| Change one limit | Keep Bobby frozen. Edit Priya's **Auto-pay limit per bill** to ₹1,800, save, then split ₹2,000 again. | Priya can now pay ₹1,800. Everyone's share drops from ₹475 to ₹450. |
| No eligible payer | With default settings, choose the **₹3,400** preset for everyone. | **Bill unpaid** lists the reasons. Even Bobby would need to pay ₹3,100. No new bill or debt appears. |
| Review a share | Set Arjun's limit to ₹400. Split ₹2,000 among all four. | Bobby can still pay. Arjun's ₹425 share needs review because it exceeds his limit. |
| Rounding | In **Text**, submit `Zomato ₹1,200.01 for You, Bobby, Priya`. | After ₹180 off, the shares are ₹340.01, ₹340 and ₹340. They add up to ₹1,020.01. |

**Start fresh safely.** Use a separate browser profile to preserve a previous run. **My group → Reset group** permanently deletes that group's bills, balances and card settings, then creates a new group. Only reset your own disposable demo.

### What to do and what to avoid

- **Use Zomato and one clear total.** For text, include digits and a currency marker, such as `Zomato ₹1,200 for You, Bobby, Priya`. Multiple prices can be ambiguous. Zomato is the only merchant adapter.
- **Choose who shares the cost.** All four agents can still offer to pay, even if someone is outside the split. Turn off **Share card offers** to keep a card out of the comparison. A frozen shared card still appears for evaluation and can be declined.
- **Keep data fictional.** Don't enter card numbers, payment credentials, addresses or real bills. Keep the room ID private. Anyone with it can operate that room, including switching profiles and deleting the group.
- **Retry the same bill after an interruption.** Use **Resume split** or **Retry split** when offered. Keep the tab open for voice and uploads. Don't change the group or start another order while checkout is pending.

## Where Sarvam AI is used

The [Sarvam integration](backend/src/backend/services/sarvam.py) handles language, document extraction and payment review. The [merchant](mcp/zomato_offers/server.py) calculates discounts and the [ledger](backend/src/backend/services/ledger.py) divides integer paise. A model cannot override a spending limit.

| Sarvam product | How to exercise it | Evidence in the app |
| --- | --- | --- |
| **Sarvam 105B** · `sarvam-105b` | Submit the **Text** example. The API validates a structured order and checks the price against explicit digits. | `INTENT` shows the source, merchant, category, total and people. |
| **Sarvam Prism** · `sarvam-prism` | Try the normal and frozen-card flows. The payer checks the whole discounted bill. Each participant then checks their share. | `DELEGATE_CHECKOUT` and `VERIFY_SPLIT` show the verdict, reason and confidence when available. |
| **Dictate** | Choose **Voice → Record**. Say “Zomato, two thousand rupees for everyone.” Stop recording and choose **Split bill**. | `DICTATE` precedes `INTENT`. If the transcript lacks a clear numeric total, use **Amount**. |
| **Document AI** · `sarvam-vision-v1` | Download the [synthetic PDF](docs/sample-bill.pdf), select **Upload**, choose the file and press **Split bill**. | `VISION` shows the item count and service charge. Check for ₹2,000 gross, already including the ₹50 charge. |
| **Mayura** · `mayura:v1` | Switch to **Bobby** for Hindi or **Priya** for Telugu before submitting a bill. | The spoken summary uses the requester's language, even when another friend pays. |
| **Bulbul** · `bulbul:v4-flash` | Play the audio on the new receipt. **You** and **Arjun** use English and skip translation. | A WAV player appears when generation succeeds. Listen before refreshing or running another bill. |

**Reading the trace.** A source of `sarvam-105b` or `prism` identifies a model result. `regex` means the explicit text parser ran, `local` means the local rules passed without Prism, and `ap2` means a hard rule blocked approval. Text and amount can still work during a service outage. Voice and receipt extraction require Sarvam. Audio is optional.

## How a bill moves through the system

1. The [Next.js client](frontend/README.md) sends the bill to [FastAPI](backend/src/backend/api/routes/rooms.py). Each submission carries a retry key.
2. The [orchestrator](backend/src/backend/services/orchestrator.py) requests offers from a local MCP server and asks [four in-process agents](backend/src/backend/services/a2a.py) for shared perks. Agents expose offer metadata and remaining capacity. Card secrets stay in the [vault](backend/src/backend/services/vault.py).
3. Candidates are tried in order of savings. Only an `AUTO_APPROVED` payer can reserve a payment. If everyone declines, the trace explains why and the ledger stays unchanged.
4. The merchant issues a repeatable sandbox receipt. The API records the shares and decisions in [Supabase](supabase/schema.sql). Across bills, offsetting debts reduce the number of repayments.

See the [backend guide](backend/README.md) for the offer table, retry rules, JSON-RPC examples and merchant interface.

## Run locally

Use Python 3.12+, uv, Node.js 22+ and npm. Keep `backend/` and `mcp/` side by side. The API launches the merchant itself.

```bash
git clone https://github.com/pyushjain/subsplit.git
cd subsplit
```

### 1. Prepare the API

Use a private Supabase test project. Run [schema.sql](supabase/schema.sql) **once** in the SQL editor of an empty project. Skip this step if the six tables already exist. The script creates tables without access policies. Restrict table access to the backend service role before use.

```bash
cd backend
uv sync --locked
cp -n .env.example .env
openssl rand -hex 32
```

Edit `backend/.env` using the [example](backend/.env.example). Keep secrets out of Git and the frontend.

| Setting | Value |
| --- | --- |
| `SUPABASE_URL` and `SUPABASE_SERVICE_KEY` | Project URL and backend service role key. Required for rooms, even with local decision rules. |
| `VAULT_MASTER_KEY` | Paste the generated value and keep it stable. An ephemeral key leaves old cards unreadable after restart. |
| `SARVAM_API_KEY` | Use a [Sarvam key](https://indus.sarvam.ai/) for the full demo. Leave blank to reproduce the local amount and text examples. |
| `CORS_ORIGINS` and `API_PREFIX` | Defaults are `["http://localhost:3000"]` and `/api`. Keep the prefix for the web client. |

In the same terminal, start one API worker.

```bash
uv run backend
```

### 2. Start the web app

Open another terminal at the repo root. The [frontend settings](frontend/.env.example) are optional for localhost.

```bash
cd frontend
npm ci
npm run dev
```

Open [localhost:3000](http://localhost:3000) and follow the [walkthrough](#judge-walkthrough). If the group won't load, check [API liveness](http://localhost:8000/healthz), the database settings and the allowed browser origin. The [stack check](http://localhost:8000/api/health/stack) calls both services and returns 503 without a working Sarvam key. See [troubleshooting](backend/README.md#troubleshooting).

## Verify without credentials

Run these from the repo root. The backend suite uses test doubles for Supabase and Sarvam and exercises the real MCP subprocess in integration tests. Frontend checks require `npm ci` first.

```bash
(cd backend && uv run --locked pytest -q && uv run --locked ruff check . ../mcp)
(cd frontend && npm run lint && npm run build)
```

For a configured test project, the [live smoke test](backend/scripts/smoke.py) checks a paid split and an identical retry, then deletes its own room. See the [verification instructions](backend/README.md#verification) before running it.
