import type { Move } from "./transfers";

/**
 * How many steps a transfer list takes when the tips work together. Rows arrive in portrait
 * order (A1, B1 ... H1, A2). Tip 1 takes the first, tip 2 the next, and so on. Wells that line up
 * down one column are reached in one step, and any others one at a time.
 */
export type Batch = { moves: Move[]; aspirations: number; dispenses: number };

const CHANNELS = 8;

/** `fixed`: tips at a fixed pitch. Otherwise they can spread apart. */
export function batchMoves(moves: Move[], fixed = false): Batch[] {
  const batches: Move[][] = [];
  // Whole runs of lined-up destinations stay together. Short ones share a batch.
  for (const run of lineUp(moves, "dest", fixed)) {
    const last = batches.at(-1);
    if (last && last.length + run.length <= CHANNELS) last.push(...run);
    else batches.push([...run]);
  }
  return batches.map((batch) => ({
    moves: batch,
    aspirations: lineUp(batch, "source", fixed).length,
    dispenses: lineUp(batch, "dest", fixed).length,
  }));
}

/** Consecutive rows that the channels can reach together. */
function lineUp(moves: Move[], end: "source" | "dest", fixed: boolean): Move[][] {
  const at = moves.map((m) => position(m[`${end}_well`]));
  // Tips are 9 mm apart: every row of a 96-well plate, every second row of a 384.
  const step = at.some((p) => p && (p.row > 8 || p.column > 12)) ? 2 : 1;
  const groups: Move[][] = [];
  moves.forEach((move, i) => {
    const group = groups.at(-1);
    const a = at[i - 1], b = at[i];
    const gap = a && b && a.column === b.column ? b.row - a.row : 0;
    // A source with no well is a trough, which every tip reaches.
    const trough = !moves[i - 1]?.[`${end}_well`] && !move[`${end}_well`];
    const together = trough || (fixed ? gap === step : gap >= step);
    if (group && group.length < CHANNELS && moves[i - 1][end] === move[end] && together) group.push(move);
    else groups.push([move]);
  });
  return groups;
}

/** Row and column from 1. Null for a position number, whose place on the plate is not known. */
function position(well: string): { row: number; column: number } | null {
  const m = /^([A-P])(\d+)$/.exec(well);
  return m && { row: m[1].charCodeAt(0) - 64, column: Number(m[2]) };
}

/** Down the columns, plate by plate in the order the plates first appear. */
export function portrait(moves: Move[]): Move[] {
  const plates = new Map<string, number>();
  for (const m of moves) if (!plates.has(m.dest)) plates.set(m.dest, plates.size);
  const rank = (m: Move) => {
    const p = position(m.dest_well);
    return [plates.get(m.dest)!, p?.column ?? 0, p?.row ?? Number(m.dest_well)];
  };
  return [...moves].sort((a, b) => {
    const [x, y] = [rank(a), rank(b)];
    return x[0] - y[0] || x[1] - y[1] || x[2] - y[2];
  });
}
