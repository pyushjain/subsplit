import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  CarFront,
  Check,
  ChevronDown,
  Clapperboard,
  Menu,
  MessageCircle,
  Network,
  Popcorn,
  ReceiptText,
  RotateCcw,
  Soup,
  UsersRound,
  X,
} from "lucide-react";
import { names, type Server, type Slug } from "@/lib/subsplit";
import { Avatar, Brand } from "./common";

type NavProps = {
  persona: Slug;
  change: (slug: Slug) => void;
  group: () => void;
  reset: () => void;
  bills: () => void;
  chat: () => void;
  servers: () => void;
  resume: boolean;
  isBills: boolean;
  unpaid: number;
  online: number;
};
export function Navigation({
  persona,
  change,
  group,
  reset,
  bills,
  chat,
  servers,
  resume,
  isBills,
  unpaid,
  online,
}: NavProps) {
  const [menu, setMenu] = useState<"profile" | "navigation" | null>(null);
  const header = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!menu) return;
    const trigger = header.current?.querySelector<HTMLButtonElement>(
      "button[aria-expanded=true]",
    );
    header.current
      ?.querySelector<HTMLButtonElement>(
        menu === "navigation" ? ".nav-links button" : ".profile-list button",
      )
      ?.focus({ preventScroll: true });
    function dismiss(event: Event) {
      if (!header.current?.contains(event.target as Node)) setMenu(null);
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMenu(null);
        trigger?.focus();
      }
    }
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("focusin", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("focusin", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, [menu]);

  return (
    <header className="masthead" ref={header}>
      <Brand onClick={chat} />
      <nav
        aria-label="Main"
        className={menu === "navigation" ? "nav-links expanded" : "nav-links"}
        onClick={() => setMenu(null)}
      >
        <button onClick={chat} aria-current={!isBills ? "page" : undefined}>
          <MessageCircle size={16} />
          Chat
        </button>
        <button onClick={bills} aria-current={isBills ? "page" : undefined}>
          <ReceiptText size={16} />
          Bills {!!unpaid && <span className="count">{unpaid}</span>}
        </button>
        <button onClick={servers}>
          <Network size={16} />
          MCP Servers <span className="count online">{online}</span>
        </button>
      </nav>
      <button
        className="profile-button"
        aria-label={"Switch profile, current profile " + names[persona]}
        aria-expanded={menu === "profile"}
        onClick={() => setMenu(menu === "profile" ? null : "profile")}
      >
        <Avatar slug={persona} size={34} />
        {names[persona]}
        <ChevronDown size={16} strokeWidth={2.4} />
      </button>
      <button
        aria-label="Menu"
        className="mobile-nav"
        aria-expanded={menu === "navigation"}
        onClick={() => setMenu(menu === "navigation" ? null : "navigation")}
      >
        {menu === "navigation" ? <X size={23} /> : <Menu size={23} />}
      </button>
      {menu === "profile" && (
        <div className="profile-list">
          <p className="muted text-xs px-3 pt-2 pb-1">
            {resume ? "Finish your split to switch profiles" : "Switch profile"}
          </p>
          {(Object.keys(names) as Slug[]).map((slug) => (
            <button
              key={slug}
              disabled={resume}
              aria-pressed={slug === persona}
              onClick={() => {
                change(slug);
                setMenu(null);
              }}
            >
              <Avatar slug={slug} size={34} />
              {names[slug]}
              {slug === persona && <Check className="ml-auto" size={17} />}
            </button>
          ))}
          <hr className="my-2 border-black/10" />
          <button
            onClick={() => {
              setMenu(null);
              bills();
            }}
          >
            <ReceiptText size={17} />
            My Bills
          </button>
          <button
            onClick={() => {
              setMenu(null);
              group();
            }}
          >
            <UsersRound size={17} />
            My Group & Cards
          </button>
          <button
            onClick={() => {
              setMenu(null);
              reset();
            }}
          >
            <RotateCcw size={17} />
            Reset Demo
          </button>
        </div>
      )}
    </header>
  );
}

const examples = [
  [Soup, "Order ₹2,000 biryani for all 4"],
  [Clapperboard, "Book Dune for 3 members"],
  [CarFront, "Get an airport cab for all 4"],
  [Popcorn, "Party snacks from Blinkit for You, Bobby, Priya"],
] as const;

export function HomeHero({
  children,
  send,
  servers,
  connect,
  disabled,
}: {
  children: ReactNode;
  send: (text: string) => void;
  servers: Server[];
  connect: () => void;
  disabled: boolean;
}) {
  return (
    <section className="welcome">
      <h1>
        Split bills.
        <br />
        Save together.
      </h1>
      <p>Find the best offer across your group’s cards.</p>
      {children}
      <div className="starters">
        {examples.map(([Icon, prompt]) => (
          <button key={prompt} disabled={disabled} onClick={() => send(prompt)}>
            <Icon size={17} />
            {prompt}
          </button>
        ))}
      </div>
      <div className="merchants">
        {["zomato", "swiggy", "blinkit", "district", "travel"].map((id) => {
          const status = servers.find((s) => s.merchant === id)?.health;
          return (
            <button
              key={id}
              title={status || "Connecting"}
              onClick={() =>
                status === "online" ? send("Browse " + id) : connect()
              }
              disabled={disabled}
            >
              <i className={status} />
              {id[0].toUpperCase() + id.slice(1)}
            </button>
          );
        })}
        <button onClick={connect}>+ Connect MCP</button>
      </div>
    </section>
  );
}
