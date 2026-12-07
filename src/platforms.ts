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
