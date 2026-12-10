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

## The five agents
| Agent | What it does | End state it owns |
|---|---|---|
| Order Processing | Reads PO emails, checks every line against list price (Context Layer tolerance) and stock, enters clean orders | Orders in the ERP with stock allocated; bad POs escalated, never entered |
| Delivery Coordination | Confirms delivery windows, attaches customer access notes to the route plan, reschedules rejections | Deliveries confirmed/rescheduled in the TMS |
| Labor Optimization | Forecasts workload vs scheduled staff, proposes shift moves | WMS staffing — **only after human approval** |
| Ops Analyst | Watches shipments and inventory continuously | Ranked findings: delays, scan gaps, stock below reorder point |
| Shipping Q&A | Answers customs/shipping questions from the knowledge base, citing the entry | Grounded answers — or an escalation, never an improvisation |

## Run it
```bash
pip install -e ".[dev]"
python demo.py                        # full run over the seed operation, with trace
pytest -q                             # 11 tests
python evals/run_scenarios.py         # 7 end-state scenarios, CI gate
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
