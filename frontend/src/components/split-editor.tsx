import { useId, useState } from "react";
import { names, price, type Line, type Slug } from "@/lib/subsplit";
import type { Shares, SplitPlan } from "@/lib/chat";
import { Avatar } from "./common";

function paise(value: string) {
  if (!/^(?:\d{1,8}(?:\.\d{0,2})?|\.\d{1,2})$/.test(value)) return NaN;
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
type Draft = {
  mode: Mode;
  amounts: Record<string, string>;
  owners: Slug[];
};

export function SplitEditor({
  shares,
  custom,
  plan,
  items,
  busy,
  apply,
  dirty,
}: {
  shares: Shares;
  custom: boolean;
  plan?: SplitPlan | null;
  items: Line[];
  busy: boolean;
  apply: (shares?: Shares) => void;
  dirty: (editing: boolean) => void;
}) {
  // The ledger awards any remaining paise in room order.
  const people = (Object.keys(names) as Slug[]).filter((s) => s in shares);
  const net = Object.values(shares).reduce((sum, n) => sum + n, 0);
  const statusId = useId();
  const saved: Draft = {
    mode: custom ? "Uneven" : "Even",
    amounts: Object.fromEntries(
      people.map((s) => [s, ((shares[s] ?? 0) / 100).toFixed(2)]),
    ),
    owners: items.map((_, i) => people[i % people.length]),
  };
  const [draft, setDraft] = useState(saved);
  const { mode, amounts, owners } = draft;

  function calculate(next: Draft) {
    const values: Shares =
      next.mode === "By item"
        ? itemized(items, next.owners, people, net)
        : Object.fromEntries(
            people.map((s, i) => [
              s,
              next.mode === "Even"
                ? Math.floor(net / people.length) +
                  Number(i < net % people.length)
                : paise(next.amounts[s]),
            ]),
          );
    const changed =
      (custom && next.mode === "Even") ||
      people.some((s) => values[s] !== shares[s]);
    return { values, changed };
  }

  function edit(next: Draft) {
    setDraft(next);
    dirty(calculate(next).changed);
  }

  const { values, changed } = calculate(draft);
  const remaining = net - Object.values(values).reduce((sum, n) => sum + n, 0);
  const options: Mode[] = items.length
    ? ["Even", "Uneven", "By item"]
    : ["Even", "Uneven"];
  return (
    <section className="splits">
      <div className="card-head">
        <h3>
          {people.length === 1
            ? "Your share"
            : `Split between ${people.length}`}
        </h3>
        {people.length > 1 && (
          <div className="market-tabs" role="group" aria-label="Split method">
            {options.map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={mode === option}
                disabled={busy}
                onClick={() => edit({ ...draft, mode: option })}
              >
                {option}
              </button>
            ))}
          </div>
        )}
      </div>
      {plan && mode === saved.mode && !changed && (
        <div className="my-3 text-sm">
          <strong>
            {plan.basis === "item"
              ? "Shared items"
              : plan.basis === "percentage"
                ? "Percentages"
                : "Before discounts"}
          </strong>
          <ul className="my-1">
            {plan.portions.map(({ owners, item, units }, index) => (
              <li key={index} className="flex flex-wrap justify-between gap-2">
                <span>{owners.map((slug) => names[slug]).join(" + ")}</span>
                <span>
                  {plan.basis === "item"
                    ? item
                    : plan.basis === "percentage"
                      ? units / 100 + "%"
                      : price(units)}
                </span>
              </li>
            ))}
          </ul>
          {plan.remaining && (
            <p>Remaining cost shared equally by the others.</p>
          )}
          <p className="muted text-xs">
            Discounts are proportional. Edit final shares below or correct the
            split in chat.
          </p>
        </div>
      )}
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
                  edit({ ...draft, owners: next });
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
            {mode === "Uneven" && people.length > 1 ? (
              <span className="share-input">
                ₹
                <input
                  aria-label={names[s] + " share in rupees"}
                  aria-invalid={!Number.isFinite(values[s])}
                  aria-describedby={changed ? statusId : undefined}
                  inputMode="decimal"
                  value={amounts[s]}
                  disabled={busy}
                  onChange={(e) =>
                    edit({
                      ...draft,
                      amounts: { ...amounts, [s]: e.target.value },
                    })
                  }
                />
              </span>
            ) : (
              <strong>{price(values[s] ?? 0)}</strong>
            )}
          </label>
        ))}
      </div>
      {(changed || mode !== saved.mode) && (
        <div className="card-head split-actions mt-3">
          <span
            id={statusId}
            className={remaining === 0 ? "text-green-800" : "text-amber-800"}
            role="status"
          >
            {!changed
              ? "Shares unchanged"
              : !Number.isFinite(remaining)
                ? "Enter rupees with up to two decimals."
                : remaining === 0
                  ? "Total matches"
                  : price(Math.abs(remaining)) +
                    (remaining > 0 ? " left to assign" : " over total")}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              className="pill compact"
              disabled={busy}
              onClick={() => edit(saved)}
            >
              Cancel
            </button>
            <button
              type="button"
              className="pill compact secondary"
              disabled={busy || !changed || remaining !== 0}
              onClick={() => apply(mode === "Even" ? undefined : values)}
            >
              Apply split
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
