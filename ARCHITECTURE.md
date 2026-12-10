# Architecture — OpsGraph

## Shape
```
email / ERP / TMS / WMS (simulated systems of record, data/seed.json)
        ^ write-back (audited)        | reads
        |                             v
  validation layer  <---  5 perceptive agents  --->  human queue
        ^                     |        (exceptions + approvals)
        |                     v
  Context Layer (versioned rules, definitions, knowledge)
                              |
                     LLM calls via llm-gateway
                     (GatewayLLM; MockLLM offline)
```

## Principles, and where each came from
1. **Agents on top of existing systems, never instead of them.**
   Pedestal's stated premise (product pages): customers keep their ERP/
   TMS/WMS; agents read and write through them. Modelled here as
   `Systems` with audited write-backs only.
2. **Context Layer / value framework.** Pedestal's blog series argues
   the last 15–25 accuracy points are tribal knowledge that must be
   externalised into versioned definitions and rules. Implemented as
   immutable, versioned `ContextVersion`s; every decision records the
   version used. The v1→v2 delay-threshold change in
   `context_layer.py` is a worked example: v1 decisions remain
   reproducible under v1 rules.
3. **Perceptive, not taskative.** Pedestal's Part 1 distinction: agents
   that perceive the operation and act with judgement inside guardrails,
   vs agents that execute one task shape. Each OpsGraph agent watches a
   surface (inbox, deliveries, staffing, shipments, questions), decides,
   and escalates the unusual.
4. **Validation layer before any write.** Pedestal's Part 2 describes an
   execution/validation layer returning traceable outputs. Here,
   `validation.py` checks order proposals against the current rules
   before the ERP is touched.
5. **Deterministic outside the LLM.** Totals, tolerances, staffing math
   and rule checks are code (Huyen, Designing ML Systems: keep the model
   away from what must be exact; Kleppmann, DDIA: derived state must be
   reproducible). The LLM's job is drafting repetitive customer text —
   precisely the traffic llm-gateway's entity-guarded cache optimises.
6. **End-state evals.** τ-bench (ICLR 2025) grades agents on resulting
   database state, not wording; `evals/run_scenarios.py` does the same
   (7 scenarios, CI gate at 1.0).

## Honest limits (v1)
- Systems of record are in-memory simulations with one seed operation;
  real ERP/TMS/WMS connectors (SAP, NetSuite, project44, email/Gmail)
  are the scoped next step, behind the same `Systems` interface.
- PO parsing is a deterministic line parser, not document AI; PDF/EDI
  ingestion is a named next step (the Unsiloed lane).
- Customer replies in delivery coordination are fixtures, not live
  voice/SMS; the agent logic (confirm / attach notes / reschedule /
  escalate) is real, the channel is simulated.
- The gateway integration is exercised via GatewayLLM with a mock
  fallback; run llm-gateway on :8000 to see agent traffic in its
  /metrics.
