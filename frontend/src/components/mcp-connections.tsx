import { useState } from "react";
import { CirclePlus, Layers3 } from "lucide-react";
import { api, type Server } from "@/lib/subsplit";
import { Widget } from "./mcp-widget";

export function Connections({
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
  const [url, setUrl] = useState("");
  const [widget, show] = useState("");
  const configure = (data: object) => api("/" + room + "/mcp", "POST", data);
  return (
    <div className="connections">
      <div>
        <h3>Room connections</h3>
        <p className="muted text-sm mt-1">
          Only enabled stores take part in price checks.
        </p>
        {servers.map((server) => (
          <div className="connection" key={server.merchant}>
            <div className="flex gap-2 items-center">
              <strong className="capitalize">
                {server.name || server.merchant}
              </strong>
              <button
                className="market-switch ml-auto"
                role="switch"
                aria-checked={server.enabled}
                aria-label={"Enable " + server.merchant}
                disabled={locked}
                onClick={() =>
                  mutate(() =>
                    configure({
                      merchant: server.merchant,
                      enabled: !server.enabled,
                    }),
                  )
                }
              >
                <span />
              </button>
            </div>
            <div className="text-sm muted">
              {server.health} · {server.transport} · {server.tools.length} tools
              · {Object.keys(server.resources).length} widgets
            </div>
            <details>
              <summary>Tools &amp; resources</summary>
              {server.tools.map((tool) => (
                <div key={tool.name} className="my-2">
                  <b>{tool.name}</b> {tool.description}
                  <small className="block muted">{tool.resource_uri}</small>
                </div>
              ))}
              {Object.entries(server.resources).map(([id, uri]) => (
                <div key={id}>
                  <button
                    className="text-left underline my-1"
                    disabled={!server.enabled}
                    onClick={() =>
                      show(
                        widget === server.merchant + id
                          ? ""
                          : server.merchant + id,
                      )
                    }
                  >
                    {uri}
                  </button>
                  {widget === server.merchant + id && server.enabled && (
                    <Widget
                      room={room}
                      merchant={server.merchant}
                      resource={id}
                      data={{ items: server.items }}
                    />
                  )}
                </div>
              ))}
            </details>
          </div>
        ))}
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          mutate(async () => {
            await configure({ url });
            setUrl("");
          });
        }}
      >
        <Layers3 size={28} />
        <h3 className="mt-4">Connect a custom MCP</h3>
        <p className="text-sm muted my-3">
          Paste a public Streamable HTTP URL to inspect its tools and open
          self-contained widgets. Remote apps can’t access room cards or make
          payments.
        </p>
        <input
          className="market-input"
          type="url"
          placeholder="https://example.com/mcp"
          aria-label="Remote MCP URL"
          required
          value={url}
          onChange={(e) => setUrl(e.target.value)}
        />
        <button className="pill primary compact mt-3" disabled={locked}>
          <CirclePlus size={16} />
          Connect server
        </button>
      </form>
    </div>
  );
}
