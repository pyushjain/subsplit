import { useState } from "react";
import { names, price, type Line, type Slug } from "@/lib/subsplit";
import type { Shares } from "@/lib/chat";
import { Avatar } from "./common";

function paise(value: string) {
  if (!/^\d{1,8}(\.\d{0,2})?$/.test(value)) return NaN;
  const [whole, fraction = ""] = value.split(".");
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}

// Allocate each discounted line in basket order. Cumulative integer division
// keeps rounding exact even when the subtotal times net exceeds 2^53.
function itemized(
  items: Line[],
  owners: Slug[],
  people: Slug[],
  net: number,
): Shares {
  const gross = items.reduce((sum, i) => sum + i.price_paise * i.quantity, 0);
  let subtotal = 0,
    allocated = 0;
  const result: Shares = Object.fromEntries(people.map((s) => [s, 0]));
  items.forEach((item, index) => {
    subtotal += item.price_paise * item.quantity;
    const through = Number((BigInt(subtotal) * BigInt(net)) / BigInt(gross));
    const who = owners[index];
    result[who] = (result[who] ?? 0) + through - allocated;
    allocated = through;
  });
  return result;
}

type Mode = "Even" | "Uneven" | "By item";
export function SplitEditor({
  shares,
  custom,
  items,
  busy,
  apply,
  dirty,
}: {
  shares: Shares;
  custom: boolean;
  items: Line[];
  busy: boolean;
  apply: (shares?: Shares) => void;
  dirty: (editing: boolean) => void;
}) {
  const people = Object.keys(shares) as Slug[];
  const net = Object.values(shares).reduce((sum, n) => sum + n, 0);
  const [mode, setMode] = useState<Mode>(custom ? "Uneven" : "Even");
  const [amounts, setAmounts] = useState(() =>
    Object.fromEntries(
      people.map((s) => [s, ((shares[s] ?? 0) / 100).toFixed(2)]),
    ),
  );
  const [owners, assign] = useState(() =>
    items.map((_, i) => people[i % people.length]),
  );
  const values: Shares =
    mode === "By item"
      ? itemized(items, owners, people, net)
      : Object.fromEntries(
          people.map((s, i) => [
            s,
            mode === "Even"
              ? Math.floor(net / people.length) +
                Number(i < net % people.length)
              : paise(amounts[s]),
          ]),
        );
  const remaining = net - Object.values(values).reduce((sum, n) => sum + n, 0);
  const options: Mode[] = items.length
    ? ["Even", "Uneven", "By item"]
    : ["Even", "Uneven"];
  return (
    <section className="chat-card splits">
      <div className="card-head">
        <h3>Split {price(net)}</h3>
        <div className="market-tabs">
          {options.map((option) => (
            <button
              key={option}
              aria-pressed={mode === option}
              disabled={busy}
              onClick={() => {
                setMode(option);
                dirty(option !== "Even" || custom);
              }}
            >
              {option}
            </button>
          ))}
        </div>
      </div>
      {mode === "By item" && (
        <>
          <p className="text-xs muted my-2">
            Assign each line. Discounts are shared in proportion to item cost.
          </p>
          {items.map((item, i) => (
            <label className="market-line justify-between" key={item.sku}>
              {item.quantity} × {item.name}
              <select
                className="market-input"
                value={owners[i]}
                disabled={busy}
                onChange={(e) => {
                  const next = owners.slice();
                  next[i] = e.target.value as Slug;
                  assign(next);
                  dirty(true);
                }}
              >
                {people.map((s) => (
                  <option key={s} value={s}>
                    {names[s]}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </>
      )}
      <div className="split-fields">
        {people.map((s) => (
          <label key={s}>
            <Avatar slug={s} size={25} />
            {names[s]}
            {mode === "Uneven" ? (
              <span>
                ₹
                <input
                  aria-label={names[s] + " share in rupees"}
                  inputMode="decimal"
                  value={amounts[s]}
                  disabled={busy}
                  onChange={(e) => {
                    setAmounts({ ...amounts, [s]: e.target.value });
                    dirty(true);
                  }}
                />
              </span>
            ) : (
              <strong>{price(values[s] ?? 0)}</strong>
            )}
          </label>
        ))}
      </div>
      {mode !== "Even" || custom ? (
        <div className="card-head mt-3">
          <span
            className={remaining === 0 ? "text-green-800" : "text-amber-800"}
            role="status"
          >
            {!Number.isFinite(remaining)
              ? "Enter rupees with up to two decimals."
              : remaining === 0
                ? "Total matches"
                : price(Math.abs(remaining)) +
                  (remaining > 0 ? " left to assign" : " over total")}
          </span>
          <button
            className="pill compact secondary"
            disabled={busy || remaining !== 0}
            onClick={() => apply(mode === "Even" ? undefined : values)}
          >
            Apply split
          </button>
        </div>
      ) : null}
    </section>
  );
}
