import { useEffect, useRef, type ReactNode } from "react";
import { X } from "lucide-react";
import type { Slug } from "@/lib/subsplit";

export function Brand({ onClick }: { onClick?: () => void }) {
  return (
    <a
      className="brand"
      href="#home"
      onClick={onClick}
      aria-label="SubSplit home"
    >
      <span aria-hidden="true" />
      SubSplit
    </a>
  );
}

export function Avatar({ slug, size = 38 }: { slug: Slug; size?: number }) {
  return (
    <span
      aria-hidden="true"
      className={"avatar " + slug}
      style={{ width: size, height: size }}
    />
  );
}

export function Dialog({
  title,
  children,
  close,
  locked = false,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
  locked?: boolean;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      className={wide ? "sheet wide" : "sheet"}
      ref={ref}
      aria-labelledby="dialog-title"
      onCancel={(event) => {
        event.preventDefault();
        if (!locked) close();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget && !locked) close();
      }}
    >
      <div className="sheet-body">
        <div className="flex items-center justify-between gap-2 mb-6">
          <h2
            className="text-[1.65rem] font-semibold tracking-[-.05em]"
            id="dialog-title"
          >
            {title}
          </h2>
          <button
            className="icon-button"
            type="button"
            onClick={close}
            aria-label="Close"
            disabled={locked}
          >
            <X size={20} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

export function Alert({ children }: { children: ReactNode }) {
  return (
    <p
      role="alert"
      className="rounded-2xl bg-orange-50 p-3 text-sm text-orange-950 my-3"
    >
      {children}
    </p>
  );
}
