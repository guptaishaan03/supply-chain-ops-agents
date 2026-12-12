"""Demo: the full operation as one multi-agent run (the platform
shape), plus a second customer running a smaller roster — the
off-the-shelf-agents business model, executable.
Usage: python demo_operation.py"""
import sys
sys.path.insert(0, "src")
from opsgraph.context_layer import customer_context, default_context
from opsgraph.human_queue import HumanQueue
from opsgraph.orchestrator import Orchestrator
from opsgraph.systems import Systems

def main():
    print("=== FULL OPERATION — default customer, full roster ===")
    systems, ctx, queue = Systems.from_seed(), default_context(), HumanQueue()
    report = Orchestrator(systems, ctx, queue).run_operation()
    print(report.summary())

    print("\n=== SECOND CUSTOMER — Northwind Retail, documents+orders roster ===")
    nw_systems = Systems.from_seed()
    nw_ctx = customer_context("Northwind Retail", 15.0)
    nw_queue = HumanQueue()
    nw = Orchestrator(nw_systems, nw_ctx, nw_queue).run_operation(roster=["documents", "orders"])
    print(nw.summary())
    print("\n(same platform, same Context machinery — a different roster and")
    print(" a 15% price tolerance instead of 2%: the per-customer product)")

if __name__ == "__main__":
    main()
