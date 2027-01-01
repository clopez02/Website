import { HEADS, type Instrument, type Platform } from "./platforms";
import type { Transfer } from "./logistics";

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
