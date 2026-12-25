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

- **Rooms.** The [client](src/lib/subsplit.ts) stores the room ID under `subsplit.room_id` in local storage. Switching profiles changes the requester and spoken language within that room. Reloading reopens the room. Clearing browser storage loses the reference while the data remains in Supabase.
- **Chat.** The [composer](src/components/composer.tsx) accepts text, voice and receipt uploads. The [SSE reader](src/lib/chat.ts) handles partial frames and the [conversation](src/components/chat-thread.tsx) renders steps, cards and sandboxed widgets. The thread lasts until a refresh or **New chat**. Bills remain in the room.
- **Inputs.** Upload accepts JPEG, PNG, WebP and PDF files up to 10 MiB. Try the [sample bill](../docs/sample-bill.pdf). Voice needs localhost or HTTPS, microphone permission and a browser with MediaRecorder support. Recording stops automatically after about 28 seconds.
- **MCP Servers.** Browse from the merchant pills in Chat. The [servers dialog](src/components/marketplace.tsx) manages inventory, hosted URLs and read-only remote connections. Only built-in widgets can request basket edits or checkout.
- **Retries.** The [page](src/app/page.tsx) saves checkout inputs and a retry key in session storage. Voice and file uploads only preview orders. Check the resolved order before paying. Use **Retry same checkout** after an interruption.
- **Receipts.** [Bill details](src/components/results.tsx) shows shares, explanations and the event trace. Audio belongs to a successful order response in the current thread. It is unavailable after a page refresh.
- **Group settings.** [My Group & Cards](src/components/agent-card.tsx) controls card sharing, freezing, automatic approvals and the per-bill limit. **Reset Demo** deletes the room on the server and starts another one.

## Check a production build

```bash
npm run lint
npm run build
npm start
```

Stop the development server first if it uses the same port. Run the [walkthrough](../README.md#judge-walkthrough) on the local build and check **My bills** after marking a share paid back.
