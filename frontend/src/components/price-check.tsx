import { useState } from "react";
import { Check } from "lucide-react";
import { names, price, type Preview } from "@/lib/subsplit";
import { Alert } from "./common";
import { Comparisons, Lines, Widget } from "./mcp-widget";

export function PriceCheck({
  quote,
  room,
  busy,
  locked,
  checkout,
  invalidate,
}: {
  quote: Preview;
  room: string;
  busy: boolean;
  locked: boolean;
  checkout: () => void;
  invalidate: () => void;
}) {
  const [offerOpen, setOfferOpen] = useState(false);
  const winner = quote.comparisons.find((c) => !c.blocked);
  return (
    <>
      <Lines items={quote.items} />
      <p className="text-sm mb-4">
        Sharing with{" "}
        {quote.participants
          .map(
            (s) =>
              names[s] +
              (quote.shares[s] !== undefined
                ? " " + price(quote.shares[s])
                : ""),
          )
          .join(" · ")}
      </p>
      {!!quote.unavailable.length && (
        <p className="text-xs muted">
          Unavailable · {quote.unavailable.join(", ")}
        </p>
      )}
      {winner ? (
        <>
          <Comparisons choices={quote.comparisons} selected={winner} />
          <details
            className="market-comparison"
            onToggle={(e) => setOfferOpen(e.currentTarget.open)}
          >
            <summary>View merchant offer card</summary>
            {offerOpen && (
              <Widget
                key={winner.merchant}
                merchant={winner.merchant}
                resource="offer-card"
                room={room}
                data={{
                  gross_paise: winner.gross_paise,
                  items: quote.items,
                  comparisons: quote.comparisons.filter(
                    (c) => c.merchant === winner.merchant,
                  ),
                }}
              />
            )}
          </details>
          <div className="market-line">
            <span>Total after offers</span>
            <strong>{price(winner.net_paise)}</strong>
          </div>
          <button
            className="pill primary w-full"
            disabled={locked}
            onClick={checkout}
          >
            {busy ? "Booking…" : "Checkout & split"}
            <Check size={17} />
          </button>
        </>
      ) : (
        <Alert>
          {quote.comparisons[0]?.blocked ?? "No shared card available"}. Check
          group settings.
        </Alert>
      )}
      <button
        className="underline mt-4 text-sm"
        disabled={locked}
        onClick={invalidate}
      >
        Back to basket
      </button>
    </>
  );
}
