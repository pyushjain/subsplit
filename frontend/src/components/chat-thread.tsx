import { useEffect, useRef, useState } from "react";
import {
  Check,
  ChevronDown,
  CircleAlert,
  LoaderCircle,
  PanelsTopLeft,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  names,
  price,
  type Comparison,
  type RoomState,
  type Selection,
  type Server,
} from "@/lib/subsplit";
import {
  runnerUp,
  type AgentStep,
  type Panel,
  type Shares,
  type Turn,
} from "@/lib/chat";
import { Alert, Avatar } from "./common";
import { Catalog, SeatMap } from "./merchant-catalog";
import { Comparisons, Lines, Widget } from "./mcp-widget";
import { BillDetails } from "./results";
import { SplitEditor } from "./split-editor";

export type Actions = {
  busy: boolean;
  editing: boolean;
  dirty: (value: boolean) => void;
  apply: (shares?: Shares) => void;
  checkout: () => void;
  change: (merchant: string, item: Selection) => void;
  confirm: (id: string, settle: boolean) => Promise<boolean>;
  group: () => void;
};

function Steps({ steps, finished }: { steps: AgentStep[]; finished: boolean }) {
  const [expanded, setExpanded] = useState<boolean | null>(null);
  const running = steps.filter((s) => s.status === "running");
  const open = expanded ?? (!finished && running.length > 0);
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => {
    if (!finished && list.current)
      list.current.scrollTop = list.current.scrollHeight;
  }, [finished, steps.length]);
  return (
    <div className="steps">
      <button aria-expanded={open} onClick={() => setExpanded(!open)}>
        {finished ? (
          steps.some((s) => s.status === "error") ? (
            <CircleAlert size={15} />
          ) : (
            <Check size={15} color="#198050" />
          )
        ) : (
          <LoaderCircle size={15} className="animate-spin" />
        )}
        Agent Steps · {steps.length}
        {!open && !finished && running.length > 0 && (
          <span>{running.at(-1)?.label}</span>
        )}
        <ChevronDown size={14} className={open ? "rotate-180" : ""} />
      </button>
      {open && (
        <ol ref={list} className={finished ? "" : "running"}>
          {steps.map((s) => (
            <li key={s.id} title={s.phase}>
              {s.status === "running" && !finished ? (
                <LoaderCircle className="animate-spin" size={14} />
              ) : s.status === "done" ? (
                <Check size={14} color="#198050" />
              ) : (
                <CircleAlert size={14} color="#b04400" />
              )}
              <span>
                {s.label}
                {s.detail && <small>{s.detail}</small>}
              </span>
              <small>
                {s.latency_ms != null ? s.latency_ms + " ms" : s.actor}
              </small>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

export function Checkout({ actions }: { actions: Actions }) {
  return (
    <button
      className="pill primary compact checkout"
      disabled={actions.busy || actions.editing}
      onClick={actions.checkout}
    >
      <ShieldCheck size={17} />
      {actions.editing ? "Apply split first" : "Checkout & Split"}
    </button>
  );
}

function OfferComparisonCard({
  choices,
  actions,
  unavailable,
}: {
  choices: Comparison[];
  actions: Actions;
  unavailable: string[];
}) {
  const best = choices.find((c) => !c.blocked);
  const other = best && runnerUp(best, choices);
  const stores = [...new Set(choices.map((c) => c.merchant))];
  const people = [...new Set(choices.map((c) => c.payer))];
  return (
    <section className="chat-card offers">
      {best ? (
        <div className="winner">
          <div className="flex items-center gap-2 text-xs font-semibold">
            <Sparkles size={15} />
            Best available offer
          </div>
          <div className="card-head">
            <h3 className="capitalize">
              {best.merchant} · {names[best.payer]}
            </h3>
            <strong>{price(best.net_paise)}</strong>
          </div>
          <p>
            {best.card_label} · {best.coupon} saves {price(best.discount_paise)}
          </p>
          {other && other.net_paise > best.net_paise && (
            <p>
              {price(other.net_paise - best.net_paise)} less than{" "}
              <span className="capitalize">{other.merchant}</span> at{" "}
              {price(other.net_paise)}
            </p>
          )}
        </div>
      ) : (
        <Alert>
          No eligible payer.{" "}
          <button className="underline" onClick={actions.group}>
            Check card settings
          </button>
        </Alert>
      )}
      <div className="quote-table">
        <table>
          <caption>Offer War · {choices.length} quotes</caption>
          <thead>
            <tr>
              <th>Card</th>
              {stores.map((s) => (
                <th key={s}>{s}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {people.map((slug) => (
              <tr key={slug}>
                <th scope="row">
                  {names[slug]}
                  <small>
                    {choices.find((c) => c.payer === slug)?.card_label}
                  </small>
                </th>
                {stores.map((store) => {
                  const c = choices.find(
                    (q) => q.merchant === store && q.payer === slug,
                  );
                  return c ? (
                    <td
                      className={
                        c === best ? "winning" : c.blocked ? "blocked" : ""
                      }
                      key={store}
                    >
                      <b>{price(c.net_paise)}</b>
                      <small>{c.blocked || c.coupon}</small>
                    </td>
                  ) : (
                    <td key={store}>—</td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!!unavailable.length && (
        <p className="text-xs muted mb-3">
          Unavailable · {unavailable.join(", ")}
        </p>
      )}
      {best && <Checkout actions={actions} />}
    </section>
  );
}

function CatalogPicker({
  servers,
  panel,
  actions,
}: {
  servers: Server[];
  panel: Panel;
  actions: Actions;
}) {
  const [index, select] = useState(0);
  const server = servers[index] ?? servers[0];
  if (!server) return null;
  const merchant = server.merchant;
  return (
    <div className="picker">
      <div className="catalog-tabs">
        {servers.map((s, i) => (
          <button
            key={s.merchant}
            className="preset capitalize"
            aria-pressed={s === server}
            onClick={() => select(i)}
          >
            {s.merchant}
          </button>
        ))}
      </div>
      <Catalog
        key={merchant}
        server={server}
        mode="shop"
        cart={panel.cart}
        name={merchant}
        locked={actions.busy}
        change={(p, quantity, seats = []) =>
          actions.change(merchant, { sku: p.sku, quantity, seats })
        }
      />
    </div>
  );
}

function Cards({
  turn,
  room,
  actions,
  servers,
  active,
}: {
  turn: Turn;
  room: RoomState;
  actions: Actions;
  servers: Server[];
  active: boolean;
}) {
  const { panel, widget } = turn;
  const paid = turn.blocks.find((b) => b.type === "receipt_card")?.result;
  if (!panel) return null;
  if (!active && !paid) {
    const preview = turn.blocks.find(
      (b) => b.type === "offer_comparison",
    )?.preview;
    if (!preview || !panel.best_quote) return null;
    return (
      <details className="chat-card inline-app">
        <summary>Earlier quote · {price(panel.best_quote.net_paise)}</summary>
        <Lines items={panel.cart} />
        <Comparisons
          choices={preview.comparisons}
          selected={panel.best_quote}
        />
        {panel.participants.map((s) => (
          <div key={s} className="market-line justify-between">
            {names[s]}
            <span>{price(panel.shares_paise[s] ?? 0)}</span>
          </div>
        ))}
      </details>
    );
  }
  const builtins = servers.filter(
    (s) => s.merchant === panel.merchant && s.enabled && s.items,
  );
  return (
    <>
      {turn.blocks.map((block) => {
        switch (block.type) {
          case "catalog_picker": {
            const options = Object.entries(block.catalogs).map(
              ([merchant, items]) =>
                ({
                  ...servers.find((s) => s.merchant === merchant),
                  merchant,
                  items,
                }) as Server,
            );
            return (
              <section key={block.type} className="chat-card">
                <h3 className="mb-3">Pick a listing</h3>
                <CatalogPicker
                  servers={options}
                  panel={panel}
                  actions={actions}
                />
              </section>
            );
          }
          case "seat_selector":
            return (
              <section key={block.product.sku} className="chat-card">
                <div className="card-head">
                  <h3>{block.product.name}</h3>
                  <b>{price(block.product.price_paise)} per seat</b>
                </div>
                <p className="muted">{block.product.detail}</p>
                <fieldset disabled={actions.busy}>
                  <SeatMap
                    item={block.product}
                    selected={block.selected}
                    change={(seats) =>
                      actions.change("district", {
                        sku: block.product.sku,
                        quantity: seats.length,
                        seats,
                      })
                    }
                  />
                </fieldset>
              </section>
            );
          case "offer_comparison":
            return (
              <OfferComparisonCard
                key={block.type}
                choices={block.preview.comparisons}
                unavailable={block.preview.unavailable}
                actions={actions}
              />
            );
          case "split_editor":
            return (
              <SplitEditor
                key={block.type}
                shares={block.shares}
                custom={block.custom}
                items={panel.cart}
                busy={actions.busy}
                apply={actions.apply}
                dirty={actions.dirty}
              />
            );
          case "receipt_card": {
            const tx = block.result.transaction;
            if (!tx) return null;
            const fresh = room.transactions.some((t) => t.id === tx.id)
              ? room
              : {
                  ...room,
                  splits: block.result.splits,
                  agent_events: block.result.agent_events,
                };
            return (
              <section key={block.type} className="chat-card">
                <h3 className="mb-3 text-green-800">Paid & split</h3>
                <BillDetails
                  room={fresh}
                  tx={tx}
                  result={block.result}
                  busy={actions.busy}
                  confirm={actions.confirm}
                />
              </section>
            );
          }
        }
      })}
      {active && !paid && panel.cart.length > 0 && builtins.length > 0 && (
        <details className="chat-card inline-app">
          <summary>
            Edit basket · <span className="capitalize">{panel.merchant}</span>
          </summary>
          <CatalogPicker servers={builtins} panel={panel} actions={actions} />
        </details>
      )}
      {widget && (
        <details
          className="chat-card inline-app"
          open={
            widget.resource !== "offer-card" &&
            widget.resource !== "receipt-card"
          }
        >
          <summary>
            <PanelsTopLeft size={16} />
            {widget.title}
            <small>
              ui://{widget.merchant}/{widget.resource}
            </small>
          </summary>
          <div inert={actions.busy || actions.editing}>
            <Widget
              room={room.room.id}
              {...widget}
              onSelect={(sku, quantity, seats) =>
                actions.change(widget.merchant, { sku, quantity, seats })
              }
              onCheckout={active && !paid ? actions.checkout : undefined}
            />
          </div>
        </details>
      )}
    </>
  );
}

export function ChatThread({
  turns,
  room,
  actions,
  servers,
}: {
  turns: Turn[];
  room: RoomState;
  actions: Actions;
  servers: Server[];
}) {
  const thread = useRef<HTMLDivElement>(null);
  const last = turns.at(-1);
  useEffect(() => {
    const container = thread.current;
    if (!container) return;
    const end = container.lastElementChild as HTMLElement | null;
    if (end) container.scrollTo({ top: end.offsetTop, behavior: "instant" });
  }, [last?.id, last?.finished, last?.blocks.length]);
  return (
    <div className="thread" ref={thread} role="log" aria-label="Conversation">
      {turns.map((turn) => (
        <article key={turn.id} className="turn">
          <div className="user-message">
            <span>{turn.user}</span>
            <Avatar slug={turn.persona} size={32} />
          </div>
          <div className="assistant-message">
            <div className="assistant-title">
              <i />
              SubSplit
            </div>
            <Steps steps={turn.steps} finished={!!turn.finished} />
            {turn.reply && <p className="reply">{turn.reply}</p>}
            {turn.error && <Alert>{turn.error}</Alert>}
            <Cards
              turn={turn}
              room={room}
              servers={servers}
              actions={actions}
              active={turn === last && !turn.error}
            />
          </div>
        </article>
      ))}
    </div>
  );
}
