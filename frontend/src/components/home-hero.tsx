import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  ArrowDown,
  Check,
  ChevronDown,
  History,
  Menu,
  MessageCircle,
  Network,
  Play,
  ReceiptText,
  RotateCcw,
  UsersRound,
  X,
} from "lucide-react";
import { examples, type Example } from "@/lib/examples";
import { names, type Slug } from "@/lib/subsplit";
import { Avatar, Brand } from "./common";
import { HeroScene } from "./hero-scene";

type NavProps = {
  persona: Slug;
  change: (slug: Slug) => void;
  group: () => void;
  reset: () => void;
  bills: () => void;
  chat: () => void;
  home: () => void;
  history?: () => void;
  servers: () => void;
  resume: boolean;
  connected: boolean;
  isBills: boolean;
  unpaid: number;
  online: number;
  landing: boolean;
  demo: () => void;
};
export function Navigation({
  persona,
  change,
  group,
  reset,
  bills,
  chat,
  home,
  history,
  servers,
  resume,
  connected,
  isBills,
  unpaid,
  online,
  landing,
  demo,
}: NavProps) {
  const [menu, setMenu] = useState<"profile" | "navigation" | null>(null);
  const header = useRef<HTMLElement>(null);
  const [compact, setCompact] = useState(false);
  useEffect(() => {
    if (!landing) return;
    function onScroll() {
      setCompact(window.scrollY > 64);
    }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [landing]);

  useEffect(() => {
    if (!menu) return;
    const trigger = header.current?.querySelector<HTMLButtonElement>(
      "button[aria-expanded=true]",
    );
    header.current
      ?.querySelector<HTMLButtonElement>(
        menu === "navigation"
          ? ".nav-links button"
          : ".profile-list button:enabled",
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
    <header
      className={landing && compact ? "masthead compact" : "masthead"}
      ref={header}
    >
      <Brand
        onClick={() => {
          setMenu(null);
          home();
        }}
      />
      <nav
        aria-label="Main"
        className={menu === "navigation" ? "nav-links expanded" : "nav-links"}
        onClick={() => setMenu(null)}
      >
        <button onClick={chat} aria-current={!isBills ? "page" : undefined}>
          <MessageCircle size={16} />
          Chat
        </button>
        {history && (
          <button onClick={history}>
            <History size={16} />
            Past chats
          </button>
        )}
        <button onClick={bills} aria-current={isBills ? "page" : undefined}>
          <ReceiptText size={16} />
          Bills {!!unpaid && <span className="count">{unpaid}</span>}
        </button>
        {landing && !history && (
          <button onClick={group}>
            <UsersRound size={17} />
            My group
          </button>
        )}
        {!landing && (
          <button onClick={servers}>
            <Network size={16} />
            MCP Servers <span className="count online">{online}</span>
          </button>
        )}
      </nav>
      {landing && (
        <button
          className="demo-trigger"
          onClick={() => {
            setMenu(null);
            demo();
          }}
        >
          <Play size={14} fill="currentColor" /> Try demo
        </button>
      )}
      <button
        className="profile-button"
        aria-label={"Switch profile, current profile " + names[persona]}
        aria-expanded={menu === "profile"}
        onClick={() => setMenu(menu === "profile" ? null : "profile")}
      >
        <Avatar slug={persona} size={34} />
        <span>{names[persona]}</span>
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
            {!connected
              ? "Connect to chat to switch profiles"
              : resume
                ? "Finish your split to switch profiles"
                : "Switch profile"}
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
          {landing && (
            <button
              onClick={() => {
                setMenu(null);
                servers();
              }}
            >
              <Network size={17} />
              MCP Servers <span className="count online">{online}</span>
            </button>
          )}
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

export function HomeHero({
  children,
  pick,
  demo,
  disabled,
}: {
  children: ReactNode;
  pick: (example: Example) => void;
  demo: () => void;
  disabled: boolean;
}) {
  return (
    <>
      <HeroScene />
      <section className="welcome">
        <h1>
          <span className="title-line">
            Split bills.
            <svg className="rays" viewBox="0 0 56 54" aria-hidden="true">
              <path d="M7 25Q8 15 12 5M22 31Q32 19 44 12M30 46Q41 42 51 43" />
            </svg>
          </span>{" "}
          <span className="title-line">
            Save{" "}
            <span className="marker">
              together.
              <svg
                viewBox="0 0 340 25"
                preserveAspectRatio="none"
                aria-hidden="true"
              >
                <path pathLength="1" d="M5 19Q142 -5 331 12Q279 11 216 20" />
              </svg>
            </span>
          </span>
        </h1>
        <p>
          SubSplit finds the best offer across your group’s cards and splits the
          discounted bill for you.
        </p>
        {children}
        <div className="starters" role="group" aria-label="Try an example bill">
          {examples.map((example) => (
            <button
              key={example.label}
              title={example.prompt}
              disabled={disabled}
              onClick={() => pick(example)}
            >
              <span aria-hidden="true">{example.icon}</span>
              {example.label}
            </button>
          ))}
        </div>
      </section>
      <button className="learn-more" onClick={() => demo()}>
        How it works
        <ArrowDown size={17} />
      </button>
    </>
  );
}
