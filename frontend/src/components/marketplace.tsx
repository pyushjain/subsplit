import { useState } from "react";
import { api, type Server } from "@/lib/subsplit";
import { Connections } from "./mcp-connections";
import { Catalog } from "./merchant-catalog";
import "./marketplace.css";

export function Marketplace({
  servers,
  room,
  mutate,
  locked,
}: {
  servers: Server[];
  room: string;
  mutate: (task: () => Promise<unknown>) => void;
  locked: boolean;
}) {
  const [stock, setStock] = useState(false);
  const [selected, select] = useState("");
  const builtins = servers.filter((s) => s.items && s.enabled);
  const current = builtins.find((s) => s.merchant === selected) ?? builtins[0];
  return (
    <div className="market">
      <div className="market-tabs w-fit mb-5">
        <button aria-pressed={!stock} onClick={() => setStock(false)}>
          Connections
        </button>
        <button aria-pressed={stock} onClick={() => setStock(true)}>
          Inventory
        </button>
      </div>
      {!stock ? (
        <Connections {...{ servers, room, mutate, locked }} />
      ) : current ? (
        <>
          <div className="catalog-tabs">
            {builtins.map((s) => (
              <button
                className="preset capitalize"
                aria-pressed={s === current}
                key={s.merchant}
                onClick={() => select(s.merchant)}
              >
                {s.merchant}
              </button>
            ))}
          </div>
          <Catalog
            key={current.merchant}
            name={current.merchant}
            server={current}
            locked={locked}
            mode="stock"
            adjust={(item, stock) =>
              mutate(() =>
                api(
                  "/" +
                    room +
                    "/mcp/" +
                    current.merchant +
                    "/stock/" +
                    item.sku,
                  "PATCH",
                  { stock },
                ),
              )
            }
          />
        </>
      ) : (
        <p>Enable a built-in server to manage its inventory.</p>
      )}
    </div>
  );
}
