"use client";

import { useEffect, useRef, useState } from "react";
import { LoaderCircle, PanelRightOpen, SquarePen } from "lucide-react";
import { Group } from "@/components/agent-card";
import { Alert, Dialog } from "@/components/common";
import { HomeHero, Navigation } from "@/components/home-hero";
import { LandingDetails } from "@/components/landing-details";
import { examples } from "@/lib/examples";
import { Marketplace } from "@/components/marketplace";
import { BillDetails, Bills } from "@/components/results";
import { Composer } from "@/components/composer";
import { ChatThread, type Actions } from "@/components/chat-thread";
import { OrderContext } from "@/components/order-context";
import {
  api,
  ApiError,
  names,
  openRoom,
  resetRoom,
  type RoomState,
  type Server,
  type Slug,
} from "@/lib/subsplit";
import {
  applyEvent,
  quoteInput,
  selections,
  streamTurn,
  type Media,
  type RequestBody,
  type Turn,
} from "@/lib/chat";
import "./chat.css";
import "./landing.css";

const titles = {
  group: "My Group & Cards",
  reset: "Reset demo?",
  receipt: "Bill details",
  servers: "MCP Servers",
  context: "Group & Order Details",
};
type View = keyof typeof titles;
type Draft = Omit<
  RequestBody,
  "requested_by_slug" | "idempotency_key" | "mode"
>;
const retryKey = (id: string) => "subsplit.retry." + id;
const friends = Object.keys(names) as Slug[];
function message(e: unknown) {
  return e instanceof ApiError
    ? e.message
    : "We couldn’t reach SubSplit. Check your connection and try again.";
}

