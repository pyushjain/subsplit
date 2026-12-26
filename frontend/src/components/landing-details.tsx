import { useRef, useState } from "react";
import Image from "next/image";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Check,
  CircleCheck,
  MousePointerClick,
  Plus,
  RotateCcw,
} from "lucide-react";
import { examples, type Example } from "@/lib/examples";
import { names, price, type Slug } from "@/lib/subsplit";
import { Avatar, Brand } from "./common";
import "./landing-details.css";

const steps = [
  {
    title: "Start with a bill",
    short: "Bill",
    detail: "Type, speak or upload a receipt. Choose who’s splitting the bill.",
  },
  {
    title: "Find the best card",
    short: "Offers",
    detail:
      "SubSplit compares offers and skips cards that can’t cover the full bill.",
  },
  {
    title: "Split what’s left",
    short: "Split",
    detail:
      "One friend pays. Everyone shares the discount. See who owes whom in Bills.",
  },
];

const cards: { owner: Slug; bank: string; limit: number }[] = [
  { owner: "you", bank: "SBI SimplyCLICK", limit: 200000 },
  { owner: "bobby", bank: "Swiggy HDFC", limit: 250000 },
  { owner: "priya", bank: "Axis ACE", limit: 150000 },
  { owner: "arjun", bank: "Kiwi UPI", limit: 50000 },
];

function Walkthrough({
  initial,
  preview,
}: {
  initial: Example;
  preview?: (message: string) => void;
}) {
  const [step, setStep] = useState(0);
  const [bill, choose] = useState(initial);
  const [settled, setSettled] = useState<Slug[]>([]);
  const stepTitle = useRef<HTMLHeadingElement>(null);
  const offers = cards
    .map(({ owner, bank, limit }) => ({
      owner,
      bank,
      saving: bill.discounts[owner],
      blocked: bill.total - bill.discounts[owner] > limit,
    }))
    .sort(
      (a, b) => Number(a.blocked) - Number(b.blocked) || b.saving - a.saving,
    );
  const best = offers[0];
  const payer = names[best.owner];
  const extra = best.saving - bill.discounts.you;
  const net = bill.total - best.saving;
  const people = cards.slice(0, bill.people);
  const paidBack = settled.length === bill.people - 1;
  const heading = [
    "Pick a sample bill",
    `${payer} ${best.owner === "you" ? "save" : "saves"} ${price(best.saving)}`,
    `${payer} ${best.owner === "you" ? "pay" : "pays"} ${price(net)}`,
  ][step];

  function restart() {
    setSettled([]);
    goTo(0);
  }

  function goTo(next: number) {
    if (step === next) return;
    setStep(next);
    requestAnimationFrame(() => {
      const title = stepTitle.current;
      title?.focus({ preventScroll: true });
      if (title && title.getBoundingClientRect().top < 85) {
        title.scrollIntoView({ block: "start" });
      }
    });
  }

  return (
    <section
      className="walkthrough"
      id="demo"
      aria-labelledby="demo-title"
      tabIndex={-1}
    >
      <div className="demo-intro">
        <p className="eyebrow">
          <MousePointerClick size={17} /> Interactive demo
        </p>
        <h2 id="demo-title">How it works</h2>
        <ol aria-label="Demo steps">
          {steps.map(({ title, detail, short }, index) => (
            <li key={title}>
              <button
                onClick={() => goTo(index)}
                aria-current={index === step ? "step" : undefined}
              >
                <span className="step-number">{index + 1}</span>
                <span className="step-mobile">{short}</span>
                <span className="step-desktop">
                  <strong>{title}</strong>
                  {detail}
                </span>
              </button>
            </li>
          ))}
        </ol>
        <p className="step-hint">{steps[step].detail}</p>
      </div>

      <div className="demo-stage">
        <div className="demo-ticket">
          <div className="demo-topline">
            <span>
              {step === 0
                ? "Sample group"
                : bill.label + " · " + price(bill.total)}
            </span>
            <span className="stack">
              {people.map(({ owner }) => (
                <Avatar key={owner} slug={owner} size={27} />
              ))}
            </span>
          </div>
          <div className="demo-content" key={step}>
            <h3 ref={stepTitle} tabIndex={-1}>
              {heading}
            </h3>
            {step === 0 ? (
              <div className="demo-options">
                {examples.map((option) => (
                  <button
                    key={option.label}
                    aria-pressed={bill === option}
                    onClick={() => {
                      if (bill !== option) setSettled([]);
                      choose(option);
                    }}
                  >
                    <span aria-hidden="true">{option.icon}</span>
                    <span>
                      <strong>{option.label}</strong>
                      <small>{option.people} people</small>
                    </span>
                    <b>{price(option.total)}</b>
                    <span className="choice-check">
                      {bill === option && <Check size={13} />}
                    </span>
                  </button>
                ))}
              </div>
            ) : step === 1 ? (
              <>
                <p>
                  {extra > 0
                    ? price(extra) + " more than with your card."
                    : "Your card has the best eligible offer."}
                </p>
                {offers.map(({ owner, bank, saving, blocked }, i) => (
                  <div
                    className={i === 0 ? "demo-offer best" : "demo-offer"}
                    key={owner}
                  >
                    <Avatar slug={owner} size={32} />
                    <span>
                      <strong>{names[owner]}</strong>
                      <small>{bank}</small>
                    </span>
                    <b>{blocked ? "Over limit" : price(saving) + " off"}</b>
                  </div>
                ))}
              </>
            ) : (
              <>
                <p>
                  {paidBack
                    ? "All settled! Everyone’s paid their share."
                    : "Try marking a share as paid back."}
                </p>
                {people.map(({ owner }, index) => {
                  const share =
                    Math.floor(net / bill.people) +
                    Number(index < net % bill.people);
                  const paid = settled.includes(owner);
                  const isPayer = owner === best.owner;
                  return (
                    <div className="demo-share" key={owner}>
                      <Avatar slug={owner} size={30} />
                      <strong>{names[owner]}</strong>
                      <b>{price(share)}</b>
                      {isPayer ? (
                        <span>Payer</span>
                      ) : (
                        <button
                          aria-label={`${names[owner]} paid back ${price(share)}`}
                          aria-pressed={paid}
                          onClick={() =>
                            setSettled(
                              paid
                                ? settled.filter((slug) => slug !== owner)
                                : [...settled, owner],
                            )
                          }
                        >
                          <CircleCheck size={15} />
                          {paid ? "Paid" : "Mark paid"}
                        </button>
                      )}
                    </div>
                  );
                })}
                <div className="saved-total">
                  Saved together <b>{price(best.saving)}</b>
                </div>
              </>
            )}
          </div>
          <div className="demo-actions">
            {step > 0 && (
              <button
                className="icon-button"
                aria-label="Previous demo step"
                onClick={() => goTo(step - 1)}
              >
                <ArrowLeft size={19} />
              </button>
            )}
            <button
              className="pill primary"
              onClick={() => {
                if (step < 2) goTo(step + 1);
                else if (preview) preview(bill.prompt);
                else restart();
              }}
            >
              {step === 0
                ? "Compare cards"
                : step === 1
                  ? "See the split"
                  : preview
                    ? "Try in chat"
                    : "Try another bill"}
              <ArrowRight size={18} />
            </button>
            {step === 2 && preview && (
              <button
                className="icon-button"
                aria-label="Restart demo"
                onClick={restart}
              >
                <RotateCcw size={17} />
              </button>
            )}
          </div>
        </div>
        <small>Practice only · No charges or saved bills</small>
      </div>
    </section>
  );
}

