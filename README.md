# OpsGraph — perceptive ops agents for supply-chain operations

An original implementation of the supply-chain ops-agent pattern: five
agents that work **on top of** existing ERP / TMS / WMS / email systems,
resolve business knowledge through a **versioned Context Layer**, pass
every action through a **validation layer**, write back to the systems of
record, and route anything unusual to a **human-in-the-loop queue**.

Built as the agent layer that runs on [llm-gateway](https://github.com/guptaishaan03/llm-gateway):
agent LLM calls go through the gateway (entity-guarded semantic cache,
rate limits, cost telemetry), and this repo supplies the supply-chain
domain the gateway's P2 target needs.

## The agents
| Agent | What it does | End state it owns |
|---|---|---|
| Order Processing | Reads PO emails, checks every line against list price (Context Layer tolerance) and stock, enters clean orders; supports a **dry-run sandbox mode** | Orders in the ERP with stock allocated; bad POs escalated, never entered |
| Document Intelligence | Ingests POs from **PDF text and EDI**, validates each against its customer's schema | Valid documents entered; schema failures escalated with the exact missing fields |
| Delivery Coordination | Confirms delivery windows over **SMS/voice**, attaches access notes, reschedules rejections and **re-sequences the route plan** | Deliveries confirmed/rescheduled in the TMS, route plan updated |
| Labor Optimization | Forecasts workload vs scheduled staff, proposes shift moves, approval surfaced in **Slack** | WMS staffing — **only after human approval** |
| Predictive Maintenance | Watches fleet sensors + maintenance records, scores failure risk from Context Layer thresholds | CMMS work orders; severity-tiered escalation (queue, and a voice call when cargo is at risk) |
| Customs Compliance | Checks every manifest line: Section 301 exposure, HTS watchlist, FDA categories | Customs flags written with KB-cited reasons; high severity escalated |
| Ops Analyst | Watches shipments, inventory, and documents continuously | Ranked findings, **each with its root cause** |
| Shipping Q&A | Answers customs/shipping questions from the knowledge base, citing the entry | Grounded answers — or an escalation, never an improvisation |
| Continuous Improvement | Compares every agent's run metrics against its rolling baseline, persists findings across runs | Drift (e.g. exception-rate climb) opened as queue items between incidents |

Platform pieces: versioned **Context Layer with a Logistics Graph**
(entity relationships), **Prompt Budget Manager** (priority-trimmed
assembly under a token cap, every assembly logged), validation layer
for every write, **correction-to-Context loop** (human overrides draft
proposed Context versions; nothing auto-applies), **multi-tenancy**
(customer-scoped contexts and schemas — the same PO enters for one
customer and escalates for another), a **cache-invalidation bridge** to
llm-gateway, and an **MCP server** (`python -m opsgraph.mcp_server`)
exposing the agents as tools. An **orchestrator** runs the whole
operation as one multi-agent product with per-customer agent rosters
and outcome reporting — the business model, mirrored and documented
in `docs/BUSINESS_MODEL.md`. Full Pedestal coverage accounting:
`docs/PEDESTAL_COVERAGE_PLAN.md`.

## Run it
```bash
pip install -e ".[dev]"
python demo.py                        # full run over the seed operation, with trace
python demo_gateway.py                # joint demo: agents through the llm-gateway, live cache + invalidation
python demo_operation.py              # the platform as sold: one orchestrated operation + a second customer's roster
pytest -q                             # 26 tests
python evals/run_scenarios.py         # 14 end-state scenarios, CI gate
uvicorn opsgraph.api:app --app-dir src --port 8001
```

## Design stance (see ARCHITECTURE.md)
- **Perceptive, not taskative**: agents watch, decide, and escalate —
  they don't just execute a fixed script.
- **Deterministic computation lives outside the LLM**: prices, totals,
  stock, staffing math, and rule checks are code; the LLM drafts
  customer-facing text. That is what keeps answers auditable.
- **Every write is traceable**: system, agent, and the exact Context
  Layer version in force are recorded in the audit trail.
- **Versions are immutable**: a rule change publishes a new Context
  version; decisions made under v1 stay v1 decisions.

## Relationship to Pedestal AI
OpsGraph is an independent, original codebase built from *public
descriptions* of the ops-agent pattern (Pedestal AI's product pages and
engineering blog, profiled in the llm-gateway repo's
`docs/research/company-profiles/pedestal-ai.md`) — the same way a
portfolio project re-implements any well-described system. No Pedestal
code, data, branding, or proprietary material is used. Where their
public writing named a principle (Context Layer / value framework,
perceptive agents, validation layer, human-on-exception), this repo
implements that principle in its own way and credits the source in
ARCHITECTURE.md.
