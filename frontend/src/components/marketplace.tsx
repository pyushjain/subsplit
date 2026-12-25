import { useEffect, useRef, useState, type CSSProperties } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Car,
  Film,
  Package,
  Search,
  ShoppingBasket,
  ShoppingBag,
  SlidersHorizontal,
  Soup,
  Store,
  Utensils,
  X,
} from "lucide-react";
import {
  api,
  names,
  price,
  type Product,
  type Server,
  type RoomState,
  type Slug,
  type Preview,
  type Selection,
  type Submission,
} from "@/lib/subsplit";
import { Alert, Avatar } from "./common";
import { Lines, Widget } from "./mcp-widget";
import { Connections } from "./mcp-connections";
import { Catalog } from "./merchant-catalog";
import { PriceCheck } from "./price-check";
import "./marketplace.css";

type Request = {
  prompt: string;
  merchant?: string;
  items?: Selection[];
  participant_slugs?: Slug[];
};
type Review = { quote: Preview; request: Request };
const brands = [
  {
    id: "zomato",
    name: "Zomato",
    icon: Utensils,
    ink: "#be2639",
    tint: "#fff0ef",
  },
  { id: "swiggy", name: "Swiggy", icon: Soup, ink: "#bb4d09", tint: "#fff2df" },
  {
    id: "blinkit",
    name: "Blinkit",
    icon: ShoppingBasket,
    ink: "#246841",
    tint: "#ecf5d8",
  },
  {
    id: "district",
    name: "District",
    icon: Film,
    ink: "#6649b1",
    tint: "#f1edff",
  },
  { id: "travel", name: "Travel", icon: Car, ink: "#1b5e91", tint: "#e6f4fe" },
];
const friends = Object.keys(names) as Slug[];
const prompts = [
  "Book Dune for 3 members",
  "Order ₹2,000 biryani for all 4",
  "Get an airport cab for all 4",
];
const theme = (b: (typeof brands)[number]) =>
  ({ "--accent": b.ink, "--tint": b.tint }) as CSSProperties;

