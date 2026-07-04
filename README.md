# cre-chatbot-strands-py

A commercial-real-estate **deal-analysis chat service** built on
[Strands Agents](https://strandsagents.com): a single agent guides the user
from "I'm looking at an office building in Austin" to an IRR verdict, a tornado
sensitivity, and market comps — with **every tool consumed remotely** from
Amazon Bedrock AgentCore **Gateway** MCP endpoints. There is no financial math
in this codebase; the service demonstrates what a Strands agent looks like when
its capabilities live behind governed, SigV4-authenticated infrastructure.

## Architecture

```
Browser / any client
   │  POST /chat            (buffered JSON)
   │  POST /chat/stream     (Server-Sent Events)
   ▼
FastAPI (this repo, :8001)
   │  one Strands Agent per request, rehydrated by FileSessionManager
   ▼
Amazon Bedrock Converse   (global.anthropic.claude-sonnet-4-6)
   │  tool calls (MCP over streamable HTTP, SigV4-signed)
   ▼
AgentCore Gateway ×2
   ├─ calc: calculate_irr, run_sensitivity
   └─ data: get_market_cap_rates, get_comparable_sales   (synthetic demo data)
```

The Strands machinery doing the work:

- **`FileSessionManager`** — conversation history *and* agent state persist to
  `./sessions/` per `sessionId`. Any turn can resume any conversation, including
  across server restarts. No session code in this repo.
- **Hooks** (`deal_state.py`) — a `DealStateTracker` subscribes to
  `AfterToolCallEvent` and mirrors tool traffic into `agent.state`
  **name-blind**: every tool call's arguments accumulate, every tool's latest
  payload is kept. It knows no field names — whatever the tool schemas
  declare is what flows. The HTTP layer reads state; it never parses
  transcripts.
- **`stream_async`** — `/chat/stream` forwards the agent's event stream as SSE
  deltas, closing with one event carrying the structured results.
- **MCP tools over Gateway** — `gateway.py` opens one long-lived `MCPClient`
  per Gateway (SigV4 via [`mcp-proxy-for-aws`](https://github.com/aws/mcp-proxy-for-aws),
  service name `bedrock-agentcore`). Tools arrive namespaced by Gateway target:
  `calc___calculate_irr`, `data___get_market_cap_rates`, …
- **Observability** — Strands ships OpenTelemetry tracing; point
  `OTEL_EXPORTER_OTLP_ENDPOINT` at a collector to get per-turn traces without
  touching this code.

## Run it

Prereqs: Python ≥3.11, [uv](https://docs.astral.sh/uv/), AWS credentials with
`bedrock-agentcore:InvokeGateway` + Bedrock model access.

**Bring your own Gateways.** The endpoint defaults in `config.py` point at the
author's dev deployment, and their `AWS_IAM` authorizer only accepts callers
from the same AWS account — from your account they'll return 403. Create two
AgentCore Gateways exposing your calculation and market-data tools (Lambda
targets with JSON tool schemas), then set `GATEWAY_CALC_URL` /
`GATEWAY_DATA_URL` in `.env` (see `.env.example`). The agent adapts to
whatever tool schemas your Gateways publish — that's the point of this repo.

```bash
uv sync
uv run uvicorn cre_chatbot_strands.app:app --port 8001
```

Buffered turn:

```bash
curl -s localhost:8001/chat -H 'Content-Type: application/json' \
  -d '{"message": "Austin office deal: purchase $5M, year-1 NOI $400k, growth 3%, hold 10 years, exit cap 6.5%. Calculate the IRR."}' | jq
```

Streaming turn (watch the tokens arrive):

```bash
curl -N localhost:8001/chat/stream -H 'Content-Type: application/json' \
  -d '{"message": "Which assumption matters most?", "sessionId": "<from the previous response>"}'
```

### Wire contract

`POST /chat` accepts `{message, sessionId?}` and returns

```jsonc
{
  "response": "…markdown…",
  "sessionId": "…",                 // send it back to continue the conversation
  "propertyType": "office",         // ┐
  "collectedFields": { ... },       // ├ structured deal state for side-panel UIs,
  "irrResult": { ... }              // ┘ harvested from tool traffic (see below)
}
```

`POST /chat/stream` takes the same request and answers `text/event-stream`:
`{"delta": "…"}` per text chunk, then `{"done": true, sessionId, propertyType,
collectedFields, irrResult}`.

A note on the structured fields: this is an agentic loop, not a form-filling
state machine — the model holds the in-progress deal in conversation context.
The service reports the structured fields when tool calls surface them
(complete at calculation time, sparse before), kept sticky in `agent.state`
across turns. If you need progressive field-by-field state, enforce it
server-side or force structured output per turn; this repo deliberately does
neither.

### Schema purity

The tool schemas are the **single source of truth for fields**, end to end:

- The agent learns its tools from the Gateway's MCP `list_tools` — names,
  types, descriptions, required lists.
- The system prompt describes the *workflow* (guided collection, grounding,
  verdicts) and never enumerates fields; the model derives "N inputs to
  collect" from the calculation tool's schema at runtime.
- `deal_state.py` captures tool arguments and payloads generically.
- `collectedFields` carries keys exactly as the schemas name them, and
  `irrResult` is the calculation tool's payload passed through whole.

The only field names in the codebase live in `wire.py`, the UI-contract
adapter — names the *UI* owns, not the tools. Consequence: **add a field to
the calculator's `tools.json` and redeploy the Gateway target; this service
needs zero changes** (there's a unit test asserting exactly that).

### Auth

`AUTH_MODE=bypass` (default) accepts all requests. `AUTH_MODE=cognito`
validates an `Authorization: Bearer <idToken>` against an Amazon Cognito user
pool (`uv sync --extra cognito`, plus `COGNITO_*` env — see `.env.example`).

## Tests

```bash
uv run pytest              # unit: hook harvesting, wire mapping (no AWS)
RUN_LIVE=1 uv run pytest   # + IRR reference values verified through the LIVE gateway
```

The live suite checks the calc Gateway against
`../cre-chatbot-amplify/irr_reference_values.json` — the reference fixture the
original TypeScript implementation of this app is verified against — to full
float precision.

## Limits, on purpose

- One MCP session per Gateway, shared across requests — not documented as safe
  under heavy concurrent tool calls. Pool clients before real traffic.
- `./sessions/` is local disk. Swap `FileSessionManager` for
  `S3SessionManager` (one line in `agent.py`) for shared/cloud persistence.

## Related projects

This service is one member of a project family that builds the same chatbot on
different agent stacks to compare them — a TypeScript/Strands original
([cre-chatbot-strands-ts](https://github.com/michitson/cre-chatbot-strands-ts),
which also owns the Next.js UI that can front this backend via
`NEXT_PUBLIC_CHAT_URL`), a Python/LangGraph state-machine variant, and a
no-code AgentCore **harness** that runs this same system prompt against these
same Gateways as pure configuration. The IRR engine itself is
[`@michitson/cre-irr`](https://www.npmjs.com/package/@michitson/cre-irr) on npm,
running inside the Lambda behind the calc Gateway.
