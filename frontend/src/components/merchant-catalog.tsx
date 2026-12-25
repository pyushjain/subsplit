import { useState } from "react";
import { ChevronDown, Minus, Plus } from "lucide-react";
import {
  price,
  type Product,
  type Server,
  type Selection,
} from "@/lib/subsplit";

function Stock({
  item,
  adjust,
  disabled,
}: {
  item: Product;
  adjust: (n: number) => void;
  disabled: boolean;
}) {
  return (
    <form
      className="stock-form"
      onSubmit={(e) => {
        e.preventDefault();
        adjust(Number(new FormData(e.currentTarget).get("stock")));
      }}
    >
      <input
        type="number"
        name="stock"
        aria-label={"Available stock for " + item.name + " " + item.detail}
        required
        min={0}
        max={item.seats.length ? item.available_seats.length : 999}
        defaultValue={item.stock}
      />
      <button disabled={disabled}>Save</button>
    </form>
  );
}

export function SeatMap({
  item,
  selected,
  change,
}: {
  item: Product;
  selected: string[];
  change: (seats: string[]) => void;
}) {
  return (
    <div className="market-seats">
      <div className="screen">
        {item.category === "movie" ? "SCREEN" : "STAGE"}
      </div>
      <div className="seat-grid">
        {item.seats.map((s) => {
          const active = selected.includes(s);
          return (
            <button
              key={s}
              disabled={
                !item.available_seats.includes(s) ||
                (!active && selected.length >= item.stock)
              }
              aria-pressed={active}
              onClick={() =>
                change(
                  active
                    ? selected.filter((seat) => seat !== s)
                    : [...selected, s],
                )
              }
            >
              {s}
            </button>
          );
        })}
      </div>
      <p className="mt-3 text-center muted text-xs">
        Choose seats · {selected.length} selected · {item.stock} available
      </p>
    </div>
  );
}

export function Catalog({
  name,
  server,
  cart = [],
  mode,
  locked,
  change,
  adjust,
}: {
  name: string;
  server: Server;
  cart?: Selection[];
  mode: "shop" | "stock";
  locked: boolean;
  change?: (product: Product, quantity: number, seats?: string[]) => void;
  adjust?: (product: Product, stock: number) => void;
}) {
  const [selected, select] = useState("");
  const products = server.items ?? [];
  const [query, search] = useState("");
  const [category, filter] = useState("");
  const categories = Array.from(new Set(products.map((p) => p.category)));
  const searchText = query.trim().toLowerCase();
  const list = products.filter(
    (item) =>
      (!category || item.category === category) &&
      [item.name, item.detail, ...(item.aliases ?? [])]
        .join(" ")
        .toLowerCase()
        .includes(searchText),
  );

  return (
    <>
      {mode === "stock" ? (
        <p className="text-sm muted mt-2">
          Set the quantity still available in this room. Existing bookings stay
          reserved.
        </p>
      ) : (
        !!server.deals?.length && (
          <details className="store-deals">
            <summary>
              {server.deals?.length} offers{" "}
              <span>
                {server.deals?.find((d) => d.terms.includes("Buy one"))
                  ?.terms ?? server.deals?.[0]?.terms}
              </span>
              <ChevronDown className="ml-auto" size={16} />
            </summary>
            {server.deals?.map((deal) => (
              <div key={deal.coupon} className="market-line">
                <span>
                  <b>{deal.coupon}</b>
                  <small>
                    {deal.card_code} {deal.category}
                  </small>
                </span>
                <span>{deal.terms}</span>
              </div>
            ))}
          </details>
        )
      )}
      <div className="store-search">
        <input
          className="market-input"
          aria-label={"Search " + name}
          placeholder={"Search " + name}
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        <select
          className="market-input"
          aria-label="Category"
          value={category}
          onChange={(e) => filter(e.target.value)}
        >
          <option value="">All types</option>
          {categories.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </div>
      <div className="store-products">
        {list.map((item) => {
          const line = cart.find((i) => i.sku === item.sku);
          const count = line?.quantity ?? 0;
          return (
            <div className="product" key={item.sku}>
              <div className="product-row">
                <div>
                  <strong>{item.name}</strong>
                  <small>
                    {item.detail} ·{" "}
                    {item.stock ? item.stock + " left" : "Sold out"}
                  </small>
                  <span>{price(item.price_paise)}</span>
                </div>
                {mode === "stock" ? (
                  <Stock
                    key={item.stock}
                    item={item}
                    adjust={(stock) => adjust?.(item, stock)}
                    disabled={locked}
                  />
                ) : item.seats.length ? (
                  <button
                    className="add"
                    aria-expanded={selected === item.sku}
                    disabled={locked || !item.stock}
                    onClick={() =>
                      select(selected === item.sku ? "" : item.sku)
                    }
                  >
                    {count ? count + " selected" : "Seats"}
                    <ChevronDown size={14} />
                  </button>
                ) : (
                  <div className="stepper">
                    {count > 0 && (
                      <>
                        <button
                          aria-label={"Remove one " + item.name}
                          disabled={locked}
                          onClick={() => change?.(item, count - 1)}
                        >
                          <Minus size={15} />
                        </button>
                        <span>{count}</span>
                      </>
                    )}
                    <button
                      disabled={locked || count >= item.stock}
                      aria-label={"Add " + item.name}
                      onClick={() => change?.(item, count + 1)}
                    >
                      {!count && "Add"}
                      <Plus size={15} />
                    </button>
                  </div>
                )}
              </div>
              {mode === "shop" && selected === item.sku && (
                <SeatMap
                  item={item}
                  selected={line?.seats ?? []}
                  change={(seats) => {
                    if (!locked) change?.(item, seats.length, seats);
                  }}
                />
              )}
            </div>
          );
        })}
        {!list.length && (
          <p className="muted py-5">
            No matching listings. Try a different search.
          </p>
        )}
      </div>
    </>
  );
}
