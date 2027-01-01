import { portrait } from "./batches";

/**
 * Reads the file behind a cherry-pick or a normalization. Two kinds:
 *   volumes         one line per transfer: source, source well, destination, destination well, volume
 *   concentrations  one line per well with its measured concentration; the volumes are worked out here
 * Columns are matched by name, then by what they hold, and the requester can correct the match.
 * Every line is checked in code. The model only ever sees the one-line summary.
 */

export type UploadKind = "volumes" | "concentrations";
type Field = "source" | "source_well" | "dest" | "dest_well" | "volume_ul" | "conc" | "target_conc" | "final_ul";

/** What the page sends: the file's text, and any choices the requester made. */
export type Upload = {
  csv: string;
  kind?: UploadKind;
  /** Field -> column number, from 0, for the ones the requester picked. Null: not in the file. */
  columns?: Partial<Record<Field, number | null>>;
  target_conc?: number | null;
  final_ul?: number | null;
};

export type Move = { source: string; source_well: string; dest: string; dest_well: string; volume_ul: number };

/** A transfer as typed in the prompt, before every part of it is known. */
export type Pick = { source_well: string; dest_well: string | null; volume_ul: number | null };

/** One line of the file, with what was worked out for it. */
export type Row = { line: number; cells: string[]; diluent?: number; sample?: number; left_out?: string };

export type ReadUpload = {
  kind: UploadKind;
  headers: string[];
  columns: Partial<Record<Field, number | null>>;
  /** Fields matched by what the column holds, because no header said so. */
  guessed: Field[];
  fields: { id: Field; label: string; required: boolean }[];
  /** Not empty: the file cannot be used yet. */
  problems: string[];
  /** Lines or wells deliberately not pipetted, and why. */
  left_out: string[];
  summary: string;
  rows: Row[];
  moves: Move[];
};

/** Goes into the spec. `csv` uses the column names the platform agents already read. */
export type SpecTransfers = {
  kind: UploadKind;
  summary: string;
  left_out: string[];
  target_conc?: number;
  final_ul?: number;
  csv: string;
};

const MAX_ROWS = 1536;
export const MAX_UPLOAD_CHARS = 200_000;
/** The shared dilution floor (volMin). Platform agents may need more. */
const MIN_UL = 2;
const SHOWN = 8;
/** The diluent's name in the transfer list. It has no source well. */
export const DILUENT = "Diluent";

const FIELDS: Record<UploadKind, { id: Field; label: string; required: boolean }[]> = {
  volumes: [
    { id: "source", label: "Source plate", required: false },
    { id: "source_well", label: "Source well", required: true },
    { id: "dest", label: "Destination plate", required: false },
    { id: "dest_well", label: "Destination well", required: true },
    { id: "volume_ul", label: "Volume (µL)", required: true },
  ],
  concentrations: [
    { id: "source", label: "Source plate", required: false },
    { id: "source_well", label: "Well", required: true },
    { id: "conc", label: "Concentration", required: true },
    { id: "target_conc", label: "Target concentration", required: false },
    { id: "final_ul", label: "Final volume (µL)", required: false },
  ],
};

/** Headers as people write them, lower case with everything but letters and digits removed. */
const NAMES: Record<Field, RegExp> = {
  source: /^((source|src|from)(plate|labware|label|rack|barcode|id|name)?|plate(id|name|barcode)?)$/,
  source_well: /^((source|src|from)(well|position|pos|wellid)|well|wellid)$/,
  dest: /^(dest|destination|dst|target|to)(plate|labware|label|rack|barcode|id|name)?$/,
  dest_well: /^(dest|destination|dst|target|to)(well|position|pos|wellid)$/,
  volume_ul: /^(transfer)?(volume|vol)(ul|µl|μl)?$/,
  conc: /^(start|starting|initial|current|measured|stock|sample)?(conc|concentration)(ngul|ngµl|ngμl|ugml|mgml|nm|um|mm)?$/,
  target_conc: /^((target|final|end|desired|normalized)(conc|concentration)(ngul|ngµl|ngμl|ugml|mgml|nm|um|mm)?|target)$/,
  final_ul: /^(final|total|target|end)(volume|vol)(ul|µl|μl)?$/,
};

const WELL = /^([A-P])0*([1-9]|1\d|2[0-4])$/i;
const POSITION = /^[1-9]\d{0,3}$/;