export function Marketplace({
  room,
  persona,
  submit,
  busy,
  resume,
  split,
  error,
  clearError,
}: {
  room: RoomState;
  persona: Slug;
  submit: (input: Submission) => void;
  busy: boolean;
  resume: boolean;
  split: () => void;
  error: string;
  clearError: () => void;
}) {
  const path = "/" + room.room.id + "/mcp";
  const [servers, setServers] = useState<Server[]>([]);
  const [merchant, choose] = useState("zomato");
  const [mode, setMode] = useState<"shop" | "stock" | "connections">("shop");
  const [prompt, typePrompt] = useState("");
  const [cart, setCart] = useState<Selection[]>([]);
  const [selected, select] = useState("");
  const [compare, setCompare] = useState(true);
  const [people, share] = useState(friends);
  const [review, setReview] = useState<Review | null>(null);
  const [working, setWorking] = useState(false);
  const [problem, warn] = useState("");
  const [attempt, refresh] = useState(0);
  const [resource, show] = useState("");

  const sidebar = useRef<HTMLElement>(null);
  const locked = busy || working;
  const server = servers.find((s) => s.merchant === merchant);
  const brand = brands.find((b) => b.id === merchant)!;
  const food = ["zomato", "swiggy"].includes(merchant);
  const products = server?.items ?? [];
  const rows = cart.flatMap((line) => {
    const product = products.find((p) => p.sku === line.sku);
    return product ? [{ ...product, ...line }] : [];
  });
  const gross = rows.reduce((acc, i) => acc + i.quantity * i.price_paise, 0);
  const winner = review?.quote.comparisons.find((c) => !c.blocked);
  const quote = review?.quote;
  const showSummary = () =>
    sidebar.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });

  useEffect(() => {
    let alive = true;
    api<Server[]>(path)
      .then((data) => {
        if (alive) setServers(data);
      })
      .catch(() => {
        if (alive)
          warn("Couldn’t load the marketplace. Check your API connection.");
      });
    return () => {
      alive = false;
    };
  }, [path, attempt]);

  function invalidate() {
    warn("");
    clearError();
    setReview(null);
  }
  function switchStore(id: string) {
    invalidate();
    choose(id);
    setCart([]);
    select("");

    show("");
  }
  async function mutate(task: () => Promise<unknown>) {
    invalidate();
    setWorking(true);
    try {
      await task();
      setServers(await api<Server[]>(path));
      setCart([]);
      select("");
    } catch (e) {
      warn(e instanceof Error ? e.message : "Couldn’t save changes.");
    } finally {
      setWorking(false);
    }
  }
  function change(item: Product, quantity: number, seats: string[] = []) {
    invalidate();
    const rest = cart.filter((row) => row.sku !== item.sku);
    if (!quantity) {
      setCart(rest);
      return;
    }
    const multi =
      merchant === "blinkit" ||
      (item.category === "food" && rows.every((r) => r.category === "food"));
    setCart([...(multi ? rest : []), { sku: item.sku, quantity, seats }]);
    if (seats.length)
      share(
        [persona, ...friends.filter((s) => s !== persona)].slice(
          0,
          seats.length,
        ),
      );
  }
  function adjust(item: Product, stock: number) {
    void mutate(() =>
      api(path + "/" + merchant + "/stock/" + item.sku, "PATCH", { stock }),
    );
  }
  async function preview(request: Request) {
    invalidate();
    setWorking(true);
    try {
      const quote = await api<Preview>(
        "/" + room.room.id + "/orders/preview",
        "POST",
        { ...request, requested_by_slug: persona },
      );
      const best = quote.comparisons.find((c) => !c.blocked);
      if (!request.items && best && quote.items.length) {
        switchStore(best.merchant);
        const items = quote.items.map(({ sku, quantity, seats }) => ({
          sku,
          quantity,
          seats,
        }));
        setCart(items);
        share(quote.participants);
        if (items[0]?.seats.length) select(items[0].sku);
        const across =
          new Set(quote.comparisons.map((c) => c.merchant)).size > 1;
        setCompare(across);
        request = { ...request, merchant: across ? "best" : best.merchant };
      }
      setReview({ request, quote });
      requestAnimationFrame(showSummary);
    } catch (e) {
      warn(e instanceof Error ? e.message : "Check your items and try again.");
      requestAnimationFrame(showSummary);
    } finally {
      setWorking(false);
    }
  }
  function checkout() {
    if (!review || !winner) return;
    const { quote, request } = review;
    submit({
      kind: "run",
      prompt: request.prompt,
      participants: quote.participants,
      merchant: request.merchant,
      items: quote.items.map(({ sku, quantity, seats }) => ({
        sku,
        quantity,
        seats,
      })),
      max_net_paise: winner.net_paise,
    });
  }

  return (
    <div className="market" style={theme(brand)}>
      <div className="market-head">
        <div>
          <div className="market-eyebrow">
            <Store size={15} />
            {room.room.name} · Sandbox
          </div>
          <h2 className="section-title">Marketplace</h2>
        </div>
        <div className="market-tabs">
          {(
            [
              ["shop", "Shop", ShoppingBag],
              ["stock", "Inventory", Package],
              ["connections", "MCP servers", SlidersHorizontal],
            ] as const
          ).map(([id, label, Icon]) => (
            <button
              key={id}
              aria-pressed={mode === id}
              disabled={locked}
              onClick={() => {
                setMode(id);
                invalidate();
                show("");
              }}
            >
              <Icon size={16} />
              {label}
            </button>
          ))}
        </div>
      </div>
      {mode === "shop" && (
        <>
          <form
            className="market-prompt"
            onSubmit={(e) => {
              e.preventDefault();
              if (prompt.trim()) void preview({ prompt });
            }}
          >
            <Search size={21} />
            <input
              aria-label="Describe your order"
              placeholder="Book Dune for 3 members"
              value={prompt}
              disabled={locked}
              onChange={(e) => {
                typePrompt(e.target.value);
                invalidate();
              }}
            />
            <button
              className="pill primary compact"
              disabled={locked || !prompt.trim()}
              aria-label="Compare prices"
            >
              <span>Compare prices</span>
              <ArrowRight size={18} />
            </button>
          </form>
          <div className="market-prompts">
            {prompts.map((p) => (
              <button
                key={p}
                disabled={locked}
                onClick={() => {
                  typePrompt(p);
                  void preview({ prompt: p });
                }}
              >
                {p}
                <ArrowUpRight size={13} />
              </button>
            ))}
          </div>
        </>
      )}
      {mode !== "shop" && problem && <Alert>{problem}</Alert>}
      {mode === "connections" ? (
        <Connections
          room={room.room.id}
          servers={servers}
          mutate={mutate}
          locked={locked || resume}
        />
      ) : (
        <>
          <div className="brand-grid" aria-label="Stores">
            {brands.map((b) => {
              const s = servers.find((s) => s.merchant === b.id);
              return (
                <button
                  key={b.id}
                  style={theme(b)}
                  aria-pressed={merchant === b.id}
                  disabled={locked}
                  onClick={() => switchStore(b.id)}
                >
                  <span className="brand-symbol">
                    <b.icon size={23} />
                  </span>
                  <span>
                    <strong>{b.name}</strong>
                    <small>
                      {!s
                        ? "Loading…"
                        : s.health === "online"
                          ? s.title
                          : s.health}
                    </small>
                  </span>
                </button>
              );
            })}
          </div>
          <div
            className={
              "store-layout " + (mode === "stock" ? "stock-layout" : "")
            }
          >
            <div className="menu-list">
              <div className="flex items-center gap-3 flex-wrap">
                <h3>{brand.name}</h3>
                <span className="muted text-sm">
                  {products.length} listings
                </span>
                {mode === "shop" &&
                  server?.enabled &&
                  server.has_ui_widgets && (
                    <select
                      value={resource}
                      aria-label="Open merchant widget"
                      className="ml-auto text-sm"
                      onChange={(e) => show(e.target.value)}
                    >
                      <option value="">Store widgets</option>
                      {Object.keys(server.resources).map((r) => (
                        <option key={r}>{r}</option>
                      ))}
                    </select>
                  )}
              </div>
              {!server ? (
                <div role="status" className="muted py-6">
                  Loading catalogs…{" "}
                  {problem && (
                    <button
                      className="underline"
                      onClick={() => {
                        refresh((n) => n + 1);
                        warn("");
                      }}
                    >
                      Retry
                    </button>
                  )}
                </div>
              ) : !server.enabled || server.health !== "online" ? (
                <p className="muted my-4">
                  This store is {server.health}.{" "}
                  <button
                    className="underline"
                    onClick={() => setMode("connections")}
                  >
                    Manage servers
                  </button>
                </p>
              ) : (
                <>
                  {resource && (
                    <Widget
                      key={merchant + resource}
                      merchant={merchant}
                      resource={resource}
                      room={room.room.id}
                      data={{ items: products, editable: true }}
                      onSelect={(sku, quantity, seats) => {
                        const product = products.find((p) => p.sku === sku);
                        if (locked || !product || quantity > product.stock)
                          return;
                        if (
                          product.seats.length &&
                          (seats.length !== quantity ||
                            !seats.every((seat) =>
                              product.available_seats.includes(seat),
                            ))
                        )
                          return;
                        change(product, quantity, seats);
                        select(seats.length ? sku : "");
                        show("");
                        requestAnimationFrame(showSummary);
                      }}
                    />
                  )}
                  <Catalog
                    key={merchant + mode + (quote ? "-preview" : "")}
                    name={brand.name}
                    server={server}
                    cart={cart}
                    mode={mode}
                    locked={locked}
                    resume={resume}
                    selected={selected}
                    select={select}
                    change={change}
                    adjust={adjust}
                  />
                </>
              )}
            </div>
            {mode === "shop" && (
              <aside className="market-cart" ref={sidebar}>
                <div className="flex items-center gap-2 mb-3">
                  <ShoppingBag size={21} />
                  <h3>{quote ? "Price check" : "Your basket"}</h3>
                  {(cart.length > 0 || quote) && (
                    <button
                      className="ml-auto"
                      aria-label="Clear basket"
                      disabled={locked}
                      onClick={() => {
                        invalidate();
                        setCart([]);
                        typePrompt("");
                        share(friends);
                      }}
                    >
                      <X size={18} />
                    </button>
                  )}
                </div>
                {resume ? (
                  <button className="pill primary w-full" onClick={split}>
                    Resume split
                  </button>
                ) : (
                  <>
                    {quote ? (
                      <>
                        <PriceCheck
                          quote={quote}
                          room={room.room.id}
                          busy={busy}
                          locked={locked}
                          checkout={checkout}
                          invalidate={invalidate}
                        />
                      </>
                    ) : (
                      <>
                        {rows.length ? (
                          <Lines items={rows} />
                        ) : (
                          <p className="muted text-sm mb-6">
                            Add items or describe an order above to compare the
                            group’s cards.
                          </p>
                        )}
                        <p className="text-sm font-medium mt-4">
                          Who’s sharing?
                        </p>
                        <div className="market-friends">
                          {friends.map((s) => (
                            <button
                              key={s}
                              aria-pressed={people.includes(s)}
                              disabled={
                                locked ||
                                (people.length === 1 && people.includes(s))
                              }
                              onClick={() =>
                                share(
                                  people.includes(s)
                                    ? people.filter((p) => p !== s)
                                    : [...people, s],
                                )
                              }
                            >
                              <Avatar slug={s} size={34} />
                              {names[s]}
                            </button>
                          ))}
                        </div>
                        {food && (
                          <label className="flex gap-2 items-center my-4 text-sm">
                            <input
                              type="checkbox"
                              checked={compare}
                              disabled={locked}
                              onChange={(e) => setCompare(e.target.checked)}
                            />
                            Best price across marketplace
                          </label>
                        )}
                        <div className="market-line">
                          <span>Subtotal</span>
                          <strong>{price(gross)}</strong>
                        </div>
                        <button
                          className="pill primary w-full"
                          disabled={locked || !cart.length || !server?.enabled}
                          onClick={() =>
                            preview({
                              prompt: brand.name + " basket",
                              merchant: food && compare ? "best" : merchant,
                              items: cart,
                              participant_slugs: people,
                            })
                          }
                        >
                          {working ? "Checking prices…" : "Compare offers"}
                          <ArrowRight size={16} />
                        </button>
                      </>
                    )}
                    <p className="demo-note mt-3">
                      Sandbox checkout · No money moves
                    </p>
                  </>
                )}
                {(problem || error) && <Alert>{problem || error}</Alert>}
              </aside>
            )}
          </div>
        </>
      )}
    </div>
  );
}
