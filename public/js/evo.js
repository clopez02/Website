// Tecan EVO dilution: create a script, simulate it on EVOsim, and show what came back.
//
// Only shown when this page is open on the PC where the EVO helper is answering.
// The public site has no connection to any PC, so there it stays hidden.

const EvoDilution = (() => {
  const EVO_URL = "http://127.0.0.1:8767";
  const LOCAL = new Set(["localhost", "127.0.0.1", "[::1]"]);
  const $ = (id) => document.getElementById(id);
  let template = null;
  let shown = []; // object URLs of the last result, to release

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  };

  async function call(path, body) {
    const res = await fetch(`${EVO_URL}${path}`, body && {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const payload = await res.json().catch(() => ({ error: `HTTP ${res.status}` }));
    if (!res.ok || payload.error) throw new Error(payload.error || `HTTP ${res.status}`);
    return payload;
  }

  function numberField(id, label, value, low, high) {
    const input = el("input");
    Object.assign(input, { type: "number", id, value, min: low, max: high, step: "any", required: true });
    const name = el("label", "", label);
    name.htmlFor = id;
    return [name, input];
  }

  async function init() {
    const panel = $("evo-dilution");
    if (!panel || !LOCAL.has(location.hostname)) return;
    try {
      template = await call("/templates/dilution");
    } catch {
      return; // no EVO helper on this PC
    }
    const part = template.parts[0];
    $("evo-fields").replaceChildren(
      ...numberField("evo-factor", "Dilution factor", part.factor.default, 1.01, 100000),
      ...numberField("evo-low", "Lowest factor the operator may enter", part.factor.low, 1.01, 100000),
      ...numberField("evo-high", "Highest factor the operator may enter", part.factor.high, 1.01, 100000),
      ...numberField("evo-reads", "Read plates for each sample plate (2 or 3 to average)", part.reads ?? 1, 1, Math.min(3, part.plates.length)),
      ...part.plates.flatMap((p, i) =>
        numberField(`evo-p${i}`, `Samples on P${i + 1}: ${p.source} (0 skips it)`, p.samples, 0, 96)),
      ...numberField("evo-total", "Total uL in each well", part.final_ul ?? template.total_ul, 1, 2000),
      ...numberField("evo-base", "First step of a two step dilution (baseDF)", part.base_df ?? template.base_df, 2, 1000),
    );
    $("evo-form").addEventListener("submit", run);
    panel.hidden = false;
  }

  function request() {
    const spec = structuredClone(template);
    delete spec.total_ul;
    delete spec.base_df;
    const part = spec.parts[0];
    const value = (id) => Number($(id).value);
    part.factor = { default: value("evo-factor"), low: value("evo-low"), high: value("evo-high") };
    part.reads = value("evo-reads");
    part.final_ul = value("evo-total");
    part.base_df = value("evo-base");
    part.plates.forEach((p, i) => { p.samples = value(`evo-p${i}`); });
    return spec;
  }

  function say(text, isError = false) {
    const node = $("evo-status");
    node.textContent = text;
    node.classList.toggle("error", isError);
    node.hidden = false;
  }

  async function run(event) {
    event.preventDefault();
    const button = $("evo-run");
    button.disabled = true;
    $("evo-result").hidden = true;
    say("Writing the script and starting EVOware. Press the arrow in its sign-in box, then OK when it asks to initialize. The run takes a few minutes.");
    try {
      show(await call("/actions/simulate_method", { spec: request() }));
      $("evo-status").hidden = true;
    } catch (err) {
      say(`Not finished: ${err.message}`, true);
    } finally {
      button.disabled = false;
    }
  }

  function download(name, content, type) {
    const link = el("a", "button secondary", `Download ${name}`);
    link.href = URL.createObjectURL(new Blob([content], { type }));
    link.download = name;
    shown.push(link.href);
    return link;
  }

  function show(done) {
    shown.forEach((url) => URL.revokeObjectURL(url));
    shown = [];
    const { run } = done;
    const problems = [...run.differences, ...run.report_differences];
    $("evo-outcome").textContent = problems.length
      ? `${problems.length} differences between the request and the simulation. ${problems.slice(0, 3).join(" ")}`
      : `The simulation did what was asked: ${run.transfers} transfers, ${run.mixes} mixes and ${run.tips} tips, in EVOware's log and in its own reports.`;
    $("evo-outcome").classList.toggle("error", problems.length > 0);
    const reads = Object.entries(done.read_plates ?? {}).filter(([, plates]) => plates.length > 1);
    if (reads.length) {
      $("evo-outcome").textContent += ` Average the same well across: ${reads.map(([from, to]) => `${to.join(", ")} (from ${from})`).join("; ")}.`;
    }
    const name = done.path.split("\\").pop();
    const bytes = Uint8Array.from(atob(done.file), (c) => c.charCodeAt(0));
    $("evo-files").replaceChildren(
      download(name, bytes, "application/octet-stream"),
      download(name.replace(/\.esc$/, ".txt"), done.print_text, "text/plain"),
    );
    $("evo-print").textContent = done.print_text;
    $("evo-reports").replaceChildren(...run.reports.map((report) => {
      const received = report.moves.filter((m) => m.volume_ul > 0);
      const box = el("details");
      box.append(el("summary", "", `${report.labware}: ${report.moves.length} moves, ${received.length} dispensed into it`));
      const table = el("table", "data-table");
      const head = el("tr");
      head.append(...["Position", "uL", "From", "From position", "Tip", "Time"].map((t) => el("th", "", t)));
      table.append(head, ...report.moves.map((m) => {
        const row = el("tr");
        row.append(...[m.position, m.volume_ul, m.from, m.from ? m.from_position : "", m.tip, m.time].map((t) => el("td", "", String(t))));
        return row;
      }));
      box.append(table);
      return box;
    }));
    $("evo-result").hidden = false;
  }

  return { init };
})();

document.addEventListener("DOMContentLoaded", EvoDilution.init);
