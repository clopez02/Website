// Method runs: the same screens in two modes.
//
//   Live    - this page is open on the PC that has the instrument software, and
//             the local helper is answering on 127.0.0.1. The page can ask the
//             helper to build a method from a spec and simulate it.
//   Replay  - the public site. No connection to any PC; the page replays runs
//             that really happened, saved under /runs/.
//
// Nothing here talks to the vendor software directly. Everything goes through
// the helper's short list of actions.

const HELPER_URL = "http://127.0.0.1:8765";
const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

const MethodRuns = (() => {
  const $ = (id) => document.getElementById(id);
  let helper = null; // health payload while the helper is reachable
  let pendingSpec = null;

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  };

  // ------------------------------------------------------------------ mode
  async function detectMode() {
    const banner = $("run-mode");
    if (!banner) return;
    if (!LOCAL_HOSTS.has(location.hostname)) {
      setMode(banner, false, "Replay mode. This site is not connected to any instrument; the runs below really happened on a VENUS 6 PC in simulation.");
      return;
    }
    try {
      const res = await fetch(`${HELPER_URL}/health`, { signal: AbortSignal.timeout(3000) });
      const health = await res.json();
      if (!health.available) {
        helper = null;
        setMode(banner, false, `Local helper is running, but VENUS is not reachable: ${health.reason}`);
        return;
      }
      helper = health;
      setMode(
        banner,
        true,
        `Live. VENUS ${health.venus_version}, ${health.simulation ? "simulation mode" : "instrument mode"}, run state ${health.run_state}. The helper accepts: ${health.actions.join(", ")}.`,
      );
    } catch {
      helper = null;
      setMode(banner, false, "Replay mode. The local helper is not running, so this page replays saved runs. Start it with: python local/venus_helper/server.py");
    }
    if (pendingSpec) offerLiveRun(pendingSpec);
  }

  function setMode(banner, live, text) {
    banner.textContent = text;
    banner.classList.toggle("live", live);
    banner.hidden = false;
  }

  // ------------------------------------------------- live run from a spec
  /** Called by the planner once a spec is on screen. */
  function offerLiveRun(spec) {
    pendingSpec = spec;
    const button = $("run-live");
    if (!button) return;
    button.hidden = !helper;
    if (!helper) return;
    button.disabled = false;
    button.textContent = "Create method and simulate on this PC";
    button.onclick = () => runLive(spec, button);
  }

  async function runLive(spec, button) {
    const status = $("run-status");
    button.disabled = true;
    say(status, "Writing the VENUS method…");
    try {
      const method = await helperPost("create_method", { spec });
      say(status, `Method ${method.name} written with ${method.instrument_steps} instrument steps. Running it in VENUS simulation, which takes a minute or two…`);
      const run = await helperPost("run_simulation", { method_id: method.method_id });
      status.hidden = true;
      showRun(run, { live: true });
    } catch (err) {
      say(status, `The helper did not run it: ${err.message}`, true);
    } finally {
      button.disabled = false;
    }
  }

  async function helperPost(action, body) {
    const res = await fetch(`${HELPER_URL}/actions/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const payload = await res.json().catch(() => ({ error: `HTTP ${res.status}` }));
    if (!res.ok || payload.error) throw new Error(payload.error || `HTTP ${res.status}`);
    return payload;
  }

  // -------------------------------------------------------------- replay
  async function loadReplays() {
    const list = $("replay-list");
    if (!list) return;
    try {
      const res = await fetch("/runs/index.json", { cache: "no-cache" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const { runs } = await res.json();
      list.replaceChildren();
      if (!runs?.length) {
        list.append(el("p", "muted", "No runs have been recorded yet."));
        return;
      }
      for (const run of runs) list.append(replayCard(run));
    } catch (err) {
      list.replaceChildren(el("p", "muted", `Could not load the saved runs: ${err.message}`));
    }
  }

  function replayCard(run) {
    const card = el("article", "card run-card");
    card.append(el("h4", "", run.title || run.id));
    card.append(
      el(
        "p",
        "muted",
        [
          run.platform,
          run.simulation ? "simulation" : "instrument",
          run.software_version || run.venus_version,
          run.instrument_steps != null && `${run.instrument_steps} instrument steps`,
          run.state,
        ]
          .filter(Boolean)
          .join(" · "),
      ),
    );
    if (run.prompt) card.append(el("blockquote", "prompt-quote small", run.prompt));
    if (run.recorded_at) card.append(el("p", "muted", `Recorded ${new Date(run.recorded_at).toLocaleString()}`));
    const open = el("button", "button secondary", "Open this run");
    open.type = "button";
    open.addEventListener("click", async () => {
      open.disabled = true;
      try {
        const res = await fetch(`/runs/${encodeURIComponent(run.id)}.json`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        showRun(await res.json(), { live: false });
      } catch (err) {
        say($("run-status"), `Could not open that run: ${err.message}`, true);
      } finally {
        open.disabled = false;
      }
    });
    card.append(open);
    return card;
  }

  // ------------------------------------------------------------ run view
  function showRun(run, { live }) {
    const panel = $("run-detail");
    const method = run.method || {};
    const outcome = run.run || {};

    const spec = run.spec || {};
    const platform = platformOf(run);

    $("run-title").textContent = spec.title || method.name || "Method run";
    $("run-facts").replaceChildren(
      ...[
        ["Method", method.name],
        ["Instrument steps", method.instrument_steps],
        ["Platform", [platform.name, platform.software_version].filter(Boolean).join(" ")],
        ["Mode", run.simulation ? "Simulation" : "Instrument"],
        ["Outcome", outcome.state],
        ["Failed movements", run.failed_movements],
        ["Trace lines", (run.trace || []).length + (run.trace_truncated ? ` of ${run.trace_truncated}` : "")],
        [live ? "Run" : "Recorded", live ? "just now, on this PC" : new Date(run.recorded_at).toLocaleString()],
      ]
        .filter(([, value]) => value != null && value !== "")
        .flatMap(([label, value]) => [el("dt", "", label), el("dd", "", String(value))]),
    );

    fillRequest(spec);
    fillSpec(spec, run.id);
    fillSteps($("run-steps"), method.steps || []);
    fillList($("run-gaps"), method.gaps || [], "Nothing was left out.");
    fillList($("run-notes"), method.notes || [], "No notes.");
    fillChecks($("run-checks"), run.movement_checks || []);
    fillTrace($("run-trace"), run.trace || []);

    panel.hidden = false;
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  /** Version-1 recordings carried a `venus_version` instead of a platform block. */
  function platformOf(run) {
    if (run.platform && typeof run.platform === "object") return run.platform;
    const named = (run.spec && run.spec.platform) || {};
    return { id: named.id, name: named.name || "Hamilton VENUS 6", software_version: run.venus_version };
  }

  /** The words the run started from: the typed prompt, then any answered question. */
  function fillRequest(spec) {
    const request = spec.request || {};
    const quote = $("run-prompt");
    if (quote) {
      const prompt = (request.prompt || "").trim();
      quote.textContent = prompt || "This run was not recorded with the prompt it came from.";
      quote.classList.toggle("muted", !prompt);
    }
    const final = request.final_prompt;
    $("run-prompt-pair").hidden = !final;
    if (quote) quote.hidden = Boolean(final);
    if (final) PromptPair.render($("run-prompt-pair"), (request.prompt || "").trim(), final);
    const list = $("run-clarifications");
    if (!list) return;
    const answered = (request.clarifications || []).filter((c) => c && (c.question || c.answer));
    list.replaceChildren(
      ...answered.map((c) => {
        const item = el("li");
        item.append(el("span", "clarify-q", c.question || ""));
        item.append(el("span", "clarify-a", c.answer || "—"));
        return item;
      }),
    );
    list.hidden = answered.length === 0;
  }

  /** The spec itself, as handed to the helper. */
  function fillSpec(spec, runId) {
    const pre = $("run-spec");
    if (!pre) return;
    const text = JSON.stringify(spec, null, 2);
    pre.textContent = text;
    const note = $("run-spec-note");
    if (note) {
      const steps = (spec.steps || []).length;
      note.textContent = spec.schema ? `· ${spec.schema}${steps ? `, ${steps} steps` : ""}` : "";
    }
    const link = $("run-spec-download");
    if (link) {
      if (link.href && link.dataset.blob) URL.revokeObjectURL(link.href);
      const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
      link.href = url;
      link.dataset.blob = "1";
      link.download = `spec-${spec.id || runId || "workflow"}.json`;
    }
  }

  function fillSteps(table, steps) {
    const rows = steps.map((step) => {
      const row = el("tr");
      row.append(el("td", "", step.id ?? ""));
      row.append(el("td", "", step.action ?? ""));
      row.append(el("td", "", step.description ?? ""));
      const where = step.skipped ? `skipped: ${step.skipped}` : step.on_deck ? "on the deck" : "off the deck";
      const cell = el("td", step.skipped ? "warn" : "", where);
      row.append(cell);
      return row;
    });
    table.replaceChildren(...rows);
  }

  function fillChecks(table, checks) {
    const rows = checks.map((check) => {
      const row = el("tr", check.ok ? "" : "warn");
      row.append(el("td", "", String(check.seq ?? "")));
      row.append(el("td", "", check.op ?? ""));
      row.append(el("td", "", describe(check.expected)));
      row.append(el("td", "", check.ok ? "matched" : check.problem || "did not match"));
      return row;
    });
    table.replaceChildren(...(rows.length ? rows : [singleCell("No movement checks in this run.", 4)]));
  }

  function describe(expected) {
    if (!expected || typeof expected !== "object") return "";
    return Object.entries(expected)
      .filter(([key]) => !["seq", "op"].includes(key))
      .map(([key, value]) => `${key}=${value}`)
      .join(" ");
  }

  function fillTrace(container, trace) {
    const filter = $("trace-filter");
    const render = () => {
      const want = filter?.value || "all";
      const lines = trace.filter((line) => {
        if (want === "user") return line.source === "USER";
        if (want === "instrument") return line.source && !["USER", "SYSTEM"].includes(line.source);
        if (want === "errors") return (line.status || "").includes("error");
        return true;
      });
      container.replaceChildren(
        ...(lines.length
          ? lines.slice(0, 1500).map((line) => {
              const row = el("div", `trace-line${(line.status || "").includes("error") ? " warn" : ""}`);
              row.append(el("span", "trace-time", (line.t || "").slice(11, 19)));
              row.append(el("span", "trace-source", line.source || ""));
              row.append(el("span", "trace-detail", `${line.step || ""}${line.details ? ` — ${line.details}` : ""}`));
              return row;
            })
          : [el("p", "muted", "No trace lines of that kind.")]),
      );
    };
    if (filter && !filter.dataset.wired) {
      filter.dataset.wired = "1";
      filter.addEventListener("change", render);
    }
    render();
  }

  function fillList(ul, items, emptyText) {
    ul.replaceChildren(...(items.length ? items : [emptyText]).map((text) => el("li", "", text)));
  }

  function singleCell(text, span) {
    const row = el("tr");
    const cell = el("td", "muted", text);
    cell.colSpan = span;
    row.append(cell);
    return row;
  }

  function say(node, text, isError = false) {
    if (!node) return;
    node.textContent = text;
    node.classList.toggle("error", isError);
    node.hidden = false;
  }

  function init() {
    detectMode();
    loadReplays();
  }

  return { init, offerLiveRun, showRun };
})();

window.MethodRuns = MethodRuns;
document.addEventListener("DOMContentLoaded", MethodRuns.init);
