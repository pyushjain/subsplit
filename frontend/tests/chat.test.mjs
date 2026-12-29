import { after, before, test } from "node:test";
import assert from "node:assert/strict";
import { chromium } from "playwright";

const site = "http://localhost:3000";
let browser;
before(async () => {
  browser = await chromium.launch();
});
after(async () => {
  await browser?.close();
});

const people = ["you", "bobby", "priya", "arjun"];
const room = {
  room: { id: "00000000-0000-4000-8000-000000000001", name: "Test group" },
  agents: people.map((slug) => ({
    slug,
    id: slug,
    display_name: slug[0].toUpperCase() + slug.slice(1),
    perks: [{ card_label: "Test card" }],
    ap2_mandate: { max_auto_paise: 200000 },
  })),
  balances: [],
  splits: [],
  transactions: [],
  agent_events: [],
};
const quote = {
  merchant: "blinkit",
  payer: "arjun",
  card_label: "Kiwi UPI",
  coupon: "KIWI20",
  gross_paise: 49900,
  discount_paise: 9980,
  net_paise: 39920,
};
function preview({
  message,
  context,
  participant_slugs: participants = people,
}) {
  let shares = Object.fromEntries(
    participants.map((s, i) => [
      s,
      Math.floor(quote.net_paise / participants.length) +
        Number(i < quote.net_paise % participants.length),
    ]),
  );
  const split_plan =
    context?.kind === "split"
      ? {
          basis: "percentage",
          portions: [
            { owners: ["you"], units: 6000, item: "" },
            { owners: ["bobby"], units: 4000, item: "" },
          ],
          remaining: false,
        }
      : null;
  if (split_plan) {
    participants = ["you", "bobby"];
    shares = { you: 23952, bobby: 15968 };
  }
  const events = [
    [
      "side_panel",
      {
        message,
        participants,
        shares_paise: shares,
        split_plan,
        best_quote: quote,
        cart: [],
        merchant: quote.merchant,
        gross_paise: quote.gross_paise,
        agents: room.agents,
        balances: [],
      },
    ],
    [
      "ui_block",
      {
        type: "offer_comparison",
        preview: { comparisons: [quote], unavailable: [] },
      },
    ],
    ["ui_block", { type: "split_editor", shares, custom: !!split_plan }],
    ["assistant_delta", { text: "Split this with your group?" }],
    ["done", { status: "PREVIEW" }],
  ];
  if (message === "Dune IMAX in Chennai") {
    const show = {
      sku: "film-0-recliner", name: "Dune",
      detail: "AMB Cinemas · 21:00 · Recliner", price_paise: 65000,
    };
    const question = "Choose another show.";
    Object.assign(events[0][1], {
      shows: [show], merchant: "district", best_quote: null, shares_paise: {},
      gross_paise: 0,
      follow_up: {
        kind: "catalog", merchant: "district", message, question,
        participants, quantity: 3, options: [show.sku],
      },
    });
    events.splice(1, 3, ["assistant_delta", { text: question }]);
  }
  return events
    .map(([kind, data]) => `event: ${kind}\ndata: ${JSON.stringify(data)}\n\n`)
    .join("");
}

async function workspace(t, width, height) {
  const page = await browser.newPage({
    viewport: { width, height },
    serviceWorkers: "block",
  });
  const errors = [];
  const modes = [];
  const requests = [];
  page.on("pageerror", (e) => errors.push(e.message));
  t.after(async () => {
    await page.close();
    assert.deepEqual(errors, []);
  });
  page.setDefaultTimeout(10000);
  // Intercept all room traffic, even when the local build has a hosted API URL.
  await page.route("**/*", (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (!url.pathname.includes("/api/rooms"))
      return url.origin === site ? route.continue() : route.abort();
    if (url.pathname.endsWith("/chat/stream")) {
      const body = request.postDataJSON();
      modes.push(body.mode);
      requests.push(body);
      return route.fulfill({
        contentType: "text/event-stream",
        body: preview(body),
      });
    }
    return route.fulfill({ json: url.pathname.endsWith("/mcp") ? [] : room });
  });
  const button = (name) => page.getByRole("button", { name, exact: true });
  const last = page.locator(".turn").last();
  const send = async (message) => {
    const input = page.getByLabel("Message SubSplit");
    await input.fill(message);
    await button("Send message").click();
    await last.locator(".checkout:enabled").waitFor();
  };
  await page.goto(site);
  return { page, button, modes, last, send, requests };
}

