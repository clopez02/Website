# Website

Professional website on Cloudflare Workers. It will host an agent that turns plain-language workflow prompts into liquid-handler methods for Tecan Freedom EVO, Hamilton VENUS 6, and Dynamic Devices Method Manager.

## Layout

| Path | What it is |
| --- | --- |
| `wrangler.jsonc` | Worker config: static assets, agent Durable Object binding |
| `src/index.ts` | Worker entry: `/api/health`, agent routing, static fallback |
| `src/agent.ts` | `MethodAgent` (Cloudflare Agents SDK): HTTP API for the workflow planner |
| `src/workflow.ts` | Planner prompts, JSON schemas, and the `WorkflowSpec` handoff type |
| `src/llm.ts` | Client for any OpenAI-compatible chat endpoint (local Qwen by default) |
| `src/mermaid.ts` | Builds the Mermaid flowchart from the planned steps |
| `src/handoff.ts` | Builds the Markdown brief for Claude Code from a spec |
| `src/diagrams.ts` | Reusable workflow diagrams, filled in per platform. Steps without a template are drawn by `src/mermaid.ts` |
| `src/transfers.ts` | Reads and checks an uploaded transfer or concentration file, and works out normalization volumes |
| `src/batches.ts` | Portrait order, and how many aspirations and dispenses a transfer list takes |
| `src/logistics.ts` | Logistics agent: what to ask, and the supply check done in code |
| `logistics-agent/` | What the Logistics agent knows, as plain text, and the prompts it was trained on |
| `src/platforms.ts` | Supported platforms and short notes the model gets for each |
| `public/` | Static site (HTML, CSS, JS) |
| `public/runs/` | Recordings of real VENUS simulation runs, for the public replay |
| `scripts/Start-Site.ps1` | One-command launcher: helper + dev server + browser |
| `local/` | The local helpers: the only part that touches vendor software ([local/README.md](local/README.md)) |
| `local/venus_helper/` | Hamilton VENUS 6: writes methods and runs them in VENUS simulation |
| `local/mm4_helper/` | Dynamic Devices Method Manager 4: writes and checks VVP worklists |
| `mm4-agent/` | What the MM4 agent knows, as plain text: playbook, practice tasks, command and scripting references, and `tools/met.py` ([mm4-agent/README.md](mm4-agent/README.md)) |

## Workflow planner

"Generate workflow" on the site runs two model calls against a local Qwen:

1. **Assess.** Checks the request is a liquid-handling workflow, restates it, and asks up to 5 clarifying questions (with suggested answers) about labware, volumes, liquids, tips, mixing, timing and devices. The user answers, or skips and lets the model assume.
2. **Plan.** Writes a structured plan: labware, liquids, ordered steps (with loops), constraints, assumptions and open questions. The Worker builds a Mermaid flowchart from the steps, so the diagram always parses.

Both calls use llama-server's JSON-schema mode, so the output always has the right shape. With the current local model, assessment takes about a minute and planning about two to three minutes.

API, at `/agents/method-agent/<instance>`:

| Request | Response |
| --- | --- |
| `POST {prompt, platform, heads, method?, clarifications?: [{question, answer}], final_prompt?: {summary, points: [{topic, text, guess}]}, transfers?: {csv, kind?, columns?, target_conc?, final_ul?}, skipQuestions?: bool}` | `{status: "questions", understood, questions}`, `{status: "spec", spec, handoffPrompt}`, or `{status: "out_of_scope", understood}` |
| `GET` | Platforms and the instance's recent specs |
| `GET ?spec=<id>` | The spec JSON |
| `GET ?spec=<id>&format=prompt` | The Claude Code brief, as Markdown |

`platform` is `tecan-evo`, `hamilton-venus6` or `dd-method-manager`. `heads` lists what the instrument has, with at least one
pipetting head, and `method` is `agent` (the default), `native`, `api` or `worklist`. `transfers` is the uploaded file; its rows go into the spec as
`transfers.csv`, and `POST /api/transfers` with the same object previews it. `GET /api/options` returns every choice; the
form is built from it, and the list lives in `src/platforms.ts`. The spec carries the choices as `instrument`, with `warnings`
worked out in code: plate moves without a gripper, and devices that a native method needs a driver for.

### Handoff to method generation

