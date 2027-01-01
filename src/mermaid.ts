import type { Step, StepAction } from "./workflow";

/**
 * Build a Mermaid flowchart from the plan's steps. Generated in code (not by
 * the model) so the diagram always parses and always matches the spec.
 */
export function workflowToMermaid(steps: Step[]): string {
  const lines = ["flowchart TD", '  start(["Start"])'];
  const loopStack: string[] = [];
  let prev = "start";

  steps.forEach((step, i) => {
    const node = `s${i + 1}`;
    lines.push(`  ${node}${shape(step.action, label(step, i + 1))}:::${category(step.action)}`);
    lines.push(`  ${prev} --> ${node}`);

    if (step.action === "loop_start") loopStack.push(node);
    if (step.action === "loop_end") {
      const head = loopStack.pop();
      if (head) lines.push(`  ${node} -.->|next iteration| ${head}`);
    }
    prev = node;
  });

  lines.push('  finish(["End"])', `  ${prev} --> finish`);
  lines.push(
    "  classDef liquid fill:#e3f2fd,stroke:#1e88e5,color:#0d2a40",
    "  classDef tips fill:#f3e5f5,stroke:#8e24aa,color:#2e0f38",
    "  classDef labware fill:#fff3e0,stroke:#fb8c00,color:#3e2400",
    "  classDef device fill:#e8f5e9,stroke:#43a047,color:#11331a",
    "  classDef control fill:#eceff1,stroke:#607d8b,color:#1f2a30",
  );
  return lines.join("\n");
}

function category(action: StepAction): string {
  switch (action) {
    case "aspirate":
    case "dispense":
    case "transfer":
    case "mix":
    case "serial_dilution":
      return "liquid";
    case "tip_pickup":
    case "tip_eject":
    case "wash_tips":
      return "tips";
    case "move_labware":
      return "labware";
    case "incubate":
    case "shake":
    case "read":
      return "device";
    default:
      return "control";
  }
}

function shape(action: StepAction, text: string): string {
  switch (action) {
    case "loop_start":
      return `{{"${text}"}}`;
    case "loop_end":
      return `(["${text}"])`;
    case "user_prompt":
      return `[/"${text}"/]`;
    case "move_labware":
      return `[["${text}"]]`;
    default:
      return `["${text}"]`;
  }
}

function label(step: Step, n: number): string {
  const parts = [`${n}. ${clip(step.description, 70)}`];
  if (step.action === "loop_start" && step.repeat) parts.push(clip(step.repeat, 50));
  const route = [step.source, step.destination].filter(Boolean).join(" → ");
  if (route) parts.push(clip(route, 60));
  if (step.volume_ul != null) parts.push(`${step.volume_ul} µL`);
  return parts.map(escape).join("<br/>");
}

function clip(text: string, max: number): string {
  const flat = text.replace(/\s+/g, " ").trim();
  return flat.length > max ? `${flat.slice(0, max - 1)}…` : flat;
}

/** Mermaid entity codes, so model text cannot break out of a quoted label. */
export function escape(text: string): string {
  return text.replace(/[#"<>`]/g, (c) => `#${c.charCodeAt(0)};`);
}
