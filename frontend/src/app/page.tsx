"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUp, LoaderCircle } from "lucide-react";
import { Group } from "@/components/agent-card";
import { Alert, Brand, Dialog } from "@/components/common";
import { HomeHero, HowItWorks } from "@/components/home-hero";
import { Marketplace } from "@/components/marketplace";
import { OrderRunner } from "@/components/order-runner";
import { BillDetails, Bills, Declined } from "@/components/results";
import {
  api,
  ApiError,
  type Job,
  openRoom,
  resetRoom,
  type Result,
  type RoomState,
  run,
  type Slug,
  type Submission,
} from "@/lib/subsplit";

function message(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 409)
      return "A bill is already in progress. Finish it with the original details.";
    if (error.status === 413) return "Choose a file under 10 MB.";
    if (error.status === 415)
      return "This file type isn’t supported. Try a photo or PDF.";
    if ([404, 422, 502].includes(error.status)) return error.message;
  }
  return "We couldn’t reach SubSplit. Check your connection and try again.";
}

const titles = {
  group: "My group",
  reset: "Reset group?",
  split: "Split a bill",
  receipt: "Bill details",
  declined: "Bill unpaid",
  about: "How it works",
};
type View = keyof typeof titles;
const retryKey = (id: string) => "subsplit.retry." + id;

