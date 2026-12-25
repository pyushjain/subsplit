import {
  Activity,
  ArrowRight,
  Check,
  CircleAlert,
  ReceiptText,
  X,
} from "lucide-react";
import { useRef } from "react";
import { Button } from "@/components/ui/button";
import { Result, RoomState, Step, price } from "@/lib/subsplit";

function Trace({ events }: { events: Step[] }) {
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <Button
        size="sm"
        variant="outline"
        disabled={!events.length}
        onClick={() => dialog.current?.showModal()}
      >
        <Activity />
        Agent trace ({events.length})
      </Button>
      <dialog
        aria-label="Agent trace"
        ref={dialog}
        className="ml-auto h-dvh max-h-dvh w-[480px] max-w-full bg-white p-0 text-slate-900 backdrop:bg-slate-950/30"
      >
        <div className="sticky top-0 flex items-center justify-between border-b bg-white px-5 py-4">
          <h2 className="font-semibold">Agent trace</h2>
          <Button
            size="icon-sm"
            variant="ghost"
            aria-label="Close"
            onClick={() => dialog.current?.close()}
          >
            <X />
          </Button>
        </div>
        <ol className="divide-y px-5">
          {events.map((step, i) => (
            <li key={i} className="py-4 text-sm">
              <div className="flex items-center gap-2">
                <span className="text-slate-500">{step.step_order}.</span>
                <strong
                  className={
                    step.event_type === "FALLBACK"
                      ? "text-amber-700"
                      : "text-teal-800"
                  }
                >
                  {step.event_type}
                </strong>
                <span className="capitalize">{step.actor}</span>
                <span className="ml-auto text-xs tabular-nums text-slate-500">
                  {step.latency_ms} ms
                </span>
              </div>
              <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-4 text-xs leading-5">
                {Object.entries(step.payload).map(([k, v]) => (
                  <div key={k} className="contents">
                    <dt className="text-slate-500">{k}</dt>
                    <dd className="break-words">{String(v ?? "—")}</dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ol>
      </dialog>
    </>
  );
}

export function Results({
  room,
  result,
  busy,
  confirm,
  select,
  selected,
}: {
  room: RoomState;
  result: Result | null;
  busy: boolean;
  confirm: (id: string, settle: boolean) => void;
  selected: string;
  select: (id: string) => void;
}) {
  const paid = room.transactions.filter((t) => t.status === "PAID");
  const tx = paid.find((t) => t.id === selected) ?? paid.at(-1);
  const refused = result?.status === "REFUSED" && !selected;
  const steps = refused
    ? result.agent_events
    : room.agent_events.filter((e) => e.transaction_id === tx?.id);
  const name = (id: string) =>
    room.agents.find((a) => a.id === id || a.slug === id)?.display_name;
  const splits = room.splits.filter((s) => s.transaction_id === tx?.id);
  return (
    <div className="grid items-start gap-5 lg:grid-cols-[2fr_1fr]">
      <section className="panel min-w-0 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">Checkout</h2>
          <div className="flex flex-wrap gap-2">
            {(paid.length > 1 || (refused && paid.length > 0)) && (
              <select
                className="rounded-lg border px-2 text-sm"
                aria-label="Order history"
                value={refused ? "" : tx?.id}
                onChange={(e) => select(e.target.value)}
              >
                {result?.status === "REFUSED" && (
                  <option value="">Latest refusal</option>
                )}
                {paid.map((t, i) => (
                  <option key={t.id} value={t.id}>
                    #{i + 1} · {price(t.net_paise)}
                  </option>
                ))}
              </select>
            )}
            <Trace events={steps} />
          </div>
        </div>
        {refused ? (
          <div className="mt-4 rounded-lg bg-amber-50 p-4 text-sm text-amber-900">
            <p className="mb-2 flex items-center gap-2 font-semibold">
              <CircleAlert size={16} />
              Order declined
            </p>
            <p>{result.reason}</p>
            {steps
              .filter((e) => e.event_type === "FALLBACK")
              .map((e) => (
                <p key={e.step_order} className="mt-1">
                  {name(String(e.payload.skipped))} · {e.payload.reason}
                </p>
              ))}
          </div>
        ) : tx ? (
          <>
            <div className="my-4 grid grid-cols-3 gap-3 rounded-xl bg-teal-950 p-4 text-white">
              {[
                ["Paid by", name(tx.payer_agent_id)],
                ["Net paid", price(tx.net_paise)],
                ["Saved", price(tx.discount_paise)],
              ].map(([label, value]) => (
                <div key={label}>
                  <p className="text-xs text-teal-100">{label}</p>
                  <p
                    className={
                      "mt-1 text-lg font-semibold sm:text-2xl " +
                      (label === "Saved" ? "text-emerald-300" : "")
                    }
                  >
                    {value}
                  </p>
                </div>
              ))}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs text-slate-500">
                  <tr>
                    <th>Friend</th>
                    <th>Share</th>
                    <th>Prism decision</th>
                    <th className="text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {splits.map((s) => (
                    <tr key={s.id}>
                      <td className="py-3 pr-2 font-medium">
                        {name(s.agent_id)}
                      </td>
                      <td className="pr-2">{price(s.share_paise)}</td>
                      <td
                        title={s.prism_reason}
                        className={
                          "pr-2 text-xs " +
                          (s.prism_verdict === "AUTO_APPROVED"
                            ? "text-teal-800"
                            : "text-amber-800")
                        }
                      >
                        {s.prism_verdict.replace("_", " ")}{" "}
                        <span className="text-slate-500">
                          {s.prism_confidence === null
                            ? "· Policy"
                            : (s.prism_confidence * 100).toFixed(1) + "%"}
                        </span>
                      </td>
                      <td className="text-right text-xs">
                        {s.status === "SETTLED" ? (
                          "Settled"
                        ) : s.status === "CONFIRMED" && s.is_payer ? (
                          <span className="inline-flex items-center gap-1">
                            <Check size={14} />
                            Payer
                          </span>
                        ) : (
                          <Button
                            variant="outline"
                            size="xs"
                            disabled={busy}
                            onClick={() =>
                              confirm(s.id, s.status === "CONFIRMED")
                            }
                          >
                            {s.status === "CONFIRMED" ? "Settle" : "Confirm"}
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {result?.transaction?.id === tx.id && result.audio_base64 && (
              <audio
                className="mt-3 h-10 w-full"
                aria-label="Spoken confirmation"
                controls
                src={"data:audio/wav;base64," + result.audio_base64}
              />
            )}
          </>
        ) : (
          <div className="grid justify-items-center gap-3 py-9 text-center text-sm text-slate-500">
            <ReceiptText className="text-slate-400" size={28} />
            Run an order to see the payer, savings and split.
          </div>
        )}
      </section>
      <aside className="panel p-5">
        <h2 className="font-semibold">Net balances</h2>
        <p className="mt-1 text-xs text-slate-500">
          Across all orders in this room
        </p>
        <ul className="mt-3 divide-y">
          {room.balances.map((b) => (
            <li
              key={b.debtor + b.creditor}
              className="flex items-center gap-2 py-3 text-sm"
            >
              {name(b.debtor)}
              <ArrowRight
                size={15}
                className="text-slate-400"
                aria-label="owes"
              />
              {name(b.creditor)}
              <strong className="ml-auto font-semibold">
                {price(b.amount_paise)}
              </strong>
            </li>
          ))}
        </ul>
        {!room.balances.length && (
          <p className="mt-5 text-sm text-slate-500">
            No outstanding balances.
          </p>
        )}
        <div className="mt-5 flex justify-between border-t pt-4 text-sm">
          <span>Total saved</span>
          <strong className="text-teal-800">
            {price(paid.reduce((sum, t) => sum + t.discount_paise, 0))}
          </strong>
        </div>
      </aside>
    </div>
  );
}
