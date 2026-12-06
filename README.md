# Website

Professional website on Cloudflare Workers. It will host an agent that turns plain-language workflow prompts into liquid-handler methods for Tecan Freedom EVO, Hamilton VENUS 6, and Dynamic Devices Method Manager.

## Layout

| Path | What it is |
| --- | --- |
| `wrangler.jsonc` | Worker config: static assets, agent Durable Object binding |
| `src/index.ts` | Worker entry: `/api/health`, agent routing, static fallback |
| `src/agent.ts` | `MethodAgent` (Cloudflare Agents SDK), placeholder for now |
| `public/` | Static site (HTML, CSS, JS) |

The agent is served at `/agents/method-agent/<instance>`. `GET` returns the supported platforms and recent requests; `POST {"prompt": "...", "platform": "tecan-evo" | "hamilton-venus6" | "dd-method-manager"}` returns a placeholder response.

## Develop

Requires Node.js 22.19 or later.

```sh
npm install
npm run cf-typegen   # generates worker-configuration.d.ts (Env types)
npm run dev          # http://localhost:8787
npm run check        # type check + deploy dry run
```

## Deploy

```sh
npx wrangler login
npm run deploy
```
