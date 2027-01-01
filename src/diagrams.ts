import { batchMoves, type Batch } from "./batches";
import { HEADS, type Instrument, type Platform } from "./platforms";
import type { Transfer } from "./logistics";
import { escape } from "./mermaid";
import { DILUENT, range, type Move, type ReadUpload } from "./transfers";

/**
 * Reusable diagrams. The Logistics agent picks the template and fills the
 * numbers in; each platform supplies its own wording for how it does a step.
 * No model writes any of this, so a diagram costs no tokens and always parses.
 */

/** How one platform does the steps of a whole-plate stamp on its 96-channel head. */
type HeadWords = {
  head: string;
  tipsOn: string;
  aspirate: string;
  dispense: string;
  tipsOff: string;
  /** Most the head takes up in one go with its usual tips, in µL. */
  max_ul: number;
};

// From the platform agents' own plans for training prompt 1 (2026-12-31).
const HEAD_96: Record<Platform, { id: string; words: (heads: string[]) => HeadWords }> = {
  "tecan-evo": {
    id: "mca96",
    words: (heads) => {
      const nested = heads.includes("roma"); // nested tips leave a wafer only a RoMa can remove
      return {
        head: "MCA96",
        tipsOn: `Get 96 ${nested ? "nested" : "boxed"} 200 µL DiTis`,
        aspirate: "MCA96 aspirate",
        dispense: "MCA96 free dispense",
        tipsOff: nested ? "Drop tips, then RoMa moves the empty wafer to waste" : "Drop tips in waste",
        max_ul: 190,
      };
    },
  },
  "hamilton-venus6": {
    id: "96",
    words: () => ({
      head: "CO-RE 96 head",
      tipsOn: "Pick up 96 CO-RE tips",
      aspirate: "Aspirate with liquid following",
      dispense: "Jet dispense",
      tipsOff: "Eject 96 tips",
      max_ul: 1000,
    }),
  },
  "dd-method-manager": {
    id: "vvp",
    words: () => ({
      head: "VVP96",
      tipsOn: "Load Tips(VVP96)",
      aspirate: "Aspirate(VVP96)",
      dispense: "Dispense(VVP96)",
      tipsOff: "Eject tips",
      max_ul: 1000,
    }),
  },
};

const STYLE = `  classDef liquid fill:#e3f2fd,stroke:#1e88e5,color:#0d2a40
  classDef tips fill:#f3e5f5,stroke:#8e24aa,color:#2e0f38
  classDef labware fill:#fff3e0,stroke:#fb8c00,color:#3e2400
  classDef control fill:#eceff1,stroke:#607d8b,color:#1f2a30`;

/** One head-full per plate: every well keeps its own tip for the whole run. */
const STAMP_96 = `flowchart TD
  start(["Start"]) --> deck["Deck: 1 source + {copies} destination plates"]:::labware
  deck --> on["{tipsOn}"]:::tips
  on --> {first}
{mix}  subgraph each ["Repeat for each of {copies} plates, same tips"]
    asp["{aspirate}<br/>{pass} µL from source{passes}"]:::liquid --> disp["{dispense}<br/>{pass} µL, A1 to A1"]:::liquid
  end
  each --> off["{tipsOff}"]:::tips
  off --> done(["End: {head} empty, plates on deck"])
${STYLE}`;

/** 8 channels: column by column, with fresh tips for each column's samples. */
const STAMP_8 = `flowchart TD
  start(["Start"]) --> deck["Deck: 1 source + {copies} destination plates"]:::labware
  deck --> column
  subgraph column ["Repeat for each column, new tips each time"]
    on["Pick up 8 tips"]:::tips --> {first}
{mix}    subgraph each ["Repeat for each of {copies} plates, same tips"]
      asp["Aspirate {volume} µL<br/>source column"]:::liquid --> disp["Dispense {volume} µL<br/>same column"]:::liquid
    end
    each --> off["Drop 8 tips"]:::tips
  end
  column --> done(["End: no tips, plates on deck"])
${STYLE}`;

/** Every sample gets its own tip, and the tips work together. One batch fits in a single pass. */
const PICK_ONCE = `flowchart TD
  start(["Start"]) --> deck["Deck: {plates}"]:::labware
  deck --> {first}
{mix}  on["{tipsOn}"]:::tips --> asp["{aspirate}"]:::liquid
  asp --> disp["{dispense}"]:::liquid
  disp --> off["{tipsOff}"]:::tips
  off --> done(["End: no tips, plates on deck"])
${STYLE}`;

const PICK_BATCHES = `flowchart TD
  start(["Start"]) --> deck["Deck: {plates}"]:::labware
  deck --> {first}
{mix}  subgraph each ["Repeat {batches} times, {most} tips at a time, new tips each time"]
    on["{tipsOn}"]:::tips --> asp["{aspirate}"]:::liquid
    asp --> disp["{dispense}"]:::liquid
    disp --> off["{tipsOff}"]:::tips
  end
  each --> done(["End: no tips, plates on deck"])
${STYLE}`;

// MM4 loads the whole head: it has no way to take only some tips (its agent, 2026-12-31).
const TIP_WORDS: Record<Platform, { head: string; on: string; off: string }> = {
  "tecan-evo": { head: "8-span", on: "Get {n} DiTis", off: "Drop the DiTis in waste" },
  "hamilton-venus6": { head: "8-span", on: "Pick up {n} CO-RE tips", off: "Eject the tips" },
  "dd-method-manager": { head: "vvp", on: "Load a box of 96 tips (VVP)<br/>{n} channels used", off: "Eject the tips" },
};

