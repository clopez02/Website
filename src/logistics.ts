import type { Clarification, Question } from "./workflow";

/**
 * The Logistics agent's rules, from logistics-agent/PLAYBOOK.md. Change both together.
 * The model reads numbers out of the request. The arithmetic is done here.
 */
export const TRANSFER_RULES = `For every transfer, make sure these are known, and ask about the ones that are not:
- Source and destination format (24, 96, 384 wells) and well volume, and that each well holds what goes into it. For a large volume in a 96 well plate, ask whether it is a 2.2 mL deep-well.
- Liquid type: aqueous, viscous, volatile or cells.
- Whether tips may be reused. Most users accept it, some do not.
- Whether to mix the source first.
- Well map: a straight stamp (A1 to A1), or any reformatting.
- For many copies of the same wells: whether one aspirate may serve several dispenses. It is less precise, so the best guess is one aspirate per dispense.
Do not ask for a plate's make or part number, deck positions, or whether plates are sealed. Assume unsealed, and all plates on the deck when they fit.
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
