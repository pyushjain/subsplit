# SubSplit web app

[Live demo](https://subsplit-kappa.vercel.app/) · [Judge walkthrough](../README.md#judge-walkthrough) · [Backend setup](../README.md#run-locally)

This Next.js app uses the App Router, TypeScript and Tailwind CSS. It serves the Geist font and [illustrations](public/) locally. The browser talks to the FastAPI server directly.

## Start the app

Start the [API](../backend/README.md) first. From `frontend/`, use Node.js 22+ and npm.

```bash
npm ci
npm run dev
```

Open [localhost:3000](http://localhost:3000). The page creates a room on first load. If **Reconnect** appears, check [API liveness](http://localhost:8000/healthz) and the [backend troubleshooting guide](../backend/README.md#troubleshooting).

For a different API host, copy [.env.example](.env.example) to `.env.local` and set `NEXT_PUBLIC_API_URL` to the API origin, without `/api`. The client adds `/api/rooms`. Set it before starting development or building for deployment. The API's `CORS_ORIGINS` must include the exact web origin, including scheme and port. Never put a service key in a public variable.

## Browser behavior

- **Try demo.** The [walkthrough](src/components/landing-details.tsx) uses [example bills](src/lib/examples.ts) from a fresh sandbox room. It works without the API. Choosing **Try in chat** requests a new preview with current card settings. When chat is offline, the home shortcuts open the matching example instead.
- **Rooms.** The [client](src/lib/subsplit.ts) stores the room ID under `subsplit.room_id` in local storage. Switching profiles changes the requester and spoken language within that room. Reloading reopens the room. Clearing browser storage loses the reference while the data remains in Supabase.
- **Chat.** The [composer](src/components/composer.tsx) accepts text, voice and receipt uploads. The [SSE reader](src/lib/chat.ts) handles partial frames and the [conversation](src/components/chat-thread.tsx) renders steps, cards and sandboxed widgets.
- **Past chats.** [IndexedDB](src/lib/conversations.ts) stores completed turns for the current room, including messages, quotes, receipts and follow-up context. Uploaded files, recordings and receipt audio are excluded. The active chat reopens on a same-tab refresh. **New chat** starts an empty thread. Search previous titles in the sidebar or open **Past chats** on mobile. Restored quotes require **Refresh offers** before checkout. Deleting a conversation keeps linked bills and balances. Clearing browser data removes local history.
- **Inputs.** Upload accepts JPEG, PNG, WebP and PDF files up to 10 MiB. Try the [sample bill](../docs/sample-bill.pdf). Voice needs localhost or HTTPS, microphone permission and a browser with MediaRecorder support. Recording stops automatically after about 28 seconds.
- **MCP Servers.** Open the profile menu on the home screen or use the header in a conversation. The [servers dialog](src/components/marketplace.tsx) manages inventory, hosted URLs and read-only remote connections. To open a catalog, type `Browse Blinkit` or another store name in chat. Only built-in widgets can request basket edits or checkout.
- **Retries.** The [page](src/app/page.tsx) saves checkout inputs and a retry key in session storage. Voice and file uploads only preview orders. Check the resolved order before paying. Use **Retry same checkout** after an interruption.
- **Receipts.** [Bill details](src/components/results.tsx) shows shares, explanations and the event trace. Audio belongs to a successful order response in the current thread. It is unavailable after a page refresh.
- **Group settings.** [My Group & Cards](src/components/agent-card.tsx) controls card sharing, freezing, automatic approvals and the per-bill limit. **Reset Demo** deletes the room on the server, clears its local chats and starts another room.

## Run the chat tests

Start the frontend on `http://localhost:3000` with `npm run dev`. In another terminal in `frontend/`, run the following commands.

```bash
npx playwright install chromium
npm run test:chat
```

The tests use isolated Chromium sessions and intercept room API calls with sample responses. They cover conversation history, quote refresh, split validation, phone layout and scrolling during replies.

## Check a production build

```bash
npm run lint
npm run build
npm start
```

Stop the development server first if it uses the same port. Run the [walkthrough](../README.md#judge-walkthrough) on the local build and check **My bills** after marking a share paid back.

## Landing art

The [hero scene](src/components/hero-scene.tsx) uses the original [character artwork](public/hills.webp) as a shared SVG texture. Its outlines and animation pivots use the original 1774 × 887 coordinate system. The pause control freezes the characters and coins. Reduced motion disables the animations automatically.

<details>
<summary>Prompts for the two new WebP assets made with the built-in image generator</summary>

The [background](public/sky.webp) uses [hills.webp](public/hills.webp) as its reference.

> Make a clean background plate for this same wide landscape illustration, aspect ratio 2:1. Remove all four cute characters, all the coins, all cast shadows from them, and the receipt. Fill behind them with the continuous empty sky and peach fuzzy rolling hills. Preserve the exact landscape, lighting, soft sky gradient, low horizon, sunbeams and corner clouds. No objects, people, text or graphics.

The [group portrait](public/group.webp) uses [friends.webp](public/friends.webp) and [hills-portrait.webp](public/hills-portrait.webp) as references.

> Create a single landscape 4:3 illustration. Reunite the four plush friends from the reference in a cozy group photo on peach hills under a powder blue sky. The golden yellow friend holds a lavender bank card with a gold chip, the coral, purple and blue star friends lean in. Match their fur, smiles and warm soft sunlight. Keep all faces and the card inside the central 80%. No lettering, numbers, logos, borders or UI.

</details>
