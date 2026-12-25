import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Check,
  FileUp,
  IndianRupee,
  LoaderCircle,
  MessageSquareText,
  Mic,
  ScanLine,
  Square,
  X,
} from "lucide-react";
import { names, price, type Slug, type Submission } from "@/lib/subsplit";
import { Alert, Avatar } from "./common";

const modes = [
  { id: "amount", title: "Amount", icon: IndianRupee },
  { id: "text", title: "Text", icon: MessageSquareText },
  { id: "receipt", title: "Upload", icon: ScanLine },
  { id: "voice", title: "Voice", icon: Mic },
] as const;
const friends = Object.keys(names) as Slug[];
const examples = [
  "Zomato ₹2,000 for all 4",
  "Book Dune for 3 members",
  "Order ₹2,000 biryani for all 4",
  "Airport cab for all 4",
  "Zomato ₹1,200 for You, Bobby, Priya",
];

function VoiceInput({
  disabled,
  onFile,
  onError,
  setRecording,
}: {
  disabled: boolean;
  onFile: (file: File) => void;
  onError: (message: string) => void;
  setRecording: (active: boolean) => void;
}) {
  const [starting, start] = useState(false);
  const [listening, listen] = useState(false);
  const recorder = useRef<MediaRecorder | null>(null);
  const active = useRef(false);
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      const current = recorder.current;
      if (current) {
        current.onstop = null;
        current.stream.getTracks().forEach((t) => t.stop());
      }
    };
  }, []);

  async function record() {
    if (recorder.current?.state === "recording") {
      recorder.current.stop();
      return;
    }
    let stream: MediaStream | undefined;
    start(true);
    setRecording(true);
    onError("");
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!active.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const mimeType = [
        "audio/webm;codecs=opus",
        "audio/mp4",
        "audio/ogg;codecs=opus",
      ].find((type) => MediaRecorder.isTypeSupported(type));
      if (!mimeType) throw new Error("Audio format unavailable");
      const mic = new MediaRecorder(stream, { mimeType });
      recorder.current = mic;
      const chunks: Blob[] = [];
      mic.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      const timer = window.setTimeout(() => {
        if (mic.state === "recording") mic.stop();
      }, 28500);
      mic.onstop = () => {
        clearTimeout(timer);
        mic.stream.getTracks().forEach((t) => t.stop());
        listen(false);
        setRecording(false);
        recorder.current = null;
        if (chunks.length)
          onFile(new File(chunks, "voice", { type: mimeType.split(";")[0] }));
        else onError("No audio recorded. Try again.");
      };
      mic.start();
      listen(true);
    } catch {
      stream?.getTracks().forEach((t) => t.stop());
      setRecording(false);
      onError(
        "We couldn’t access your microphone. Check your browser permissions or type the bill instead.",
      );
    } finally {
      start(false);
    }
  }

  return (
    <div className="text-center my-6">
      <p className="text-sm muted text-balance mb-4" role="status">
        {listening
          ? "Listening… Recording stops after 28 seconds."
          : "Say the amount and who’s sharing, like “Zomato, two thousand rupees for everyone.”"}
      </p>
      <button
        className={"pill " + (listening ? "danger" : "secondary")}
        disabled={disabled || starting}
        type="button"
        onClick={record}
      >
        {listening ? (
          <>
            <Square size={17} /> Stop recording
          </>
        ) : (
          <>
            <Mic size={18} /> {starting ? "Starting…" : "Record"}
          </>
        )}
      </button>
    </div>
  );
}

