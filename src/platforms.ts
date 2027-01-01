/** Liquid-handling platforms the assistant plans workflows for. */
export const PLATFORMS = {
  "tecan-evo": "Tecan Freedom EVO (EVOware)",
  "hamilton-venus6": "Hamilton VENUS 6",
  "dd-method-manager": "Dynamic Devices Method Manager",
} as const;

export type Platform = keyof typeof PLATFORMS;

export function isPlatform(value: unknown): value is Platform {
  return typeof value === "string" && Object.hasOwn(PLATFORMS, value);
}

/**
 * Short platform notes for the model: what a method author on that platform
 * needs pinned down. Kept brief on purpose: the local model is slow to read
 * long prompts, and the detail matters more at method-generation time.
 */
export const PLATFORM_NOTES: Record<Platform, string> = {
  "tecan-evo":
    "Tecan Freedom EVO with EVOware. Methods need worktable carriers and grid/site positions, " +
    "the arm used (LiHa pipetting arm, MCA 96/384 head, RoMa plate gripper), fixed tips vs disposable tips (DiTi) " +
    "with wash station use, and an EVOware liquid class per liquid.",
  "hamilton-venus6":
    "Hamilton STAR/Vantage with VENUS 6. Methods need a deck layout (carriers, labware, sequences), " +
    "the channels used (1 mL/5 mL independent channels or the CO-RE 96 head), CO-RE tip type and size, " +
    "a liquid class per liquid, and the gripper (iSWAP or CO-RE grip) for plate moves.",
  "dd-method-manager":
    "Dynamic Devices Lynx with Method Manager. Methods need deck positions and labware, " +
    "the pipetting head used (e.g. the 96-channel VVP head with per-channel volumes, or single-channel heads), " +
    "tip type, liquid handling parameters per liquid, and the gripper for plate moves.",
};

/** What the requester can tick for each platform. At least one `pipette` is needed. */
export type Head = { id: string; label: string; kind: "pipette" | "gripper" };

export const HEADS: Record<Platform, Head[]> = {
  "dd-method-manager": [
    { id: "vvp", label: "VVP", kind: "pipette" },
    { id: "384", label: "384 head", kind: "pipette" },
    { id: "gripper", label: "Gripper", kind: "gripper" },
  ],
  "tecan-evo": [
    { id: "8-span", label: "8-span", kind: "pipette" },
    { id: "mca96", label: "MCA96", kind: "pipette" },
    { id: "roma", label: "RoMa", kind: "gripper" },
  ],
  "hamilton-venus6": [
    { id: "8-span", label: "8-span", kind: "pipette" },
    { id: "96", label: "96 head", kind: "pipette" },
    { id: "384", label: "384 head", kind: "pipette" },
    { id: "iswap", label: "iSWAP", kind: "gripper" },
  ],
};

export const METHOD_STYLES = {
  agent: { label: "Agent choice", help: "The platform agent picks the best fit and says why." },
  native: {
    label: "Native",
    help: "A method your scientists can open and edit in the vendor software.",
    warning:
      "Native methods only use what the vendor software offers. If the workflow needs more, such as a device without a driver, you may need extra functionality. We will flag it when we detect it.",
  },
  api: { label: "API / Python", help: "Started and controlled by other software." },
  worklist: { label: "Worklist", help: "A file carries the wells and volumes, and the method stays the same." },
} as const;

export type MethodStyle = keyof typeof METHOD_STYLES;

export type Instrument = { heads: string[]; method: MethodStyle };

/** Everything the prompt form needs, so the page and the planner share one list. */
export const FORM_OPTIONS = {
  platforms: (Object.keys(HEADS) as Platform[]).map((id) => ({ id, label: PLATFORMS[id], heads: HEADS[id] })),
  methods: Object.entries(METHOD_STYLES).map(([id, style]) => ({ id, ...style })),
};

/** Checks the form's choices. Returns a message for the requester when they do not fit the platform. */
export function parseInstrument(platform: Platform, heads: unknown, method: unknown): Instrument | string {
  const known = HEADS[platform];
  const ids = Array.isArray(heads) ? [...new Set(heads)] : [];
  const unknown = ids.find((id) => !known.some((h) => h.id === id));
  if (unknown !== undefined) return `${PLATFORMS[platform]} has no "${String(unknown).slice(0, 40)}" option.`;
  if (!known.some((h) => h.kind === "pipette" && ids.includes(h.id))) {
    return `Pick at least one pipetting head: ${known.filter((h) => h.kind === "pipette").map((h) => h.label).join(", ")}.`;
  }
  const style = method ?? "agent";
  if (typeof style !== "string" || !Object.hasOwn(METHOD_STYLES, style)) {
    return `Unknown method type. Use one of: ${Object.keys(METHOD_STYLES).join(", ")}.`;
  }
  // In the platform's own order, whatever order they were ticked in.
  return { heads: known.filter((h) => ids.includes(h.id)).map((h) => h.id), method: style as MethodStyle };
}

/** The choices in words, for the model and for the handoff brief. */
export function describeInstrument(platform: Platform, { heads, method }: Instrument): string {
  const names = (have: boolean) => HEADS[platform].filter((h) => heads.includes(h.id) === have).map((h) => h.label);
  const missing = names(false);
  return (
    `The instrument has: ${names(true).join(", ")}.` +
    (missing.length ? ` It does not have: ${missing.join(", ")}.` : "") +
    ` Method type wanted: ${METHOD_STYLES[method].label}. ${METHOD_STYLES[method].help}`
  );
}

/** Steps the chosen instrument or method type may not cover. Checked in code, not by the model. */
export function instrumentWarnings(
  platform: Platform,
  { heads, method }: Instrument,
  steps: { id: string; action: string }[],
): string[] {
  const where = (...actions: string[]) => steps.filter((s) => actions.includes(s.action)).map((s) => s.id);
  const warnings: string[] = [];
  const gripper = HEADS[platform].find((h) => h.kind === "gripper");
  const moves = where("move_labware");
  if (moves.length && gripper && !heads.includes(gripper.id)) {
    warnings.push(`Plates are moved (${moves.join(", ")}), but ${gripper.label} is not selected. An operator would have to move them.`);
  }
  const devices = where("read", "shake", "incubate");
  if (devices.length && method === "native") {
    warnings.push(`A native method needs a driver in the vendor software for the device in ${devices.join(", ")}. Without one, this needs extra functionality.`);
  }
  return warnings;
}
