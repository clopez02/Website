// Each visitor gets their own agent instance, keyed by a random id kept in localStorage.
const AGENT_URL = (() => {
  let id = localStorage.getItem("agentSession");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("agentSession", id);
  }
  return `/agents/method-agent/${id}`;
})();

const MERMAID_URL = "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";

document.getElementById("year").textContent = new Date().getFullYear();

const $ = (id) => document.getElementById(id);
const form = $("agent-form");
const statusEl = $("agent-status");
const questionsForm = $("questions-form");
const result = $("result");

/** The request being worked on: the original prompt plus every answer so far. */
let current = null;
let lastSpec = null;
let lastHandoff = "";

// The form's choices come from the Worker, so the page and the planner share one list.
const SAVED = "instrumentChoices";
let options = null;

function savedChoices() {
  try {
    return JSON.parse(localStorage.getItem(SAVED)) || {};
  } catch {
    return {};
  }
}

const checkedValues = (name) => [...form.querySelectorAll(`input[name="${name}"]:checked`)].map((i) => i.value);

function saveChoices() {
  const saved = savedChoices();
  localStorage.setItem(
    SAVED,
    JSON.stringify({
      platform: $("platform").value,
      method: checkedValues("method")[0],
      heads: { ...saved.heads, [$("platform").value]: checkedValues("heads") },
    }),
  );
}

function choice(type, name, { id, label }, checked) {
  const wrap = el("label", "option");
  const input = Object.assign(document.createElement("input"), { type, name, value: id, checked });
  wrap.append(input, el("span", "", label));
  return wrap;
}

function showHeads() {
  const platform = options.platforms.find((p) => p.id === $("platform").value);
  const had = savedChoices().heads?.[platform.id] ?? [];
  $("heads").replaceChildren(...platform.heads.map((h) => choice("checkbox", "heads", h, had.includes(h.id))));
}

function showMethodHelp() {
  const method = options.methods.find((m) => m.id === checkedValues("method")[0]);
  $("method-help").textContent = method.help;
  $("method-warning").textContent = method.warning ?? "";
  $("method-warning").hidden = !method.warning;
}

async function loadOptions() {
  try {
    const res = await fetch("/api/options");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    options = await res.json();
  } catch (err) {
    showStatus(`Could not load the platform options: ${err.message}. Reload the page to try again.`, true);
    return;
  }
  const saved = savedChoices();
  $("platform").replaceChildren(...options.platforms.map((p) => new Option(p.label, p.id, false, p.id === saved.platform)));
  const method = options.methods.some((m) => m.id === saved.method) ? saved.method : options.methods[0].id;
  $("methods").replaceChildren(...options.methods.map((m) => choice("radio", "method", m, m.id === method)));
  showHeads();
  showMethodHelp();
}

form.addEventListener("change", (event) => {
  if (!options) return;
  if (event.target.id === "platform") showHeads();
  if (event.target.name === "method") showMethodHelp();
  saveChoices();
});

form.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!options) return;
  if (!TransferFile.ready()) return showStatus("Finish or remove the transfer file first.", true);
  const data = Object.fromEntries(new FormData(form));
  current = {
    prompt: data.prompt,
    platform: data.platform,
    heads: checkedValues("heads"),
    method: data.method,
    clarifications: [],
    points: [],
  };
  run({});
});

questionsForm.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!TransferFile.ready()) return showStatus("Finish or remove the transfer file first.", true);
  current.points = draftPoints();
  for (const field of questionsForm.querySelectorAll("input[data-question]")) {
    const answer = field.value.trim();
    if (answer) current.clarifications.push({ question: field.dataset.question, answer });
  }
  run({});
});

$("skip-questions").addEventListener("click", () => {
  if (!TransferFile.ready()) return showStatus("Finish or remove the transfer file first.", true);
  current.points = draftPoints();
  run({ skipQuestions: true });
});

/** Settled points, then this round's answers. An empty field counts as our best guess. */
function draftPoints() {
  const points = new Map(current.points.map((p) => [p.topic, p]));
  for (const field of questionsForm.querySelectorAll("input[data-question]")) {
    const answer = field.value.trim();
    const text = answer || field.dataset.guess;
    if (text) points.set(field.dataset.topic, { topic: field.dataset.topic, text, guess: !answer });
  }
  return [...points.values()];
}

/** Only shown once answers are in: before that there is no new prompt yet. */
function showNewPrompt(summary) {
  if (current.points.length) PromptPair.render($("prompt-pair"), current.prompt, { summary, points: current.points });
}

$("start-over").addEventListener("click", () => {
  current = null;
  $("run-live").hidden = true;
  result.hidden = true;
  questionsForm.hidden = true;
  $("prompt-pair").hidden = true;
  statusEl.hidden = true;
  $("prompt").focus();
});

