import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  ArrowDown,
  ChevronRight,
  Film,
  Check,
  ChevronDown,
  CircleAlert,
  GitCompareArrows,
  LoaderCircle,
  RefreshCw,
  ShoppingBasket,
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
  reply?: (text: string) => void;
  busy: boolean;
  editing: boolean;
  dirty: (value: boolean) => void;
  apply: (shares?: Shares) => void;
  checkout: () => void;
  refresh?: () => void;
  change: (merchant: string, item: Selection) => void;
  confirm: (id: string, settle: boolean) => Promise<boolean>;
  group: () => void;
};

function Steps({ steps, finished }: { steps: AgentStep[]; finished: boolean }) {
  const [open, setExpanded] = useState(false);
  const running = steps.filter((s) => s.status === "running");
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => {
    if (!finished && list.current)
      list.current.scrollTop = list.current.scrollHeight;
  }, [finished, steps.length]);
  if (!steps.length && finished) return null;
  return (
    <div className="steps">
      <button
        aria-expanded={open}
        disabled={!steps.length}
        onClick={() => setExpanded(!open)}
      >
        {finished ? (
          steps.some((s) => s.status === "error") ? (
            <CircleAlert size={15} />
          ) : (
            <Check size={15} color="#198050" />
          )
        ) : (
          <LoaderCircle size={15} className="animate-spin" />
        )}
        <span>
          {finished
            ? "Agent steps · " + steps.length
            : running.at(-1)?.label || "Working…"}
        </span>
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

function Checkout({ actions }: { actions: Actions }) {
  return (
    <button
      className="pill primary compact checkout"
      disabled={actions.busy || actions.editing}
      onClick={actions.refresh ?? actions.checkout}
    >
      {actions.refresh ? <RefreshCw size={16} /> : <ShieldCheck size={17} />}
      {actions.editing
        ? "Apply split first"
        : actions.refresh
          ? "Refresh offers"
          : "Checkout & Split"}
    </button>
  );
}

function OfferComparison({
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
    <>
      {best ? (
        <div className="winner">
          <div className="card-head">
            <span className="best-label">
              <Sparkles size={15} />
              {actions.refresh ? "Saved offer" : "Best offer"}
            </span>
            <span className="discount">Save {price(best.discount_paise)}</span>
          </div>
          <div className="card-head">
            <h3 className="capitalize">{best.merchant}</h3>
            <div className="winning-price">
              <s>{price(best.gross_paise)}</s>
              <strong>{price(best.net_paise)}</strong>
            </div>
          </div>
          <p>
            <Avatar slug={best.payer} size={22} />
            {names[best.payer]} · {best.card_label}
            <span>{best.coupon}</span>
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
      {choices.length > 0 && (
        <details className="compare-offers" open={!best}>
          <summary>
            <GitCompareArrows size={16} />
            Compare {choices.length} {choices.length === 1 ? "offer" : "offers"}
            <ChevronDown size={16} />
          </summary>
          <div className="quote-table">
            <table aria-label="Offers by card and merchant">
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
        </details>
      )}
      {!!unavailable.length && (
        <p className="text-xs muted mb-3">
          Unavailable · {unavailable.join(", ")}
        </p>
      )}
    </>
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
      {servers.length > 1 && (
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
      )}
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
  const [tool, showTool] = useState<"basket" | "widget" | null>(null);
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
  const canEdit =
    active && !paid && panel.cart.length > 0 && builtins.length > 0;
  const offer = turn.blocks.find((b) => b.type === "offer_comparison");
  const split = turn.blocks.find((b) => b.type === "split_editor");
  const showWidget =
    widget &&
    !paid &&
    active &&
    !(actions.refresh && widget.resource === "offer-card");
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
              <details key={block.product.sku} className="chat-card inline-app">
                <summary>
                  {block.product.name} · {block.selected.join(", ")}
                  <ChevronDown size={16} />
                </summary>
                <p className="muted">
                  {block.product.detail} · {price(block.product.price_paise)}{" "}
                  per seat
                </p>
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
              </details>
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
      {(offer || showWidget) && (
        <section className="chat-card offers">
          {offer && (
            <OfferComparison
              choices={offer.preview.comparisons}
              unavailable={offer.preview.unavailable}
              actions={actions}
            />
          )}
          {split && (
            <SplitEditor
              shares={split.shares}
              custom={split.custom}
              plan={panel.split_plan}
              items={panel.cart}
              busy={actions.busy}
              apply={actions.apply}
              dirty={actions.dirty}
            />
          )}
          {(canEdit || showWidget || (offer && panel.best_quote)) && (
            <div className="offer-actions">
              {canEdit && (
                <button
                  className="offer-tool"
                  aria-expanded={tool === "basket"}
                  onClick={() => showTool(tool === "basket" ? null : "basket")}
                >
                  <ShoppingBasket size={17} /> Edit basket
                </button>
              )}
              {showWidget && (
                <button
                  className="offer-tool"
                  aria-expanded={tool === "widget"}
                  title={widget.title}
                  onClick={() => showTool(tool === "widget" ? null : "widget")}
                >
                  <PanelsTopLeft size={16} />{" "}
                  <span className="capitalize">{widget.merchant}</span> app
                </button>
              )}
              {offer && panel.best_quote && <Checkout actions={actions} />}
            </div>
          )}
          {tool === "basket" && canEdit && (
            <CatalogPicker servers={builtins} panel={panel} actions={actions} />
          )}
          {tool === "widget" && showWidget && (
            <div inert={actions.busy || actions.editing}>
              <Widget
                room={room.room.id}
                {...widget}
                onSelect={(sku, quantity, seats) =>
                  actions.change(widget.merchant, { sku, quantity, seats })
                }
                onCheckout={offer ? actions.checkout : undefined}
              />
            </div>
          )}
        </section>
      )}
    </>
  );
}

function ShowChoices({ panel, actions }: { panel: Panel; actions: Actions }) {
  const draft = panel.follow_up;
  if (!actions.reply || draft?.kind !== "catalog" || draft.merchant !== "district")
    return null;
  const disabled = actions.busy || actions.editing;
  const needsCount = !draft.quantity && panel.shows?.length === 1;
  return (
    <div className="show-choices">
      {needsCount ? (
        <div className="flex gap-2" role="group" aria-label="Ticket count">
          {[1, 2, 3, 4].map((count) => (
            <button
              key={count}
              disabled={disabled}
              aria-label={count + (count === 1 ? " ticket" : " tickets")}
              onClick={() => actions.reply?.(String(count))}
            >
              {count}
            </button>
          ))}
        </div>
      ) : panel.shows?.map((show) => {
        const [venue, time, format] = show.detail.split(" · ");
        if (!format) return null;
        return (
          <button
            key={show.sku}
            disabled={disabled}
            onClick={() => actions.reply?.(format)}
          >
            <strong>{time}</strong>
            <span>{venue}<small>{show.name} · {format}</small></span>
            <span>{price(show.price_paise)}<small>per ticket</small></span>
            <ChevronRight size={16} />
          </button>
        );
      })}
      <button
        className="browse-shows"
        disabled={disabled}
        onClick={() => actions.reply?.("Browse District")}
      >
        <Film size={16} /> Browse District
      </button>
    </div>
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
  const [away, setAway] = useState(false);
  const follow = useRef({ id: "", position: 0 });
  // Follow incoming content until the question reaches the top. A manual
  // scroll stops following, even if more stream events arrive afterwards.
  useLayoutEffect(() => {
    const container = thread.current;
    const end = container?.lastElementChild as HTMLElement | null;
    if (!container || !end || !last) return;
    const previous = follow.current;
    if (
      last.id === previous.id &&
      Math.abs(previous.position - container.scrollTop) > 2
    )
      return;
    const promptHeight = end.firstElementChild?.clientHeight ?? 0;
    container.scrollTop = end.offsetTop + Math.max(0, promptHeight - 100);
    follow.current = { id: last.id, position: container.scrollTop };
  }, [last]);

  useEffect(() => {
    const container = thread.current;
    const end = container?.lastElementChild as HTMLElement | null;
    if (!container || !end) return;
    const update = () => {
      const top = Math.min(
        end.offsetTop,
        container.scrollHeight - container.clientHeight,
      );
      setAway(container.scrollTop < top - 60);
    };
    const observer = new ResizeObserver(update);
    observer.observe(container);
    observer.observe(end);
    container.addEventListener("scroll", update, { passive: true });
    return () => {
      observer.disconnect();
      container.removeEventListener("scroll", update);
    };
  }, [last?.id]);
  return (
    <div className="thread-frame">
      <div className="thread" ref={thread} role="log" aria-label="Conversation">
        {turns.map((turn) => (
          <article key={turn.id} className="turn" data-running={!turn.finished}>
            <div className="user-message">
              <span>{turn.user}</span>
              <Avatar slug={turn.persona} size={32} />
            </div>
            <div className="assistant-message">
              <div className="assistant-head">
                <div className="assistant-title">
                  <i />
                  SubSplit
                </div>
                <Steps steps={turn.steps} finished={!!turn.finished} />
              </div>
              {(turn.reply || (!turn.finished && !turn.error)) && (
                <p className="reply">
                  {turn.reply || (
                    <span className="typing" aria-label="Thinking">
                      <i />
                      <i />
                      <i />
                    </span>
                  )}
                </p>
              )}
              {turn === last && turn.finished && !turn.error && turn.panel && (
                <ShowChoices panel={turn.panel} actions={actions} />
              )}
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
      {away && (
        <button
          className="jump-latest icon-button"
          aria-label="Jump to latest"
          onClick={() => {
            const el = thread.current;
            if (el)
              el.scrollTop = (el.lastElementChild as HTMLElement).offsetTop;
          }}
        >
          <ArrowDown size={17} />
        </button>
      )}
    </div>
  );
}