export function OrderRunner({
  busy,
  submit,
  draft,
  connected,
  error,
  reconnect,
  pending,
  persona,
}: {
  busy: boolean;
  submit: (input: Submission) => void;
  draft: Submission | null;
  connected: boolean;
  error: string;
  reconnect?: () => void;
  pending: boolean;
  persona: Slug;
}) {
  const [mode, setMode] = useState<(typeof modes)[number]["id"]>(
    draft?.kind === "run" ? "text" : (draft?.kind ?? "amount"),
  );
  const [recording, setRecording] = useState(false);
  const [merchant, setMerchant] = useState("Zomato");
  const [amount, setAmount] = useState("2000");
  const [prompt, setPrompt] = useState(
    draft?.kind === "run" ? draft.prompt : examples[0],
  );
  const [shared, setShared] = useState(draft?.participants ?? friends);
  const [file, setFile] = useState<File | null>(
    draft && draft.kind !== "run" ? draft.file : null,
  );
  const [problem, warn] = useState("");
  const upload = useRef<HTMLInputElement>(null);
  const paise = Math.round(Number(amount) * 100);
  const invalidAmount =
    paise <= 0 || paise > 2147483647 || !Number.isFinite(paise);
  const participants = shared.length === friends.length ? undefined : shared;
  const chooseFriends = mode === "amount" || mode === "receipt";
  const disabled = busy || recording;
  const missing =
    mode === "amount"
      ? invalidAmount
      : mode === "text"
        ? !prompt.trim()
        : !file;

  function send() {
    if (disabled || missing || !connected) return;
    if (mode === "amount")
      submit({
        kind: "run",
        prompt:
          merchant +
          " " +
          price(paise) +
          " for " +
          (participants
            ? participants.map((slug) => names[slug]).join(", ")
            : "all 4"),
        participants,
      });
    else if (mode === "text") submit({ kind: "run", prompt: prompt.trim() });
    else if (file)
      submit({
        kind: mode,
        file,
        participants: mode === "receipt" ? participants : undefined,
      });
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        send();
      }}
    >
      {pending && (
        <Alert>
          Submit the original bill again with the same total and friends to
          finish the split.
        </Alert>
      )}
      <div className="modes" role="group" aria-label="Add a bill by">
        {modes.map(({ id, title, icon: Icon }) => (
          <button
            type="button"
            key={id}
            aria-pressed={mode === id}
            disabled={disabled}
            onClick={() => {
              if (id === mode) return;
              setMode(id);
              setFile(null);
              warn("");
            }}
          >
            <Icon size={17} />
            {title}
          </button>
        ))}
      </div>
      {mode === "amount" ? (
        <div className="text-center mt-6">
          <label className="muted text-sm font-medium" htmlFor="amount">
            Bill total
          </label>
          <select
            className="block mx-auto mt-2 px-3 py-2 bg-stone-100 rounded-xl text-sm"
            aria-label="Merchant"
            value={merchant}
            disabled={disabled}
            onChange={(e) => setMerchant(e.target.value)}
          >
            <option>Zomato</option>
            <option>Swiggy</option>
            <option value="Best">Best price across marketplace · food</option>
            <option>Blinkit</option>
            <option>District</option>
            <option>Travel</option>
          </select>
          <div className="amount-field">
            <span>₹</span>
            <input
              id="amount"
              inputMode="decimal"
              placeholder="0"
              disabled={disabled}
              value={amount}
              autoComplete="off"
              style={{
                width: Math.max(1, amount.length) + "ch",
                fontSize: amount.length > 8 ? "0.74em" : undefined,
              }}
              onFocus={(e) => e.target.select()}
              onChange={(e) => {
                const cleaned = e.target.value.replaceAll(",", "");
                if (/^\d{0,8}(\.\d{0,2})?$/.test(cleaned)) setAmount(cleaned);
              }}
            />
          </div>
          {invalidAmount && amount && (
            <p className="text-xs text-red-700">
              Enter ₹0.01 to ₹2,14,74,836.47
            </p>
          )}
          <div className="flex justify-center gap-2 mt-2">
            {["1200", "2000", "3400"].map((value) => (
              <button
                type="button"
                className="preset"
                key={value}
                disabled={disabled}
                aria-pressed={amount === value}
                onClick={() => setAmount(value)}
              >
                {price(Number(value) * 100)}
              </button>
            ))}
          </div>
        </div>
      ) : mode === "text" ? (
        <div className="my-5">
          <label htmlFor="description" className="text-sm font-medium">
            Describe the bill and who’s sharing
          </label>
          <textarea
            className="text-field w-full mt-2"
            id="description"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            disabled={disabled}
            rows={2}
            maxLength={4000}
            placeholder="Zomato ₹2,000 for everyone"
          />
          <p className="muted text-sm mt-4 mb-2">Try an example</p>
          <div className="flex gap-2 flex-wrap">
            {examples.map((text) => (
              <button
                key={text}
                type="button"
                className="preset"
                disabled={disabled}
                onClick={() => setPrompt(text)}
              >
                {text}
              </button>
            ))}
          </div>
        </div>
      ) : file ? (
        <div className="file-preview">
          {mode === "voice" ? <Mic size={19} /> : <FileUp size={19} />}
          <span className="truncate grow">
            {mode === "voice" ? "Recording ready" : file.name}
          </span>
          <button
            type="button"
            className="icon-button"
            aria-label="Remove file"
            disabled={disabled}
            onClick={() => setFile(null)}
          >
            <X size={17} />
          </button>
        </div>
      ) : mode === "receipt" ? (
        <>
          <button
            className="upload-area"
            type="button"
            disabled={disabled}
            onClick={() => upload.current?.click()}
          >
            <FileUp size={26} /> Upload a sample bill
            <span className="text-xs muted">
              JPG, PNG, WebP or PDF up to 10 MB
            </span>
          </button>
          <input
            type="file"
            hidden
            ref={upload}
            accept="image/jpeg,image/png,image/webp,application/pdf"
            onChange={(event) => {
              const receipt = event.target.files?.[0];
              event.target.value = "";
              if (!receipt) return;
              if (receipt.size > 10 * 1024 * 1024)
                return warn("Choose a receipt under 10 MB.");
              if (!receipt.size)
                return warn("This file is empty. Choose another receipt.");
              warn("");
              setFile(receipt);
            }}
          />
        </>
      ) : (
        <VoiceInput
          disabled={busy}
          onFile={setFile}
          onError={warn}
          setRecording={setRecording}
        />
      )}
      {chooseFriends && (
        <fieldset className="mt-7">
          <legend className="font-medium text-sm">Who’s sharing?</legend>
          <div className="grid grid-cols-4 mt-3 gap-2">
            {friends.map((slug) => {
              const selected = shared.includes(slug);
              return (
                <button
                  className="friend"
                  key={slug}
                  type="button"
                  aria-pressed={selected}
                  disabled={disabled || (selected && shared.length === 1)}
                  onClick={() =>
                    setShared(
                      friends.filter((s) =>
                        s === slug ? !selected : shared.includes(s),
                      ),
                    )
                  }
                >
                  <span className="relative flex">
                    <Avatar slug={slug} size={48} />
                    {selected && (
                      <span className="tick">
                        <Check size={12} strokeWidth={3} />
                      </span>
                    )}
                  </span>
                  {names[slug]}
                </button>
              );
            })}
          </div>
        </fieldset>
      )}
      {(mode === "voice" || mode === "receipt") && (
        <p className="demo-note mt-5">
          Use sample data only.{" "}
          {mode === "voice"
            ? "Audio is sent to Sarvam for transcription."
            : "Receipts are sent to Sarvam to read the total."}
        </p>
      )}
      {problem && <Alert>{problem}</Alert>}
      {error && <Alert>{error}</Alert>}
      {reconnect ? (
        <button
          type="button"
          className="pill secondary w-full mt-3"
          onClick={reconnect}
        >
          Reconnect
        </button>
      ) : (
        <button
          className="pill primary w-full mt-6"
          type="submit"
          disabled={disabled || missing || !connected}
        >
          {busy || !connected ? (
            <>
              <LoaderCircle className="animate-spin" size={19} />
              {busy ? "Checking offers and splitting…" : "Connecting…"}
            </>
          ) : (
            <>
              Split{" "}
              {mode === "amount" && !invalidAmount ? price(paise) : "bill"}{" "}
              <ArrowRight size={19} />
            </>
          )}
        </button>
      )}
      <p className="demo-note mt-3">
        {persona === "you" ? "Demo payment" : "Demo as " + names[persona]} · No
        money moves
      </p>
    </form>
  );
}
