// The optional file behind a cherry-pick or a normalization. The Worker reads and checks it
// (src/transfers.ts). This shows the file's own columns with our match under each header, and
// lets the user correct it.

const TransferFile = (() => {
  const KINDS = { volumes: "Transfer volumes", concentrations: "Concentrations" };
  const input = document.getElementById("transfer-file");
  const panel = document.getElementById("transfer-panel");

  let upload = null; // what is sent: { csv, kind, columns, target_conc, final_ul }, only what the user chose
  let usable = false;
  let latest = 0; // only the newest check may draw

  const node = (tag, className, ...content) => {
    const el = document.createElement(tag);
    if (className) el.className = className;
    el.append(...content);
    return el;
  };

  function field(id, label, control) {
    control.id = `transfer-${id}`;
    return node("label", "transfer-field", label, control);
  }

  function clear() {
    latest++;
    upload = null;
    usable = false;
    input.value = "";
    panel.hidden = true;
  }

  async function check() {
    const mine = ++latest;
    usable = false;
    let read;
    try {
      const res = await fetch("/api/transfers", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(upload),
      });
      read = await res.json();
      if (!res.ok) throw new Error(read.error || `HTTP ${res.status}`);
    } catch (err) {
      read = { error: err.message };
    }
    if (mine !== latest) return;
    usable = !read.error && !read.problems.length;
    const focused = document.activeElement?.id;
    render(read);
    if (focused?.startsWith("transfer-")) document.getElementById(focused)?.focus();
  }

  function render(read) {
    const parts = [];
    if (read.error) parts.push(node("p", "notice", read.error));
    else {
      parts.push(settings(read));
      if (read.summary) parts.push(node("p", "transfer-summary", read.summary));
      if (read.problems.length) parts.push(notice("To fix", read.problems));
      if (read.guessed.length) parts.push(node("p", "why", "The headers didn't name every column, so we guessed from the values. Please check the match under each header."));
      if (read.rows.length) parts.push(node("div", "transfer-scroll", preview(read)));
      if (read.left_out.length && !read.problems.length) parts.push(notice("Left out", read.left_out));
    }
    const remove = node("button", "chip", "Remove file");
    remove.type = "button";
    remove.addEventListener("click", clear);
    parts.push(remove);
    panel.replaceChildren(...parts);
    panel.hidden = false;
  }

  function settings(read) {
    const grid = node("div", "transfer-fields");
    const kind = document.createElement("select");
    for (const [id, label] of Object.entries(KINDS)) kind.add(new Option(label, id, false, id === read.kind));
    kind.addEventListener("change", () => {
      upload.kind = kind.value;
      upload.columns = {}; // match the columns again for the other kind
      check();
    });
    grid.append(field("kind", "The file holds", kind));
    if (read.kind === "concentrations") {
      for (const [id, label] of [["target_conc", "Target (same unit)"], ["final_ul", "Final volume (µL)"]]) {
        if (read.columns[id] != null) continue; // the file has it
        const number = Object.assign(document.createElement("input"), { type: "number", min: "0", step: "any", value: upload[id] ?? "" });
        number.addEventListener("change", () => {
          upload[id] = number.value === "" ? null : Number(number.value);
          check();
        });
        grid.append(field(id, label, number));
      }
    }
    return grid;
  }

  /** The file's header, and under it the field we matched, which the user can change. */
  function columnHead(read, header, i) {
    const current = read.fields.find((f) => read.columns[f.id] === i);
    const select = document.createElement("select");
    select.id = `transfer-col-${i}`;
    select.setAttribute("aria-label", `What the column "${header}" holds`);
    select.add(new Option("Not used", ""));
    for (const f of read.fields) select.add(new Option(f.label, f.id, false, f === current));
    select.addEventListener("change", () => {
      if (current) upload.columns[current.id] = null;
      if (select.value) upload.columns[select.value] = i;
      check();
    });
    const th = node("th", current ? "" : "unused", node("span", "column-name", header), select);
    if (current && read.guessed.includes(current.id)) th.append(node("span", "guess-tag", "our guess"));
    return th;
  }

  function preview(read) {
    const extra = read.kind === "concentrations" ? ["Diluent to Add (µL)", "Sample to Add (µL)"] : [];
    const head = node("tr", "", ...read.headers.map((h, i) => columnHead(read, h, i)), ...extra.map((h) => node("th", "added", h)));
    const unused = read.headers.map((_, i) => !read.fields.some((f) => read.columns[f.id] === i));
    const rows = read.rows.map((r) => {
      const tr = node("tr", r.left_out ? "warn" : "", ...r.cells.map((c, i) => node("td", unused[i] ? "unused" : "", c)));
      if (r.left_out && extra.length) tr.append(Object.assign(node("td", "added", "Left out"), { colSpan: 2 }));
      else if (extra.length) tr.append(node("td", "added", String(r.diluent ?? "")), node("td", "added", String(r.sample ?? "")));
      return tr;
    });
    if (read.hidden) {
      const gap = Object.assign(node("td", "muted", `… ${read.hidden} more row${read.hidden === 1 ? "" : "s"} …`), { colSpan: read.headers.length + extra.length });
      rows.splice(rows.length / 2, 0, node("tr", "", gap));
    }
    return node("table", "data-table", node("thead", "", head), node("tbody", "", ...rows));
  }

  function notice(title, items) {
    const list = node("ul", "", ...items.slice(0, 10).map((t) => node("li", "", t)));
    if (items.length > 10) list.append(node("li", "", `and ${items.length - 10} more`));
    return node("div", "notice", node("h4", "", title), list);
  }

  input.addEventListener("change", async () => {
    const file = input.files[0];
    if (!file) return clear();
    const mine = ++latest;
    usable = false;
    upload = { csv: "", columns: {} };
    const csv = file.size > 1_000_000 ? null : await file.text();
    if (mine !== latest) return;
    if (csv === null) return render({ error: "The file is too large." });
    upload.csv = csv;
    check();
  });

  // The fields here belong to the file, not to the saved instrument choices.
  panel.addEventListener("change", (event) => event.stopPropagation());
  panel.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && event.target.type === "number") {
      event.preventDefault();
      event.target.blur();
    }
  });

  return { ready: () => !upload || usable, payload: () => upload ?? undefined };
})();
