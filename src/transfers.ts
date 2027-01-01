/**
 * Reads the file behind a cherry-pick or a normalization. Two kinds:
 *   volumes         one line per transfer: source, source well, destination, destination well, volume
 *   concentrations  one line per well with its measured concentration; the volumes are worked out here
 * Columns are matched by name, in any order, and the requester can correct the match.
 * Every line is checked in code. The model only ever sees the one-line summary.
 */

export type UploadKind = "volumes" | "concentrations";
type Field = "source" | "source_well" | "dest" | "dest_well" | "volume_ul" | "conc";

/** What the page sends: the file's text, and any choices the requester made. */
export type Upload = {
  csv: string;
  kind?: UploadKind;
  /** Field -> column number, from 0. Overrides the match by name. */
  columns?: Partial<Record<Field, number | null>>;
  target_conc?: number | null;
  final_ul?: number | null;
};

export type Move = { source: string; source_well: string; dest: string; dest_well: string; volume_ul: number };

export type ReadUpload = {
  kind: UploadKind;
  headers: string[];
  columns: Partial<Record<Field, number | null>>;
  fields: { id: Field; label: string; required: boolean }[];
  /** Not empty: the file cannot be used yet. */
  problems: string[];
  /** Lines or wells deliberately not pipetted, and why. */
  left_out: string[];
  summary: string;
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
  ],
};

/** Headers as people write them, lower case with everything but letters and digits removed. */
const NAMES: Record<Field, RegExp> = {
  source: /^(source|src|from)(plate|labware|label|rack|barcode|id|name)?$/,
  source_well: /^(source|src|from)(well|position|pos|wellid)$/,
  dest: /^(dest|destination|dst|target|to)(plate|labware|label|rack|barcode|id|name)?$/,
  dest_well: /^(dest|destination|dst|target|to)(well|position|pos|wellid)$/,
  volume_ul: /^(transfer)?(volume|vol)(ul|µl|μl)?$/,
  conc: /^(conc|concentration|startconc|startconcentration)(ngul|ngµl|ngμl|ugml|mgml|nm|um|mm)?$/,
};

const WELL = /^([A-P])0*([1-9]|1\d|2[0-4])$/i;
const POSITION = /^[1-9]\d{0,3}$/;

export function readUpload(upload: Upload): ReadUpload {
  const { rows, comma } = splitRows(upload.csv);
  const noHeader = rows.length > 0 && rows[0].cells.some((c) => WELL.test(c));
  const headers = noHeader ? rows[0].cells.map((_, i) => `Column ${i + 1}`) : (rows[0]?.cells ?? []);
  const data = noHeader ? rows : rows.slice(1);

  const named = (field: Field) => {
    const i = headers.findIndex((h) => NAMES[field].test(key(h)));
    return i < 0 ? null : i;
  };
  const kind = upload.kind ?? (named("conc") !== null && named("volume_ul") === null ? "concentrations" : "volumes");
  const fields = FIELDS[kind];

  const columns: ReadUpload["columns"] = {};
  for (const { id } of fields) {
    const chosen = upload.columns?.[id];
    columns[id] = chosen === undefined ? named(id) : chosen !== null && headers[chosen] !== undefined ? chosen : null;
  }
  // A normalization file usually just says "well".
  if (kind === "concentrations" && columns.source_well === null && upload.columns?.source_well === undefined) {
    const well = headers.findIndex((h) => /^(well|wellid|position|pos)$/.test(key(h)));
    columns.source_well = well < 0 ? null : well;
  }

  const result: ReadUpload = { kind, headers, columns, fields, problems: [], left_out: [], summary: "", moves: [] };
  const { problems } = result;
  if (!data.length) problems.push("The file has no lines to read.");
  if (data.length > MAX_ROWS) problems.push(`The file has ${data.length} lines. The most is ${MAX_ROWS}.`);
  for (const f of fields) {
    if (f.required && columns[f.id] === null) problems.push(`Which column holds the ${f.label.toLowerCase()}?`);
  }
  const target = upload.target_conc ?? 0;
  const final = upload.final_ul ?? 0;
  if (kind === "concentrations") {
    if (!(target > 0)) problems.push("What is the target concentration, in the same unit as the file?");
    if (!(final > 0)) problems.push("What is the final volume in each well?");
  }
  if (problems.length) return result;

  const seen = new Map<string, number>();
  const bad: string[] = [];
  for (const { line, cells } of data) {
    const value = (f: Field) => (columns[f] == null ? "" : (cells[columns[f]!] ?? "").trim());
    const number = (f: Field) => {
      const text = comma ? value(f).replace(",", ".") : value(f);
      return /^\d*\.?\d+(e[+-]?\d+)?$/i.test(text) ? Number(text) : NaN;
    };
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
      const volume = number("volume_ul");
      if (!to) bad.push(`Line ${line}: "${clip(value("dest_well"))}" is not a well.`);
      else if (!Number.isFinite(volume)) bad.push(`Line ${line}: "${clip(value("volume_ul"))}" is not a volume.`);
      else if (repeated(seen, [source, from, dest, to], line)) bad.push(`Line ${line}: the same transfer is already on line ${seen.get([source, from, dest, to].join("\n"))}.`);
      else if (volume === 0) result.left_out.push(`${dest} ${to}: 0 µL, treated as a dropout.`);
      else result.moves.push({ source, source_well: from, dest, dest_well: to, volume_ul: volume });
      continue;
    }

    const conc = number("conc");
    if (!Number.isFinite(conc)) bad.push(`Line ${line}: "${clip(value("conc"))}" is not a concentration.`);
    else if (repeated(seen, [source, from], line)) bad.push(`Line ${line}: ${from} is already on line ${seen.get([source, from].join("\n"))}.`);
    else {
      const name = value("source") ? `${source} ${from}` : from;
      const dest = value("source") ? `${source} normalized` : "Destination";
      const sample = round((target * final) / conc);
      const buffer = round(final - sample);
      if (conc < target) result.left_out.push(`${name}: ${conc} is already below the target of ${target}.`);
      else if (sample < MIN_UL) result.left_out.push(`${name}: needs ${sample} µL of sample, under the ${MIN_UL} µL minimum. Dilute it first.`);
      else if (buffer > 0 && buffer < MIN_UL) result.left_out.push(`${name}: needs ${buffer} µL of buffer, under the ${MIN_UL} µL minimum.`);
      else {
        if (buffer > 0) result.moves.push({ source: "Buffer", source_well: "", dest, dest_well: from, volume_ul: buffer });
        result.moves.push({ source, source_well: from, dest, dest_well: from, volume_ul: sample });
      }
    }
  }

  if (bad.length) {
    problems.push(...bad.slice(0, SHOWN));
    if (bad.length > SHOWN) problems.push(`And ${bad.length - SHOWN} more lines like these.`);
  } else if (!result.moves.length) {
    problems.push("Nothing in the file can be pipetted.");
    problems.push(...result.left_out.slice(0, SHOWN));
  }
  if (!problems.length) result.summary = summarize(result, target, final);
  return result;
}

