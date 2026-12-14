"""Scenario eval: grade the END STATE, not the wording (tau-bench style).

Each scenario sets up a fresh operation, runs agents, and asserts on the
resulting state of the ERP/TMS/WMS, the human queue, and the audit trail.
Exit 1 below the gate. Usage: python evals/run_scenarios.py [--gate 1.0]
"""
from __future__ import annotations
import argparse, sys
sys.path.insert(0, "src")
from opsgraph.agents import *
from opsgraph.channels import ChannelSet
from opsgraph.context_layer import customer_context, default_context
from opsgraph.corrections import draft_from_correction, publish_proposal
from opsgraph.human_queue import HumanQueue
from opsgraph.systems import Systems
from opsgraph.orchestrator import Orchestrator
from opsgraph.predictions import PredictionsAgent

def fresh():
    return Systems.from_seed(), default_context(), HumanQueue()

def sc_clean_orders_entered():
    s, ctx, q = fresh(); OrderProcessingAgent(s, ctx, q).run()
    return set(s.orders) == {"PO-9001", "PO-9002", "PO-9005"} and s.orders["PO-9001"]["total"] == 4880.00

def sc_bad_orders_never_entered():
    s, ctx, q = fresh(); OrderProcessingAgent(s, ctx, q).run()
    return "PO-9003" not in s.orders and "PO-9004" not in s.orders and len(q.pending()) >= 2

def sc_delivery_end_state():
    s, ctx, q = fresh(); DeliveryCoordinationAgent(s, ctx, q).run()
    return (s.deliveries["SHP-3002"]["status"] == "rescheduled"
            and s.deliveries["SHP-3001"]["status"] == "confirmed"
            and "4417" in s.deliveries["SHP-3001"]["access_notes"])

def sc_labor_requires_approval():
    s, ctx, q = fresh(); labor = LaborOptimizationAgent(s, ctx, q); labor.propose()
    if s.shifts[0]["staff"] != 6: return False
    item = [i for i in q.items if i.kind == "approval"][0]
    q.decide(item.id, approve=True); labor.apply_approved()
    return s.shifts[0]["staff"] == 7

def sc_analyst_finds_the_three_problems():
    s, ctx, q = fresh(); _, f = OpsAnalystAgent(s, ctx, q).run()
    kinds = {(x["kind"], x["entity"]) for x in f}
    return {("delay", "SHP-3004"), ("scan_gap", "SHP-3005"), ("stock", "SKU-5003")} <= kinds

def sc_qa_grounded_or_escalated():
    s, ctx, q = fresh(); qa = ShippingQAAgent(s, ctx, q)
    a = qa.answer("What does an FDA hold mean for our entry?")
    b = qa.answer("How do we handle a radioactive cargo claim?")
    return a["source"] == "KB-3" and b["escalated"] is True

def sc_audit_trail_complete():
    s, ctx, q = fresh()
    OrderProcessingAgent(s, ctx, q).run(); DeliveryCoordinationAgent(s, ctx, q).run()
    # 3 order entries + 4 delivery updates + 1 route-plan update (C2) = 8 audited writes
    return len(s.writes) == 8 and all(w.by_agent for w in s.writes)

def sc_maintenance_end_state():
    s, ctx, q = fresh(); ch = ChannelSet()
    PredictiveMaintenanceAgent(s, ctx, q, channels=ch).run()
    sev = {w["asset"]: w["detail"]["severity"] for w in s.work_orders}
    return sev.get("RF-101") == "critical" and sev.get("RF-102") == "high" and len(s.work_orders) == 2

def sc_customs_end_state():
    s, ctx, q = fresh(); CustomsComplianceAgent(s, ctx, q).run()
    kinds = {f["kind"] for m in s.compliance_flags for f in m["flags"]}
    return kinds == {"section_301", "hts_misclassification_risk", "fda_hold_check"}

def sc_documents_end_state():
    s, ctx, q = fresh(); DocumentIntelligenceAgent(s, ctx, q).run()
    return s.orders.get("PO-9010", {}).get("total") == 1240.00 and "PO-9011" in s.orders \
        and any(i.payload.get("doc") == "DOC-3" for i in q.items)

