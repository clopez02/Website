import { chatJson, modelName } from "./llm";
import { stampDiagram, transferDiagram } from "./diagrams";
import { TRANSFER_RULES, capacityQuestion, supplyQuestion, type Transfer } from "./logistics";
import { workflowToMermaid } from "./mermaid";
import { toSpec, typedTransfers, type ReadUpload, type SpecTransfers } from "./transfers";
import {
  PLATFORMS,
  PLATFORM_NOTES,
  describeInstrument,
  instrumentWarnings,
  type Instrument,
  type Platform,
} from "./platforms";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export type Clarification = { question: string; answer: string };

export type Question = { id: string; topic: string; question: string; why: string; suggestions: string[] };

/**
 * What we think the requester means, built up as they answer. `guess` marks a
 * point they have not confirmed. Shown next to their own prompt, and in replays.
 */
export type FinalPrompt = { summary: string; points: { topic: string; text: string; guess: boolean }[] };

/** Step 1 output: is the request in scope, and is it complete enough to plan? */
export type Assessment = {
  in_scope: boolean;
  understood: string;
  ready: boolean;
  transfer?: Transfer;
  key_points?: { topic: string; text: string }[];
  questions: Question[];
};

export const STEP_ACTIONS = [
  "tip_pickup",
  "aspirate",
  "dispense",
  "transfer",
  "mix",
  "serial_dilution",
  "tip_eject",
  "wash_tips",
  "move_labware",
  "incubate",
  "shake",
  "read",
  "wait",
  "user_prompt",
  "loop_start",
  "loop_end",
  "other",
] as const;
export type StepAction = (typeof STEP_ACTIONS)[number];

export type Labware = {
  id: string;
  name: string;
  type: string;
  deck_position: string | null;
  contents: string | null;
};

export type Liquid = {
  name: string;
  labware_id: string;
  volume_ul: number | null;
  liquid_class: string | null;
};

export type Step = {
  id: string;
  action: StepAction;
  description: string;
  source: string | null;
  destination: string | null;
  volume_ul: number | null;
  tips: string | null;
  repeat: string | null;
  notes: string | null;
};

/** What the model writes in step 2. The handoff spec wraps this with metadata. */
export type WorkflowPlan = {
  title: string;
  summary: string;
  assumptions: string[];
  labware: Labware[];
  liquids: Liquid[];
  steps: Step[];
  constraints: string[];
  open_questions: string[];
};

/**
 * The handoff contract. This is the document a later Claude Code step reads to
 * generate the actual platform method. Bump SPEC_SCHEMA on breaking changes.
 */
export const SPEC_SCHEMA = "lab-automation/workflow-spec@1";

export type WorkflowSpec = {
  schema: typeof SPEC_SCHEMA;
  id: string;
  created_at: string;
  platform: { id: Platform; name: string };
  /** Missing on specs saved before the form asked for it. */
  instrument?: Instrument & { warnings: string[] };
  request: { prompt: string; final_prompt?: FinalPrompt; clarifications: Clarification[] };
  /** Every transfer, when they came in a file or were typed well by well. */
  transfers?: SpecTransfers;
  generated_by: { model: string };
  diagram: { format: "mermaid"; source: string };
} & WorkflowPlan;

// ---------------------------------------------------------------------------
// JSON schemas (llama-server enforces these as a grammar)
// ---------------------------------------------------------------------------

// Size limits keep the plan inside the output budget. The local model writes
// about 10 tokens/s, and an unbounded plan (e.g. one step per well) can run past
// max_tokens and come back as cut-off JSON. llama-server enforces these.
const str = { type: "string" };
const text = (maxLength: number) => ({ type: "string", maxLength });
const textList = (maxItems: number, maxLength = 200) => ({ type: "array", maxItems, items: text(maxLength) });
const nullableText = (maxLength: number) => ({ type: ["string", "null"], maxLength });
const nullableNum = { type: ["number", "null"] };

const ASSESSMENT_SCHEMA = {
  type: "object",
  properties: {
    in_scope: { type: "boolean" },
    understood: str,
    ready: { type: "boolean" },
    transfer: {
      type: "object",
      properties: {
        workflow: { type: "string", enum: ["stamp", "other"] },
        volume_ul: nullableNum,
        copies: nullableNum,
        source_well_max_ul: nullableNum,
        mix_source: { type: ["boolean", "null"] },
        multi_dispense: { type: ["boolean", "null"] },
        dest_well_max_ul: nullableNum,
        picks: {
          type: "array",
          maxItems: 24,
          items: {
            type: "object",
            properties: { source_well: text(4), dest_well: nullableText(4), volume_ul: nullableNum },
            required: ["source_well", "dest_well", "volume_ul"],
          },
        },
      },
      required: ["workflow", "volume_ul", "copies", "source_well_max_ul", "mix_source", "multi_dispense", "dest_well_max_ul", "picks"],
    },
    key_points: {
      type: "array",
      maxItems: 20,
      items: { type: "object", properties: { topic: text(30), text: text(120) }, required: ["topic", "text"] },
    },
    questions: {
      type: "array",
      maxItems: 5,
      items: {
        type: "object",
        properties: {
          id: str,
          topic: text(30),
          question: str,
          why: str,
          suggestions: { type: "array", items: str, maxItems: 4 },
        },
        required: ["id", "topic", "question", "why", "suggestions"],
      },
    },
  },
  required: ["in_scope", "understood", "ready", "transfer", "key_points", "questions"],
};

