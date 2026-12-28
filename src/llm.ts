/**
 * Minimal client for an OpenAI-compatible chat completions endpoint.
 *
 * In local dev this is llama.cpp's `llama-server` running Qwen on the same PC
 * (default http://127.0.0.1:8080/v1). The same code works against Ollama,
 * LM Studio, vLLM, or a hosted provider: only LLM_BASE_URL / LLM_MODEL change.
 */

export type ChatMessage = { role: "system" | "user" | "assistant"; content: string };

/** Settings read from `vars` in wrangler.jsonc, plus optional secrets. */
type LlmSettings = {
  LLM_BASE_URL?: string;
  LLM_MODEL?: string;
  LLM_TIMEOUT_MS?: string;
  /** Secret: bearer token, e.g. llama-server --api-key. */
  LLM_API_KEY?: string;
  /** Secrets: Cloudflare Access service token, when the model sits behind a Cloudflare Tunnel. */
  LLM_CF_ACCESS_CLIENT_ID?: string;
  LLM_CF_ACCESS_CLIENT_SECRET?: string;
};

export class LlmError extends Error {
  constructor(message: string, readonly status = 502) {
    super(message);
  }
}

export function modelName(env: Env): string {
  return (env as unknown as LlmSettings).LLM_MODEL || "qwen";
}

/**
 * Ask the model for JSON that matches `schema`. llama-server turns the schema
 * into a grammar, so the output is constrained to valid JSON of that shape.
 */
export async function chatJson<T>(
  env: Env,
  messages: ChatMessage[],
  schema: object,
  opts: { maxTokens: number },
): Promise<T> {
  const cfg = env as unknown as LlmSettings;
  const base = (cfg.LLM_BASE_URL || "http://127.0.0.1:8080/v1").replace(/\/+$/, "");
  const timeoutMs = Number(cfg.LLM_TIMEOUT_MS) || 900_000;

  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (cfg.LLM_API_KEY) headers.Authorization = `Bearer ${cfg.LLM_API_KEY}`;
  if (cfg.LLM_CF_ACCESS_CLIENT_ID && cfg.LLM_CF_ACCESS_CLIENT_SECRET) {
    headers["CF-Access-Client-Id"] = cfg.LLM_CF_ACCESS_CLIENT_ID;
    headers["CF-Access-Client-Secret"] = cfg.LLM_CF_ACCESS_CLIENT_SECRET;
  }

  let res: Response;
  try {
    res = await fetch(`${base}/chat/completions`, {
      method: "POST",
      headers,
      signal: AbortSignal.timeout(timeoutMs),
      body: JSON.stringify({
        model: modelName(env),
        messages,
        temperature: 0.2,
        max_tokens: opts.maxTokens,
        response_format: { type: "json_schema", json_schema: { name: "output", strict: true, schema } },
        // Qwen's chat template: skip the reasoning trace. Structured output is
        // enough here, and on a local GPU it roughly halves the wait.
        chat_template_kwargs: { enable_thinking: false },
      }),
    });
  } catch (err) {
    const reason = err instanceof Error && err.name === "TimeoutError" ? "timed out" : "is unreachable";
    throw new LlmError(`The workflow model at ${base} ${reason}.`, 503);
  }

  if (!res.ok) {
    const detail = (await res.text().catch(() => "")).slice(0, 300);
    throw new LlmError(`The workflow model returned HTTP ${res.status}. ${detail}`.trim());
  }

  const data = (await res.json()) as {
    choices?: { message?: { content?: string }; finish_reason?: string }[];
  };
  const choice = data.choices?.[0];
  const content = choice?.message?.content ?? "";
  try {
    return JSON.parse(content) as T;
  } catch {
    if (choice?.finish_reason === "length") {
      throw new LlmError(
        `The workflow model ran out of room after ${opts.maxTokens} tokens. Try a shorter request or split the workflow into parts.`,
      );
    }
    throw new LlmError("The workflow model returned invalid JSON.");
  }
}