$("download-spec").addEventListener("click", () => {
  if (!lastSpec) return;
  const blob = new Blob([JSON.stringify(lastSpec, null, 2)], { type: "application/json" });
  const link = Object.assign(document.createElement("a"), {
    href: URL.createObjectURL(blob),
    download: "workflow-spec.json",
  });
  link.click();
  URL.revokeObjectURL(link.href);
});

$("copy-handoff").addEventListener("click", async (event) => {
  await navigator.clipboard.writeText(lastHandoff);
  event.target.textContent = "Copied";
  setTimeout(() => (event.target.textContent = "Copy Claude Code brief"), 1500);
});

async function run({ skipQuestions = false }) {
  setBusy(true);
  questionsForm.hidden = true;
  result.hidden = true;
  $("prompt-pair").hidden = true;
  showNewPrompt("");
  showStatus(
    skipQuestions || current.clarifications.length
      ? "Drafting the workflow. The local model can take a minute or two…"
      : "Checking the request…",
  );

  try {
    const res = await fetch(AGENT_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        prompt: current.prompt,
        platform: current.platform,
        heads: current.heads,
        method: current.method,
        clarifications: current.clarifications,
        final_prompt: current.points.length ? { summary: current.summary, points: current.points } : undefined,
        transfers: TransferFile.payload(),
        skipQuestions,
      }),
    });
    const body = await res.json().catch(() => ({ error: `HTTP ${res.status}` }));
    if (!res.ok || body.error) throw new Error(body.error || `HTTP ${res.status}`);

    if (body.status === "questions") showQuestions(body);
    else if (body.status === "spec") await showSpec(body);
    else if (body.status === "out_of_scope") {
      showStatus(`This doesn't look like a liquid-handling workflow. ${body.understood}`, true);
    } else throw new Error("Unexpected response from the assistant.");
  } catch (err) {
    $("prompt-pair").hidden = true;
    showStatus(`Could not generate the workflow: ${err.message}`, true);
  } finally {
    setBusy(false);
  }
}

function showQuestions({ understood, questions, final_prompt: refined }) {
  statusEl.hidden = true;
  current.summary = understood;
  if (refined) current.points = refined.points;
  showNewPrompt(understood);
  const list = $("questions");
  list.replaceChildren();

  questions.forEach((q, i) => {
    const wrap = el("div", "question");
    const inputId = `q-${i}`;
    const label = el("label", "", q.question);
    label.htmlFor = inputId;
    const input = Object.assign(document.createElement("input"), { type: "text", id: inputId });
    input.dataset.question = q.question;
    input.dataset.topic = q.topic || q.question;
    input.dataset.guess = q.suggestions?.[0] ?? "";
    wrap.append(label, el("p", "why", q.why), input);

    if (q.suggestions?.length) {
      const chips = el("div", "chips");
      for (const [n, s] of q.suggestions.entries()) {
        const chip = el("button", "chip", s);
        if (n === 0) chip.prepend(el("span", "chip-tag", "Best guess"));
        chip.type = "button";
        chip.addEventListener("click", () => {
          input.value = s;
        });
        chips.append(chip);
      }
      wrap.append(chips);
    }
    list.append(wrap);
  });

  questionsForm.hidden = false;
  questionsForm.querySelector("input")?.focus();
}

async function showSpec({ spec, handoffPrompt }) {
  lastSpec = spec;
  lastHandoff = handoffPrompt;
  statusEl.hidden = true;

  const final = spec.request.final_prompt;
  if (final) PromptPair.render($("prompt-pair"), spec.request.prompt, final);
  $("result-title").textContent = spec.title;
  $("result-summary").textContent = spec.summary;
  fillList($("result-assumptions"), spec.assumptions);
  fillList($("result-open"), spec.open_questions);
  const warnings = spec.instrument?.warnings ?? [];
  fillList($("result-warnings"), warnings);
  $("result-warnings-box").hidden = !warnings.length;
  $("result-json").textContent = JSON.stringify(spec, null, 2);
  result.hidden = false;

  // Offer a live run when this page is open on the PC with the instrument software.
  window.MethodRuns?.offerLiveRun(spec);

  const diagram = $("diagram");
  try {
    const { default: mermaid } = await import(MERMAID_URL);
    mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "neutral" });
    const { svg } = await mermaid.render(`wf-${spec.id}`, spec.diagram.source);
    diagram.innerHTML = svg;
  } catch {
    // Fall back to the Mermaid source so the diagram is never lost.
    diagram.replaceChildren(el("pre", "agent-output", spec.diagram.source));
  }
}

function fillList(ul, items) {
  ul.replaceChildren(...(items.length ? items : ["None"]).map((t) => el("li", "", t)));
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

function showStatus(text, isError = false) {
  statusEl.textContent = text;
  statusEl.classList.toggle("error", isError);
  statusEl.hidden = false;
}

function setBusy(busy) {
  for (const b of document.querySelectorAll("#agent button")) b.disabled = busy;
}

loadOptions();