test("history survives reload, refreshes previous quotes and deletes only the chosen chat", async (t) => {
  const { page, button, modes, send } = await workspace(t, 1366, 768);
  await send("Party snacks");
  await button("New chat").click();
  await send("Groceries");
  await page.reload();
  await button("Refresh offers").waitFor();
  await page.getByRole("searchbox", { name: "Search chats" }).fill("PARTY");
  assert.equal(await page.locator(".past-row").count(), 1);
  await button("Party snacks").click();
  await page.locator(".user-message").getByText("Party snacks").waitFor();
  await button("Refresh offers").click();
  await button("Checkout & Split").waitFor();
  assert.deepEqual(modes, ["chat", "chat", "preview"]);
  await button("Delete chat Party snacks").click();
  await button("Delete").click();
  await page.locator(".chat-welcome").waitFor();
  await page.reload();
  await button("Past chats").click();
  await button("Groceries").waitFor();
  assert.deepEqual(
    await page.locator("dialog .chat-subject").allTextContents(),
    ["Groceries"],
  );
});

test("split edits gate checkout and can be cancelled", async (t) => {
  const { page, button, send } = await workspace(t, 1280, 720);
  await send("Split a bill");
  await button("Uneven").click();
  await page.getByLabel("You share in rupees").fill("100");
  assert(await button("Apply split first").isDisabled());
  assert(await button("Apply split").isDisabled());
  await page.getByLabel("Bobby share in rupees").fill("99.60");
  assert(await button("Apply split").isEnabled());
  await button("Cancel").click();
  assert(await button("Checkout & Split").isEnabled());
});

test("phone layout keeps the group sheet open across edits and reaches the latest reply", async (t) => {
  const { page, button, last, send } = await workspace(t, 390, 844);
  await send("Blinkit for four");
  await button("Group & order").click();
  for (const slug of ["Arjun", "Priya"]) {
    await page.getByRole("checkbox", { name: "Include " + slug }).uncheck();
    await page.locator("dialog input[type=checkbox]:enabled").first().waitFor();
  }
  await page.locator("dialog").getByText("2 people sharing").waitFor();
  await button("Close").click();
  await last.getByText("Split between 2").waitFor();
  const bounds = await last.locator(".checkout").boundingBox();
  const composer = await page.locator(".composer").boundingBox();
  assert(bounds.y + bounds.height < composer.y);
  assert(
    await page
      .locator(".thread")
      .evaluate((el) => el.scrollWidth === el.clientWidth),
  );
  await button("Past chats").click();
  await button("Blinkit for four").waitFor();
});

test("an incoming quote respects a reader who scrolled back", async (t) => {
  const { page, button, send, last } = await workspace(t, 390, 740);
  for (const item of ["Chips", "Salsa", "Soda", "Popcorn"]) await send(item);

  // Hold the next stream open until the reader has returned to the first turn.
  const { promise, resolve } = Promise.withResolvers();
  await page.route("**/chat/stream", async (route) => {
    await promise;
    await route.fallback();
  });
  await page.getByLabel("Message SubSplit").fill("Ice cream");
  await button("Send message").click();
  await last.locator(".typing").waitFor();
  const thread = page.locator(".thread");
  await thread.evaluate((el) => (el.scrollTop = 0));
  resolve();
  await last.locator(".checkout:enabled").waitFor();
  assert.equal(await thread.evaluate((el) => el.scrollTop), 0);
  await button("Jump to latest").click();
  await button("Jump to latest").waitFor({ state: "hidden" });
  assert(await thread.evaluate((el) => el.scrollTop > 0));
});

test("chat corrections use the current quote and send exact shares only on confirmation", async (t) => {
  const { page, button, last, send, requests } = await workspace(t, 1280, 720);
  await send("Blinkit ₹499");
  await send("I pay 60%, Bobby 40%");
  await last.getByText("Percentages").waitFor();
  assert.equal(requests[1].message, "Blinkit ₹499");
  assert.equal(requests[1].context.instruction, "I pay 60%, Bobby 40%");
  assert.equal(requests[1].mode, "preview");
  await page.reload();
  await button("Refresh offers").click();
  await last.getByText("Percentages").waitFor();
  assert.equal(requests[2].context.plan.basis, "percentage");
  assert.equal(requests[2].custom_shares_paise, undefined);
  const checkout = page.waitForRequest(
    (req) =>
      req.url().endsWith("/chat/stream") &&
      req.postDataJSON().mode === "checkout",
  );
  await button("Checkout & Split").click();
  const body = (await checkout).postDataJSON();
  assert.deepEqual(body.custom_shares_paise, { you: 23952, bobby: 15968 });
  assert.equal(body.context, undefined);
});

test("movie alternatives keep the draft on mobile", async (t) => {
  const { page, button, requests, last } = await workspace(t, 375, 740);
  await page.getByLabel("Message SubSplit").fill("Dune IMAX in Chennai");
  await button("Send message").click();
  await button("Browse District").waitFor();
  const show = page.getByRole("button", { name: /21:00.*Recliner/ });
  const bounds = await show.boundingBox();
  assert.ok(bounds.x >= 0 && bounds.x + bounds.width <= 375);
  await show.click();
  await last.locator(".checkout:enabled").waitFor();
  assert.equal(requests[1].message, "Recliner");
  assert.equal(requests[1].context.quantity, 3);
  assert.equal(await show.count(), 0);
});
