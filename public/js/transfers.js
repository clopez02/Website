// The optional file behind a cherry-pick or a normalization. The Worker reads and checks it
// (src/transfers.ts); this shows what it understood and lets the user correct the columns.

const TransferFile = (() => {
  const KINDS = { volumes: "Transfer volumes", concentrations: "Concentrations" };
  const input = document.getElementById("transfer-file");
  const panel = document.getElementById("transfer-panel");

  let upload = null; // what is sent: { csv, kind, columns, target_conc, final_ul }
  let usable = false;
  let latest = 0; // only the newest check may draw

  const node = (tag, className, text) => {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text != null) el.textContent = text;
    return el;
  };

  function field(id, label, control) {
    const wrap = node("label", "transfer-field", label);
    control.id = `transfer-${id}`;
    wrap.append(control);
    return wrap;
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
      upload.kind = read.kind;
      upload.columns = read.columns;
      parts.push(choices(read));
      if (read.problems.length) parts.push(notice("To fix", read.problems));
      else {
        parts.push(node("p", "transfer-summary", read.summary), preview(read));
        if (read.left_out.length) parts.push(notice("Left out", read.left_out));
      }
    }
    const remove = node("button", "chip", "Remove file");
    remove.type = "button";
    remove.addEventListener("click", clear);
    parts.push(remove);
    panel.replaceChildren(...parts);
    panel.hidden = false;
  }

  function choices(read) {
    const grid = node("div", "transfer-fields");
    const kind = document.createElement("select");
    for (const [id, label] of Object.entries(KINDS)) kind.add(new Option(label, id, false, id === read.kind));
    kind.addEventListener("change", () => {
      upload.kind = kind.value;
      upload.columns = {}; // match the columns again for the other kind
      check();
    });
    grid.append(field("kind", "The file holds", kind));

    for (const { id, label, required } of read.fields) {
      const select = document.createElement("select");
      select.add(new Option(required ? "Choose a column" : "Not in the file", ""));
      read.headers.forEach((h, i) => select.add(new Option(h || `Column ${i + 1}`, i, false, i === read.columns[id])));
      select.addEventListener("change", () => {
        upload.columns[id] = select.value === "" ? null : Number(select.value);
        check();
      });
      grid.append(field(id, label, select));
    }

    if (read.kind === "concentrations") {
      for (const [id, label] of [["target_conc", "Target (same unit)"], ["final_ul", "Final volume (µL)"]]) {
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

  function preview({ preview: moves, count }) {
    const table = node("table", "data-table");
    const row = (tag, cells) => {
      const tr = node("tr");
      tr.append(...cells.map((c) => node(tag, "", c)));
      return tr;
    };
    const head = node("thead");
    head.append(row("th", ["From", "To", "µL"]));
    const body = node("tbody");
    body.append(...moves.map((m) => row("td", [`${m.source} ${m.source_well}`, `${m.dest} ${m.dest_well}`, String(m.volume_ul)])));
    if (count > moves.length) body.append(row("td", [`and ${count - moves.length} more`, "", ""]));
    table.append(head, body);
    return table;
  }

  function notice(title, items) {
    const box = node("div", "notice");
    const list = node("ul");
    list.append(...items.slice(0, 10).map((t) => node("li", "", t)));
    if (items.length > 10) list.append(node("li", "", `and ${items.length - 10} more`));
    box.append(node("h4", "", title), list);
    return box;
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

  return { ready: () => !upload || usable, payload: () => (upload ? upload : undefined) };
})();