const PLAN_SCHEMA = {
  type: "object",
  properties: {
    title: text(100),
    summary: text(400),
    assumptions: textList(10),
    labware: {
      type: "array",
      maxItems: 16,
      items: {
        type: "object",
        properties: { id: text(40), name: text(80), type: text(80), deck_position: nullableText(40), contents: nullableText(120) },
        required: ["id", "name", "type", "deck_position", "contents"],
      },
    },
    liquids: {
      type: "array",
      maxItems: 16,
      items: {
        type: "object",
        properties: { name: text(60), labware_id: text(40), volume_ul: nullableNum, liquid_class: nullableText(60) },
        required: ["name", "labware_id", "volume_ul", "liquid_class"],
      },
    },
    steps: {
      type: "array",
      minItems: 1,
      maxItems: 30,
      items: {
        type: "object",
        properties: {
          id: text(8),
          action: { type: "string", enum: STEP_ACTIONS },
          description: text(120),
          source: nullableText(80),
          destination: nullableText(80),
          volume_ul: nullableNum,
          tips: nullableText(60),
          repeat: nullableText(80),
          notes: nullableText(240),
        },
        required: ["id", "action", "description", "source", "destination", "volume_ul", "tips", "repeat", "notes"],
      },
    },
    constraints: textList(8),
    open_questions: textList(8),
  },
  required: ["title", "summary", "assumptions", "labware", "liquids", "steps", "constraints", "open_questions"],
};

// ---------------------------------------------------------------------------
// Prompts
// ---------------------------------------------------------------------------

function requestBlock(
  platform: Platform,
  instrument: Instrument,
  prompt: string,
  clarifications: Clarification[],
  list?: SpecTransfers,
): string {
  const qa = clarifications.length
    ? "\n\nAnswers to earlier questions:\n" +
      clarifications.map((c) => `- Q: ${c.question}\n  A: ${c.answer}`).join("\n")
    : "";
  const attached = list ? `\n\nTransfer list, already read and checked: ${list.summary}` : "";
  return `Target platform: ${PLATFORMS[platform]}\n${describeInstrument(platform, instrument)}\n\nWorkflow request:\n${prompt}${attached}${qa}`;
}

/** Points to reword, including the guesses the requester let stand. */
function pointsBlock(finalPrompt?: FinalPrompt): string {
  if (!finalPrompt?.points.length) return "";
  return `\n\nPoints:\n${finalPrompt.points.map((p) => `- ${p.topic}: ${p.text}${p.guess ? " (assumed)" : ""}`).join("\n")}`;
}

const ASSESS_SYSTEM = (platform: Platform) => `You are a senior lab automation engineer reviewing a workflow request before anyone writes a liquid-handler method.
Platform notes: ${PLATFORM_NOTES[platform]}

Tasks:
1. in_scope: false if the request is not a lab liquid-handling or plate-handling workflow. Then leave questions empty.
2. understood: the request rewritten in 1-3 plain sentences, as the requester would have written it with every answer already included. Use corrected values only. Never mention the original wording, a correction, or an old value.
3. Check the request for what a method author needs: labware for every source and destination (plate format, tubes, troughs), volumes, liquids and their type (aqueous, viscous, volatile, cells), sample count and well pattern, tip type and when tips change, mixing, incubation or timing, and any other devices (reader, shaker, heater, centrifuge).
4. questions: ask at most 5 short, specific questions, only about gaps that would change the method. Do not ask about things a reasonable default covers; those become assumptions later. Do not repeat a question that already has an answer, and do not ask which heads, gripper or method type to use: they are given. For each, give a topic of one to three words (e.g. "Liquid", "Destination plates"), why it matters (one short sentence) and 2-4 likely answers as suggestions, with your best guess first.
5. transfer: read these from the request and answers, null when not stated. workflow is "stamp" only for whole plates copied straight across (A1 to A1), otherwise "other". volume_ul per well per copy, copies drawn from the same source wells (1 when several source plates share them), source_well_max_ul and dest_well_max_ul (what one well holds). picks: only when the request names individual wells and no transfer list is given, one row for each source well in the order given, with the volume for that well. "200 µL of A1, A7" is 200 µL from each. Work out dest_well from the answers ("down column 1 in order" is A1, B1, C1), the same one for all when pooled, and null until it is known. Otherwise an empty list. Do not calculate anything, and do not ask whether the source holds enough: that is checked separately.
6. key_points: when points are listed with the request, return each one with the same topic and its text rewritten as a short fact that fits the rewritten request (e.g. "whoops, I meant 30" becomes "30 µL per well"). Otherwise an empty list.
7. ready: true when no questions remain.

${TRANSFER_RULES}`;