export function readUpload(upload: Upload): ReadUpload {
  const { rows, comma } = splitRows(upload.csv);
  const noHeader = rows.length > 0 && rows[0].cells.some((c) => WELL.test(c));
  const headers = (rows[0]?.cells ?? []).map((c, i) => (noHeader || !c ? `Column ${i + 1}` : c));
  const lines: Row[] = (noHeader ? rows : rows.slice(1)).map(({ line, cells }) => ({ line, cells: headers.map((_, i) => cells[i] ?? "") }));
  const toNumber = (text: string) => {
    const plain = comma ? text.replace(",", ".") : text;
    return /^\d*\.?\d+(e[+-]?\d+)?$/i.test(plain) ? Number(plain) : NaN;
  };

  const { kind, columns, guessed } = matchColumns(upload, headers, lines, toNumber);
  const fields = FIELDS[kind];
  const result: ReadUpload = { kind, headers, columns, guessed, fields, problems: [], left_out: [], summary: "", rows: lines, moves: [] };
  const { problems } = result;
  if (!lines.length) problems.push("The file has no lines to read.");
  if (lines.length > MAX_ROWS) problems.push(`The file has ${lines.length} lines. The most is ${MAX_ROWS}.`);
  for (const f of fields) {
    if (f.required && columns[f.id] === null) problems.push(`Which column holds the ${f.label.toLowerCase()}?`);
  }
  const wanted = { target: upload.target_conc ?? 0, final: upload.final_ul ?? 0 };
  if (kind === "concentrations") {
    if (columns.target_conc === null && !(wanted.target > 0)) problems.push("What is the target concentration, in the same unit as the file?");
    if (columns.final_ul === null && !(wanted.final > 0)) problems.push("What is the final volume in each well?");
  }
  if (problems.length) return result;

  const seen = new Map<string, number>();
  const bad: string[] = [];
  const diluents: Move[] = [];
  const samples: Move[] = [];
  const leaveOut = (row: Row, where: string, why: string) => {
    row.left_out = why;
    result.left_out.push(`${where}: ${why}`);
  };
  for (const row of lines) {
    const { line, cells } = row;
    const value = (f: Field) => (columns[f] == null ? "" : cells[columns[f]!]);
    const source = value("source") || "Source";
    // A named source with no well is a trough, as in the EVO worklist file.
    const trough = kind === "volumes" && !value("source_well") && value("source") !== "";
    const from = trough ? "" : well(value("source_well"));
    if (from === null) {
      bad.push(`Line ${line}: "${clip(value("source_well"))}" is not a well.`);
      continue;
    }

    if (kind === "volumes") {
      const dest = value("dest") || "Destination";
      const to = well(value("dest_well"));
      const volume = toNumber(value("volume_ul"));
      const before = to && firstLine(seen, [source, from, dest, to], line);
      if (!to) bad.push(`Line ${line}: "${clip(value("dest_well"))}" is not a well.`);
      else if (!Number.isFinite(volume)) bad.push(`Line ${line}: "${clip(value("volume_ul"))}" is not a volume.`);
      else if (before) bad.push(`Line ${line}: the same transfer is already on line ${before}.`);
      else if (volume === 0) leaveOut(row, `${dest} ${to}`, "0 µL, treated as a dropout.");
      else samples.push({ source, source_well: from, dest, dest_well: to, volume_ul: volume });
      continue;
    }

    const conc = toNumber(value("conc"));
    const before = firstLine(seen, [source, from], line);
    const target = columns.target_conc == null ? wanted.target : toNumber(value("target_conc"));
    const final = columns.final_ul == null ? wanted.final : toNumber(value("final_ul"));
    if (!Number.isFinite(conc)) bad.push(`Line ${line}: "${clip(value("conc"))}" is not a concentration.`);
    else if (!(target > 0)) bad.push(`Line ${line}: "${clip(value("target_conc"))}" is not a target concentration.`);
    else if (!(final > 0)) bad.push(`Line ${line}: "${clip(value("final_ul"))}" is not a final volume.`);
    else if (before) bad.push(`Line ${line}: ${from} is already on line ${before}.`);
    else {
      const name = value("source") ? `${source} ${from}` : from;
      const dest = value("source") ? `${source} normalized` : "Destination";
      const sample = round((target * final) / conc);
      const diluent = round(final - sample);
      if (conc < target) leaveOut(row, name, `${conc} is already below the target of ${target}.`);
      else if (sample < MIN_UL) leaveOut(row, name, `needs ${sample} µL of sample, under the ${MIN_UL} µL minimum. Dilute it first.`);
      else if (diluent > 0 && diluent < MIN_UL) leaveOut(row, name, `needs ${diluent} µL of diluent, under the ${MIN_UL} µL minimum.`);
      else {
        row.diluent = diluent;
        row.sample = sample;
        if (diluent > 0) diluents.push({ source: DILUENT, source_well: "", dest, dest_well: from, volume_ul: diluent });
        samples.push({ source, source_well: from, dest, dest_well: from, volume_ul: sample });
      }
    }
  }
  // All the diluent goes in first, so its tips never touch a sample.
  result.moves = [...portrait(diluents), ...portrait(samples)];

  if (bad.length) {
    problems.push(...bad.slice(0, SHOWN));
    if (bad.length > SHOWN) problems.push(`And ${bad.length - SHOWN} more lines like these.`);
  } else if (!samples.length) {
    problems.push("Nothing in the file can be pipetted.", ...result.left_out.slice(0, SHOWN));
  }
  if (!problems.length) result.summary = summarize(result, wanted);
  return result;
}

