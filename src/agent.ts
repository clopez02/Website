import { Agent } from "agents";

/** Liquid-handling platforms the agent will eventually generate methods for. */
export const PLATFORMS = {
  "tecan-evo": "Tecan Freedom EVO (EVOware)",
  "hamilton-venus6": "Hamilton VENUS 6",
  "dd-method-manager": "Dynamic Devices Method Manager",
} as const;

export type Platform = keyof typeof PLATFORMS;

type TranslationRecord = {
  id: string;
  platform: Platform;
  prompt: string;
  createdAt: string;
};

type State = {
  history: TranslationRecord[];
};

/**
 * Placeholder agent. Later this will turn a plain-language workflow prompt
 * into a method for the selected platform. For now it validates the request,
 * keeps a short history in its state, and returns a stub response.
 */
export class MethodAgent extends Agent<Env, State> {
  initialState: State = { history: [] };

  async onRequest(request: Request): Promise<Response> {
    if (request.method === "GET") {
      return Response.json({ platforms: PLATFORMS, history: this.state.history });
    }

    if (request.method !== "POST") {
      return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, POST" } });
    }

    let body: { prompt?: unknown; platform?: unknown };
    try {
      body = await request.json();
    } catch {
      return Response.json({ error: "Body must be JSON." }, { status: 400 });
    }

    const prompt = typeof body.prompt === "string" ? body.prompt.trim() : "";
    const platform = body.platform as Platform;
    if (!prompt) {
      return Response.json({ error: "A workflow prompt is required." }, { status: 400 });
    }
    if (!(platform in PLATFORMS)) {
      return Response.json(
        { error: `Unknown platform. Use one of: ${Object.keys(PLATFORMS).join(", ")}.` },
        { status: 400 },
      );
    }

    const record: TranslationRecord = {
      id: crypto.randomUUID(),
      platform,
      prompt: prompt.slice(0, 4000),
      createdAt: new Date().toISOString(),
    };
    this.setState({ history: [record, ...this.state.history].slice(0, 20) });

    return Response.json({
      id: record.id,
      platform,
      status: "placeholder",
      message: `Method generation for ${PLATFORMS[platform]} is not implemented yet.`,
    });
  }
}
