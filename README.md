# SubSplit

**Find the best card in your group before anyone pays.**

[**Watch the demo on YouTube ↗**](https://www.youtube.com/watch?v=agbaGITDz5E) · [Try SubSplit](https://subsplit-kappa.vercel.app/) · [Judge walkthrough](#judge-walkthrough)

[Sarvam AI Year-End Hackathon](https://www.sarvam.ai/year-end-hackathon) · Resolution 03 · **Save More Money**

[![Watch the SubSplit hackathon demo on YouTube](frontend/public/media/social-preview.jpg)](https://www.youtube.com/watch?v=agbaGITDz5E)

## The ₹200 question

Four friends order ₹2,000 worth of dinner. Your card saves ₹100. Bobby’s saves ₹300. By the time everyone opens a bill-splitting app, someone has already paid and the chance to save another ₹200 is gone.

SubSplit brings that decision into the group chat. It compares offers, checks who can cover the full charge, and shows everyone their share before checkout.

| Who pays? | Discount | Card charge | Per person |
| --- | ---: | ---: | ---: |
| You | ₹100 | ₹1,900 | ₹475 |
| **Bobby** | **₹300** | **₹1,700** | **₹425** |

Each friend saves **₹50 more** by choosing Bobby. He covers his own share, so only three people owe him money.

> **Sandbox demo** · Payments, merchants, cards and inventory are simulated. No money moves or orders are placed. Use fictional details and the [sample receipt](docs/sample-bill.pdf). The live app can send text, recordings and documents to Sarvam.

## Judge walkthrough

**How to run SubSplit** — Open [the hosted app](https://subsplit-kappa.vercel.app/) in a browser. No installation, login or test account is required. Select **Try demo** for a quick preview. The guided example runs in your browser without changing your group.

For an interactive run, open **Chat** in a fresh browser profile. Use the default **Hyderabad Squad** and select **You**. The numbers below use local approval rules. Live Sarvam Prism decisions can vary.

1. Send `Zomato ₹2,000 for all 4`. Open **Compare offers** and look for Bobby’s ₹300 discount and four ₹425 shares.
2. Select **Checkout & Split**. Open **Agent Steps** to see why Bobby could cover the full ₹1,700 and how each friend’s share was checked.
3. Open **Bills → Who owes what**. On the bill, choose **Settle → Mark paid back** for Priya. Three balances become two. **Saved together** stays at ₹300.

**What if Bobby freezes his card?** In **My Group & Cards → Bobby**, turn on **Freeze card**. Start a new chat and repeat the prompt. Priya’s ₹1,800 charge exceeds her ₹1,500 limit, so your card wins at ₹1,900. Look for both skipped cards in **Agent Steps**.

![SubSplit chat comparing Swiggy and Zomato offers alongside the group split](docs/chat.png)

### Try a different bill

| Send in Chat | What to look for |
| --- | --- |
| `Zomato ₹2,000. I had ₹500, Bobby had ₹700 and Priya had ₹800.` | With ₹300 off, the discount follows each person’s spend. The shares are ₹425, ₹595 and ₹680. |
| `Book Dune for 3 members` | District offers three ₹350 seats. Priya’s buy-one-get-one offer brings the total to ₹700. |
| `Zomato ₹3,400 for everyone` | With default limits, nobody can cover the charge. No bill or debt is created. |

For a movie that isn’t available in the requested format, try `Book 3 IMAX tickets for Dune in Chennai`. Choose an alternative show to preview three seats, or browse District for a different film.

Use the default cards for these examples. Earlier checkouts count toward spending limits.

## Where Sarvam AI fits

| Interaction | Sarvam integration | How to see it |
| --- | --- | --- |
| Describe a bill | **Sarvam 105B** extracts the merchant, amount and participants. | Check the `INTENT` event in **Agent Steps**. |
| Speak an order | **Dictate** transcribes the recording. | Tap the microphone and say “Zomato, two thousand rupees for everyone.” |
| Upload a receipt | **Document AI** reads the total. | Attach the [sample PDF](docs/sample-bill.pdf). The ₹2,000 total already includes the ₹50 charge. |
| Review a payment | **Prism** reviews the payer’s full charge and each participant’s individual share. | Inspect `DELEGATE_CHECKOUT` and `VERIFY_SPLIT` for decisions and reasons. |
| Hear the result | **Mayura** translates the summary and **Bulbul** reads it aloud. | Switch to Bobby for Hindi or Priya for Telugu before submitting. Play the new receipt. |

The [Sarvam integration](backend/src/backend/services/sarvam.py) supports language and review. Spending limits remain binding. Without a Sarvam key, explicit text and amount requests can use local rules. Voice input, document extraction and spoken summaries require Sarvam.

## How checkout works

1. The [Next.js client](frontend/README.md) sends the request to [FastAPI](backend/src/backend/api/routes/stream.py) and displays progress as events arrive.
2. The [orchestrator](backend/src/backend/services/orchestrator.py) queries matching [MCP merchant servers](mcp) in parallel. Swiggy, Zomato, Blinkit, District and Travel run inside the API process. Four [participant agents](backend/src/backend/services/a2a.py) share eligible perks and remaining capacity while card secrets stay in the [vault](backend/src/backend/services/vault.py).
3. The orchestrator tries the lowest net charge first. Only an approved payer can reserve checkout. A retry key protects against duplicate submissions.
4. The [ledger](backend/src/backend/services/ledger.py) calculates shares in integer paise. Supabase stores bills and decisions so the group can track repayments and offset debts across bills.

[API and merchant documentation](backend/README.md) · [Frontend guide](frontend/README.md) · [Watch the demo](https://www.youtube.com/watch?v=agbaGITDz5E)
