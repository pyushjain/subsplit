import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowDown,
  Check,
  ChevronDown,
  Menu,
  Plus,
  ScanLine,
  Percent,
  UsersRound,
  X,
} from "lucide-react";
import { names, price, type RoomState, type Slug } from "@/lib/subsplit";
import { Avatar, Brand } from "./common";

type HeroProps = {
  room: RoomState | null;
  persona: Slug;
  change: (slug: Slug) => void;
  split: () => void;
  group: () => void;
  about: () => void;
  resume: boolean;
};

function Navigation({ persona, change, group, about, resume }: HeroProps) {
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
      <Brand />
      <nav
        aria-label="Main"
        className={menu === "navigation" ? "nav-links expanded" : "nav-links"}
        onClick={() => setMenu(null)}
      >
        <a href="#marketplace">Marketplace</a>
        <button onClick={about}>How it works</button>
        <button onClick={group}>My group</button>
        <a href="#bills">My bills</a>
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
        </div>
      )}
    </header>
  );
}

export function HomeHero(props: HeroProps) {
  const { room, persona, split, resume } = props;
  const paid = room?.transactions.filter((t) => t.status === "PAID") ?? [];
  const saved = paid.reduce((total, t) => total + t.discount_paise, 0);
  const balance =
    room?.balances.reduce(
      (sum, b) =>
        sum +
        (b.creditor === persona
          ? b.amount_paise
          : b.debtor === persona
            ? -b.amount_paise
            : 0),
      0,
    ) ?? 0;
  const debts = room?.balances.filter((b) => b.debtor === persona) ?? [];
  const creditor = debts.length === 1 ? debts[0].creditor : null;
  const owes =
    (persona === "you" ? "You owe" : names[persona] + " owes") +
    (creditor ? " " + (creditor === "you" ? "you" : names[creditor]) : "");
  const gets =
    persona === "you" ? "You get back" : names[persona] + " gets back";
  const upToDate = persona === "you" ? "You’re" : names[persona] + " is";
  const active = paid.length > 0 && !resume;

  return (
    <section id="home" className="hero-frame">
      <div className="hero">
        <Navigation {...props} />
        <div className="hero-content">
          {resume ? (
            <>
              <h1>
                Finish your
                <br />
                bill split.
              </h1>
              <p>One bill still needs your attention.</p>
            </>
          ) : active ? (
            <>
              {balance === 0 ? (
                <h1>
                  {upToDate}
                  <br />
                  all settled.
                </h1>
              ) : (
                <h1 className="balance-heading">
                  <span>{balance > 0 ? gets : owes}</span>
                  <br />
                  {price(Math.abs(balance))}
                </h1>
              )}
              <p>
                Your group saved {price(saved)} on{" "}
                {paid.length === 1 ? "1 bill" : paid.length + " bills"}.
              </p>
            </>
          ) : (
            <>
              <h1>
                Split bills.
                <br />
                Save together.
              </h1>
              <p>
                Find the best card offer and see
                <br className="intro-break" /> who owes what.
              </p>
            </>
          )}
          <div className="hero-actions">
            {!active && !resume && (
              <a href="#marketplace" className="pill primary">
                Marketplace <ArrowRight size={19} />
              </a>
            )}
            {active && (
              <a href="#bills" className="pill primary">
                View bills <ArrowDown size={19} />
              </a>
            )}
            <button
              className={"pill " + (resume ? "primary" : "glass")}
              onClick={split}
            >
              {active ? (
                <>
                  <Plus size={19} />
                  New bill
                </>
              ) : (
                <>
                  {resume ? "Resume split" : "Split a bill"}
                  {resume && <ArrowRight size={21} />}
                </>
              )}
            </button>
          </div>
        </div>
        <a href="#bills" className="down-link" aria-label="Scroll to my bills">
          <ChevronDown size={24} strokeWidth={2.2} />
        </a>
      </div>
    </section>
  );
}

export function HowItWorks({ split }: { split: () => void }) {
  return (
    <>
      <ol className="space-y-6">
        {[
          {
            icon: ScanLine,
            title: "Add your bill",
            body: "Shop the marketplace, describe a booking, or enter a bill total. Choose who’s sharing.",
          },
          {
            icon: Percent,
            title: "Get the best available offer",
            body: "SubSplit compares merchant prices and coupons across shared cards, then asks the lowest-cost eligible payer for approval.",
          },
          {
            icon: UsersRound,
            title: "See who owes what",
            body: "The discounted total is split evenly. Open My bills to review shares and mark friends paid back.",
          },
        ].map(({ icon: Icon, title, body }) => (
          <li className="flex gap-4 items-start" key={title}>
            <span className="feature-icon">
              <Icon size={22} />
            </span>
            <div>
              <h3 className="font-semibold mb-1">{title}</h3>
              <p className="text-sm muted leading-relaxed">{body}</p>
            </div>
          </li>
        ))}
      </ol>
      <p className="demo-note mt-6">
        This demo uses sample cards. No money moves and no order is placed.
      </p>
      <button className="pill primary w-full mt-5" onClick={split}>
        Split a bill <ArrowRight size={18} />
      </button>
    </>
  );
}
