"""Scenario eval: grade the END STATE, not the wording (tau-bench style).

Each scenario sets up a fresh operation, runs agents, and asserts on the
resulting state of the ERP/TMS/WMS, the human queue, and the audit trail.
Exit 1 below the gate. Usage: python evals/run_scenarios.py [--gate 1.0]
"""
from __future__ import annotations
import argparse, sys
sys.path.insert(0, "src")
from opsgraph.agents import *
from opsgraph.context_layer import default_context
from opsgraph.human_queue import HumanQueue
from opsgraph.systems import Systems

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
    return len(s.writes) == 7 and all(w.by_agent for w in s.writes)

SCENARIOS = [
    ("clean orders entered with correct totals", sc_clean_orders_entered),
    ("bad orders never entered, escalated instead", sc_bad_orders_never_entered),
    ("delivery end state: rescheduled + confirmed with notes", sc_delivery_end_state),
    ("labor plan writes only after approval", sc_labor_requires_approval),
    ("analyst finds delay, scan gap, stock-out", sc_analyst_finds_the_three_problems),
    ("Q&A grounded in knowledge or escalated", sc_qa_grounded_or_escalated),
    ("audit trail covers every write", sc_audit_trail_complete),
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