The spec (`schema: "lab-automation/workflow-spec@1"`, type `WorkflowSpec` in `src/workflow.ts`) is the contract for the next stage. Claude Code will read the spec JSON plus the brief from `src/handoff.ts`, and write the platform method. The brief tells it to settle the open questions first and to verify the drafting model's assumptions. Method generation is not built yet. For now the site offers "Download spec (JSON)" and "Copy Claude Code brief", so a spec can be handed over by hand.

### Model endpoint

The Worker calls `${LLM_BASE_URL}/chat/completions` (OpenAI-compatible), set in `wrangler.jsonc`:

| Setting | Default | Notes |
| --- | --- | --- |
| `LLM_BASE_URL` | `http://127.0.0.1:8080/v1` | llama.cpp `llama-server`. Ollama is `http://127.0.0.1:11434/v1`, LM Studio `http://127.0.0.1:1234/v1` |
| `LLM_MODEL` | `qwen` | llama-server ignores it; Ollama and LM Studio need the real model name |
| `LLM_TIMEOUT_MS` | `900000` | Per model call. Planning allows up to 8000 output tokens, which is about 13 minutes at 10 tokens/s |
| `LLM_API_KEY` (secret) | none | Sent as a bearer token, e.g. for `llama-server --api-key` |
| `LLM_CF_ACCESS_CLIENT_ID` / `_SECRET` (secrets) | none | Cloudflare Access service token, for a tunnelled model |

For local overrides, put values in `.dev.vars` (git-ignored), e.g. `LLM_BASE_URL=http://127.0.0.1:11434/v1`.

**Deployed Worker.** A Worker on Cloudflare cannot reach `127.0.0.1` on this PC, so `npm run deploy` alone gives a site whose planner reports "model is unreachable". To use the local Qwen from the deployed site, expose llama-server through a Cloudflare Tunnel (`cloudflared tunnel`) on a hostname such as `llm.<your-domain>`, protect it with Cloudflare Access (service token) and `llama-server --api-key`, then set `LLM_BASE_URL` to `https://llm.<your-domain>/v1` and the secrets with `wrangler secret put`. The PC must be on for the planner to work. The other route is to switch `LLM_BASE_URL` to a hosted model.

## Two ways to run the same site

| | Locally, on the instrument PC | Public site |
| --- | --- | --- |
| Workflow planner | local model | local model through a tunnel, or a hosted one |
| Method creation and simulation | the local helper on `127.0.0.1:8765` drives VENUS 6 | not connected to any PC |
| Method runs section | live: builds the method and simulates it | replays runs from `public/runs/` |

The helper accepts a short, fixed list of actions (`health`, `create_method`,
`run_simulation`, `list_runs`, `get_run`), binds to the loopback interface, runs
only methods it created itself, and refuses to start a run unless VENUS is in
simulation. What VENUS 6.4 does and does not allow from outside its GUI is
written up in [local/README.md](local/README.md).

Quickest way to start both and open the browser:

```powershell
.\scripts\Start-Site.ps1
```

It starts the VENUS helper and the dev server (reusing whatever is already up),
waits for the site, prints whether it came up live or in replay, and opens it.
`-Stop` shuts both down, `-NoHelper` runs replay only, and `-Shortcut` puts a
desktop shortcut there so it is one double-click. `scripts\start-site.cmd` is
the same thing for double-clicking from Explorer.

By hand, in two terminals:

```powershell
cd local
python -m venus_helper.server      # then npm run dev, and open http://localhost:8787
```

Hamilton VENUS 6 is wired up first. A second helper, for Dynamic Devices Method
Manager 4, writes and checks VVP worklists on `127.0.0.1:8766`; it is driven by
its API and the command line, and is not on the site yet. MM4 is not installed
on this PC, so unlike the VENUS helper it has not been run against the real
software. Tecan EVO is planned; nothing talks to it yet.

```powershell
cd local
python -m mm4_helper.server        # http://127.0.0.1:8766
python run_worklist.py examples\mm4-worklist-normalization.json --variable
```

## Develop

Requires Node.js 22.19 or later.

```sh
npm install
npm run cf-typegen   # generates worker-configuration.d.ts (Env types)
npm run dev          # http://localhost:8787 (start llama-server on :8080 first)
npm run check        # type check + deploy dry run
python -m unittest discover -s local/tests   # helper tests (no VENUS or MM4 needed)
```

## Deploy

```sh
npx wrangler login
npm run deploy
```
