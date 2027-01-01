import { describeInstrument, type Platform } from "./platforms";
import type { WorkflowSpec } from "./workflow";

/**
 * What the method generator should produce for each platform. Method
 * generation itself is not built yet; this text is the brief Claude Code will
 * get together with the spec JSON.
 */
const TARGET_OUTPUT: Record<Platform, string> = {
  "tecan-evo": "an EVOware Standard method script (.esc) with a matching worktable, and a list of the liquid classes it uses",
  "hamilton-venus6": "a VENUS 6 method (.med with its HSL), deck layout (.lay) and the liquid classes it uses",
  "dd-method-manager": "a Method Manager method for the Lynx, with its deck layout and liquid handling parameters",
};

/** Where a platform counts wells differently from the spec. */
const WELL_ORDER: Partial<Record<Platform, string>> = {
  "dd-method-manager":
    " A Method Manager VI string lists the wells across the rows (A01, A02 ... A12, B01), not in portrait order. Place each volume by its well name, never by its row number in the list.",
};

/** The refined prompt, with the points the requester never confirmed marked. */
function finalPromptText({ request: { final_prompt: final } }: WorkflowSpec): string {
  if (!final) return "";
  const points = final.points.map((p) => `- ${p.topic}: ${p.text}${p.guess ? " (our guess, not confirmed)" : ""}`);
  return `\nWhat we understood: ${final.summary}\n${points.join("\n")}\n`;
}

/** The rows stay in the spec: a long list would only bloat the brief. */
function transfersText({ platform, transfers: file }: WorkflowSpec): string {
  if (!file) return "";
  const buffer = file.kind === "concentrations" ? " Rows from `Diluent` come first and have no source well." : "";
  const left = file.left_out.length ? `\nLeft out. Tell the requester, and do not pipette these:\n${file.left_out.map((l) => `- ${l}`).join("\n")}\n` : "";
  return `
## Transfer list
${file.summary}

Every transfer is CSV text in the spec's \`transfers.csv\` field (not a separate file), with the columns \`source,source_well,dest,dest_well,volume_ul\`. Use those rows exactly, and do not retype them. They are in portrait order by destination (A1, B1 ... H1, A2), and the sources can be scattered: tip 1 takes the first row, tip 2 the next. Let the tips work together: aspirate each sample with its own tip, then dispense every tip that lines up in one step.${WELL_ORDER[platform.id] ?? ""}${buffer}
${left}`;
}

/** Markdown brief for Claude Code. The spec JSON is the source of truth; this frames it. */
export function buildHandoffPrompt(spec: WorkflowSpec): string {
  const list = (items: string[]) => (items.length ? items.map((i) => `- ${i}`).join("\n") : "- None");
  return `# Generate a ${spec.platform.name} method

Write ${TARGET_OUTPUT[spec.platform.id]} for the workflow below.

The attached \`workflow-spec.json\` (schema \`${spec.schema}\`) is the source of truth. It was drafted by an AI model (${spec.generated_by.model}) and reviewed by the requester through clarifying questions.

## Workflow
**${spec.title}**: ${spec.summary}

What the requester typed: ${spec.request.prompt}
${finalPromptText(spec)}${transfersText(spec)}
## Instrument and method type
${spec.instrument ? describeInstrument(spec.platform.id, spec.instrument) : "Not given. Ask which heads the instrument has."}

Found by the planner's own checks:
${list(spec.instrument?.warnings ?? [])}

## Before you write anything
These points are unresolved. Ask the Logistics agent about each one, or state the value you will use:
${list(spec.open_questions)}

The drafting model assumed the following. Check each against the platform before relying on it:
${list(spec.assumptions)}

## Rules
- How the method is built is your decision, as the agent for this platform. The spec sets the workflow and the science.
- Use only the labware, liquids and steps in the spec. Do not add steps; flag gaps instead.
- Keep the step order and the loop structure (loop_start / loop_end) in the spec.
- Meet every constraint:
${list(spec.constraints)}
- Assume each source holds enough, unless the spec says otherwise. Do not ask about source or dead volume.
- Aspirate with liquid level detection (cLLD on the 8-span, the VVP's own LLD). The one exception is a full transfer or reformat that empties the well: then aspirate the largest volume from 0.1 mm above the well bottom (z-max), with LLD off and no dead volume.
- Send questions to the Logistics agent, which speaks with the requester. Do not ask the requester directly.
- For cells, aspirate and dispense gently, and say which speeds you used.
- Dispense above the final liquid level, worked out from the volume in the well.
- Pick liquid classes and tip types that suit each liquid, and say which ones you picked.
- After a simulation, prove the wells: for each transfer, list the source well, tip, destination well and volume from the software's own log or report, and compare them with the spec. Do not use your own script as the proof.
- Note any step that needs a simulation run or a wet test before production use.

## Flow
\`\`\`mermaid
${spec.diagram.source}
\`\`\`
`;
}
