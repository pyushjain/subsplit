export type Slug = "you" | "bobby" | "priya" | "arjun";
export const names: Record<Slug, string> = {
  you: "You",
  bobby: "Bobby",
  priya: "Priya",
  arjun: "Arjun",
};
export type Agent = {
  id: string;
  slug: Slug;
  display_name: string;
  language: string;
  ap2_mandate: { max_auto_paise: number; frozen: boolean };
  is_frozen: boolean;
  is_shared_with_group: boolean;
  perks: { card_label: string; remaining_cap_paise: number }[];
};
export type Transaction = {
  id: string;
  created_at: string;
  requested_by_agent_id: string;
  merchant: string;
  payer_agent_id: string;
  discount_paise: number;
  net_paise: number;
  gross_paise: number;
  idempotency_key: string;
  status: "PENDING" | "PAID" | "FAILED";
};
export type Split = {
  id: string;
  transaction_id: string;
  agent_id: string;
  share_paise: number;
  is_payer: boolean;
  prism_verdict: "AUTO_APPROVED" | "FLAGGED" | "DISPUTED";
  prism_confidence: number | null;
  prism_reason: string | null;
  status: "PENDING" | "CONFIRMED" | "SETTLED";
};
export type Step = {
  transaction_id: string | null;
  step_order: number;
  actor: Slug;
  event_type: string;
  latency_ms: number;
  payload: Record<string, string | number | boolean | null>;
};
export type RoomState = {
  room: { id: string; name: string };
  agents: Agent[];
  transactions: Transaction[];
  splits: Split[];
  balances: { debtor: Slug; creditor: Slug; amount_paise: number }[];
  agent_events: Step[];
};
export type Result = {
  status: "PAID" | "REFUSED";
  transaction: Transaction | null;
  agent_events: Step[];
  audio_base64: string | null;
  reason: string | null;
};
export type Submission = (
  { kind: "run"; prompt: string } | { kind: "voice" | "receipt"; file: File }
) & { participants?: Slug[] };
export type Job = { input: Submission; requester: Slug; key: string };
export const price = (paise: number) =>
  "₹" +
  (paise / 100).toLocaleString("en-IN", {
    minimumFractionDigits: paise % 100 ? 2 : 0,
    maximumFractionDigits: 2,
  });

const base =
  (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(
    /\/$/,
    "",
  ) + "/api/rooms";
const storageKey = "subsplit.room_id";
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export function api(path: string, method: "DELETE"): Promise<void>;
export function api<T>(
  path: string,
  method?: "GET" | "POST" | "PATCH",
  data?: FormData | object,
): Promise<T>;
export async function api(
  path: string,
  method = "GET",
  data?: FormData | object,
): Promise<unknown> {
  const response = await fetch(base + path, {
    method,
    cache: "no-store",
    headers:
      data && !(data instanceof FormData)
        ? { "Content-Type": "application/json" }
        : undefined,
    body: data instanceof FormData ? data : JSON.stringify(data),
    signal: AbortSignal.timeout(120000),
  });
  if (!response.ok) {
    const problem = await response.json().catch(() => null);
    throw new ApiError(
      response.status,
      typeof problem?.detail === "string"
        ? problem.detail
        : "Request failed (" + response.status + ").",
    );
  }
  return response.status === 204 ? undefined : response.json();
}

async function loadRoom() {
  const stored = localStorage.getItem(storageKey);
  if (stored && /^[0-9a-f-]{36}$/i.test(stored)) {
    try {
      return await api<RoomState>("/" + stored);
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 404)) throw error;
    }
  }
  const state = await api<RoomState>("", "POST");
  localStorage.setItem(storageKey, state.room.id);
  return state;
}

let loading: Promise<RoomState> | undefined;
export function openRoom() {
  // Coalesce concurrent mounts, including React Strict Mode in development.
  return (loading ??= loadRoom().finally(() => {
    loading = undefined;
  }));
}

export async function resetRoom(id: string) {
  await api("/" + id, "DELETE");
  localStorage.removeItem(storageKey);
  return openRoom();
}

export function run(id: string, job: Job) {
  const options = {
    requested_by_slug: job.requester,
    idempotency_key: job.key,
  };
  const path = "/" + id + "/orders/" + job.input.kind;
  if (job.input.kind === "run")
    return api<Result>(path, "POST", {
      ...options,
      prompt: job.input.prompt,
      participant_slugs: job.input.participants,
    });
  const form = new FormData();
  for (const [key, value] of Object.entries(options)) form.set(key, value);
  for (const slug of job.input.participants ?? [])
    form.append("participant_slugs", slug);
  form.set("file", job.input.file);
  return api<Result>(path, "POST", form);
}
