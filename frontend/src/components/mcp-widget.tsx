import { useEffect, useRef, useState } from "react";
import { base, names, price, type Comparison, type Line } from "@/lib/subsplit";

export function Widget({
  room,
  merchant,
  resource,
  data,
  onSelect,
  onCheckout,
}: {
  room: string;
  merchant: string;
  resource: string;
  data?: object;
  onCheckout?: () => void;
  onSelect?: (sku: string, quantity: number, seats: string[]) => void;
}) {
  const iframe = useRef<HTMLIFrameElement>(null);
  const [height, setHeight] = useState(320);
  const [html, setHTML] = useState("");
  const [failed, setFailed] = useState(false);
  const path =
    base +
    "/" +
    room +
    "/mcp/" +
    merchant +
    "/widget/" +
    encodeURIComponent(resource);
  useEffect(() => {
    const control = new AbortController();
    fetch(path, { signal: control.signal, referrerPolicy: "no-referrer" })
      .then((response) => {
        if (!response.ok) throw Error();
        return response.text();
      })
      .then((body) => {
        if (!control.signal.aborted) setHTML(body);
      })
      .catch(() => {
        if (!control.signal.aborted) setFailed(true);
      });
    return () => control.abort();
  }, [path]);
  // Remote apps can initialize. Only local widgets may suggest a basket line.
  useEffect(() => {
    function receive(event: MessageEvent) {
      const child = iframe.current?.contentWindow;
      if (!child || event.source !== child || event.origin !== "null") return;
      const msg = event.data;
      if (
        msg?.method === "ui/notifications/size-changed" &&
        Number.isFinite(msg.params?.height)
      ) {
        setHeight(Math.max(90, Math.min(1000, Math.ceil(msg.params.height))));
        return;
      }
      if (
        !merchant.startsWith("remote_") &&
        resource === "offer-card" &&
        msg?.method === "subsplit/checkout"
      ) {
        onCheckout?.();
        return;
      }
      if (
        !merchant.startsWith("remote_") &&
        msg?.method === "subsplit/select" &&
        onSelect
      ) {
        const { sku, quantity, seats } = msg.params ?? {};
        if (
          typeof sku === "string" &&
          Number.isInteger(quantity) &&
          quantity > 0 &&
          Array.isArray(seats) &&
          seats.every((s) => typeof s === "string")
        )
          onSelect(sku, quantity, seats);
        return;
      }
      if (msg?.jsonrpc !== "2.0" || msg.method !== "ui/initialize") return;
      child.postMessage(
        {
          jsonrpc: "2.0",
          id: msg.id,
          result: {
            protocolVersion: msg.params?.protocolVersion,
            hostInfo: { name: "SubSplit", version: "1.0" },
            hostCapabilities: {},
            hostContext: { theme: "light" },
          },
        },
        "*",
      );
    }
    window.addEventListener("message", receive);
    return () => window.removeEventListener("message", receive);
  }, [merchant, onSelect, onCheckout, resource]);
  if (failed)
    return (
      <p role="alert" className="muted text-sm">
        Widget unavailable. Check MCP Servers.
      </p>
    );
  if (!html)
    return (
      <p role="status" className="muted text-sm">
        Opening widget…
      </p>
    );
  return (
    <iframe
      ref={iframe}
      className="mcp-frame"
      style={{ height }}
      title={merchant + " " + resource}
      sandbox="allow-scripts"
      referrerPolicy="no-referrer"
      srcDoc={html}
      onLoad={() => {
        if (data && !merchant.startsWith("remote_"))
          iframe.current?.contentWindow?.postMessage(
            {
              jsonrpc: "2.0",
              method: "ui/notifications/tool-result",
              params: { structuredContent: data },
            },
            "*",
          );
      }}
    />
  );
}

export function Lines({ items }: { items: Line[] }) {
  return items.map((item) => (
    <div className="market-line" key={item.sku}>
      <span>
        {item.quantity} × {item.name}
        <small>{item.detail}</small>
        {item.seats.length > 0 && <b>{item.seats.join(" · ")}</b>}
      </span>
      <span>{price(item.price_paise * item.quantity)}</span>
    </div>
  ));
}

export function Comparisons({
  choices,
  selected,
}: {
  choices: Comparison[];
  selected: Comparison;
}) {
  const other = choices.find(
    (c) => c.merchant !== selected.merchant && !c.blocked,
  );
  return (
    <>
      <div className="market-saving">
        <strong className="capitalize">{selected.merchant}</strong> ·{" "}
        {names[selected.payer]} · {selected.card_label}
        <span>
          {selected.coupon} saves {price(selected.discount_paise)}
        </span>
        {other && other.net_paise > selected.net_paise && (
          <span>
            {price(other.net_paise - selected.net_paise)} cheaper than{" "}
            <b className="capitalize">{other.merchant}</b> at{" "}
            {price(other.net_paise)}
          </span>
        )}
      </div>
      <details className="market-comparison">
        <summary>Compare all {choices.length} card quotes</summary>
        {choices.map((c) => (
          <div className="market-line" key={c.merchant + c.payer}>
            <span>
              <b className="capitalize">{c.merchant}</b> · {names[c.payer]}
              <small>
                {c.card_label} · {c.coupon}
              </small>
              {c.blocked && (
                <small className="text-amber-800">{c.blocked}</small>
              )}
            </span>
            <span className={c.blocked ? "line-through muted" : ""}>
              {price(c.net_paise)}
            </span>
          </div>
        ))}
      </details>
    </>
  );
}
