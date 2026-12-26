import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  ChevronDown,
  LoaderCircle,
  Mic,
  Paperclip,
  Square,
} from "lucide-react";
import { names, type Slug } from "@/lib/subsplit";
import type { Media } from "@/lib/chat";
import { Alert, Avatar } from "./common";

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

  const label = listening
    ? "Stop and send voice order"
    : "Record voice order with Dictate";
  return (
    <button
      className={"icon-button " + (listening ? "danger animate-pulse" : "")}
      disabled={disabled || starting}
      type="button"
      onClick={record}
      aria-label={label}
      title={label}
    >
      {listening ? (
        <Square size={16} fill="currentColor" />
      ) : starting ? (
        <LoaderCircle className="animate-spin" size={18} />
      ) : (
        <Mic size={19} />
      )}
    </button>
  );
}

export function Composer({
  disabled,
  busy,
  send,
  group,
  people,
  followUp,
}: {
  disabled: boolean;
  busy: boolean;
  send: (text: string, media?: Media) => void;
  group: () => void;
  people: Slug[];
  followUp: boolean;
}) {
  const [prompt, setPrompt] = useState("");
  const [error, warn] = useState("");
  const [recording, record] = useState(false);
  const upload = useRef<HTMLInputElement>(null);
  const submit = () => {
    if (!prompt.trim() || disabled || recording) return;
    send(prompt.trim());
    setPrompt("");
    warn("");
  };
  function media(kind: Media["kind"], file: File) {
    if (file.size > 10 * 1024 * 1024) {
      warn("Choose a file under 10 MB.");
      return;
    }
    warn("");
    send(kind === "voice" ? "Voice order" : "Receipt · " + file.name, {
      kind,
      file,
    });
  }
  return (
    <form
      className="composer"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <textarea
        rows={1}
        maxLength={4000}
        aria-label="Message SubSplit"
        placeholder={
          recording
            ? "Listening… tap stop to send"
            : followUp
              ? "Reply to SubSplit…"
              : "What are we splitting today?"
        }
        value={prompt}
        readOnly={recording}
        onChange={(e) => setPrompt(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            submit();
          }
        }}
      />
      <div className="tools">
        <input
          ref={upload}
          type="file"
          className="hidden"
          accept="image/png,image/jpeg,image/webp,application/pdf"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) media("receipt", file);
            e.target.value = "";
          }}
        />
        <button
          type="button"
          className="icon-button"
          disabled={disabled || recording}
          aria-label="Upload receipt or PDF"
          title="Scan a receipt or PDF with Document AI"
          onClick={() => upload.current?.click()}
        >
          <Paperclip size={19} />
        </button>
        <VoiceInput
          disabled={disabled}
          setRecording={record}
          onError={warn}
          onFile={(file) => media("voice", file)}
        />
        <button
          type="button"
          className="composer-group"
          onClick={group}
          aria-label="Group and card settings"
          title={people.map((s) => names[s]).join(", ")}
        >
          <span className="stack">
            {people.map((slug) => (
              <Avatar key={slug} size={25} slug={slug} />
            ))}
          </span>
          {people.length} sharing <ChevronDown size={14} />
        </button>
        <button
          className="send"
          aria-label="Send message"
          disabled={disabled || recording || !prompt.trim()}
        >
          {busy ? (
            <LoaderCircle size={20} className="animate-spin" />
          ) : (
            <ArrowUp size={23} />
          )}
        </button>
      </div>
      {error && <Alert>{error}</Alert>}
    </form>
  );
}