const questions = [
  [
    "Why compare cards before splitting?",
    "For a ₹2,000 dinner, your card might save ₹100. Bobby’s could save ₹300. Split four ways, that brings each share from ₹475 down to ₹425. Each friend keeps an extra ₹50.",
  ],
  [
    "Can someone else use my card?",
    "Your friends can see offers you share, without seeing a card number. In My group, each person can set a payment limit, freeze their card or turn off sharing. SubSplit checks the payer’s limit against the whole discounted bill.",
  ],
  [
    "What if we didn’t spend the same amount?",
    "Choose Uneven in the chat preview to enter exact amounts, or By item to assign items to friends. SubSplit distributes the discount and checks that the shares add up before checkout.",
  ],
  [
    "What can I ask SubSplit to do?",
    "Try “Order ₹2,000 biryani for all 4” to compare delivery offers, or “Book Dune for 3 members” to check seats and ticket discounts. You can also browse a store by typing “Browse” followed by its name.",
  ],
  [
    "Where does AI help?",
    "Sarvam AI can read receipts, transcribe voice orders and help review payments. You can hear a bill summary in English, Hindi or Telugu depending on the active profile. Spending limits still apply.",
  ],
  [
    "Does this move real money?",
    "No. All cards, orders and payments are simulated. The walkthrough stays in your browser. In chat, Checkout & Split saves a sandbox bill. Use fictional details only. Text, recordings and uploaded receipts may be sent to Sarvam AI.",
  ],
];

export function LandingDetails({
  initial,
  run,
  preview,
  chat,
}: {
  initial: Example;
  run: number;
  preview?: (message: string) => void;
  chat: () => void;
}) {
  return (
    <div className="landing-details">
      <Walkthrough key={run} initial={initial} preview={preview} />
      <section className="faq" aria-labelledby="faq-title">
        <Image
          src="/group.webp"
          alt="The four SubSplit friends with their card"
          width={1448}
          height={1086}
          sizes="(max-width: 800px) 94vw, (max-width: 1250px) 42vw, 520px"
        />
        <div>
          <h2 id="faq-title">Good to know</h2>
          {questions.map(([question, answer]) => (
            <details key={question} name="questions">
              <summary>
                {question}
                <Plus size={20} />
              </summary>
              <p>{answer}</p>
            </details>
          ))}
        </div>
      </section>
      <footer>
        <Brand onClick={chat} />
        <span>Sandbox demo · No real charges or bookings</span>
        <button onClick={chat}>
          Back to chat <ArrowUp size={16} />
        </button>
      </footer>
    </div>
  );
}
