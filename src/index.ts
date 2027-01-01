import { routeAgentRequest } from "agents";
import { FORM_OPTIONS } from "./platforms";
import { parseUpload, readUpload } from "./transfers";

export { MethodAgent } from "./agent";

export default {
  async fetch(request, env): Promise<Response> {
    const url = new URL(request.url);

    // Lightweight health check for monitoring.
    if (url.pathname === "/api/health") {
      return Response.json({ ok: true });
    }

    // What the prompt form offers: platforms, their heads, and method types.
    if (url.pathname === "/api/options") {
      return Response.json(FORM_OPTIONS);
    }

    // Reads an uploaded transfer or concentration file and says what it understood. Saves nothing.
    if (url.pathname === "/api/transfers") {
      if (request.method !== "POST") return new Response("Method not allowed", { status: 405, headers: { Allow: "POST" } });
      const upload = parseUpload(await request.json().catch(() => null));
      if (typeof upload === "string") return Response.json({ error: upload }, { status: 400 });
      const { moves, rows, ...read } = readUpload(upload);
      const ends = rows.length > 8 ? [...rows.slice(0, 4), ...rows.slice(-4)] : rows;
      return Response.json({ ...read, rows: ends, hidden: rows.length - ends.length });
    }

    // /agents/method-agent/<name> (HTTP or WebSocket) -> MethodAgent instance.
    const agentResponse = await routeAgentRequest(request, env);
    if (agentResponse) return agentResponse;

    // Anything else falls back to the static site.
    return env.ASSETS.fetch(request);
  },
} satisfies ExportedHandler<Env>;
