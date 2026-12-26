import type { Turn } from "./chat";

export type Conversation = {
  id: string;
  title: string;
  updatedAt: number;
  turns: Turn[];
};
export type ConversationSummary = Omit<Conversation, "turns">;

// Keep listing history cheap, and commit the summary and transcript together.
async function transaction<T>(
  mode: "readonly" | "readwrite",
  run: (summaries: IDBObjectStore, chats: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  const db = await new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open("subsplit.conversations", 1);
    request.onupgradeneeded = () => {
      request.result.createObjectStore("summaries");
      request.result.createObjectStore("chats");
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  try {
    return await new Promise<T>((resolve, reject) => {
      const tx = db.transaction(["summaries", "chats"], mode);
      tx.onabort = () => reject(tx.error);
      try {
        const request = run(
          tx.objectStore("summaries"),
          tx.objectStore("chats"),
        );
        tx.oncomplete = () => resolve(request.result);
      } catch (error) {
        tx.abort();
        reject(error);
      }
    });
  } finally {
    db.close();
  }
}

// Compound keys start with the room ID. An array sorts after every string ID.
function roomKeys(roomId: string) {
  return IDBKeyRange.bound([roomId], [roomId, []]);
}

export async function listConversations(roomId: string) {
  const summaries = await transaction<ConversationSummary[]>(
    "readonly",
    (store) => store.getAll(roomKeys(roomId)),
  );
  return summaries.sort((a, b) => b.updatedAt - a.updatedAt);
}

export async function readConversation(roomId: string, id: string) {
  return transaction<Conversation | undefined>("readonly", (_, chats) =>
    chats.get([roomId, id]),
  );
}

export async function saveConversation(roomId: string, chat: Conversation) {
  const { id, title, updatedAt } = chat;
  const turns = chat.turns
    .filter((turn) => turn.finished)
    .map((turn) => ({
      ...turn,
      blocks: turn.blocks.map((block) =>
        block.type === "receipt_card"
          ? { ...block, result: { ...block.result, audio_base64: null } }
          : block,
      ),
    }));
  if (!turns.length) return;
  const key = [roomId, id];
  const summary = { id, title, updatedAt };
  await transaction("readwrite", (summaries, chats) => {
    summaries.put(summary, key);
    return chats.put({ ...summary, turns }, key);
  });
}

async function remove(key: IDBKeyRange | IDBValidKey) {
  await transaction("readwrite", (summaries, chats) => {
    summaries.delete(key);
    return chats.delete(key);
  });
}

export async function deleteConversation(roomId: string, id: string) {
  return remove([roomId, id]);
}

export async function clearConversations(roomId: string) {
  return remove(roomKeys(roomId));
}