def sc_dry_run_changes_nothing():
    s, ctx, q = fresh(); OrderProcessingAgent(s, ctx, q).run(dry_run=True)
    return len(s.orders) == 0 and len(s.writes) == 0

def sc_delivery_channels_and_route():
    s, ctx, q = fresh(); ch = ChannelSet()
    DeliveryCoordinationAgent(s, ctx, q, channels=ch).run()
    return len(ch.outbox.by_channel("sms")) == 4 and s.deliveries["SHP-3002"]["route"][-1] == "FoodMart Denver"

def sc_customer_tolerance_changes_outcome():
    s = Systems.from_seed(); q = HumanQueue()
    DocumentIntelligenceAgent(s, customer_context("Northwind Retail", 15.0), q).run()
    return "PO-9012" in s.orders

def sc_correction_becomes_context_only_on_publish():
    ctx = default_context()
    draft_from_correction(ctx, new_version="v3", changelog="c", rule_changes={"price_tolerance_pct": 5.0})
    if ctx.current.version != "v2": return False
    publish_proposal(ctx, "v3")
    return ctx.current.rules.price_tolerance_pct == 5.0 and ctx.get("v2").rules.price_tolerance_pct == 2.0

def sc_full_operation_end_state():
    s, ctx, q = fresh()
    report = Orchestrator(s, ctx, q).run_operation()
    o = report.outcomes
    return (o["orders_entered"] == 5 and o["work_orders_raised"] == 2
            and o["customs_flags"] == 3 and o["audited_writes"] == len(s.writes)
            and s.deliveries["SHP-3002"]["status"] == "rescheduled")

def sc_predictions_promotion_gate():
    s, ctx, q = fresh(); agent = PredictionsAgent(s, ctx, q)
    agent.run()
    # backtest passed, but the incumbent still serves and nothing is saved
    if agent.store.champion != "incumbent:planned-days" or s.models: return False
    if agent.predict_eta("DEN-DAL", 2.0) != 2.0: return False
    item = [i for i in q.items if i.agent == "predictions" and i.kind == "approval"][0]
    q.decide(item.id, approve=True); agent.apply_approved()
    return (agent.store.champion == "challenger:lane_mean_delay"
            and "challenger:lane_mean_delay" in s.models
            and agent.predict_eta("DEN-DAL", 2.0) > 3.0
            and any(w.system == "PREDICTIONS" for w in s.writes))

SCENARIOS = [
    ("predictions: backtest gate + human-approved promotion only", sc_predictions_promotion_gate),
    ("full operation: orchestrated end state across all systems", sc_full_operation_end_state),
    ("clean orders entered with correct totals", sc_clean_orders_entered),
    ("bad orders never entered, escalated instead", sc_bad_orders_never_entered),
    ("delivery end state: rescheduled + confirmed with notes", sc_delivery_end_state),
    ("labor plan writes only after approval", sc_labor_requires_approval),
    ("analyst finds delay, scan gap, stock-out", sc_analyst_finds_the_three_problems),
    ("Q&A grounded in knowledge or escalated", sc_qa_grounded_or_escalated),
    ("audit trail covers every write", sc_audit_trail_complete),
    ("maintenance: work orders at right severities", sc_maintenance_end_state),
    ("customs: all three flag kinds written", sc_customs_end_state),
    ("documents: valid POs entered, schema failure escalated", sc_documents_end_state),
    ("dry run changes nothing", sc_dry_run_changes_nothing),
    ("delivery: channels used, route plan updated", sc_delivery_channels_and_route),
    ("multi-tenancy: customer tolerance changes outcome", sc_customer_tolerance_changes_outcome),
    ("correction becomes context only on publish", sc_correction_becomes_context_only_on_publish),
]

def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--gate", type=float, default=1.0)
    args = ap.parse_args()
    passed = 0
    for name, fn in SCENARIOS:
        try:
            ok = bool(fn())
        except Exception as e:
            ok = False; print(f"ERROR {name}: {e}")
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    rate = passed / len(SCENARIOS)
    print(f"\nscenario pass rate: {passed}/{len(SCENARIOS)} = {rate:.2f} (gate {args.gate})")
    return 0 if rate >= args.gate else 1

if __name__ == "__main__":
    raise SystemExit(main())