/**
 * Which column holds what: the requester's choice, then the header's name, then what the values
 * look like. The last kind is listed in `guessed`, so the page can ask for a second look.
 */
function matchColumns(upload: Upload, headers: string[], lines: Row[], toNumber: (text: string) => number) {
  const named = (field: Field) => headers.findIndex((h) => NAMES[field].test(key(h)));
  const mostly = (i: number, test: (text: string) => boolean) => {
    const filled = lines.map((r) => r.cells[i]).filter(Boolean);
    return filled.length > 0 && filled.filter(test).length >= 0.8 * filled.length;
  };
  const all = headers.map((_, i) => i);
  const wells = all.filter((i) => mostly(i, (t) => WELL.test(t)));
  // A column that only counts 1, 2, 3 is a row number, not a volume.
  const numbers = all.filter((i) => mostly(i, (t) => Number.isFinite(toNumber(t))) && !(lines.length > 1 && lines.every((r, n) => toNumber(r.cells[i]) === n + 1)));

  const hasDest = named("dest_well") >= 0 || wells.length > 1;
  const kind: UploadKind = upload.kind ?? (!hasDest && (named("conc") >= 0 || wells.length === 1) ? "concentrations" : "volumes");

  const columns: ReadUpload["columns"] = {};
  const guessed: Field[] = [];
  const taken = new Set<number>();
  const set = (id: Field, i: number | undefined) => {
    if (i === undefined || i < 0 || i >= headers.length || taken.has(i)) return false;
    columns[id] = i;
    taken.add(i);
    return true;
  };
  const fields = FIELDS[kind].map((f) => f.id);
  const open = () => fields.filter((id) => columns[id] === undefined);
  for (const id of fields) {
    const chosen = upload.columns?.[id];
    if (chosen === null) columns[id] = null;
    else set(id, chosen);
  }
  for (const id of open()) set(id, named(id));
  for (const id of open()) {
    if (!FIELDS[kind].find((f) => f.id === id)!.required) continue;
    const likely = id === "source_well" || id === "dest_well" ? wells : numbers;
    if (set(id, likely.find((i) => !taken.has(i)))) guessed.push(id);
  }
  for (const id of open()) columns[id] = null;
  return { kind, columns, guessed };
}

/** The same checks for transfers typed in the prompt. Undefined until every one is complete. */
export function typedTransfers(picks: Pick[] | undefined): ReadUpload | undefined {
  if (!picks?.length || picks.some((p) => !p.source_well || !p.dest_well || !p.volume_ul)) return undefined;
  const rows = picks.map((p) => [p.source_well, p.dest_well, p.volume_ul].join("\t"));
  const read = readUpload({ csv: ["source_well\tdest_well\tvolume_ul", ...rows].join("\n"), kind: "volumes" });
  return read.problems.length ? undefined : read;
}

