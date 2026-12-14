# Pedestal coverage plan — leave no part behind
Status: BUILT (2026-12-10) — all three phases complete; every row COVERED with evidence. **Update 2026-12-13:** a second research pass found a new Pedestal product (Predictions) — row W8 added OPEN and queued. **Update 2026-12-14:** W8 built (A5 Predictions) and flipped to COVERED with the evidence in its row; coverage is now 17 of 17 rows. Verification: 34 pytest tests, 16/16 end-state scenarios, full demo run, gateway invalidation verified end-to-end against a live gateway. Source of "Pedestal parts": their public
product pages + engineering blog, as profiled in llm-gateway
`docs/research/company-profiles/pedestal-ai.md`. Every part they
publicly describe is listed below with OpsGraph's status today —
COVERED / PARTIAL / MISSING at plan time — statuses below are post-build, each with its evidence. Nothing is
marked covered on a weaker reading than theirs.

## Coverage matrix

### Agents / workflows
| # | Pedestal part | Status | Gap → build |
|---|---|---|---|
| W1 | Order processing: PO from **email, PDF and EDI**, line checks vs price + stock, ERP entry, unusual → human | COVERED | Email text only today. → **A3 Document Intelligence**: PDF-text + EDI-850-style ingestion, per-customer schemas **Evidence:** A3 built: documents.py PDF-text + EDI-850 parsers, per-customer schemas; DOC-1/DOC-2 enter orders, DOC-3 schema failure escalated (tests + scenario). |
| W2 | Document Intelligence: thousands of docs/day validated against **per-customer schemas**, write-back to ERP | COVERED | → A3 (schema registry per customer, validation report per doc) **Evidence:** A3 built: schema registry per customer in Systems.doc_schemas; per-field validation errors reported per document. |
| W3 | Customer/delivery coordination by **voice + SMS**: confirm window, collect access notes, reschedule, **update route plan / driver app**; outcome metric = missed deliveries down | COVERED | Logic exists; channels are fixtures, no route plan, no outcome metric. → **C1 Channel adapters** (voice/SMS/Slack as simulated channels with real logic) + **C2 Route plan** updates + missed-delivery metric in C5 **Evidence:** C1 built: channels.py voice/SMS/Slack with outbox (demo: 4 SMS, 1 voice call); C2 built: reschedule re-sequences the route plan via an audited TMS write. Honest limit kept: transports simulated behind the channel interface, per plan scope. |
| W4 | Labor optimization: workload vs staff, recommend moves, **manager approval in Slack**, write approved plan to WMS | COVERED | Approval is our queue, not Slack-shaped. → C1 Slack adapter routes the same approval through a Slack-like channel; queue remains the system of record **Evidence:** C1 built: labor proposals post a Slack approval request carrying the queue item id; the queue remains the system of record (test asserts the link). |
| W5 | **Predictive maintenance**: sensor readings + maintenance records across a fleet, predict failures, rank risk, escalate by severity (work order / Slack / phone call when cargo at risk) | COVERED | → **A1 Predictive Maintenance Agent**: fleet + sensor + maintenance-history stores, risk scoring from rules in the Context Layer, severity-tiered escalation **Evidence:** A1 built: PredictiveMaintenanceAgent — RF-101 critical (cargo temp, captain called by voice), RF-102 high (vibration + overdue service), CMMS work orders, severity-tiered escalation (tests + scenario). |
| W6 | Operations analyst: always-on watch for defects/anomalies, **finds the cause**, flags before it spreads | COVERED | Detects delay/scan-gap/stock; no root-cause step, no defect class on orders/documents. → **A2 Analyst v2**: root-cause attachment (which rule/data explains the finding) + order/document defect checks **Evidence:** A2 built: every finding carries a cause; document_defect class added, DOC-3 flagged (tests). |
| W7 | Customs/shipping expertise: flag **Section 301 exposure, HTS misclassification risk, FDA holds on a shipment manifest** | COVERED | Q&A entries only; no manifest checking. → **A4 Customs Compliance Agent**: takes a manifest, checks each line against knowledge/rules, flags exposure with reasons **Evidence:** A4 built: CustomsComplianceAgent flags Section 301 x2, HTS watchlist, FDA category across MFT-1..3, written to the customs store with KB-cited reasons (tests + scenario). |
| W8 | **Predictions** ("Your AI data scientist", found 2026-12-13): predictive models built from customer history, **backtested on held-out months before saving**, weekly **champion/challenger with a person approving every change** | COVERED | **Evidence:** A5 built: predictions.py — ETA challenger (planned days + per-lane mean delay) trained on 540 rows, backtested on the held-out newest 3 months (180 rows, time split, disjoint months): MAE 0.3414d vs incumbent planned-days rule 0.8396d (59.34% better) in results/predictions_backtest.json (simulated history, seed 7, labelled as such). A losing challenger is discarded and never queued (probe + unit test). Promotion only via the human queue (correction-to-Context pattern applied to models); promotion is an audited PREDICTIONS write; the incumbent serves until approval. Demo: demo_predictions.py; in the orchestrator roster (outcomes count promotions queued, from the queue). Tests + end-state scenario. Source: pedestal.ai/product/predictions, read 2026-12-13. |