const PLAN_SYSTEM = (platform: Platform) => `You are a senior lab automation engineer. Turn the workflow request into a structured method plan for ${PLATFORMS[platform]}. A separate tool will later write the actual method from your plan, so be precise and complete.
Platform notes: ${PLATFORM_NOTES[platform]}

Rules:
- Use only the heads and gripper the instrument has. For whole-plate transfers, use the 96-channel head (96 head, MCA96 or VVP) when it has one, unless the user chose another.
- Use the answers given. Where information is still missing, choose a conservative, common default and record it in assumptions.
- labware: every plate, tube rack, trough and tip box, with short ids (e.g. src_plate, dst_plate, tips_200). deck_position only if known.
- liquids: what is in each labware and roughly how much (µL), with a liquid class name when known.
- steps: in execution order, ids s1, s2, ... Use source/destination labware ids and well ranges (e.g. "src_plate A1:H12"). Put volumes in volume_ul. Use loop_start and loop_end to bracket blocks that repeat, with repeat describing the loop (e.g. "for each of 12 columns").
- Use tip_pickup / tip_eject for tips, transfer for an aspirate-then-dispense move, and read only for a plate reader or barcode read. Put worklist or calculation logic in notes, with the formula written out and checked.
- constraints: hard requirements (sterility, timing limits, temperature, order).
- open_questions: anything that must be confirmed before the method can run. Not source volumes or dead volume: assume there is enough, unless the numbers given do not add up.
- Keep descriptions short (under 15 words) and notes to one or two sentences.
- When a transfer list is given, its rows go to the method separately: write one loop "for each row of the transfer list" and do not list or invent rows.
- Never write one step per well, column or sample: use one loop_start/loop_end block with repeat instead. At most 30 steps.`;

/** The new prompt: the model's rewrite, with our own record of what is still a guess. */
export function refinePrompt(finalPrompt: FinalPrompt, { understood, key_points }: Assessment): FinalPrompt {
  const reworded = new Map((key_points ?? []).map((p) => [p.topic.trim().toLowerCase(), p.text.trim()]));
  return {
    summary: understood || finalPrompt.summary,
    points: finalPrompt.points.map((p) => ({ ...p, text: reworded.get(p.topic.trim().toLowerCase()) || p.text })),
  };
}

// ---------------------------------------------------------------------------
// Pipeline
// ---------------------------------------------------------------------------

export async function assessWorkflow(
  env: Env,
  platform: Platform,
  instrument: Instrument,
  prompt: string,
  clarifications: Clarification[],
  finalPrompt?: FinalPrompt,
  file?: ReadUpload,
  list?: SpecTransfers,
) {
  const assessment = await chatJson<Assessment>(
    env,
    [
      { role: "system", content: ASSESS_SYSTEM(platform) },
      { role: "user", content: requestBlock(platform, instrument, prompt, clarifications, list) + pointsBlock(finalPrompt) },
    ],
    ASSESSMENT_SCHEMA,
    { maxTokens: 2600 },
  );
  // Settled first: every later answer depends on the volumes being possible.
  if (!assessment.in_scope) return assessment;
  const moves = (file ?? typedTransfers(assessment.transfer?.picks))?.moves;
  const supply = moves
    ? capacityQuestion(moves, assessment.transfer, clarifications)
    : supplyQuestion(assessment.transfer, clarifications);
  if (!supply) return assessment;
  return { ...assessment, ready: false, questions: [supply, ...assessment.questions] };
}

export async function planWorkflow(
  env: Env,
  platform: Platform,
  instrument: Instrument,
  prompt: string,
  clarifications: Clarification[],
  finalPrompt?: FinalPrompt,
  transfer?: Transfer,
  file?: ReadUpload,
  fileSpec?: SpecTransfers,
): Promise<WorkflowSpec> {
  const typed = file ? undefined : typedTransfers(transfer?.picks);
  const list = typed ? toSpec(typed) : fileSpec;
  const plan = await chatJson<WorkflowPlan>(
    env,
    [
      { role: "system", content: PLAN_SYSTEM(platform) },
      { role: "user", content: requestBlock(platform, instrument, prompt, clarifications, list) },
    ],
    PLAN_SCHEMA,
    { maxTokens: 8000 },
  );

  const read = file ?? typed;
  const diagram = read ? transferDiagram(platform, instrument, read, transfer) : stampDiagram(platform, instrument, transfer);
  return {
    schema: SPEC_SCHEMA,
    id: crypto.randomUUID(),
    created_at: new Date().toISOString(),
    platform: { id: platform, name: PLATFORMS[platform] },
    instrument: { ...instrument, warnings: instrumentWarnings(platform, instrument, plan.steps) },
    request: { prompt, ...(finalPrompt ? { final_prompt: finalPrompt } : {}), clarifications },
    ...(list ? { transfers: list } : {}),
    generated_by: { model: modelName(env) },
    ...plan,
    // A template when one fits, otherwise drawn from the steps. Never written by the model, so it always parses.
    diagram: { format: "mermaid", source: diagram ?? workflowToMermaid(plan.steps) },
  };
}