export default function Home() {
  const [room, update] = useState<RoomState | null>(null);
  const [servers, setServers] = useState<Server[]>([]);
  const [view, open] = useState<View | null>(null);
  const [bills, showBills] = useState(false);
  const [selected, select] = useState("");
  const [persona, switchTo] = useState<Slug>("you");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [retry, setRetry] = useState<RequestBody | null>(null);
  const [editing, dirty] = useState(false);
  const [error, warn] = useState("");
  const [attempt, reconnect] = useState(0);
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState({ bill: examples[0], run: 0 });
  const lock = useRef(false);
  const roomId = room?.room.id;
  const path = "/" + roomId;
  const pending = room?.transactions.find((t) => t.status === "PENDING");
  const resume = !!retry || !!pending;
  const disabled = busy || !room || resume;
  const last = turns.at(-1);
  const panel = last?.panel;
  const followUp =
    last?.persona === persona && !last.error
      ? (panel?.follow_up ?? undefined)
      : undefined;
  const paid = last?.blocks.some((b) => b.type === "receipt_card");
  const preview = last?.blocks.find(
    (b) => b.type === "offer_comparison",
  )?.preview;
  const custom = last?.blocks.find((b) => b.type === "split_editor")?.custom;
  const tx = room?.transactions.find((t) => t.id === selected);
  const unpaid = new Set(
    room?.splits
      .filter(
        (s) =>
          s.status === "PENDING" ||
          (!s.is_payer && s.status !== "SETTLED" && s.share_paise > 0),
      )
      .map((s) => s.transaction_id),
  ).size;

  useEffect(() => {
    let active = true;
    openRoom()
      .then(async (data) => {
        if (!active) return;
        update(data);
        const key = retryKey(data.room.id);
        const saved = sessionStorage.getItem(key);
        if (saved) {
          const body: RequestBody = JSON.parse(saved);
          if (
            body.mode === "checkout" &&
            !data.transactions.some(
              (t) =>
                t.status === "PAID" &&
                t.idempotency_key === body.idempotency_key,
            )
          ) {
            switchTo(body.requested_by_slug);
            setRetry(body);
          } else sessionStorage.removeItem(key);
        }
        const list = await api<Server[]>("/" + data.room.id + "/mcp");
        if (active) setServers(list);
      })
      .catch((e) => {
        if (active) warn(message(e));
      });
    return () => {
      active = false;
    };
  }, [attempt]);

  async function action(task: () => Promise<void>) {
    if (lock.current) return false;
    lock.current = true;
    setBusy(true);
    warn("");
    try {
      await task();
      return true;
    } catch (e) {
      warn(message(e));
      return false;
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  function clear() {
    window.scrollTo({ top: 0, behavior: "instant" });
    setTurns([]);
    dirty(false);
    showBills(false);
    open(null);
    warn("");
  }
  function navigate(toBills: boolean) {
    if (toBills) dirty(false);
    showBills(toBills);
    open(null);
    window.scrollTo({
      top: 0,
      behavior: toBills || bills ? "instant" : "auto",
    });
    if (!toBills && !bills) {
      document
        .querySelector<HTMLTextAreaElement>(".composer textarea")
        ?.focus({ preventScroll: true });
    }
  }
  function showDemo(bill = examples[0]) {
    setDemo((old) => ({ bill, run: old.run + 1 }));
  }
  useEffect(() => {
    if (!demo.run) return;
    const target = document.getElementById("demo");
    if (!target) return;
    target.focus({ preventScroll: true });
    target.scrollIntoView({
      block:
        target.offsetHeight + 100 < window.innerHeight ? "center" : "start",
    });
  }, [demo]);
  async function refreshServers() {
    setServers(await api<Server[]>(path + "/mcp"));
  }
  function run(body: RequestBody, label: string, media?: Media) {
    if (!roomId || lock.current) return;
    const checkout = body.mode === "checkout";
    const key = retryKey(roomId);
    const id = crypto.randomUUID();
    const turn: Turn = {
      id,
      user: label,
      persona: body.requested_by_slug,
      steps: [],
      reply: "",
      blocks: [],
    };
    open(null);
    showBills(false);
    if (!last) window.scrollTo({ top: 0, behavior: "instant" });
    dirty(false);
    setTurns((all) => [...all, turn]);
    const change = (updateTurn: (t: Turn) => Turn) =>
      setTurns((all) => all.map((t) => (t.id === id ? updateTurn(t) : t)));
    void action(async () => {
      if (checkout) sessionStorage.setItem(key, JSON.stringify(body));
      let uncertain = checkout;
      let interrupted = false;
      try {
        const status = await streamTurn(
          roomId,
          body,
          (event) => {
            change((t) => applyEvent(t, event));
            if (event.kind === "side_panel") {
              const { agents, balances } = event.data;
              update((old) => (old ? { ...old, agents, balances } : old));
            }
          },
          media,
        );
        uncertain = checkout && status === "ERROR";
      } catch (e) {
        interrupted = !(e instanceof ApiError) || e.status >= 500;
        change((t) => ({ ...t, error: message(e), finished: true }));
      }
      if (!checkout) return;
      const snapshot = await api<RoomState>(path).catch(() => null);
      if (snapshot) update(snapshot);
      const known = snapshot?.transactions.find(
        (t) => t.idempotency_key === body.idempotency_key,
      );
      // A lost response can arrive while the original worker still holds the
      // room lock. Reuse its key until a fresh snapshot resolves the outcome.
      if (
        known?.status === "PENDING" ||
        (uncertain && !snapshot) ||
        (interrupted && !known)
      ) {
        setRetry(body);
        return;
      }
      setRetry(null);
      sessionStorage.removeItem(key);
      if (known?.status === "PAID" && uncertain) {
        select(known.id);
        open("receipt");
      }
      if (known?.status === "PAID") await refreshServers();
    });
  }
  function send(
    draft: Draft,
    label = draft.message,
    mode: RequestBody["mode"] = "chat",
    media?: Media,
  ) {
    if (disabled) return;
    run(
      {
        ...draft,
        mode,
        requested_by_slug: persona,
        idempotency_key: crypto.randomUUID(),
      },
      label,
      media,
    );
  }
  function submit(text: string, media?: Media) {
    if (panel && preview && !paid && !media) {
      const subset = friends.filter((s) =>
        new RegExp("\\b" + s + "\\b", "i").test(text),
      );
      if (
        /^(split|share|just|only|for|with)\b/i.test(text) &&
        !/[₹\d]/.test(text) &&
        subset.length
      ) {
        send(
          { ...quoteInput(panel), participant_slugs: subset },
          text,
          "preview",
        );
        return;
      }
      const seats = text.toUpperCase().match(/\b[A-I]\d{1,2}\b/g);
      if (seats && panel.cart[0]?.seats.length) {
        send(
          {
            ...quoteInput(panel),
            message: "Updated seats",
            cart: [{ sku: panel.cart[0].sku, seats, quantity: seats.length }],
          },
          text,
          "preview",
        );
        return;
      }
    }
    const context = media?.kind === "receipt" ? undefined : followUp;
    send({ message: text, context }, text, "chat", media);
  }

  function reprice() {
    if (panel && preview && !paid)
      send(
        {
          ...quoteInput(panel),
          custom_shares_paise: custom ? panel.shares_paise : undefined,
        },
        "Check offers again",
        "preview",
      );
  }
  async function patch(id: string, changes: Record<string, number | boolean>) {
    const ok = await action(async () =>
      update(
        await api<RoomState>(
          path + "/agents/" + id + "/mandate",
          "PATCH",
          changes,
        ),
      ),
    );
    if (ok) reprice();
    return ok;
  }
  function toggle(slug: Slug) {
    if (!panel || paid) return;
    const included = panel.participants.includes(slug);
    const people = included
      ? panel.participants.filter((s) => s !== slug)
      : [...panel.participants, slug];
    if (people.length)
      send(
        { ...quoteInput(panel), participant_slugs: people },
        (included ? "Remove " : "Include ") +
          names[slug] +
          (included ? " from the split" : " in the split"),
        preview ? "preview" : "chat",
      );
  }
  const actions: Actions = {
    busy: disabled,
    editing,
    dirty,
    group: () => open("group"),
    change: (merchant, item) => {
      if (!panel || paid) return;
      const current = panel.cart.find((l) => l.sku === item.sku);
      const others = panel.cart.filter((l) => l.sku !== item.sku);
      const lines =
        merchant === "district" || merchant === "travel"
          ? []
          : selections(others);
      if (item.quantity) lines.push(item);
      const name =
        current?.name ??
        servers
          .find((s) => s.merchant === merchant)
          ?.items?.find((i) => i.sku === item.sku)?.name ??
        item.sku;
      const label = item.quantity
        ? item.seats.length
          ? "Select " + item.seats.join(", ")
          : item.quantity + " × " + name
        : "Remove " + name;
      if (!lines.length) {
        send(
          {
            message: "Browse " + merchant,
            participant_slugs: panel.participants,
          },
          label,
        );
        return;
      }
      send(
        {
          message: "Updated basket",
          active_merchant: panel.active_merchant === "best" ? "best" : merchant,
          cart: lines,
          participant_slugs: panel.participants,
        },
        label,
        "preview",
      );
    },
    apply: (shares) => {
      if (panel)
        send(
          { ...quoteInput(panel), custom_shares_paise: shares },
          shares ? "Apply custom shares" : "Split evenly",
          "preview",
        );
    },
    checkout: () => {
      if (!panel?.best_quote || !preview || paid || editing) return;
      send(
        {
          ...quoteInput(panel),
          custom_shares_paise: custom ? panel.shares_paise : undefined,
          max_net_paise: panel.best_quote.net_paise,
        },
        "Checkout & Split",
        "checkout",
      );
    },
    confirm: (id, settle) =>
      action(async () =>
        update(
          await api<RoomState>(
            path + "/splits/" + id + "/confirm?settle=" + settle,
            "POST",
          ),
        ),
      ),
  };
  const context = room && last && (
    <OrderContext
      room={room}
      turn={last}
      panel={panel ?? (!last.finished ? turns.at(-2)?.panel : undefined)}
      actions={actions}
      patch={patch}
      toggle={toggle}
      bills={() => navigate(true)}
    />
  );
  const composer = (
    <Composer
      disabled={disabled}
      busy={busy}
      send={submit}
      group={() => open(last ? "context" : "group")}
      people={panel?.participants ?? friends}
      followUp={!!followUp}
    />
  );
  const landing = !bills && !last;
  function reconnectRoom() {
    warn("");
    reconnect((n) => n + 1);
  }
  const alert = error && (
    <Alert>
      {error}{" "}
      {!room && (
        <button className="underline" onClick={reconnectRoom}>
          Reconnect
        </button>
      )}
    </Alert>
  );
  return (
    <main id="home" className={landing ? "hero-frame" : "app-shell"}>
      <div className={landing ? "hero" : bills ? "ledger-page" : "workspace"}>
        <Navigation
          landing={landing}
          demo={showDemo}
          persona={persona}
          change={switchTo}
          group={actions.group}
          reset={() => open("reset")}
          bills={() => navigate(true)}
          chat={() => navigate(false)}
          servers={() => open("servers")}
          resume={disabled}
          connected={!!room}
          isBills={bills}
          unpaid={unpaid}
          online={servers.filter((s) => s.health === "online").length}
        />
        {!view && error && (!landing || room) && (
          <div className="notice">{alert}</div>
        )}
        {resume && (
          <div className="notice">
            <Alert>
              One checkout needs attention.{" "}
              {retry ? (
                <button
                  className="underline"
                  disabled={busy}
                  onClick={() => run(retry, "Resume checkout")}
                >
                  Retry same checkout
                </button>
              ) : (
                "Resume it from the original tab."
              )}
            </Alert>
          </div>
        )}
        {bills ? (
          room ? (
            <section className="bills">
              <Bills
                room={room}
                split={clear}
                group={actions.group}
                select={(id) => {
                  select(id);
                  open("receipt");
                }}
              />
            </section>
          ) : (
            !error && <LoaderCircle className="animate-spin mx-auto" />
          )
        ) : last && room ? (
          <div className="workspace-grid">
            <section className="conversation">
              <div className="thread-tools">
                <button onClick={clear} disabled={busy}>
                  <SquarePen size={16} />
                  New chat
                </button>
                <button
                  onClick={() => open("context")}
                  className="context-trigger"
                >
                  <PanelRightOpen size={16} />
                  Group & order
                </button>
              </div>
              <ChatThread
                turns={turns}
                room={room}
                servers={servers}
                actions={actions}
              />
              <div className="compose-bottom">
                {composer}
                <small>Sandbox checkout · No real charges or bookings</small>
              </div>
            </section>
            <aside className="side">
              <h2>Group & Order Details</h2>
              {context}
            </aside>
          </div>
        ) : (
          <HomeHero
            disabled={busy || resume}
            demo={showDemo}
            pick={(bill) => (room ? submit(bill.prompt) : showDemo(bill))}
          >
            {composer}
            {!room && error && (
              <p className="offline" role="status">
                Chat offline · Examples open in demo mode
                <button onClick={reconnectRoom}>Reconnect</button>
              </p>
            )}
          </HomeHero>
        )}
      </div>
      {landing && (
        <LandingDetails
          run={demo.run}
          initial={demo.bill}
          preview={disabled ? undefined : submit}
          chat={() => navigate(false)}
        />
      )}
      {view && (
        <Dialog
          title={titles[view]}
          key={view}
          close={() => open(null)}
          locked={busy && view !== "context"}
          wide={view === "servers"}
        >
          {!room && !error && <LoaderCircle className="animate-spin mx-auto" />}
          {view === "context" && context}
          {room && view === "group" && (
            <Group
              room={room}
              persona={persona}
              disabled={disabled}
              busy={busy}
              reset={() => open("reset")}
              patch={patch}
            />
          )}
          {room && view === "servers" && (
            <Marketplace
              room={room.room.id}
              servers={servers}
              locked={disabled}
              mutate={async (task) => {
                const ok = await action(async () => {
                  await task();
                  await refreshServers();
                });
                if (ok) reprice();
              }}
            />
          )}
          {view === "reset" && room && (
            <>
              <p>
                This permanently deletes all bills, balances and card settings
                for {room.room.name}.
              </p>
              <div className="mt-5 flex gap-3">
                <button
                  className="pill secondary"
                  disabled={busy}
                  onClick={() => open(null)}
                >
                  Cancel
                </button>
                <button
                  className="pill danger"
                  disabled={busy}
                  onClick={() =>
                    action(async () => {
                      const fresh = await resetRoom(room.room.id);
                      sessionStorage.removeItem(retryKey(room.room.id));
                      setRetry(null);
                      update(fresh);
                      switchTo("you");
                      clear();
                      setServers(
                        await api<Server[]>("/" + fresh.room.id + "/mcp"),
                      );
                    })
                  }
                >
                  Reset Demo
                </button>
              </div>
            </>
          )}
          {view === "receipt" && tx && room && (
            <BillDetails
              room={room}
              tx={tx}
              result={
                turns
                  .flatMap((t) => t.blocks)
                  .filter((b) => b.type === "receipt_card")
                  .find((b) => b.result.transaction?.id === tx.id)?.result ??
                null
              }
              busy={busy}
              confirm={actions.confirm}
            />
          )}
          {alert}
        </Dialog>
      )}
    </main>
  );
}
