import {
  Check,
  ChevronDown,
  CreditCard,
  LockKeyhole,
  Pencil,
  RotateCcw,
  X,
} from "lucide-react";
import { useState } from "react";
import { type Agent, price, type RoomState, type Slug } from "@/lib/subsplit";
import { Alert, Avatar } from "./common";

type Changes = Record<string, number | boolean>;
type GroupProps = {
  room: RoomState;
  persona: Slug;
  disabled: boolean;
  patch: (id: string, changes: Changes) => Promise<boolean>;
  reset: () => void;
  busy: boolean;
};

export function Group({
  room,
  persona,
  disabled,
  patch,
  reset,
  busy,
}: GroupProps) {
  const [expanded, expand] = useState<Slug | null>(persona);
  return (
    <>
      <div className="flex justify-between items-center mb-3 gap-3">
        <h3 className="font-medium">{room.room.name}</h3>
        <span className="muted text-sm">{room.agents.length} people</span>
      </div>
      {disabled && !busy && (
        <Alert>Finish your last split before changing card settings.</Alert>
      )}
      <div className="divide-y divide-black/10">
        {room.agents.map((agent) => (
          <AgentCard
            key={agent.id}
            agent={agent}
            disabled={disabled}
            open={expanded === agent.slug}
            toggle={() => expand(expanded === agent.slug ? null : agent.slug)}
            patch={(changes) => patch(agent.id, changes)}
          />
        ))}
      </div>
      <button
        className="flex items-center text-sm gap-2 mt-6 muted hover:text-red-700"
        onClick={reset}
        disabled={busy}
      >
        <RotateCcw size={15} />
        Reset group
      </button>
    </>
  );
}

export function AgentCard({
  agent,
  share,
  disabled,
  patch,
  open,
  toggle,
}: {
  agent: Agent;
  share?: string;
  disabled: boolean;
  patch: (changes: Changes) => Promise<boolean>;
  open: boolean;
  toggle: () => void;
}) {
  const [editing, edit] = useState(false);
  const mandate = agent.ap2_mandate;
  const perk = agent.perks[0];
  const status = agent.is_frozen
    ? "Card frozen"
    : mandate.frozen
      ? "Auto-pay paused"
      : (perk?.card_label ?? "Private card");
  const language =
    agent.language === "hi-IN"
      ? "Hindi"
      : agent.language === "te-IN"
        ? "Telugu"
        : "English";
  return (
    <article>
      <button
        className="member-row"
        aria-expanded={open}
        onClick={() => {
          toggle();
          edit(false);
        }}
      >
        <Avatar slug={agent.slug} size={44} />
        <span className="grow">
          <span className="font-semibold">{agent.display_name}</span>
          <span className="block text-xs muted mt-0.5">
            {status} ·{" "}
            {share !== undefined
              ? "AP2 " + price(mandate.max_auto_paise)
              : language}
          </span>
        </span>
        {share !== undefined && <strong>{share}</strong>}
        <ChevronDown size={18} className={open ? "rotate-180" : ""} />
      </button>
      {open && (
        <div className="settings">
          <div className="flex items-center gap-2 font-medium">
            {perk ? <CreditCard size={18} /> : <LockKeyhole size={17} />}
            {perk
              ? price(perk.remaining_cap_paise) + " left this month"
              : "Private card"}
          </div>
          <div className="flex justify-between flex-wrap items-center gap-2 py-3">
            <span>Auto-pay limit per bill</span>
            {editing ? (
              <form
                className="flex items-center gap-1"
                onSubmit={async (e) => {
                  e.preventDefault();
                  const value = Number(
                    new FormData(e.currentTarget).get("limit"),
                  );
                  if (await patch({ max_auto_paise: Math.round(value * 100) }))
                    edit(false);
                }}
              >
                ₹
                <input
                  type="number"
                  aria-label={agent.display_name + " auto-pay limit in rupees"}
                  name="limit"
                  required
                  autoFocus
                  inputMode="decimal"
                  min="0"
                  step="0.01"
                  max="21474836.47"
                  className="rounded-lg w-24 p-1.5 bg-white"
                  defaultValue={mandate.max_auto_paise / 100}
                />
                <button
                  className="icon-button small"
                  disabled={disabled}
                  aria-label="Save limit"
                >
                  <Check size={16} />
                </button>
                <button
                  className="icon-button small"
                  type="button"
                  onClick={() => edit(false)}
                  aria-label="Cancel edit"
                >
                  <X size={16} />
                </button>
              </form>
            ) : (
              <button
                className="inline-flex gap-2 items-center font-semibold"
                aria-label={"Edit " + agent.display_name + " limit"}
                onClick={() => edit(true)}
                disabled={disabled}
              >
                {price(mandate.max_auto_paise)} <Pencil size={14} />
              </button>
            )}
          </div>
          {[
            {
              key: "is_shared_with_group",
              label: "Share card offers",
              value: agent.is_shared_with_group,
            },
            { key: "is_frozen", label: "Freeze card", value: agent.is_frozen },
            {
              key: "frozen",
              label: "Pause automatic approvals",
              value: mandate.frozen,
            },
          ].map(({ key, label, value }) => (
            <button
              key={key}
              role="switch"
              className="switch"
              disabled={disabled}
              aria-checked={value}
              onClick={() => patch({ [key]: !value })}
            >
              {label}
              <span aria-hidden="true" />
            </button>
          ))}
        </div>
      )}
    </article>
  );
}
