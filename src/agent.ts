import { Agent } from "agents";
import { buildHandoffPrompt } from "./handoff";
import { LlmError } from "./llm";
import type { Transfer } from "./logistics";
import { PLATFORMS, isPlatform, parseInstrument } from "./platforms";
import { parseUpload, readUpload, toSpec, type ReadUpload, type SpecTransfers } from "./transfers";
import { assessWorkflow, planWorkflow, refinePrompt, type Clarification, type FinalPrompt, type WorkflowSpec } from "./workflow";

export { PLATFORMS, type Platform } from "./platforms";

type State = {
  /** Most recent specs first. Kept so a later method-generation step can fetch them by id. */
  specs: WorkflowSpec[];
};

const MAX_PROMPT = 4000;
const MAX_ANSWER = 500;
/** Saved state is one database row of at most 2 MB, and a spec can carry a long transfer list. */
const MAX_SAVED_CHARS = 600_000;
/** After this many answered questions, stop asking and plan with assumptions. */
const MAX_CLARIFICATIONS = 10;

/**
 * Turns a plain-language workflow into a reviewed, structured spec.
 *
 * POST { prompt, platform, heads, method?, clarifications?, final_prompt?, transfers?, skipQuestions? }
 *   -> { status: "questions", understood, questions }   more information needed
 *   -> { status: "spec", spec, handoffPrompt }           plan ready for handoff
 *   -> { status: "out_of_scope", understood }            not a liquid-handling workflow
 * GET                       -> platforms and recent specs
 * GET ?spec=<id>            -> the spec JSON (the handoff document)
 * GET ?spec=<id>&format=prompt -> the Claude Code brief as Markdown
 */
export class MethodAgent extends Agent<Env, State> {
  initialState: State = { specs: [] };

  async onRequest(request: Request): Promise<Response> {
    if (request.method === "GET") return this.handleGet(new URL(request.url));
    if (request.method !== "POST") {
      return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, POST" } });
    }

    let body: { prompt?: unknown; platform?: unknown; heads?: unknown; method?: unknown; clarifications?: unknown; final_prompt?: unknown; transfers?: unknown; skipQuestions?: unknown };
    try {
      body = await request.json();
    } catch {
      return Response.json({ error: "Body must be JSON." }, { status: 400 });
    }

    const prompt = typeof body.prompt === "string" ? body.prompt.trim().slice(0, MAX_PROMPT) : "";
    if (!prompt) return Response.json({ error: "A workflow prompt is required." }, { status: 400 });
    if (!isPlatform(body.platform)) {
      return Response.json(
        { error: `Unknown platform. Use one of: ${Object.keys(PLATFORMS).join(", ")}.` },
        { status: 400 },
      );
    }
    const platform = body.platform;
    const instrument = parseInstrument(platform, body.heads, body.method);
    if (typeof instrument === "string") return Response.json({ error: instrument }, { status: 400 });
    const clarifications = parseClarifications(body.clarifications);
    let finalPrompt = parseFinalPrompt(body.final_prompt);

    let file: ReadUpload | undefined;
    let fileSpec: SpecTransfers | undefined;
    if (body.transfers) {
      const upload = parseUpload(body.transfers);
      if (typeof upload === "string") return Response.json({ error: upload }, { status: 400 });
      file = readUpload(upload);
      if (file.problems.length) return Response.json({ error: `The transfer file needs fixing. ${file.problems.join(" ")}` }, { status: 400 });
      fileSpec = toSpec(file, upload);
    }

    try {
      const skip = body.skipQuestions === true || clarifications.length >= MAX_CLARIFICATIONS;
      let transfer: Transfer | undefined;
      // After a skip this still runs when there are guesses, to fold them into the new prompt.
      if (!skip || finalPrompt) {
        const assessment = await assessWorkflow(this.env, platform, instrument, prompt, clarifications, finalPrompt, file, fileSpec);
        if (!assessment.in_scope) {
          return Response.json({ status: "out_of_scope", understood: assessment.understood });
        }
        if (finalPrompt) finalPrompt = refinePrompt(finalPrompt, assessment);
        transfer = assessment.transfer;
        if (!skip && !assessment.ready && assessment.questions.length > 0) {
          return Response.json({
            status: "questions",
            understood: assessment.understood,
            questions: assessment.questions,
            final_prompt: finalPrompt,
          });
        }
      }

      const spec = await planWorkflow(this.env, platform, instrument, prompt, clarifications, finalPrompt, transfer, file, fileSpec);
      this.setState({ specs: keepRecent([spec, ...this.savedSpecs()]) });
      return Response.json({ status: "spec", spec, handoffPrompt: buildHandoffPrompt(spec) });
    } catch (err) {
      if (err instanceof LlmError) return Response.json({ error: err.message }, { status: err.status });
      console.error("Workflow planner failed", err);
      return Response.json({ error: `Internal error: ${err instanceof Error ? err.message : String(err)}` }, { status: 500 });
    }
  }

  /**
   * Specs from saved state. Instances created before the planner existed have
   * a different saved shape (`{ history: [...] }`) with no `specs` key.
   */
  private savedSpecs(): WorkflowSpec[] {
    const specs = (this.state as Partial<State> | undefined)?.specs;
    return Array.isArray(specs) ? specs : [];
  }

  private handleGet(url: URL): Response {
    const id = url.searchParams.get("spec");
    if (!id) {
      return Response.json({
        platforms: PLATFORMS,
        specs: this.savedSpecs().map((s) => ({
          id: s.id,
          title: s.title,
          platform: s.platform.id,
          created_at: s.created_at,
        })),
      });
    }
    const spec = this.savedSpecs().find((s) => s.id === id);
    if (!spec) return Response.json({ error: "No spec with that id." }, { status: 404 });
    if (url.searchParams.get("format") === "prompt") {
      return new Response(buildHandoffPrompt(spec), { headers: { "Content-Type": "text/markdown; charset=utf-8" } });
    }
    return Response.json(spec);
  }
}

/** The newest specs that fit in saved state. The one just made is always kept. */
function keepRecent(specs: WorkflowSpec[]): WorkflowSpec[] {
  let size = 0;
  return specs.slice(0, 20).filter((s, i) => (size += JSON.stringify(s).length) <= MAX_SAVED_CHARS || i === 0);
}

function parseClarifications(value: unknown): Clarification[] {
  if (!Array.isArray(value)) return [];
  return value
    .filter(
      (c): c is Clarification =>
        typeof c?.question === "string" && typeof c?.answer === "string" && c.answer.trim() !== "",
    )
    .slice(0, MAX_CLARIFICATIONS)
    .map((c) => ({ question: c.question.slice(0, MAX_ANSWER), answer: c.answer.trim().slice(0, MAX_ANSWER) }));
}

function parseFinalPrompt(value: unknown): FinalPrompt | undefined {
  const { summary, points } = (value ?? {}) as { summary?: unknown; points?: unknown };
  if (typeof summary !== "string" || !summary.trim() || !Array.isArray(points)) return undefined;
  return {
    summary: summary.trim().slice(0, MAX_PROMPT),
    points: points
      .filter((p) => typeof p?.topic === "string" && typeof p?.text === "string" && p.text.trim() !== "")
      .slice(0, 2 * MAX_CLARIFICATIONS)
      .map((p) => ({ topic: p.topic.slice(0, MAX_ANSWER), text: p.text.trim().slice(0, MAX_ANSWER), guess: p.guess === true })),
  };
}