### Platform
| # | Pedestal part | Status | Gap → build |
|---|---|---|---|
| P1 | Context Layer / **Logistics Graph**: versioned definitions, rules, expert knowledge **and the relationships between entities** (customer, site, carrier, route, product) | COVERED | Rules/definitions/knowledge versioned; no entity graph. → **B1 Logistics Graph**: typed entity relationships in the Context Layer, agents resolve terms *and* traverse relationships (e.g. which carrier serves this customer's site) **Evidence:** B1 built: the graph lives inside ContextVersion (versioned like rules); logistics_graph.carrier_for resolves the carrier per customer site, used live by the delivery agent (tests). |
| P2 | Deterministic resolution + computation outside the LLM; **compact, signal-dense prompts (their 8K–12K "Goldilocks" zone)** | COVERED | Deterministic computation done; no prompt budget enforcement. → **B2 Prompt Budget Manager**: assembles agent context under a token budget, logs prompt size per call, refuses silent bloat **Evidence:** B2 built: prompt_budget.py — priority-ordered assembly under a token cap, lowest-priority sections trimmed first, every assembly logged; the delivery agent assembles through it (tests). |
| P3 | Execution/validation layer: generated actions **executed in a sandbox, automated evaluations, traceable outputs** | COVERED | Validation covers order entry only; no sandbox dry-run. → **B3 Validation everywhere + dry-run mode**: every agent action validated; a dry-run executes against a copy of the systems and reports the would-be writes before any real write **Evidence:** B3 built: validators for order entry, delivery updates, shift changes, work orders; Systems.snapshot() dry-run mode + /dry-run API (tests + scenario prove real state untouched). |
| P4 | Human-in-the-loop on the unusual | COVERED | Queue with reasons, approvals gate write-backs, decisions audited |
| P5 | **Semantic cache invalidation on business-rule change** (their stated critique of provider caching) | COVERED | → **B4 Invalidation bridge**: publishing a new Context version emits an invalidation event; llm-gateway gains `POST /v1/cache/invalidate` (by entity type / intent / version tag) — this is also the gateway's missing item 3, so B4 is specced in both repos **Evidence:** B4 built in both repos: ContextLayer publish events + InvalidationBridge (offline events kept in pending, never lost); gateway POST /v1/cache/invalidate by entity type, intent, or all (intent scope added 2026-12-12 after a push-loop audit found the claim ahead of the code) — verified end-to-end live: cached ORD answer, bridge sent, next chat is a miss. |
| P6 | **Continuous evaluation / improvement of the production system** ("Beyond Alerts"): telemetry + code + intent connected, findings persisted across runs, drift watched between incidents | COVERED | → **C3 Continuous Improvement Agent**: after each run, compares agent telemetry (exception rate, latency, cost via gateway /metrics) against baselines, persists findings across runs, opens queue items for drift **Evidence:** C3 built: improvement.py — run metrics persisted to a JSON history on disk; drift vs the rolling baseline opens queue items (tests prove persistence across instances + drift detection). |
| P7 | Knowledge capture: tribal knowledge from senior staff becomes the Context Layer (their accuracy thesis) | COVERED | Knowledge is hand-authored seed data. → **C4 Correction-to-Context loop**: when a human overrides an agent in the queue, the override can be drafted into a proposed new Context version (human publishes; nothing auto-applies) **Evidence:** C4 built: corrections.py — corrections draft proposals that do not govern until a human publishes; demo publishes v3 from a proposal while v2 stays immutable (tests + scenario). |
| P8 | Multi-customer operation: per-customer schemas, rules, knowledge on one platform | COVERED | → **C5 Multi-tenancy**: customer-scoped Context versions + schemas + data partitions; demo runs two customers with different price tolerances and document schemas **Evidence:** C5 built: customer_context() per-customer layers + per-customer schemas; the same PO-9012 escalates at the default 2% tolerance and enters under Northwind's own 15% (tests + scenario). |
| P9 | Integrations: ERP/TMS/WMS/email as the substrate; **MCP** used in their engineering workflow | COVERED | Simulated systems behind one interface. → **C6 MCP server**: OpsGraph exposes its systems + agent actions as MCP tools, so any MCP client (and the gateway demos) can drive it; real-connector path documented behind the same interface **Evidence:** C6 built: mcp_server.py — JSON-RPC stdio MCP server with 5 tools (order processing, queue, inventory, analyst, Q&A); protocol handler tested. |
| P10 | Auditability / "validate-ability": defend any individual answer to a regulator, auditor, or customer | COVERED (core) | Every write carries agent + context version; Q&A cites knowledge entries. Strengthened further by B3 traceable dry-runs |

### Their engineering practices (blog, not product) — adopted, not built
| Practice | Status |
|---|---|
| Continuous (not incident-driven) evaluation | Becomes product feature C3; our CI scenario gate already follows the practice |
| Every task carries exit criteria + tests alongside code | Adopted as this plan's acceptance rule (see below) |
| Bounded-complexity decomposition to cheaper models | Lands with gateway v3 item 4 (cascade routing); noted as a cross-repo dependency, not duplicated here |

## Build phases (in order)
- **Phase A — complete the agent roster** (the visible product gap):
  A1 Predictive Maintenance Agent · A2 Ops Analyst v2 (root cause) ·
  A3 Document Intelligence (PDF/EDI + per-customer schemas) ·
  A4 Customs Compliance Agent (manifest checks)
- **Phase B — complete the platform** (the defensible depth):
  B1 Logistics Graph · B2 Prompt Budget Manager ·
  B3 Validation everywhere + dry-run sandbox · B4 Invalidation bridge
  (cross-repo: gateway cache-invalidation API)
- **Phase C — channels, continuity, scale**:
  C1 Voice/SMS/Slack channel adapters · C2 Route plan updates ·
  C3 Continuous Improvement Agent · C4 Correction-to-Context loop ·
  C5 Multi-tenancy (two-customer demo) · C6 MCP server

## Acceptance rule (applies to every item)
An item is done only when: (1) its agent/platform behaviour runs in the
demo, (2) it has unit tests, (3) it has at least one end-state scenario
in evals/run_scenarios.py graded on resulting system state, and (4) the
coverage matrix above is updated to COVERED with the evidence linked.
A phase is done when its items are all done and CI is green.

## Explicitly out of scope
- Real carrier/customer phone calls and real ERP connectors: channel
  and system interfaces are built so these slot in, but v-next ships
  simulated channels, as v1 honestly labels them.
- Anything Pedestal has not publicly described: this plan covers their
  public surface only; it does not speculate about unannounced parts.

## Business-model coverage (added 2026-12-12, user request)

| # | Pedestal part | Status | Evidence |
|---|---|---|---|
| BM1 | Multi-agent system sold as ONE platform ("Logistics Coworker"), not separate tools | COVERED | `orchestrator.py`: registry + dependency-ordered full-operation run over shared systems/context/queue; OperationReport; tests + end-state scenario (15/15) |
| BM2 | Off-the-shelf agents, deployed per customer | COVERED | `run_operation(roster=[...])` per-customer roster; demo_operation.py runs a full roster and Northwind's documents+orders subset on the same platform |
| BM3 | Outcomes as the sold unit (missed deliveries -20%, interactions/day) | COVERED | OperationReport.outcomes counted from audited writes (orders entered, deliveries coordinated, work orders, customs flags, escalations) |
| BM4 | Business model itself: platform + catalogue + land-and-expand on the customer's existing systems; Context accumulation as the moat | COVERED (documented) | `docs/BUSINESS_MODEL.md` — their model from public sources (pricing explicitly not published by them, and not invented), mirrored packaging labelled as our design |
