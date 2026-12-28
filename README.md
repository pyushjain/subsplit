<h1 align="center">
  <img src="frontend/public/media/social-preview.jpg" width="100%" alt="SubSplit — Split bills. Save together.">
</h1>

<p align="center">
  <a href="https://subsplit-kappa.vercel.app/"><strong>Try the live demo ↗</strong></a> &nbsp; · &nbsp;
  <a href="docs/sample-bill.pdf">Sample receipt</a> &nbsp; · &nbsp;
  <a href="#run-locally">Run locally</a> &nbsp; · &nbsp;
  <a href="backend/README.md">API guide</a>
</p>

<p align="center">
  <a href="https://www.sarvam.ai/year-end-hackathon">Sarvam AI Year-End Hackathon</a> · Resolution 03 · <strong>Save More Money</strong>
</p>

## Who should pay?

Four friends are about to split a ₹2,000 dinner. Paying with your own card would save ₹100. Bobby's card could save ₹300, but can his agent approve the whole payment?

SubSplit checks the group's shared offers and spending limits **before checkout**, then splits the discounted total and tracks repayments.

| ₹2,000 dinner | Card savings | Group pays | Each friend owes |
| :--- | ---: | ---: | ---: |
| Your card | ₹100 | ₹1,900 | ₹475 |
| **Bobby’s card** | **₹300** | **₹1,700** | **₹425** |

In this example, picking Bobby saves the group **an extra ₹200** over your card. Each friend owes ₹425 for dinner instead of ₹475.

<p align="center">
  <img src="docs/subsplit-preview.gif" width="480" alt="SubSplit launch preview">
  <br>
  <a href="frontend/public/media/subsplit-launch-16x9.mp4">Watch the full video with sound · 50 seconds</a>
</p>

> [!IMPORTANT]
> **Sandbox only.** All profiles, catalogs, inventory, offers and checkouts are simulated. No money moves and no food is ordered. Use fictional details only. The live app can send text, audio and receipts to Sarvam.

