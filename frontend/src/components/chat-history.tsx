import { useState } from "react";
import {
  ArrowUpRight,
  History,
  MessageCircle,
  Search,
  SquarePen,
  Trash2,
} from "lucide-react";
import type { ConversationSummary } from "@/lib/conversations";
import { price } from "@/lib/subsplit";

function dateGroup(timestamp: number) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  if (timestamp >= today.getTime()) return "Today";
  today.setDate(today.getDate() - 1);
  return timestamp >= today.getTime() ? "Yesterday" : "Earlier";
}

export function ChatHistory({
  chats,
  current,
  disabled,
  saved,
  start,
  select,
  remove,
  bills,
  warning,
}: {
  chats: ConversationSummary[];
  current?: string;
  disabled: boolean;
  saved: number;
  start: () => void;
  select: (id: string) => void;
  remove: (id: string) => void;
  bills: () => void;
  warning: string;
}) {
  const [query, search] = useState("");
  const [deleting, confirm] = useState("");
  const matches = chats.filter((chat) =>
    chat.title.toLowerCase().includes(query.trim().toLowerCase()),
  );
  return (
    <div className="chat-history">
      <button
        className="pill primary compact"
        onClick={() => {
          search("");
          confirm("");
          start();
        }}
        disabled={disabled}
      >
        <SquarePen size={16} />
        New chat
      </button>
      <label className="chat-search">
        <Search size={17} />
        <input
          type="search"
          placeholder="Search chats"
          aria-label="Search chats"
          value={query}
          onChange={(e) => {
            search(e.target.value);
            confirm("");
          }}
        />
      </label>
      <div className="past-list">
        {warning && (
          <p className="history-warning" role="status">
            {warning}
          </p>
        )}
        {!matches.length && (
          <p className="empty-history">
            <History size={21} />
            {chats.length
              ? "No matching chats"
              : "Your chats will appear here."}
          </p>
        )}
        {matches.map(({ id, title, updatedAt }, i) => {
          const group = dateGroup(updatedAt);
          return (
            <div key={id}>
              {(!i || group !== dateGroup(matches[i - 1].updatedAt)) && (
                <h3>{group}</h3>
              )}
              <div
                className="past-row"
                aria-current={current === id || undefined}
              >
                <button
                  className="past-open"
                  onClick={() => {
                    confirm("");
                    search("");
                    select(id);
                  }}
                  disabled={disabled}
                  title={title}
                  aria-label={title}
                >
                  <MessageCircle size={16} />
                  <span>
                    <span className="chat-subject">{title}</span>
                    <time dateTime={new Date(updatedAt).toISOString()}>
                      {new Date(updatedAt).toLocaleString("en-IN", {
                        ...(group === "Earlier"
                          ? { day: "numeric", month: "short" }
                          : {}),
                        hour: "numeric",
                        minute: "2-digit",
                      })}
                    </time>
                  </span>
                </button>
                <button
                  className="past-delete"
                  aria-label={"Delete chat " + title}
                  aria-expanded={deleting === id}
                  title="Delete chat"
                  disabled={disabled}
                  onClick={() => confirm(deleting === id ? "" : id)}
                >
                  <Trash2 size={15} />
                </button>
              </div>
              {deleting === id && (
                <div className="delete-prompt">
                  <p>Delete this chat? Your bills will stay in the group.</p>
                  <button onClick={() => confirm("")}>Cancel</button>
                  <button
                    disabled={disabled}
                    onClick={() => {
                      confirm("");
                      remove(id);
                    }}
                  >
                    Delete
                  </button>
                </div>
              )}
            </div>
          );
        })}
      </div>
      <button className="savings" onClick={bills}>
        <span>
          Saved together <strong>{price(saved)}</strong>
        </span>
        <span>
          View bills <ArrowUpRight size={15} />
        </span>
      </button>
    </div>
  );
}
