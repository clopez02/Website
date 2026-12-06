// Each visitor gets their own agent instance, keyed by a random id kept in localStorage.
const AGENT_URL = (() => {
  let id = localStorage.getItem("agentSession");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("agentSession", id);
  }
  return `/agents/method-agent/${id}`;
})();

document.getElementById("year").textContent = new Date().getFullYear();

const form = document.getElementById("agent-form");
const output = document.getElementById("agent-output");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  const data = Object.fromEntries(new FormData(form));

  button.disabled = true;
  output.hidden = false;
  output.textContent = "Working…";

  try {
    const res = await fetch(AGENT_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: data.prompt, platform: data.platform }),
    });
    const body = await res.json().catch(() => ({ error: `HTTP ${res.status}` }));
    output.textContent = JSON.stringify(body, null, 2);
  } catch (err) {
    output.textContent = `Could not reach the assistant: ${err.message}`;
  } finally {
    button.disabled = false;
  }
});
