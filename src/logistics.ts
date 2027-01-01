import { drawn, type Move, type Pick } from "./transfers";
import type { Clarification, Question } from "./workflow";

/**
 * The Logistics agent's rules, from logistics-agent/PLAYBOOK.md. Change both together.
 * The model reads numbers out of the request. The arithmetic is done here.
 */
export const TRANSFER_RULES = `For every transfer, make sure these are known, and ask about the ones that are not:
- Source and destination format (24, 96, 384 wells) and well volume, and that each well holds what goes into it. For a large volume in a 96 well plate, ask whether it is a 2.2 mL deep-well.
- Liquid type: aqueous, viscous, volatile or cells.
- Whether tips may be reused. Most users accept it, some do not.
- Whether to mix the source first. Cells settle: say so, and for cells the best guess is a gentle mix. If the user says no, accept it.
- When several sources go to "a new vessel": pooled together, or kept in separate wells? Ask this first. Best guess: separate. If pooled, ask whether to mix the pool, and do not ask for a well map. A pool must stay below the brim so it can be mixed (about 2,000 µL in a 2.2 mL deep-well). Pooling into one well goes one pick at a time; only a trough lets channels pool together.
- Well map: a straight stamp (A1 to A1), or any reformatting.
- For many copies of the same wells: whether one aspirate may serve several dispenses. It is less precise, so the best guess is one aspirate per dispense.
Assume each source holds enough. Do not ask how much is in it, or about dead volume, unless the user gave a volume that does not add up.
Aspirates use liquid level detection. The exception is a full transfer or reformat, where all the liquid in the well is taken from 0.1 mm above the well bottom with no dead volume: for that, only the largest volume is needed.
Do not ask for a plate's make or part number, deck positions, or whether plates are sealed. Assume unsealed, and all plates on the deck when they fit.
Do not rule a format out by volume alone: some 384-well plates are deep. Well names beyond H12 mean 384.
Processing order is always portrait, down the columns (A1, B1 ... H1, A2), unless the user clearly says otherwise. Tips work together, one sample each, so separate picks are aspirated one by one and dispensed in one step when the destinations run down a column.
For picks with no destination given, the best guess is down column 1 in the order listed (A1, B1, C1). If the user asks for wells along a row, keep them, and say that a column would need only one dispense.
Normalization wells below the target are left out and reported. Do not offer to transfer them undiluted; do it only if the user asks.
When a file is attached, its wells, volumes and well map are settled: do not ask about them. Still check that the labware fits them.
For a normalization with no file, ask for the transfer file: either start concentrations with a target, or a list of volumes. Ask the same for a cherry-pick that does not say which wells and volumes.
When tips are reused, each source well keeps its own tip. Never share a tip between samples.
Never change the labware the user named, and never swap in other labware to make the volumes work. Combine related points into one question.`;

/** What the model reads out of the request. Null when not stated. */
export type Transfer = {
  /** "stamp" is a whole plate copied straight across, A1 to A1. */
  workflow: "stamp" | "other";
  volume_ul: number | null;
  copies: number | null;
  source_well_max_ul: number | null;
  mix_source: boolean | null;
  multi_dispense: boolean | null;
  dest_well_max_ul: number | null;
  /** Wells named one by one in the prompt, when there is no file. */
  picks: Pick[];
};

/** The usual 96 deep-well, used when the source plate is not given. */
const DEEP_WELL_UL = 2200;

/** One source plate cannot fill every copy: ask, rather than change the user's setup. */
export function supplyQuestion(transfer: Transfer | undefined, answered: Clarification[]): Question | null {
  const { volume_ul: volume, copies, source_well_max_ul: stated } = transfer ?? {};
  if (!volume || !copies || volume <= 0 || copies <= 1) return null;
  const max = stated && stated > 0 ? stated : DEEP_WELL_UL;
  const need = volume * copies;
  if (need <= max) return null;
  const question = `${copies} x ${volume} µL needs ${need} µL from each source well, plus dead volume. Can you double-check the volumes, or do you have more than one source plate?`;
  if (answered.some((c) => c.question === question)) return null;
  const plates = Math.ceil(copies / Math.max(1, Math.floor(max / volume)));
  return {
    id: "supply",
    topic: "Volumes",
    question,
    why: stated ? `You said the source wells hold ${max} µL.` : `A typical 96 deep-well plate holds ${max} µL in each well.`,
    suggestions: [
      ...(volume < max ? [`I have ${plates} or more source plates`] : []),
      `${volume} µL is the total for all ${copies} copies`,
      "The volumes need correcting",
    ],
  };
}

/** More than a well holds, by the plate sizes the user gave: ask, rather than change anything. */
export function capacityQuestion(moves: Move[], transfer: Transfer | undefined, answered: Clarification[]): Question | null {
  for (const end of ["source", "dest"] as const) {
    const max = transfer?.[`${end}_well_max_ul`];
    if (!max || max <= 0) continue;
    const over = [...drawn(moves.filter((m) => m[`${end}_well`]), end)].filter(([, ul]) => ul > max);
    if (!over.length) continue;
    const [place, ul] = over.reduce((a, b) => (b[1] > a[1] ? b : a));
    const question = `${place} ${end === "source" ? "must supply" : "would receive"} ${Math.round(ul * 100) / 100} µL, and its wells hold ${max} µL. Can you double-check the volumes and the plate?`;
    if (answered.some((c) => c.question === question)) continue;
    return {
      id: "capacity",
      topic: "Volumes",
      question,
      why: over.length > 1 ? `${over.length} wells are over the limit.` : "This well is over the limit.",
      suggestions: ["The volumes need correcting", "The plate holds more than that"],
    };
  }
  return null;
}
