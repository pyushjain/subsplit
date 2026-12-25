import {
  Check,
  CreditCard,
  Snowflake,
  LockKeyhole,
  Pencil,
} from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Agent, price } from "@/lib/subsplit";

const colors = {
  you: "bg-emerald-100 text-emerald-800",
  bobby: "bg-amber-100 text-amber-900",
  priya: "bg-violet-100 text-violet-800",
  arjun: "bg-sky-100 text-sky-800",
};

export function AgentCard({
  agent,
  active,
  disabled,
  patch,
}: {
  agent: Agent;
  active: boolean;
  disabled: boolean;
  patch: (delta: Record<string, number | boolean>) => Promise<boolean>;
}) {
  const [editing, edit] = useState(false);
  const mandate = agent.ap2_mandate;
  const perk = agent.perks[0];
  const frozen = mandate.frozen || agent.is_frozen;
  return (
    <article className={"panel p-4 " + (active ? "ring-1 ring-teal-600" : "")}>
      <div className="flex items-center gap-2.5">
        <span
          className={
            "grid size-9 place-items-center rounded-full font-semibold " +
            colors[agent.slug]
          }
        >
          {agent.display_name[0]}
        </span>
        <div className="grow">
          <h3 className="font-semibold">{agent.display_name}</h3>
          <span className="text-xs text-slate-500">{agent.language}</span>
        </div>
        {frozen ? (
          <span className="flex items-center gap-1 text-xs text-blue-700">
            <Snowflake size={14} />
            Frozen
          </span>
        ) : (
          <button
            type="button"
            disabled={disabled}
            className="text-xs font-medium text-teal-800 underline-offset-4 hover:underline"
            title="Toggle card sharing"
            onClick={() =>
              patch({ is_shared_with_group: !agent.is_shared_with_group })
            }
          >
            {agent.is_shared_with_group ? "Shared" : "Private"}
          </button>
        )}
      </div>
      <div className="mt-3 rounded-lg bg-slate-50 px-3 py-2.5">
        <div className="flex items-center gap-2 text-sm font-semibold">
          {perk ? <CreditCard size={16} /> : <LockKeyhole size={16} />}
          {perk?.card_label ?? "Private card"}
        </div>
        <div className="mt-1 text-xs text-slate-600">
          {perk
            ? price(perk.remaining_cap_paise) + " left this month"
            : "Sharing disabled"}
        </div>
      </div>
      <div className="my-2 flex min-h-9 items-center justify-between gap-1 text-sm">
        <span className="text-slate-600">AP2 cap</span>
        {editing ? (
          <form
            className="flex items-center gap-1"
            onSubmit={async (e) => {
              e.preventDefault();
              const value = String(new FormData(e.currentTarget).get("cap"));
              const [whole, part = ""] = value.split(".");
              if (
                await patch({
                  max_auto_paise:
                    Number(whole) * 100 + Number(part.padEnd(2, "0")),
                })
              )
                edit(false);
            }}
          >
            ₹
            <input
              aria-label={agent.display_name + " cap in rupees"}
              name="cap"
              required
              autoFocus
              inputMode="decimal"
              pattern="[0-9]{1,8}([.][0-9]{1,2})?"
              className="w-20 rounded border p-1"
              defaultValue={mandate.max_auto_paise / 100}
              onKeyDown={(e) => {
                if (e.key === "Escape") edit(false);
              }}
            />
            <Button
              disabled={disabled}
              type="submit"
              size="icon-sm"
              aria-label="Save cap"
            >
              <Check />
            </Button>
          </form>
        ) : (
          <button
            disabled={disabled}
            className="flex items-center gap-1.5 font-semibold"
            aria-label={"Edit " + agent.display_name + " cap"}
            onClick={() => edit(true)}
          >
            {price(mandate.max_auto_paise)}
            <Pencil className="text-slate-400" size={13} />
          </button>
        )}
      </div>
      <div className="grid grid-cols-2 gap-1.5">
        {(["card", "agent"] as const).map((type) => {
          const card = type === "card";
          const frozen = card ? agent.is_frozen : mandate.frozen;
          return (
            <Button
              size="sm"
              key={type}
              variant="outline"
              disabled={disabled}
              aria-pressed={frozen}
              className={
                "px-1 text-xs " +
                (frozen
                  ? "border-blue-300 bg-blue-50 text-blue-800"
                  : "text-slate-600")
              }
              onClick={() =>
                patch({ [card ? "is_frozen" : "frozen"]: !frozen })
              }
            >
              {frozen ? "Unfreeze" : "Freeze"} {type}
            </Button>
          );
        })}
      </div>
    </article>
  );
}