export default function Home() {
  const [state, update] = useState<RoomState | null>(null);
  const [result, show] = useState<Result | null>(null);
  const [selected, select] = useState("");
  const [view, setView] = useState<View | null>(null);
  const [persona, switchTo] = useState<Slug>("you");
  const [draft, setDraft] = useState<Submission | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, warn] = useState("");
  const [retry, setRetry] = useState<Job | null>(null);
  const [attempt, reconnect] = useState(0);
  const [offline, setOffline] = useState(false);
  const locked = useRef(false);

  useEffect(() => {
    let active = true;
    openRoom()
      .then((data) => {
        if (!active) return;
        update(data);
        const saved = sessionStorage.getItem(retryKey(data.room.id));
        const unfinished = data.transactions.find(
          (t) => t.status === "PENDING",
        );
        const requester = data.agents.find(
          (a) => a.id === unfinished?.requested_by_agent_id,
        );
        if (requester) switchTo(requester.slug);
        if (!saved) return;
        const job: Job = JSON.parse(saved);
        if (
          data.transactions.some(
            (t) => t.idempotency_key === job.key && t.status === "PAID",
          )
        ) {
          sessionStorage.removeItem(retryKey(data.room.id));
        } else {
          switchTo(job.requester);
          setRetry(job);
        }
      })
      .catch(() => {
        if (active) setOffline(true);
      });
    return () => {
      active = false;
    };
  }, [attempt]);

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

  const roomId = state?.room.id;
  const pending = state?.transactions.find((t) => t.status === "PENDING");
  const resume = !!retry || !!pending;
  const tx = state?.transactions.find((t) => t.id === selected);

  function open(next: View | null) {
    warn("");
    if (next !== "declined" && next !== "split") setDraft(null);
    setView(next);
  }
  const split = () => open("split");
  const group = () => open("group");

  function send(job: Job) {
    if (!roomId) return;
    const key = retryKey(roomId);
    void action(async () => {
      if (job.input.kind === "run")
        sessionStorage.setItem(key, JSON.stringify(job));
      try {
        const response = await run(roomId, job);
        const snapshot = await api<RoomState>("/" + roomId);
        update(snapshot);
        setDraft(response.status === "REFUSED" ? job.input : null);
        show(response);
        select(response.transaction?.id ?? "");
        setRetry(null);
        sessionStorage.removeItem(key);
        open(response.status === "PAID" ? "receipt" : "declined");
      } catch (error) {
        const latest = await api<RoomState>("/" + roomId).catch(() => null);
        if (latest) update(latest);
        const known = latest?.transactions.find(
          (t) => t.idempotency_key === job.key,
        );
        if (known?.status === "PAID") {
          select(known.id);
          show(null);
          setRetry(null);
          sessionStorage.removeItem(key);
          open("receipt");
          return;
        }
        if (
          (latest && !known) ||
          (error instanceof ApiError && error.status < 500)
        ) {
          setRetry(null);
          sessionStorage.removeItem(key);
        } else setRetry(job);
        throw error;
      }
    });
  }
  function submit(input: Submission) {
    send({
      input,
      requester: persona,
      key: pending?.idempotency_key ?? crypto.randomUUID(),
    });
  }

  function reset() {
    if (!roomId) return;
    void action(async () => {
      const fresh = await resetRoom(roomId);
      sessionStorage.removeItem(retryKey(roomId));
      update(fresh);
      show(null);
      setRetry(null);
      select("");
      switchTo("you");
      open(null);
    });
  }

  function tryAgain() {
    setOffline(false);
    reconnect((n) => n + 1);
  }
  const connectionError =
    "We couldn’t load your group. Check your connection and try again.";
  const connection = offline ? (
    <div className="text-center">
      <p className="text-sm muted mb-4" role="alert">
        {connectionError}
      </p>
      <button className="pill secondary compact" onClick={tryAgain}>
        Reconnect
      </button>
    </div>
  ) : (
    <div
      role="status"
      className="flex justify-center items-center muted gap-2 text-sm"
    >
      <LoaderCircle size={18} className="animate-spin" />
      Loading your group…
    </div>
  );

  return (
    <main>
      <HomeHero
        room={state}
        group={group}
        about={() => open("about")}
        split={split}
        persona={persona}
        change={switchTo}
        resume={resume}
      />
      <section id="marketplace">
        {state ? (
          <Marketplace
            key={state.room.id + "." + state.transactions.length}
            room={state}
            persona={persona}
            submit={submit}
            busy={busy}
            resume={resume}
            split={split}
            error={view ? "" : error}
            clearError={() => warn("")}
          />
        ) : (
          connection
        )}
      </section>
      <section id="bills" className="bills">
        {state ? (
          <Bills
            room={state}
            split={split}
            group={group}
            select={(id) => {
              select(id);
              open("receipt");
            }}
          />
        ) : (
          connection
        )}
      </section>
      <footer>
        <Brand />
        <button onClick={() => open("about")}>How it works</button>
        <a href="#home" aria-label="Back to top" className="icon-button">
          <ArrowUp size={18} />
        </a>
      </footer>
      {view && (
        <Dialog
          title={titles[view]}
          key={view}
          close={() => open(null)}
          locked={busy}
        >
          {view === "about" && <HowItWorks split={split} />}
          {view === "group" &&
            (state ? (
              <Group
                room={state}
                persona={persona}
                busy={busy}
                disabled={busy || resume}
                reset={() => open("reset")}
                patch={(id, delta) =>
                  action(async () =>
                    update(
                      await api<RoomState>(
                        "/" + roomId + "/agents/" + id + "/mandate",
                        "PATCH",
                        delta,
                      ),
                    ),
                  )
                }
              />
            ) : (
              connection
            ))}
          {view === "reset" && (
            <>
              <p className="muted">
                This permanently deletes every bill, balance and card setting
                for {state?.room.name} and starts a new group.
              </p>
              <div className="flex gap-3 mt-6">
                <button
                  className="pill secondary flex-1"
                  disabled={busy}
                  onClick={group}
                >
                  Cancel
                </button>
                <button
                  className="pill danger flex-1"
                  disabled={busy}
                  onClick={reset}
                >
                  Reset group
                </button>
              </div>
            </>
          )}
          {view === "split" &&
            (retry ? (
              <>
                <p className="muted">
                  We lost the connection before we could confirm your bill.
                  Retry to check its status and finish the same split.
                </p>
                {retry.input.kind === "run" && (
                  <p className="my-4 font-medium wrap-anywhere">
                    {retry.input.prompt}
                  </p>
                )}
                {error && <Alert>{error}</Alert>}
                <button
                  className="pill primary mt-5 w-full"
                  disabled={busy}
                  onClick={() => send(retry)}
                >
                  {busy ? "Checking bill…" : "Retry split"}
                </button>
              </>
            ) : (
              <OrderRunner
                busy={busy}
                submit={submit}
                draft={draft}
                error={offline ? connectionError : error}
                connected={!!state}
                reconnect={offline ? tryAgain : undefined}
                pending={!!pending}
                persona={persona}
              />
            ))}
          {view === "declined" && result && (
            <Declined result={result} group={group} edit={split} />
          )}
          {view === "receipt" && tx && state && (
            <BillDetails
              room={state}
              tx={tx}
              result={result}
              busy={busy}
              confirm={(id, settle) =>
                action(async () =>
                  update(
                    await api<RoomState>(
                      "/" +
                        roomId +
                        "/splits/" +
                        id +
                        "/confirm?settle=" +
                        settle,
                      "POST",
                    ),
                  ),
                )
              }
            />
          )}
          {error && view !== "split" && <Alert>{error}</Alert>}
        </Dialog>
      )}
    </main>
  );
}
