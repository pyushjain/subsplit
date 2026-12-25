"use client";

import { useEffect, useRef, useState } from "react";
import { LoaderCircle, RotateCcw, Split } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AgentCard } from "@/components/agent-card";
import { OrderRunner } from "@/components/order-runner";
import { Results } from "@/components/results";
import {
  api,
  ApiError,
  Job,
  openRoom,
  resetRoom,
  Result,
  RoomState,
  run,
  Slug,
  Submission,
} from "@/lib/subsplit";

function message(error: unknown) {
  return error instanceof ApiError
    ? error.message
    : "Couldn’t reach SubSplit. Check your connection and API server.";
}

export default function Home() {
  const [state, update] = useState<RoomState | null>(null);
  const [result, show] = useState<Result | null>(null);
  const [selected, select] = useState("");
  const [persona, switchTo] = useState<Slug>("you");
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, warn] = useState("");
  const [retry, setRetry] = useState<Job | null>(null);
  const locked = useRef(false);

  useEffect(() => {
    let active = true;
    openRoom()
      .then((data) => {
        if (!active) return;
        update(data);
        const pending = sessionStorage.getItem(
          "subsplit.retry." + data.room.id,
        );
        if (pending) {
          const job: Job = JSON.parse(pending);
          if (
            !data.transactions.some(
              (t) => t.idempotency_key === job.key && t.status === "PAID",
            )
          )
            setRetry(job);
        }
      })
      .catch((err) => {
        if (active) warn(message(err));
      });
    return () => {
      active = false;
    };
  }, []);

  async function action(task: () => Promise<void>) {
    if (locked.current) return false;
    locked.current = true;
    setBusy(true);
    warn("");
    try {
      await task();
      return true;
    } catch (error) {
      warn(message(error));
      return false;
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }

  if (!state)
    return (
      <main className="grid min-h-dvh place-content-center gap-4 p-6 text-center">
        <h1 className="text-xl font-semibold">SubSplit</h1>
        {error ? (
          <>
            <p role="alert">{error}</p>
            <Button onClick={() => location.reload()}>Reconnect</Button>
          </>
        ) : (
          <span role="status">Connecting to your room…</span>
        )}
      </main>
    );

  const room = state.room;
  const storage = "subsplit.retry." + room.id;
  const disabled = busy || recording;
  const pending = state.transactions.find((t) => t.status === "PENDING");
  function send(job: Job) {
    return action(async () => {
      if (job.input.kind === "run")
        sessionStorage.setItem(storage, JSON.stringify(job));
      try {
        const response = await run(room.id, job);
        const snapshot = await api<RoomState>("/" + room.id);
        update(snapshot);
        show(response);
        select(response.transaction?.id ?? "");
        setRetry(null);
        sessionStorage.removeItem(storage);
      } catch (error) {
        const latest = await api<RoomState>("/" + room.id).catch(() => null);
        if (latest) update(latest);
        const known = latest?.transactions.find(
          (t) => t.idempotency_key === job.key,
        );
        if (known?.status === "PAID") {
          select(known.id);
          show(null);
          setRetry(null);
          sessionStorage.removeItem(storage);
          return;
        }
        if (
          (latest && !known) ||
          (error instanceof ApiError && error.status < 500)
        ) {
          setRetry(null);
          sessionStorage.removeItem(storage);
        } else setRetry(job);
        throw error;
      }
    });
  }
  function submit(input: Submission) {
    void send({
      input,
      requester: persona,
      key: pending?.idempotency_key ?? crypto.randomUUID(),
    });
  }
  function reset() {
    if (
      !window.confirm(
        "Delete this sandbox room, including every order and split?",
      )
    )
      return;
    void action(async () => {
      const fresh = await resetRoom(room.id);
      sessionStorage.removeItem(storage);
      update(fresh);
      show(null);
      setRetry(null);
      select("");
      switchTo("you");
    });
  }

  return (
    <>
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-4 py-4 sm:px-6">
          <span className="grid size-9 place-items-center rounded-xl bg-teal-800 text-white">
            <Split size={21} />
          </span>
          <span className="text-xl font-bold tracking-tight">SubSplit</span>
          <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800">
            Sandbox
          </span>
          <Button
            className="ml-auto"
            variant="ghost"
            disabled={disabled}
            onClick={reset}
          >
            <RotateCcw />
            Reset room
          </Button>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl space-y-5 px-4 py-6 sm:px-6 sm:py-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              {room.name}
            </h1>
            <p className="mt-1 text-sm text-slate-500">
              Four money agents · Individual encrypted vaults
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="text-slate-600">Order as</span>
            <div
              className="flex rounded-xl border bg-white p-1"
              role="group"
              aria-label="Persona"
            >
              {state.agents.map((a) => (
                <Button
                  key={a.slug}
                  size="sm"
                  variant="ghost"
                  disabled={disabled || !!retry}
                  aria-pressed={persona === a.slug}
                  onClick={() => switchTo(a.slug)}
                  className={
                    persona === a.slug
                      ? "bg-teal-800 text-white hover:bg-teal-800 hover:text-white"
                      : ""
                  }
                >
                  {a.display_name}
                </Button>
              ))}
            </div>
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {state.agents.map((a) => (
            <AgentCard
              key={a.id}
              agent={a}
              active={persona === a.slug}
              disabled={disabled || !!retry}
              patch={(delta) =>
                action(async () =>
                  update(
                    await api<RoomState>(
                      "/" + room.id + "/agents/" + a.id + "/mandate",
                      "PATCH",
                      delta,
                    ),
                  ),
                )
              }
            />
          ))}
        </div>
        {(error || retry || pending) && (
          <div
            role="alert"
            className="flex flex-wrap items-center gap-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950"
          >
            {error || "An order was interrupted."}
            {retry ? (
              <Button
                variant="outline"
                disabled={disabled}
                onClick={() => send(retry)}
              >
                Retry same order
              </Button>
            ) : pending ? (
              "Resubmit the original input as the same persona to finish checkout."
            ) : null}
          </div>
        )}
        {busy && (
          <div
            role="status"
            className="flex items-center gap-2 text-sm text-teal-800"
          >
            <LoaderCircle className="animate-spin" size={16} />
            Working with your agents…
          </div>
        )}
        <OrderRunner
          key={room.id}
          busy={busy || !!retry}
          setRecording={setRecording}
          submit={submit}
        />
        <Results
          room={state}
          result={result}
          busy={disabled}
          selected={selected}
          select={select}
          confirm={(id, settle) =>
            action(async () =>
              update(
                await api<RoomState>(
                  "/" + room.id + "/splits/" + id + "/confirm?settle=" + settle,
                  "POST",
                ),
              ),
            )
          }
        />
      </main>
    </>
  );
}