export function toSpec(read: ReadUpload, upload: Upload): SpecTransfers {
  const quote = (s: string) => (/[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
  return {
    kind: read.kind,
    summary: read.summary,
    left_out: read.left_out,
    ...(read.kind === "concentrations" ? { target_conc: upload.target_conc!, final_ul: upload.final_ul! } : {}),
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

function summarize({ kind, moves, left_out }: ReadUpload, target: number, final: number): string {
  const samples = kind === "volumes" ? moves : moves.filter((m) => m.source_well);
  const volumes = samples.map((m) => m.volume_ul);
  const range = (v: number[]) => {
    const low = Math.min(...v), high = Math.max(...v);
    return low === high ? `${low} µL` : `${low} to ${high} µL`;
  };
  const drawn = new Map<string, number>();
  for (const m of samples) {
    const id = `${m.source} ${m.source_well}`.trim();
    drawn.set(id, (drawn.get(id) ?? 0) + m.volume_ul);
  }
  const [most, total] = [...drawn].reduce((a, b) => (b[1] > a[1] ? b : a));
  const count = (pick: (m: Move) => string) => new Set(samples.map(pick)).size;
  const some = (n: number, what: string) => `${n} ${what}${n === 1 ? "" : "s"}`;
  const skipped = left_out.length ? ` ${left_out.length} left out.` : "";
  if (kind === "concentrations") {
    const buffer = round(moves.filter((m) => !m.source_well).reduce((sum, m) => sum + m.volume_ul, 0));
    return `Normalize ${some(samples.length, "well")} to ${target} in ${final} µL: ${range(volumes)} of sample each, ${buffer} µL of buffer in all.${skipped}`;
  }
  return `${some(samples.length, "transfer")} of ${range(volumes)}, from ${some(count((m) => m.source), "source")} to ${some(count((m) => m.dest), "destination")}. Most drawn from one well: ${round(total)} µL from ${most}.${skipped}`;
}

/** A01 and a1 are both A1. A plain number is a position, as on a tube rack. */
function well(text: string): string | null {
  const m = WELL.exec(text);
  if (m) return m[1].toUpperCase() + m[2];
  return POSITION.test(text) ? text : null;
}

function repeated(seen: Map<string, number>, parts: string[], line: number): boolean {
  const id = parts.join("\n");
  if (seen.has(id)) return true;
  seen.set(id, line);
  return false;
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
