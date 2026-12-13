# Roadmap / task list — OpsGraph (supply-chain-ops-agents)

The single consolidated list. Coverage accounting lives in
docs/PEDESTAL_COVERAGE_PLAN.md; this file only tracks state.
Updated 2026-12-13.
Build standard: docs/IDEOLOGY.md (the five rules every session here follows).

## Done

- [x] **9 agents** — Order Processing, Document Intelligence, Delivery
  Coordination, Labor Optimization, Predictive Maintenance, Customs
  Compliance, Ops Analyst, Shipping Q&A, Continuous Improvement — on
  simulated ERP/TMS/WMS/email, all writes validated and audited.
- [x] **Platform** — versioned Context Layer with Logistics Graph, human
  queue as system of record, sandbox dry-runs, prompt budgets,
  correction-to-Context loop, multi-tenancy with per-customer rosters,
  MCP server (5 tools), invalidation bridge to llm-gateway.
- [x] **Orchestrator** — all workflow agents as one dependency-ordered
  operation; outcomes counted from audited writes.
- [x] **Business-model mirror** — BM1–BM4 in the coverage plan;
  docs/BUSINESS_MODEL.md (Pedestal's model from public sources only;
  go-live pricing $25K–$50K added 2026-12-13 when they published it).
- [x] **Coverage: 16 of 17 functional rows COVERED** with tests +
  end-state scenarios (29 tests, 15/15 scenarios, CI green).

## Next (queued)

- [ ] **W8 / A5 — Predictions agent** (added 2026-12-13 from Pedestal's
  new Predictions product page): ETA model over shipment history;
  **backtest gate** — a challenger must beat the incumbent rule on
  held-out months before it can be saved; **champion/challenger with
  human-approved promotion** through the existing queue — the
  correction-to-Context pattern applied to models. Acceptance follows
  the coverage plan's rule: demo behaviour + unit tests + at least one
  end-state scenario + coverage row flipped to COVERED with evidence.

## Later / conditional

- [ ] **Customer Portal mirror** — Pedestal names a white-labelled
  portal product (third-party catalogue, not yet verified on their own
  pages). Re-check their site first; build only if verified.
- [ ] **Real channel transports** (carrier voice/SMS) and real ERP
  connectors — explicitly out of scope today; the interfaces are built
  so they slot in without agent changes.
- [ ] **Gateway components 4–5** (streaming; auth + quotas + RBAC) —
  tracked in the llm-gateway roadmap; OpsGraph consumes them via the
  joint demo when they land.

## Waiting on Ishaan

- [ ] **Pedestal outreach** — draft lives in the llm-gateway repo
  (docs/OUTREACH_DRAFT.md). NOT sent; show-before-send rule.
