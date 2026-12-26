import {
  ArrowRight,
  Check,
  ChevronDown,
  ChevronRight,
  CircleCheck,
  Plus,
  ReceiptText,
  Utensils,
} from "lucide-react";
import { useState } from "react";
import {
  names,
  price,
  type Result,
  type RoomState,
  type Slug,
  type Split,
  type Step,
  type Transaction,
} from "@/lib/subsplit";
import { Comparisons, Lines, Widget } from "./mcp-widget";
import { Avatar } from "./common";

function merchant(tx: Transaction) {
  return tx.merchant[0].toUpperCase() + tx.merchant.slice(1);
}

function date(tx: Transaction) {
  return new Date(tx.created_at).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function status(splits: Split[]) {
  const toReview = splits.filter((s) => s.status === "PENDING").length;
  if (toReview) return toReview + " to review";
  const unpaid = splits.filter(
    (s) => !s.is_payer && s.status !== "SETTLED" && s.share_paise > 0,
  ).length;
  return unpaid
    ? unpaid + (unpaid === 1 ? " share due" : " shares due")
    : "All settled";
}

export function Bills({
  room,
  split,
  disabled,
  group,
  select,
}: {
  room: RoomState;
  split: () => void;
  disabled: boolean;
  group: () => void;
  select: (id: string) => void;
}) {
  const paid = room.transactions.filter((t) => t.status === "PAID").reverse();
  const saved = paid.reduce((total, t) => total + t.discount_paise, 0);
  const byBill = new Map<string, Split[]>();
  for (const share of room.splits) {
    const list = byBill.get(share.transaction_id) ?? [];
    list.push(share);
    byBill.set(share.transaction_id, list);
  }
  return (
    <>
      <div className="flex items-center justify-between gap-3 mb-8">
        <h2 className="section-title">My bills</h2>
        <button
          className="pill primary compact"
          disabled={disabled}
          onClick={split}
        >
          <Plus size={18} />
          Split a bill
        </button>
      </div>
      <div className="bills-grid">
        <div>
          {paid.length ? (
            <ul className="divide-y divide-black/10">
              {paid.map((tx) => {
                const payer = room.agents.find(
                  (a) => a.id === tx.payer_agent_id,
                )!;
                const shares = byBill.get(tx.id) ?? [];
                return (
                  <li key={tx.id}>
                    <button
                      className="history-row"
                      onClick={() => select(tx.id)}
                    >
                      <span className="merchant-icon">
                        <Utensils size={21} />
                      </span>
                      <span className="grow">
                        <span className="block font-semibold">
                          {merchant(tx)}
                        </span>
                        <span className="muted text-sm">
                          {payer.display_name} paid{" "}
                          <span className="bill-date">· {date(tx)}</span>
                        </span>
                      </span>
                      <span className="text-right">
                        <strong className="block font-semibold">
                          {price(tx.net_paise)}
                        </strong>
                        <span className="muted text-sm">{status(shares)}</span>
                      </span>
                      <ChevronRight size={18} />
                    </button>
                  </li>
                );
              })}
            </ul>
          ) : (
            <div className="empty-bills">
              <span className="icon-stack">
                <ReceiptText size={32} />
              </span>
              <h3>No bills yet</h3>
              <p className="muted text-sm max-w-65">
                Your first split will show up here with everyone’s share and
                payment status.
              </p>
            </div>
          )}
        </div>
        <aside className="balance-panel">
          <button className="group-row" onClick={group}>
            <span className="stack">
              {room.agents.map((a) => (
                <Avatar key={a.id} slug={a.slug} size={34} />
              ))}
            </span>
            {room.room.name} <ChevronRight size={17} />
          </button>
          <h3>Who owes what</h3>
          {paid.length > 1 && room.balances.length > 0 && (
            <p className="muted text-sm my-2">
              After offsetting what friends owe each other across all bills.
            </p>
          )}
          {room.balances.length ? (
            <ul>
              {room.balances.map((b) => (
                <li
                  key={b.debtor + b.creditor}
                  className="flex items-center gap-2 py-2 text-sm"
                >
                  <Avatar slug={b.debtor} size={28} />
                  {names[b.debtor]} <ArrowRight size={15} aria-label="owes" />{" "}
                  {names[b.creditor]}
                  <strong className="ml-auto font-semibold">
                    {price(b.amount_paise)}
                  </strong>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm muted flex items-center gap-2 py-3">
              <CircleCheck size={17} />
              No outstanding balances.
            </p>
          )}
          <div className="mt-5 pt-5 border-t border-black/10 flex items-center justify-between">
            <span className="text-sm font-medium">Saved together</span>
            <strong className="text-xl tracking-tight">{price(saved)}</strong>
          </div>
        </aside>
      </div>
    </>
  );
}

function Trace({ events }: { events: Step[] }) {
  if (!events.length) return null;
  return (
    <details className="trace">
      <summary className="flex items-center justify-between">
        Technical details <ChevronDown size={16} />
      </summary>
      <ol className="divide-y divide-black/10">
        {events.map((step) => (
          <li key={step.step_order} className="py-3 text-xs">
            <div className="flex items-center gap-2 flex-wrap">
              <strong>{step.event_type}</strong>
              <span>{names[step.actor]}</span>
              <span className="ml-auto muted">{step.latency_ms} ms</span>
            </div>
            <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3 leading-5">
              {Object.entries(step.payload).map(([key, value]) => (
                <div className="contents" key={key}>
                  <dt className="muted">{key}</dt>
                  <dd className="wrap-anywhere">{String(value ?? "—")}</dd>
                </div>
              ))}
            </dl>
          </li>
        ))}
      </ol>
    </details>
  );
}

function friendlyReason(reason: unknown) {
  switch (reason) {
    case "Above AP2 auto limit":
      return "Over the auto-pay limit";
    case "Above daily limit":
      return "Over the daily limit";
    case "Agent frozen":
      return "Automatic approvals paused";
    case "Card frozen":
      return "Card frozen";
    case "Blocked category":
      return "Purchase category blocked";
    case "Monthly card limit reached":
      return "Monthly limit reached";
    default:
      return "Needs approval";
  }
}

export function BillDetails({
  room,
  tx,
  result,
  busy,
  confirm,
}: {
  room: RoomState;
  tx: Transaction;
  result: Result | null;
  busy: boolean;
  confirm: (id: string, settle: boolean) => Promise<boolean>;
}) {
  const [showReceipt, toggleReceipt] = useState(false);
  const [review, setReview] = useState<Split | null>(null);
  const memberIds = room.agents.map((a) => a.id);
  const shares = room.splits
    .filter((s) => s.transaction_id === tx.id)
    .sort(
      (a, b) => memberIds.indexOf(a.agent_id) - memberIds.indexOf(b.agent_id),
    );
  const even = shares.every(
    (s, i) =>
      s.share_paise ===
      Math.floor(tx.net_paise / shares.length) +
        Number(i < tx.net_paise % shares.length),
  );
  const payer = room.agents.find((a) => a.id === tx.payer_agent_id)!;
  const chosen = tx.purchase?.comparisons.find(
    (c) => c.merchant === tx.merchant && c.payer === payer.slug,
  );
  const payerName = payer.slug === "you" ? "you" : payer.display_name;
  const events = room.agent_events.filter((e) => e.transaction_id === tx.id);
  const skipped = events.filter((e) => e.event_type === "FALLBACK");
  const reviewing = review && room.agents.find((a) => a.id === review.agent_id);
  const settling = review?.status === "CONFIRMED";
  return (
    <>
      <div className="receipt">
        <div className="flex items-center justify-between gap-3">
          <span className="font-semibold text-lg">{merchant(tx)}</span>
          <span className="text-xs muted">{date(tx)} · Demo</span>
        </div>
        <small className="block muted wrap-anywhere my-2">
          Receipt · {tx.receipt_ref}
        </small>
        {tx.purchase && <Lines items={tx.purchase.items} />}
        <div className="flex justify-between my-3 text-sm">
          <span>Original bill</span>
          <span>{price(tx.gross_paise)}</span>
        </div>
        <div className="flex justify-between text-sm text-green-800">
          <span>Card savings</span>
          <span>−{price(tx.discount_paise)}</span>
        </div>
        <div className="flex justify-between items-center gap-2 border-t border-dashed border-black/20 pt-4 mt-4">
          <span className="flex items-center gap-2 font-medium">
            <Check size={18} />
            {payer.display_name} paid
          </span>
          <strong className="text-2xl tracking-[-.04em]">
            {price(tx.net_paise)}
          </strong>
        </div>
      </div>
      {tx.purchase && chosen && (
        <>
          <Comparisons choices={tx.purchase.comparisons} selected={chosen} />
          <button
            className="text-sm underline"
            onClick={() => toggleReceipt(!showReceipt)}
          >
            {showReceipt ? "Hide" : "Open"} merchant receipt
          </button>
          {showReceipt && (
            <Widget
              room={room.room.id}
              merchant={tx.merchant}
              resource="receipt-card"
              data={{
                items: tx.purchase.items,
                receipt_ref: tx.receipt_ref,
                coupon: chosen.coupon,
                gross_paise: tx.gross_paise,
                net_paise: tx.net_paise,
                discount_paise: tx.discount_paise,
              }}
            />
          )}
        </>
      )}
      <div className="mt-6 mb-2 flex justify-between items-center">
        <h3 className="font-semibold">Everyone’s share</h3>
        <span className="muted text-sm" aria-live="polite">
          {status(shares)}
        </span>
      </div>
      <ul className="divide-y divide-black/8">
        {shares.map((share) => {
          const person = room.agents.find((a) => a.id === share.agent_id)!;
          const source = events.find(
            (e) => e.event_type === "VERIFY_SPLIT" && e.actor === person.slug,
          )?.payload.source;
          const due =
            share.status === "PENDING" ||
            (!share.is_payer &&
              share.status === "CONFIRMED" &&
              share.share_paise > 0);
          return (
            <li key={share.id} className="share-row">
              <Avatar slug={person.slug} size={34} />
              <span className="grow font-medium">
                {person.display_name}
                <small
                  title={share.prism_reason ?? undefined}
                  className={
                    "block text-xs " +
                    (share.prism_verdict === "AUTO_APPROVED"
                      ? "text-green-800"
                      : "text-amber-800")
                  }
                >
                  {source === "local"
                    ? "Local policy"
                    : source === "ap2"
                      ? "AP2"
                      : "Prism"}{" "}
                  ·{" "}
                  {share.prism_verdict === "AUTO_APPROVED"
                    ? "Approved"
                    : share.prism_verdict.toLowerCase()}
                </small>
              </span>
              <span>{price(share.share_paise)}</span>
              <span className="share-action">
                {due ? (
                  <button
                    className="preset"
                    disabled={busy}
                    aria-label={
                      (share.status === "PENDING"
                        ? "Review share for "
                        : "Mark paid back for ") + person.display_name
                    }
                    onClick={() => setReview(share)}
                  >
                    {share.status === "PENDING" ? "Review" : "Settle"}
                  </button>
                ) : (
                  <span className="muted text-xs">
                    {share.is_payer
                      ? "Payer"
                      : share.share_paise
                        ? "Paid back"
                        : "No balance"}
                  </span>
                )}
              </span>
            </li>
          );
        })}
      </ul>
      {review && reviewing && (
        <div
          className="confirm-share"
          role="group"
          aria-label="Confirm share"
          key={review.id}
        >
          <p>
            {settling
              ? `Did ${reviewing.slug === "you" ? "you" : reviewing.display_name} pay ${payerName} back ${price(review.share_paise)}?`
              : `Confirm ${reviewing.slug === "you" ? "your" : reviewing.display_name + "’s"} share of ${price(review.share_paise)}?`}
          </p>
          <p className="muted text-xs mt-1">
            {settling
              ? "This updates your records. No money moves."
              : friendlyReason(review.prism_reason) +
                ". Confirming accepts the amount."}
          </p>
          <div className="flex gap-2 mt-3 justify-end">
            <button
              autoFocus
              className="pill compact secondary"
              disabled={busy}
              onClick={() => setReview(null)}
            >
              Cancel
            </button>
            <button
              className="pill compact primary"
              disabled={busy}
              onClick={async () => {
                if (await confirm(review.id, settling)) setReview(null);
              }}
            >
              {settling ? "Mark paid back" : "Confirm"}
            </button>
          </div>
        </div>
      )}
      {result?.transaction?.id === tx.id && result.audio_base64 && (
        <audio
          className="mt-4 h-10 w-full"
          aria-label="Spoken confirmation"
          controls
          src={"data:audio/wav;base64," + result.audio_base64}
        />
      )}
      <details className="trace">
        <summary className="flex items-center justify-between">
          How we split this bill <ChevronDown size={16} />
        </summary>
        <div className="space-y-2 text-sm mt-2">
          <p>
            {payer.display_name} had the best available offer within the group’s
            card limits.
            {shares.length > 1 &&
              ` After the discount, we split ${price(tx.net_paise)} ${even ? "equally" : "by custom shares"} among ${shares.length} people.`}
          </p>
          {even && shares.length > 1 && tx.net_paise % shares.length !== 0 && (
            <p>
              The extra paise went to the first shares so the total adds up
              exactly.
            </p>
          )}
          {skipped.map(({ payload, step_order }) => (
            <p key={step_order}>
              {names[payload.skipped as Slug]} ·{" "}
              {friendlyReason(payload.reason)}
            </p>
          ))}
        </div>
        <Trace events={events} />
      </details>
    </>
  );
}
