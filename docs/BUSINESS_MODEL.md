# Business model — Pedestal's, and how this project mirrors it

Two parts. Part 1 is Pedestal's model as stated on their public
product page, engineering blog, and launch announcement (sources in
`llm-gateway/docs/research/company-profiles/pedestal-ai.md`; read
2026-12-09/10; pricing funnel added from their homepage on 2026-12-13).
Where they do not publish a detail (ongoing rates), this document says
so rather than inventing it. Part 2 is the mirror:
how OpsGraph + llm-gateway are packaged so the same model runs on
this codebase — the packaging there is our design, labelled as such.

## Part 1 — Pedestal's model, from their public material

**Product shape.** A platform, not a point tool: off-the-shelf
perceptive agents ("Logistics Coworker") that run multi-step ops
workflows end-to-end on top of the customer's *existing* ERP, TMS,
WMS and email — explicitly not a rip-and-replace. Under the agents
sits the Context Layer / Logistics Graph ("value framework"):
versioned business definitions, rules, and expert knowledge that the
agents resolve against, so the customer's tribal knowledge becomes a
maintained asset instead of prompt stuffing.

**Who buys.** Operations organisations in supply chain, logistics,
manufacturing and retail — the launch announcement names the Fortune
500 scale explicitly (a Fortune 500 ecommerce company running 5,000+
delivery-coordination calls a day, 20%+ fewer missed deliveries).

**What is sold, in their words' shape.**
- Agent workflows as the unit of value: customer coordination
  (voice/SMS), order processing incl. document intelligence, labor
  optimization, predictive maintenance, operations analyst, customs /
  shipping expertise.
- Outcomes as the proof: missed deliveries down 20%+, thousands of
  customer interactions a day, millions of customers reached a year.
- The platform underneath as the reason it works: auditability
  ("validate-ability"), deterministic computation outside the model,
  continuous improvement of the production system.

**Motion (inferred from the product structure, labelled as such).**
Land with one workflow on the systems the customer already runs;
the Context Layer accumulates the customer's rules, exceptions and
corrections, which is the switching cost — every month of operation
makes the layer a better map of *their* business than anything a
competitor could start from. Expand across workflows on the same
layer. Funding to date: $4.7M seed led by Eclipse (launch
announcement, PR Newswire, 2026-11-17). **Pricing update (2026-12-13):**
their homepage now publishes the go-live funnel — 1 hour to pick a use
case, a free 1-week prototype ("no cost if it's a fit for both sides"),
and **$25K–$50K to go live in production within 1 month**. Ongoing
(per-seat/usage) pricing is still not published anywhere read; nothing
here guesses it.

## Part 2 — The mirror: this project's packaging (our design)

Same shape, executable at demo scale:

| Business component | Pedestal | Here |
|---|---|---|
| Platform | Context Layer / Logistics Graph | `context_layer.py` + Logistics Graph, versioned and audited; corrections enter only by human publish |
| Agent catalogue | Off-the-shelf workflows | 9 agents in `agents.py`, each independently testable |
| The product as sold | One coworker running the operation | `orchestrator.py`: one dependency-ordered full-operation run, one report |
| Per-customer product | Per-customer schemas, rules, knowledge | `customer_context()` + per-customer doc schemas + **roster selection** (`run_operation(roster=[...])`): Northwind runs documents+orders at a 15% tolerance while the default customer runs all 8 at 2% — same platform, different product |
| Integration story | On top of existing ERP/TMS/WMS/email | Simulated systems behind one interface + MCP server (`mcp_server.py`) as the standard-protocol surface |
| Serving economics | Per-query cost as a production blocker | llm-gateway: entity-guarded cache, cascade routing, per-request cost telemetry, all benched |
| Outcome reporting | Missed deliveries −20%, interactions/day | `OperationReport.outcomes`: orders entered, deliveries coordinated, work orders raised, customs flags, escalations — counted from audited writes, not agent self-report |
| Trust / audit | "Validate-ability" | Every write carries agent + context version; eval gates grade end state against an independent oracle |
| Continuous improvement | "Beyond Alerts" | ContinuousImprovementAgent comparing runs against persisted baselines |

**Packaging (our design, mirroring the shape).** Three layers, in
the order a customer buys them: (1) *Platform* — the Context Layer
and gateway, priced as the substrate; (2) *Agents* — per-workflow,
from the catalogue, enabled per roster; (3) *Outcomes* — reported
per operation run from the audit trail, the renewal conversation.
The demo of exactly this packaging is `demo_operation.py`: a full
operation, then a second customer on a smaller roster with different
rules, on the same code.

**The moat, mirrored honestly.** In this codebase the moat claim is
testable rather than rhetorical: a customer's Context accumulates
versions (v1 → v2 → v3 in the demos), each one encoding a correction
a human made — and the correction-to-Context loop (C4) plus the
invalidation bridge mean the accumulated knowledge *governs* the
agents and *expires* their caches. Whoever holds the truest, most
current map of the customer's operation holds the account; the code
here is built so that map is the product.