const fill = (template: string, values: Record<string, string | number>) =>
  template.replace(/\{(\w+)\}/g, (_, key: string) => String(values[key]));

/**
 * The diagram for a straight whole-plate stamp, or null when no template fits
 * and the planned steps should be drawn instead.
 */
export function stampDiagram(platform: Platform, { heads }: Instrument, transfer: Transfer | undefined): string | null {
  const { workflow, volume_ul: volume, copies, mix_source, multi_dispense } = transfer ?? {};
  if (workflow !== "stamp" || multi_dispense) return null;
  if (!volume || volume <= 0 || !copies || !Number.isInteger(copies) || copies < 1) return null;

  const mix = mix_source ? '  mix["Mix source wells"]:::liquid --> each\n' : "";
  const values = { volume, copies, mix, first: mix ? "mix" : "each" };

  const { id, words } = HEAD_96[platform];
  if (heads.includes(id)) {
    const w = words(heads);
    const n = Math.ceil(volume / w.max_ul);
    const pass = Math.round((volume / n) * 10) / 10;
    return fill(STAMP_96, { ...values, ...w, pass, passes: n > 1 ? `<br/>${n} equal passes` : "" });
  }
  const has8 = HEADS[platform].some((h) => h.id === "8-span") && heads.includes("8-span");
  return has8 ? fill(STAMP_8, values) : null;
}

/** The diagram for a cherry-pick or a normalization, from its transfer list. */
export function transferDiagram(platform: Platform, { heads }: Instrument, read: ReadUpload, transfer?: Transfer): string | null {
  const words = TIP_WORDS[platform];
  if (!heads.includes(words.head)) return null;
  const normalize = read.kind === "concentrations";
  const samples = normalize ? read.moves.filter((m) => m.source !== DILUENT) : read.moves;
  const diluents = normalize ? read.moves.filter((m) => m.source === DILUENT) : [];

  const safe = (name: string) => escape(name.slice(0, 40));
  const names = (pick: (m: Move) => string) => {
    const all = [...new Set(read.moves.map(pick))];
    return all.length > 3 ? `${all.length} plates` : all.map(safe).join(", ");
  };
  const before: { id: string; node: string }[] = [];
  if (transfer?.mix_source) before.push({ id: "mix", node: 'mix["Mix source wells"]:::liquid' });
  if (diluents.length) before.push({ id: "dil", node: `dil["Add diluent to ${diluents.length} wells<br/>${range(diluents)}"]:::liquid` });

  const batches = plan(platform, samples);
  const total = (of: "aspirations" | "dispenses") => batches.reduce((sum, b) => sum + b[of], 0);
  const sizes = batches.map((b) => b.moves.length);
  const most = Math.max(...sizes);
  const steps = (n: number, what: string) => `${n} ${what}${n === 1 ? "" : "s"}`;
  const once = batches.length === 1;
  const ids = [...before.map((b) => b.id), once ? "on" : "each"];
  const used = sizes.every((n) => n === most) ? String(most) : `up to ${most}`;
  const shared = {
    plates: `${names((m) => m.source)} → ${names((m) => m.dest)}`,
    first: ids[0],
    mix: before.map((b, i) => `  ${b.node} --> ${ids[i + 1]}\n`).join(""),
    tipsOn: words.on.replace("{n}", used),
    tipsOff: words.off,
  };
  if (!once || samples.length > 8) {
    return fill(once ? PICK_ONCE : PICK_BATCHES, {
      ...shared,
      batches: batches.length,
      most: used,
      aspirate: `Aspirate ${range(samples)}<br/>${steps(total("aspirations"), "aspiration")} in all`,
      dispense: `Dispense ${range(samples)}<br/>${steps(total("dispenses"), "dispense")} in all`,
    });
  }
  const tips = (say: (m: Move) => string) => samples.map((m, i) => `Tip ${i + 1}: ${say(m)}`).join("<br/>");
  return fill(PICK_ONCE, {
    ...shared,
    aspirate: `${steps(total("aspirations"), "aspiration")}<br/>${tips((m) => `${m.source_well || safe(m.source)}, ${m.volume_ul} µL`)}`,
    dispense: `${steps(total("dispenses"), "dispense")}${total("dispenses") === 1 && most > 1 ? `, all ${most} tips together` : ""}<br/>${tips((m) => m.dest_well)}`,
  });
}

/** The VVP sets a volume per tip, so it does a plate in one go when no well changes place. */
function plan(platform: Platform, samples: Move[]): Batch[] {
  if (platform !== "dd-method-manager") return batchMoves(samples);
  const plates = new Map<string, Move[]>();
  for (const m of samples) plates.set(`${m.source}\n${m.dest}`, [...(plates.get(`${m.source}\n${m.dest}`) ?? []), m]);
  const straight = samples.every((m) => m.source_well === m.dest_well && /^[A-H]([1-9]|1[0-2])$/.test(m.source_well));
  return straight ? [...plates.values()].map((moves) => ({ moves, aspirations: 1, dispenses: 1 })) : batchMoves(samples, true);
}
