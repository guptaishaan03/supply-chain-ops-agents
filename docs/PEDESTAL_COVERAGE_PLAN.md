# Pedestal coverage plan — leave no part behind
Status: PLAN (2026-12-10). Source of "Pedestal parts": their public
product pages + engineering blog, as profiled in llm-gateway
`docs/research/company-profiles/pedestal-ai.md`. Every part they
publicly describe is listed below with OpsGraph's status today —
COVERED / PARTIAL / MISSING — and the build that closes it. Nothing is
marked covered on a weaker reading than theirs.

## Coverage matrix

### Agents / workflows
| # | Pedestal part | Status | Gap → build |
|---|---|---|---|
| W1 | Order processing: PO from **email, PDF and EDI**, line checks vs price + stock, ERP entry, unusual → human | PARTIAL | Email text only today. → **A3 Document Intelligence**: PDF-text + EDI-850-style ingestion, per-customer schemas |
| W2 | Document Intelligence: thousands of docs/day validated against **per-customer schemas**, write-back to ERP | MISSING | → A3 (schema registry per customer, validation report per doc) |
| W3 | Customer/delivery coordination by **voice + SMS**: confirm window, collect access notes, reschedule, **update route plan / driver app**; outcome metric = missed deliveries down | PARTIAL | Logic exists; channels are fixtures, no route plan, no outcome metric. → **C1 Channel adapters** (voice/SMS/Slack as simulated channels with real logic) + **C2 Route plan** updates + missed-delivery metric in C5 |
| W4 | Labor optimization: workload vs staff, recommend moves, **manager approval in Slack**, write approved plan to WMS | PARTIAL | Approval is our queue, not Slack-shaped. → C1 Slack adapter routes the same approval through a Slack-like channel; queue remains the system of record |
| W5 | **Predictive maintenance**: sensor readings + maintenance records across a fleet, predict failures, rank risk, escalate by severity (work order / Slack / phone call when cargo at risk) | MISSING | → **A1 Predictive Maintenance Agent**: fleet + sensor + maintenance-history stores, risk scoring from rules in the Context Layer, severity-tiered escalation |
| W6 | Operations analyst: always-on watch for defects/anomalies, **finds the cause**, flags before it spreads | PARTIAL | Detects delay/scan-gap/stock; no root-cause step, no defect class on orders/documents. → **A2 Analyst v2**: root-cause attachment (which rule/data explains the finding) + order/document defect checks |
| W7 | Customs/shipping expertise: flag **Section 301 exposure, HTS misclassification risk, FDA holds on a shipment manifest** | PARTIAL | Q&A entries only; no manifest checking. → **A4 Customs Compliance Agent**: takes a manifest, checks each line against knowledge/rules, flags exposure with reasons |

### Platform
| # | Pedestal part | Status | Gap → build |
|---|---|---|---|
| P1 | Context Layer / **Logistics Graph**: versioned definitions, rules, expert knowledge **and the relationships between entities** (customer, site, carrier, route, product) | PARTIAL | Rules/definitions/knowledge versioned; no entity graph. → **B1 Logistics Graph**: typed entity relationships in the Context Layer, agents resolve terms *and* traverse relationships (e.g. which carrier serves this customer's site) |
| P2 | Deterministic resolution + computation outside the LLM; **compact, signal-dense prompts (their 8K–12K "Goldilocks" zone)** | PARTIAL | Deterministic computation done; no prompt budget enforcement. → **B2 Prompt Budget Manager**: assembles agent context under a token budget, logs prompt size per call, refuses silent bloat |
| P3 | Execution/validation layer: generated actions **executed in a sandbox, automated evaluations, traceable outputs** | PARTIAL | Validation covers order entry only; no sandbox dry-run. → **B3 Validation everywhere + dry-run mode**: every agent action validated; a dry-run executes against a copy of the systems and reports the would-be writes before any real write |
| P4 | Human-in-the-loop on the unusual | COVERED | Queue with reasons, approvals gate write-backs, decisions audited |
| P5 | **Semantic cache invalidation on business-rule change** (their stated critique of provider caching) | MISSING | → **B4 Invalidation bridge**: publishing a new Context version emits an invalidation event; llm-gateway gains `POST /v1/cache/invalidate` (by entity type / intent / version tag) — this is also the gateway's missing item 3, so B4 is specced in both repos |
| P6 | **Continuous evaluation / improvement of the production system** ("Beyond Alerts"): telemetry + code + intent connected, findings persisted across runs, drift watched between incidents | MISSING | → **C3 Continuous Improvement Agent**: after each run, compares agent telemetry (exception rate, latency, cost via gateway /metrics) against baselines, persists findings across runs, opens queue items for drift |
| P7 | Knowledge capture: tribal knowledge from senior staff becomes the Context Layer (their accuracy thesis) | PARTIAL | Knowledge is hand-authored seed data. → **C4 Correction-to-Context loop**: when a human overrides an agent in the queue, the override can be drafted into a proposed new Context version (human publishes; nothing auto-applies) |
| P8 | Multi-customer operation: per-customer schemas, rules, knowledge on one platform | MISSING | → **C5 Multi-tenancy**: customer-scoped Context versions + schemas + data partitions; demo runs two customers with different price tolerances and document schemas |
| P9 | Integrations: ERP/TMS/WMS/email as the substrate; **MCP** used in their engineering workflow | PARTIAL | Simulated systems behind one interface. → **C6 MCP server**: OpsGraph exposes its systems + agent actions as MCP tools, so any MCP client (and the gateway demos) can drive it; real-connector path documented behind the same interface |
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
