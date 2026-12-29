import {
  ApiError,
  base,
  type Comparison,
  type Line,
  type Preview,
  type Product,
  type Result,
  type RoomState,
  type Selection,
  type Slug,
} from "./subsplit";

export type Shares = Partial<Record<Slug, number>>;
export type SplitPlan = {
  basis: "percentage" | "amount" | "item";
  portions: { owners: Slug[]; units: number; item: string }[];
  remaining: boolean;
};

type FollowUp = {
  kind: "catalog" | "bill" | "split_bill";
  message: string;
  question: string;
  participants: Slug[];
  merchant: string | null;
  quantity: number | null;
  options: string[];
};
export type RequestBody = {
  message: string;
  requested_by_slug: Slug;
  mode: "chat" | "preview" | "checkout";
  idempotency_key: string;
  cart?: Selection[];
  active_merchant?: string;
  participant_slugs?: Slug[];
  custom_shares_paise?: Shares;
  max_net_paise?: number;
  context?:
    FollowUp | { kind: "split"; plan?: SplitPlan; instruction?: string };
};
export type Media = { kind: "voice" | "receipt"; file: File };
export type Panel = Pick<RoomState, "agents" | "balances"> & {
  split_plan?: SplitPlan | null;
  shows?: Pick<Product, "sku" | "name" | "detail" | "price_paise">[];
  follow_up?: FollowUp | null;
  message: string;
  merchant: string | null;
  active_merchant: string | null;
  gross_paise: number;
  best_quote: Comparison | null;
  cart: Line[];
  participants: Slug[];
  shares_paise: Shares;
};
export type Block =
  | { type: "catalog_picker"; catalogs: Record<string, Product[]> }
  | { type: "seat_selector"; product: Product; selected: string[] }
  | { type: "offer_comparison"; preview: Preview }
  | { type: "split_editor"; shares: Shares; custom: boolean }
  | { type: "receipt_card"; result: Result };
export type AppWidget = {
  merchant: string;
  resource: string;
  title: string;
  data: object;
};
export type AgentStep = {
  id: string;
  phase: string;
  actor: string;
  label: string;
  status: "running" | "done" | "error";
  detail?: string;
  latency_ms?: number;
};
type StreamEvent =
  | { kind: "step"; data: AgentStep }
  | { kind: "assistant_delta"; data: { text: string } }
  | { kind: "ui_block"; data: Block }
  | { kind: "side_panel"; data: Panel }
  | { kind: "mcp_widget"; data: AppWidget }
  | { kind: "error"; data: { message: string; retryable: boolean } }
  | {
      kind: "done";
      data: { status: "PREVIEW" | "PAID" | "REFUSED" | "ERROR" };
    };

export type Turn = {
  id: string;
  user: string;
  persona: Slug;
  reply: string;
  steps: AgentStep[];
  blocks: Block[];
  widget?: AppWidget;
  panel?: Panel;
  error?: string;
  finished?: boolean;
};
export function applyEvent(turn: Turn, event: StreamEvent): Turn {
  switch (event.kind) {
    case "assistant_delta":
      return { ...turn, reply: turn.reply + event.data.text };
    case "step": {
      const steps = turn.steps.slice();
      const index = steps.findIndex((step) => step.id === event.data.id);
      steps[index < 0 ? steps.length : index] = event.data;
      return { ...turn, steps };
    }
    case "ui_block":
      return { ...turn, blocks: [...turn.blocks, event.data] };
    case "side_panel":
      return { ...turn, panel: event.data };
    case "mcp_widget":
      return { ...turn, widget: event.data };
    case "error":
      return { ...turn, error: event.data.message };
    case "done":
      return { ...turn, finished: true };
    default:
      return turn;
  }
}

// The receipt is authoritative even if refreshing the room afterwards fails.
export function recordPayment(room: RoomState, result: Result): RoomState {
  const tx = result.transaction;
  if (!tx || tx.status !== "PAID") return room;
  return {
    ...room,
    transactions: [...room.transactions.filter((t) => t.id !== tx.id), tx],
    splits: [
      ...room.splits.filter((s) => s.transaction_id !== tx.id),
      ...result.splits,
    ],
    agent_events: [
      ...room.agent_events.filter((e) => e.transaction_id !== tx.id),
      ...result.agent_events,
    ],
  };
}

export async function streamTurn(
  room: string,
  body: RequestBody,
  receive: (event: StreamEvent) => void,
  media?: Media,
) {
  const form = new FormData();
  if (media) {
    form.set("file", media.file);
    form.set("requested_by_slug", body.requested_by_slug);
    form.set("idempotency_key", body.idempotency_key);
    if (body.context) form.set("context", JSON.stringify(body.context));
    body.participant_slugs?.forEach((s) => form.append("participant_slugs", s));
  }
  const res = await fetch(
    base + "/" + room + "/chat/stream" + (media ? "/" + media.kind : ""),
    {
      method: "POST",
      headers: media ? undefined : { "Content-Type": "application/json" },
      body: media ? form : JSON.stringify(body),
      signal: AbortSignal.timeout(150000),
    },
  );
  if (!res.ok || !res.body) {
    const problem = await res.json().catch(() => null);
    throw new ApiError(
      res.status,
      typeof problem?.detail === "string"
        ? problem.detail
        : "Couldn’t start this turn. Check your message and try again.",
    );
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) throw new Error("Incomplete stream");
      buffer = (buffer + value).replace(/\r\n/g, "\n");
      let end;
      while ((end = buffer.indexOf("\n\n")) !== -1) {
        const frame = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        const kind = frame.match(/^event: (.+)$/m)?.[1];
        const raw = frame.match(/^data: (.+)$/m)?.[1];
        if (!kind || !raw) continue;
        const event = { kind, data: JSON.parse(raw) } as StreamEvent;
        receive(event);
        if (event.kind === "done") return event.data.status;
      }
    }
  } finally {
    await reader.cancel();
  }
}

export function selections(lines: Line[]): Selection[] {
  return lines.map(({ sku, quantity, seats }) => ({ sku, quantity, seats }));
}

export function quoteInput(panel: Panel) {
  return {
    message: panel.message,
    participant_slugs: panel.participants,
    cart: selections(panel.cart),
    active_merchant: panel.active_merchant ?? undefined,
  };
}

export function runnerUp(best: Comparison, choices: Comparison[]) {
  return choices.find((c) => !c.blocked && c.merchant !== best.merchant);
}
