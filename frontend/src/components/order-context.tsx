import { Minus, Plus, ReceiptText, Settings2, Tag } from "lucide-react";
import { useState } from "react";
import {
  names,
  price,
  type RoomState,
  type Server,
  type Slug,
} from "@/lib/subsplit";
import type { Panel, Turn } from "@/lib/chat";
import { AgentCard } from "./agent-card";
import type { Actions } from "./chat-thread";

export function OrderContext({
  room,
  turn,
  panel,
  actions,
  toggle,
  patch,
  servers,
}: {
  room: RoomState;
  turn?: Turn;
  panel?: Panel;
  actions: Actions;
  toggle: (slug: Slug) => void;
  patch: (
    id: string,
    changes: Record<string, boolean | number>,
  ) => Promise<boolean>;
  servers: Server[];
}) {
  const [expanded, expand] = useState<Slug | null>(null);
  const people = panel?.participants ?? (Object.keys(names) as Slug[]);
  const paid = turn?.blocks.some((b) => b.type === "receipt_card");
  const best = panel?.best_quote;
  const stock = servers.find((s) => s.merchant === panel?.merchant)?.items;
  const editable = !!panel && !paid;
  return (
    <div className="context">
      <section className="group-panel">
        <div className="card-head">
          <div>
            <h3>{room.room.name}</h3>
            <p>
              {people.length} {people.length === 1 ? "person" : "people"}{" "}
              sharing
            </p>
          </div>
          <button
            onClick={actions.group}
            className="icon-button"
            aria-label="Group settings"
            title="Group settings"
          >
            <Settings2 size={18} />
          </button>
        </div>
        {room.agents.map((a) => {
          const included = people.includes(a.slug);
          const amount = panel?.shares_paise[a.slug];
          return (
            <div className="person" key={a.id}>
              {editable && (
                <input
                  type="checkbox"
                  aria-label={"Include " + a.display_name}
                  checked={included}
                  disabled={actions.busy || (included && people.length === 1)}
                  onChange={() => toggle(a.slug)}
                />
              )}
              <AgentCard
                agent={a}
                open={expanded === a.slug}
                toggle={() => expand(expanded === a.slug ? null : a.slug)}
                share={amount === undefined ? "" : price(amount)}
                disabled={actions.busy}
                patch={(changes) => patch(a.id, changes)}
              />
            </div>
          );
        })}
      </section>
      <section className="summary">
        <div className="card-head">
          <h3>{paid ? "Paid order" : "Order summary"}</h3>
          {panel?.merchant && (
            <span className="capitalize">{panel.merchant}</span>
          )}
        </div>
        {panel?.cart.map((line) => {
          const adjust = (quantity: number) =>
            actions.change(panel.merchant!, {
              sku: line.sku,
              quantity,
              seats: [],
            });
          const limit = stock?.find(
            (product) => product.sku === line.sku,
          )?.stock;
          return (
            <div className="market-line" key={line.sku}>
              <span>
                {line.quantity} × {line.name}
                <small>{line.detail}</small>
                {!!line.seats.length && <b>{line.seats.join(" · ")}</b>}
              </span>
              {editable && panel.merchant && !line.seats.length && (
                <div className="quantity">
                  <button
                    disabled={actions.busy}
                    onClick={() => adjust(line.quantity - 1)}
                    aria-label={"Decrease " + line.name}
                  >
                    <Minus size={14} />
                  </button>
                  <button
                    disabled={
                      actions.busy ||
                      (limit !== undefined && line.quantity >= limit)
                    }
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
          <p className="empty-order">
            <ReceiptText size={24} />
            {turn?.error ??
              (actions.busy
                ? "Checking availability…"
                : panel?.follow_up
                  ? "Reply in chat to continue."
                  : panel
                    ? "Choose a listing to compare offers."
                    : "Your order will appear here.")}
          </p>
        )}
        {best && (
          <>
            <div className="market-line text-green-800">
              <span className="flex items-center gap-2">
                <Tag size={14} /> {best.coupon}
              </span>
              <span>−{price(best.discount_paise)}</span>
            </div>
            <div className="market-line total">
              <b>{paid ? "Paid" : "Total"}</b>
              <strong>{price(best.net_paise)}</strong>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