| Explore the app | Under the hood | Development |
| :--- | :--- | :--- |
| [Chat workspace](#try-the-chat-workspace) | [Sarvam AI](#where-sarvam-ai-is-used) | [Local setup](#run-locally) |
| [Judge walkthrough](#judge-walkthrough) | [Bill lifecycle](#how-a-bill-moves-through-the-system) | [Verification](#verify-without-credentials) |
| [Alternate outcomes](#try-a-different-outcome) | [API guide](backend/README.md) | [Troubleshooting](backend/README.md#troubleshooting) |

## Try the chat workspace

### Browser demo

Select **Try demo** for a three-step walkthrough. Choose a sample bill, compare card offers and mark a share as paid back. The walkthrough uses examples that run in the browser. It works without an API connection and leaves your room unchanged.

### Live chat with your group

After [local setup](#run-locally), choose **Try in chat** to preview the same request using your group's current cards and limits.

You can also type a bill, pick a starter, record a voice order or attach a receipt. Type `Browse Blinkit` to open a catalog.

Only **Checkout & Split** creates a sandbox bill. For an existing database, apply [marketplace.sql](supabase/marketplace.sql) first.

![Biryani quote comparing Swiggy and Zomato with group shares and the order summary](docs/chat.png)

### Split by what each person spent

Tell chat who ordered what, or enter amounts or percentages. SubSplit applies the winning discount proportionally and shows each person’s final share before checkout. With no split instructions, the group shares the bill equally.

| Try in chat | What to check |
| :--- | :--- |
| `Zomato ₹2,000. I had ₹500, Bobby had ₹700 and Priya had ₹800.` | With ₹300 off, the shares are ₹425, ₹595 and ₹680. |
| `Zomato ₹2,000. I'll pay 50%, Bobby 30% and Priya 20%.` | Percentages apply to the discounted total. |
| `Zomato ₹2,000. Bobby 40%, split the rest equally.` | Each of the other three friends covers 20%. |
| `Bobby ordered two burgers, Priya ordered a pizza, and Arjun and I shared the fries.` | The catalog supplies the prices. Arjun and you share the fries equally. |

To change the last example, reply **before checkout** with `Actually, give Bobby's burger to Priya`. The whole burger line moves to Priya. Name each catalog item once and list everyone sharing that line together. For a bill from outside the catalog, use amounts or percentages.

**Refresh offers** recalculates the chat split against the new quote. To override it, edit the final rupee amounts in **Uneven** and choose **Apply split**. Review the shares before choosing **Checkout & Split**.

### Prompts to try

| Prompt or selection | Expected result |
| --- | --- |
| `Book Dune for 3 members` | District selects A1–A3 at ₹350 each. Priya’s Axis BOGO saves ₹350. The group splits ₹700. Ask for Dune recliners to try the SBI offer instead. |
| `Can you book 3 tickets for Dune part 3?` | District lists Dune without a part number. SubSplit asks whether you want that listing. Reply `Classic` or `recliners` to preview three tickets, or name a different film. |
| `Order ₹2,000 biryani for all 4` | Four portions cost ₹2,000 at both stores. Bobby’s Swiggy HDFC saves ₹420 on Swiggy, beating Zomato by ₹120. |
| `Book a table for 4 on Swiggy Dineout` | A dinner booking is priced per guest. Dineout coupons apply to dining. |
| `Blinkit 2 chips and 1 salsa` | The receipt lists both products. Try adding beer or cigarettes to see the new room’s blocked categories. |
| `Get an airport cab for all 4` | One fare covers all four friends. The SBI airport coupon takes ₹238 off ₹1,190. |

<details>
<summary><strong>Workspace controls and shortcuts</strong></summary>

#### Conversations and quotes

- **Past chats** keeps completed conversations in this browser for the current room. Search by title in the sidebar, or choose **Past chats** on smaller screens. Select a conversation to continue it. Use **Refresh offers** on a saved quote to get current prices before checkout. Deleting a chat leaves its bills and repayments intact.
- **Compare offers** opens the card and merchant breakdown. The split editor and checkout stay together in the quote.
- **Follow-up questions** keep the current request in the chat. Try `Book two movie tickets`, then answer with just the title. For an existing bill, you can give the merchant and amount in separate replies. Use **New chat** to clear the draft.
- **Agent Steps** shows live tool activity, timings and approval decisions. Open the merchant’s inline app to inspect its own offer or receipt.

#### Participants and shares

- The **group panel** lets you change participants, card settings and quantities. On mobile use **Group & order**. A group size without names selects the requester first, then friends in room order.
- **Uneven** accepts rupee shares with up to two decimal places. **By item** assigns each basket line to a friend and distributes the discount proportionally. Choose **Apply split** to check the total before checkout.

#### Merchant servers and inventory

- **Profile → MCP Servers** on the home screen lists the five Streamable HTTP endpoints, health, tools and widgets. Copy an endpoint to connect an MCP client. Custom HTTPS servers are read-only. **Inventory** edits room stock while preserving paid and pending reservations.

</details>

## Judge walkthrough

1. **Start a new room**<br>
   Open **Chat** in a fresh browser profile with the local app running. A new room starts with **Hyderabad Squad**. Stay on **You**.
2. **Compare the cards**<br>
   Enter `Zomato ₹2,000 for all 4`. Check the card comparison and four shares of ₹425. Choose **Checkout & Split**.
3. **Check approvals**<br>
   Under local policy, **Bobby** pays **₹1,700** after a **₹300** discount. The receipt includes each friend’s review status. Live Prism decisions can vary. Choose **Review → Confirm** to accept a flagged share.
4. **Inspect the trace**<br>
   Open **Agent Steps** for timing details. The saved bill’s **How we split this bill → Technical details** also shows four perk checks, the payer’s approval, sandbox checkout and four split checks.
5. **Record a repayment**<br>
   Open **Bills**. Under **Who owes what**, check the three ₹425 balances. Open the bill and choose **Settle → Mark paid back** next to Priya. Two balances remain and **Saved together** stays at ₹300.

## Try a different outcome

Use **New chat** after the first split. On mobile, **My Group & Cards** and **My Bills** are in the menu. Each row below starts from the default group. Prior payments consume daily and monthly limits.

| What to test | What to do | What to look for |
| --- | --- | --- |
| Best card is frozen | In **My Group & Cards → Bobby**, enable **Freeze card**. Split ₹2,000 four ways. | Bobby is skipped. Priya's ₹1,800 charge exceeds her ₹1,500 limit. **You** pay ₹1,900. Look for two `FALLBACK` events. |
| Change one limit | Keep Bobby frozen. Edit Priya's **Auto-pay limit per bill** to ₹1,800, save, then split ₹2,000 again. | Priya can now pay ₹1,800. Everyone's share drops from ₹475 to ₹450. |
| No eligible payer | With default settings, enter `Zomato ₹3,400 for everyone`. | The comparison lists the blocked cards. Even Bobby would need to pay ₹3,100. No new bill or debt appears. |
| Review a share | Set Arjun's limit to ₹400. Split ₹2,000 among all four. | Bobby can still pay. Arjun's ₹425 share needs review because it exceeds his limit. |
| Rounding | In **Chat**, submit `Zomato ₹1,200.01 for You, Bobby, Priya`. | After ₹180 off, the shares are ₹340.01, ₹340 and ₹340. They add up to ₹1,020.01. |

> [!WARNING]
> **Start fresh safely.** Use a separate browser profile to preserve a previous run. **Profile → Reset Demo** permanently deletes that group's bills, balances, card settings and chats saved in this browser, then creates a new group. Only reset your own disposable demo.

### What to do and what to avoid

- **Use one clear total for an existing bill.** For example, enter `Zomato ₹1,200 for You, Bobby, Priya`. To compare delivery platforms, enter `Food ₹1,200 for all 4`.
- **Choose who shares the cost.** All four agents can still offer to pay, even if someone is outside the split. Turn off **Share card offers** to keep a card out of the comparison. A frozen shared card still appears for evaluation and can be declined.
- **Keep data fictional.** Don't enter card numbers, payment credentials, addresses or real bills. Keep the room ID private. Anyone with it can operate that room, including switching profiles and deleting the group.
- **Retry the same bill after an interruption.** Use **Retry same checkout** when offered. Keep the tab open for voice and uploads. Don't change the group or start another order while checkout is pending.

## Where Sarvam AI is used

The [Sarvam integration](backend/src/backend/services/sarvam.py) handles language, document extraction and payment review. The [merchant servers](mcp/_shared/offers.py) calculate discounts and the [ledger](backend/src/backend/services/ledger.py) divides integer paise. A model cannot override a spending limit.

| Sarvam product | How to exercise it | Evidence in the app |
| --- | --- | --- |
| **Sarvam 105B** · `sarvam-105b` | Submit a bill in **Chat**. Sarvam streams a short explanation when available. The API validates a structured order and checks the price against explicit digits. | `INTENT` shows the source, merchant, category, total and people. |
| **Sarvam Prism** · `sarvam-prism` | Try the normal and frozen-card flows. The payer checks the whole discounted bill. Each participant then checks their share. | `DELEGATE_CHECKOUT` and `VERIFY_SPLIT` show the verdict, reason and confidence when available. |
| **Dictate** | Tap the microphone. Say “Zomato, two thousand rupees for everyone.” Stop recording to preview the order. | Agent Steps shows transcription. If the total is unclear, type it into Chat. |
| **Document AI** · `sarvam-vision-v1` | Download the [synthetic PDF](docs/sample-bill.pdf), then attach it with the paperclip. | Agent Steps shows Document AI processing. Check for ₹2,000 gross, already including the ₹50 charge. |
| **Mayura** · `mayura:v1` | Switch to **Bobby** for Hindi or **Priya** for Telugu before submitting a bill. | The spoken summary uses the requester's language, even when another friend pays. |
| **Bulbul** · `bulbul:v4-flash` | Play the audio on the new receipt. **You** and **Arjun** use English and skip translation. | A WAV player appears when generation succeeds. Listen before refreshing or running another bill. |

### Reading the trace

| Source | Meaning |
| :--- | :--- |
| `sarvam-105b` or `prism` | A model returned the result. |
| `regex` | The explicit text parser ran. |
| `local` | The local rules passed without Prism. |
| `ap2` | A hard rule blocked approval. |

Text and amount can still work during a service outage. Voice and receipt extraction require Sarvam. Audio is optional.

## How a bill moves through the system

1. **Submit the bill**<br>
   The [Next.js client](frontend/README.md) sends the bill to [FastAPI](backend/src/backend/api/routes/stream.py). Each submission carries a retry key.
2. **Collect offers**<br>
   The [orchestrator](backend/src/backend/services/orchestrator.py) requests offers from matching enabled merchants in parallel and asks [four in-process agents](backend/src/backend/services/a2a.py) for shared perks. Agents expose offer metadata and remaining capacity. Card secrets stay in the [vault](backend/src/backend/services/vault.py).
3. **Approve a payer**<br>
   Candidates are tried from lowest to highest net price. Only an `AUTO_APPROVED` payer can reserve a payment. If everyone declines, the trace explains why and the ledger stays unchanged.
4. **Record the split**<br>
   The merchant issues a repeatable sandbox receipt. The API records the shares and decisions in [Supabase](supabase/schema.sql). Across bills, offsetting debts reduce the number of repayments.

See the [backend guide](backend/README.md) for the offer table, retry rules, JSON-RPC examples and merchant interface.

## Run locally

**Prerequisites** &nbsp; `Python 3.12+` · `uv` · `Node.js 22+` · `npm`

Keep `backend/` and `mcp/` side by side. The API mounts all five merchant servers in the same process.

```bash
git clone https://github.com/pyushjain/subsplit.git
cd subsplit
```

### 1. Prepare the API

Use a private Supabase test project. Run [schema.sql](supabase/schema.sql) **once** in the SQL editor of an empty project. If the six tables already exist, run only [marketplace.sql](supabase/marketplace.sql).

> [!IMPORTANT]
> The script creates tables without access policies. Restrict table access to the backend service role before use.

```bash
cd backend
uv sync --locked
cp -n .env.example .env
openssl rand -hex 32
```

#### Environment variables

Edit `backend/.env` using the [example](backend/.env.example). Keep secrets out of Git and the frontend.

| Setting | Value |
| --- | --- |
| `SUPABASE_URL` and `SUPABASE_SERVICE_KEY` | Project URL and backend service role key. Required for rooms, even with local decision rules. |
| `VAULT_MASTER_KEY` | Paste the generated value and keep it stable. An ephemeral key leaves old cards unreadable after restart. |
| `SARVAM_API_KEY` | Use a [Sarvam key](https://indus.sarvam.ai/) for the full demo. Leave blank to reproduce the local amount and text examples. |
| `PUBLIC_API_URL` | API origin without `/api`. Defaults to `http://localhost:8000`. Set the public HTTPS origin on deployment for MCP links and host validation. |
| `CORS_ORIGINS` and `API_PREFIX` | Defaults are `["http://localhost:3000"]` and `/api`. Keep the prefix for the web client. |

#### Start the API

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

Open [localhost:3000](http://localhost:3000) and follow the [walkthrough](#judge-walkthrough).

### Check the connection

If the group won't load, check [API liveness](http://localhost:8000/healthz), the database settings and the allowed browser origin.

The [stack check](http://localhost:8000/api/health/stack) calls both services and returns 503 without a working Sarvam key. See [troubleshooting](backend/README.md#troubleshooting).

## Verify without credentials

Run these from the repo root. The backend suite uses test doubles for Supabase and Sarvam and exercises hosted MCP, in-process sessions, the standalone CLI and SSE. Frontend checks require `npm ci` first.

```bash
(cd backend && uv run --locked pytest -q && uv run --locked ruff check . ../mcp)
(cd frontend && npm run lint && npm run build)
```

---

**Optional live check**

For a configured test project, the [live smoke test](backend/scripts/smoke.py) checks a paid split and an identical retry, then deletes its own room. See the [verification instructions](backend/README.md#verification) before running it.

<p align="center"><a href="#who-should-pay">↑ Back to the overview</a></p>
