import { ArrowUpRight, Minus, Plus, Settings2 } from "lucide-react";
import { useState } from "react";
import { names, price, type RoomState, type Slug } from "@/lib/subsplit";
import { runnerUp, type Panel, type Turn } from "@/lib/chat";
import { AgentCard } from "./agent-card";
import { Checkout, type Actions } from "./chat-thread";

export function OrderContext({
  room,
  turn,
  panel,
  actions,
  toggle,
  patch,
  bills,
}: {
  room: RoomState;
  turn: Turn;
  panel?: Panel;
  actions: Actions;
  toggle: (slug: Slug) => void;
  patch: (
    id: string,
    changes: Record<string, boolean | number>,
  ) => Promise<boolean>;
  bills: () => void;
}) {
  const [expanded, expand] = useState<Slug | null>(null);
  const people = panel?.participants ?? (Object.keys(names) as Slug[]);
  const paid = turn.blocks.some((b) => b.type === "receipt_card");
  const preview = turn.blocks.find(
    (b) => b.type === "offer_comparison",
  )?.preview;
  const best = panel?.best_quote;
  const other = best && preview && runnerUp(best, preview.comparisons);
  const saved = room.transactions
    .filter((t) => t.status === "PAID")
    .reduce((sum, t) => sum + t.discount_paise, 0);
  return (
    <div className="context">
      <div className="card-head">
        <h3>Who’s sharing</h3>
        <button
          onClick={actions.group}
          className="muted flex gap-1 items-center"
        >
          <Settings2 size={15} />
          Group settings
        </button>
      </div>
      {room.agents.map((a) => {
        const included = people.includes(a.slug);
        const amount = panel?.shares_paise[a.slug];
        return (
          <div className="person" key={a.id}>
            <input
              type="checkbox"
              aria-label={"Include " + a.display_name}
              checked={included}
              disabled={
                actions.busy ||
                paid ||
                !panel ||
                (included && people.length === 1)
              }
              onChange={() => toggle(a.slug)}
            />
            <AgentCard
              agent={a}
              open={expanded === a.slug}
              toggle={() => expand(expanded === a.slug ? null : a.slug)}
              share={amount === undefined ? "—" : price(amount)}
              disabled={actions.busy}
              patch={(changes) => patch(a.id, changes)}
            />
          </div>
        );
      })}
      <div className="summary">
        <div className="card-head">
          <h3>{paid ? "Paid order" : "Order summary"}</h3>
          <span className="capitalize">{panel?.merchant}</span>
        </div>
        {panel?.cart.map((line) => {
          const adjust = (quantity: number) =>
            actions.change(panel.merchant!, {
              sku: line.sku,
              quantity,
              seats: [],
            });
          return (
            <div className="market-line" key={line.sku}>
              <span>
                {line.quantity} × {line.name}
                <small>{line.detail}</small>
                {!!line.seats.length && <b>{line.seats.join(" · ")}</b>}
              </span>
              {!paid && !line.seats.length && (
                <div className="quantity">
                  <button
                    disabled={actions.busy}
                    onClick={() => adjust(line.quantity - 1)}
                    aria-label={"Decrease " + line.name}
                  >
                    <Minus size={14} />
                  </button>
                  <button
                    disabled={actions.busy}
                    onClick={() => adjust(line.quantity + 1)}
                    aria-label={"Increase " + line.name}
                  >
                    <Plus size={14} />
                  </button>
                </div>
              )}
            </div>
          );
        })}
        {panel?.gross_paise ? (
          <div className="market-line">
            <span>Subtotal</span>
            {price(panel.gross_paise)}
          </div>
        ) : (
          <p className="muted my-3">
            {actions.busy
              ? "Checking availability…"
              : panel?.follow_up
                ? "Reply in chat to continue."
                : "Choose a listing to compare offers."}
          </p>
        )}
        {best && (
          <>
            <div className="market-line text-green-800">
              {best.coupon}
              <span>−{price(best.discount_paise)}</span>
            </div>
            <div className="market-line">
              <b>{paid ? "Paid" : "Total"}</b>
              <strong>{price(best.net_paise)}</strong>
            </div>
            {other && best.net_paise < other.net_paise && (
              <p className="text-green-800 mb-3">
                {price(other.net_paise - best.net_paise)} less than{" "}
                <span className="capitalize">{other.merchant}</span>
              </p>
            )}
            {!paid && preview && <Checkout actions={actions} />}
          </>
        )}
      </div>
      <button onClick={bills} className="savings">
        <span>
          Saved together<strong>{price(saved)}</strong>
        </span>
        <span>
          Bills <ArrowUpRight size={16} />
        </span>
      </button>
    </div>
  );
}
