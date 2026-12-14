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
- [x] **Coverage: 17 of 17 functional rows COVERED** with tests +
  end-state scenarios (34 tests, 16/16 scenarios, CI green).

## Next (queued)

- (none in this repo — the gateway components 4–5 below are next in the pair)

- [x] **W8 / A5 — Predictions agent** (built 2026-12-14): ETA challenger
  (planned days + per-lane mean delay) over simulated shipment history
  (720 rows, seed 7); **backtest gate** on the held-out newest 3 months:
  MAE 0.3414d vs incumbent 0.8396d (59.34% better,
  results/predictions_backtest.json); a losing challenger is discarded;
  **champion/challenger promotion only through the human queue** —
  demo_predictions.py, 5 unit tests, 1 end-state scenario, in the
  orchestrator roster. Coverage row W8 flipped to COVERED.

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
