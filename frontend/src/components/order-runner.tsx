import { useEffect, useRef, useState } from "react";
import { ArrowRight, FileUp, LoaderCircle, Mic, Square } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Submission } from "@/lib/subsplit";

const presets = [
  "Zomato ₹2,000 for all 4",
  "Zomato ₹3,400 for all 4",
  "Zomato ₹1,200 for You, Bobby, Priya",
];

export function OrderRunner({
  busy,
  submit,
  setRecording,
}: {
  busy: boolean;
  submit: (input: Submission) => void;
  setRecording: (active: boolean) => void;
}) {
  const [prompt, setPrompt] = useState(presets[0]);
  const [listening, listen] = useState(false);
  const [error, warn] = useState("");
  const [starting, start] = useState(false);
  const upload = useRef<HTMLInputElement>(null);
  const recorder = useRef<MediaRecorder | null>(null);

  useEffect(
    () => () => {
      const current = recorder.current;
      if (current) {
        current.onstop = null;
        current.stream.getTracks().forEach((t) => t.stop());
      }
    },
    [],
  );

  async function record() {
    if (recorder.current?.state === "recording") {
      recorder.current.stop();
      return;
    }
    let stream: MediaStream | undefined;
    start(true);
    setRecording(true);
    warn("");
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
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
          submit({
            kind: "voice",
            file: new File(chunks, "voice", { type: mimeType.split(";")[0] }),
          });
        else warn("No audio recorded. Try again.");
      };
      mic.start();
      listen(true);
    } catch {
      stream?.getTracks().forEach((t) => t.stop());
      setRecording(false);
      warn(
        "Microphone unavailable. Allow microphone access on localhost or HTTPS.",
      );
    } finally {
      start(false);
    }
  }
  function send(value: string) {
    warn("");
    setPrompt(value);
    submit({ kind: "run", prompt: value.trim() });
  }
  const disabled = busy || listening || starting;
  return (
    <section className="panel p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-semibold">New order</h2>
        <div className="flex gap-2">
          <Button
            variant="outline"
            disabled={busy || starting}
            onClick={record}
            className={listening ? "text-red-700" : ""}
          >
            {listening ? (
              <>
                <Square />
                Stop &amp; send
              </>
            ) : (
              <>
                <Mic />
                Record
              </>
            )}
          </Button>
          <Button
            variant="outline"
            disabled={disabled}
            onClick={() => upload.current?.click()}
          >
            <FileUp />
            Upload bill
          </Button>
          <input
            hidden
            type="file"
            ref={upload}
            accept="image/jpeg,image/png,image/webp,application/pdf"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              if (file.size > 10 * 1024 * 1024) {
                warn("Upload a file under 10 MiB.");
                return;
              }
              warn("");
              submit({ kind: "receipt", file });
            }}
          />
        </div>
      </div>
      <form
        className="my-4 flex flex-col gap-2 sm:flex-row"
        onSubmit={(e) => {
          e.preventDefault();
          send(prompt);
        }}
      >
        <input
          disabled={disabled}
          className="min-w-0 grow rounded-lg border border-slate-300 px-3 py-2.5 focus:outline-teal-600"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          aria-label="Order"
          maxLength={4000}
          placeholder="Merchant, total and friends"
        />
        <Button
          className="h-11 bg-teal-800 px-5 hover:bg-teal-900"
          type="submit"
          disabled={disabled || !prompt.trim()}
        >
          {busy ? <LoaderCircle className="animate-spin" /> : null}Run order
          <ArrowRight />
        </Button>
      </form>
      {listening && (
        <p role="status" className="mb-3 text-sm text-red-700">
          Recording… Sending automatically after 28 seconds.
        </p>
      )}
      {error && (
        <p role="alert" className="mb-3 text-sm text-red-700">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="text-slate-500">Quick runs</span>
        {presets.map((value) => (
          <button
            key={value}
            disabled={disabled}
            className="rounded-full border px-3 py-1.5 text-slate-700 hover:bg-slate-50"
            onClick={() => send(value)}
          >
            {value}
          </button>
        ))}
      </div>
    </section>
  );
}
