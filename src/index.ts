import { routeAgentRequest } from "agents";
import { FORM_OPTIONS } from "./platforms";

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

    // /agents/method-agent/<name> (HTTP or WebSocket) -> MethodAgent instance.
    const agentResponse = await routeAgentRequest(request, env);
    if (agentResponse) return agentResponse;

    // Anything else falls back to the static site.
    return env.ASSETS.fetch(request);
  },
} satisfies ExportedHandler<Env>;