export function toSpec(read: ReadUpload, upload?: Upload): SpecTransfers {
  const quote = (s: string) => (/[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
  return {
    kind: read.kind,
    summary: read.summary,
    left_out: read.left_out,
    ...(read.kind === "concentrations" ? {
          ...(read.columns.target_conc == null ? { target_conc: upload!.target_conc! } : {}),
          ...(read.columns.final_ul == null ? { final_ul: upload!.final_ul! } : {}),
        } : {}),
    csv: [
      "source,source_well,dest,dest_well,volume_ul",
      ...read.moves.map((m) => [m.source, m.source_well, m.dest, m.dest_well, m.volume_ul].map((v) => quote(String(v))).join(",")),
    ].join("\n"),
  };
}

/** Checks the shape of what the page sent. Returns a message when it is not an upload. */
export function parseUpload(value: unknown): Upload | string {
  const v = (value ?? {}) as Record<string, unknown>;
  if (typeof v.csv !== "string" || !v.csv.trim()) return "The file is empty.";
  if (v.csv.length > MAX_UPLOAD_CHARS) return "The file is too large.";
  if (v.csv.includes("\u0000") || v.csv.startsWith("PK")) return "This is not a text file. In Excel, save it as CSV and try again.";
  if (v.kind !== undefined && v.kind !== "volumes" && v.kind !== "concentrations") return "Unknown kind of file.";
  const columns: Upload["columns"] = {};
  for (const [field, i] of Object.entries((v.columns as object | null) ?? {})) {
    if (Object.hasOwn(NAMES, field) && (i === null || (Number.isInteger(i) && i >= 0))) columns[field as Field] = i;
  }
  const positive = (n: unknown) => (typeof n === "number" && Number.isFinite(n) && n > 0 ? n : null);
  return { csv: v.csv, kind: v.kind, columns, target_conc: positive(v.target_conc), final_ul: positive(v.final_ul) };
}

function summarize({ kind, moves, left_out, rows, columns }: ReadUpload, { target, final }: { target: number; final: number }): string {
  const samples = moves.filter((m) => m.source !== DILUENT || kind === "volumes");
  const skipped = left_out.length ? ` ${left_out.length} left out.` : "";
  const plate = (source: boolean) => places(samples.map((m) => (source ? [m.source, m.source_well] : [m.dest, m.dest_well])));
  if (kind === "concentrations") {
    const diluent = Math.round(moves.filter((m) => m.source === DILUENT).reduce((sum, m) => sum + m.volume_ul, 0));
    const wells = left_out.length ? plate(true).replace(/^(\d+) wells?/, `$1 of ${rows.length} wells`) : plate(true);
    return `${wells} normalized to ${columns.target_conc == null ? target : "each well's own target"} in ${columns.final_ul == null ? `${final} µL` : "each well's own final volume"}: ${range(samples)} of sample each, and ${diluent} µL of diluent in total.${skipped}`;
  }
  const [most, total] = [...drawn(samples)].reduce((a, b) => (b[1] > a[1] ? b : a));
  return `${some(samples.length, "transfer")} of ${range(samples)}, from ${plate(true)} to ${plate(false)}. Most drawn from one place: ${round(total)} µL from ${most}.${skipped}`;
}

/** "96 wells on 1 plate", with troughs counted apart because they have no wells. */
function places(list: string[][]): string {
  const wells = new Set<string>(), plates = new Set<string>(), troughs = new Set<string>();
  for (const [plate, name] of list) {
    if (name) {
      wells.add(`${plate}\n${name}`);
      plates.add(plate);
    } else troughs.add(plate);
  }
  return [
    ...(wells.size ? [`${some(wells.size, "well")} on ${some(plates.size, "plate")}`] : []),
    ...(troughs.size ? [some(troughs.size, "trough")] : []),
  ].join(" and ");
}

/** µL taken from each source well, or put in each destination well. */
export function drawn(moves: Move[], end: "source" | "dest" = "source"): Map<string, number> {
  const totals = new Map<string, number>();
  for (const m of moves) {
    const id = `${m[end]} ${m[`${end}_well`]}`.trim();
    totals.set(id, (totals.get(id) ?? 0) + m.volume_ul);
  }
  return totals;
}

export function range(moves: { volume_ul: number }[]): string {
  const volumes = moves.map((m) => m.volume_ul);
  const low = Math.min(...volumes), high = Math.max(...volumes);
  return low === high ? `${low} µL` : `${low} to ${high} µL`;
}

const some = (n: number, what: string) => `${n} ${what}${n === 1 ? "" : "s"}`;

/** A01 and a1 are both A1. A plain number is a position, as on a tube rack. */
function well(text: string): string | null {
  const m = WELL.exec(text);
  if (m) return m[1].toUpperCase() + m[2];
  return POSITION.test(text) ? text : null;
}

/** The line that already has this, or 0 when this is the first. */
function firstLine(seen: Map<string, number>, parts: string[], line: number): number {
  const id = parts.join("\n");
  const before = seen.get(id) ?? 0;
  if (!before) seen.set(id, line);
  return before;
}

const round = (n: number) => Math.round(n * 100) / 100;
const key = (header: string) => header.toLowerCase().replace(/[^\p{L}\d]/gu, "");
const clip = (text: string) => (text.length > 30 ? `${text.slice(0, 29)}…` : text);

/** CSV, semicolon or tab separated, with quoted values. `comma`: decimals may use a comma. */
function splitRows(csv: string): { rows: { line: number; cells: string[] }[]; comma: boolean } {
  const text = csv.replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n");
  const first = text.trimStart().split("\n", 1)[0];
  const separator = ["\t", ";", ","].find((s) => first.includes(s)) ?? ",";
  const rows: { line: number; cells: string[] }[] = [];
  let cells: string[] = [], cell = "", quoted = false, line = 1, start = 1;
  const endRow = () => {
    cells.push(cell.trim());
    if (cells.some(Boolean)) rows.push({ line: start, cells });
    cells = [];
    cell = "";
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === "\n") line++;
    if (quoted) {
      if (c !== '"') cell += c;
      else if (text[i + 1] === '"') cell += text[++i];
      else quoted = false;
    } else if (c === '"' && !cell.trim()) {
      quoted = true;
      cell = "";
    } else if (c === separator) {
      cells.push(cell.trim());
      cell = "";
    } else if (c === "\n") {
      endRow();
      start = line;
    } else cell += c;
  }
  endRow();
  return { rows, comma: separator !== "," };
}
