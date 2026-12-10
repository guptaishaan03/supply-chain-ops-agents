"""Demo: run all five agents over the seed operation and print the trace.
Usage: python demo.py"""
import sys
sys.path.insert(0, "src")
from opsgraph.agents import *
from opsgraph.context_layer import default_context
from opsgraph.human_queue import HumanQueue
from opsgraph.systems import Systems

def main():
    systems = Systems.from_seed()
    ctx = default_context()
    queue = HumanQueue()
    print(f"Context Layer version in force: {ctx.current.version}\n")

    run = OrderProcessingAgent(systems, ctx, queue).run()
    print("ORDER PROCESSING"); [print("  +", a) for a in run.actions]
    [print("  ! escalated:", e) for e in run.escalations]

    run = DeliveryCoordinationAgent(systems, ctx, queue).run()
    print("\nDELIVERY COORDINATION"); [print("  +", a) for a in run.actions]

    labor = LaborOptimizationAgent(systems, ctx, queue)
    run = labor.propose()
    print("\nLABOR OPTIMISATION"); [print("  +", a) for a in run.actions]
    for item in queue.pending():
        if item.kind == "approval":
            queue.decide(item.id, approve=True, by="demo-manager")
    applied = labor.apply_approved()
    print(f"  manager approved, applied to WMS: {applied}")

    run, findings = OpsAnalystAgent(systems, ctx, queue).run()
    print("\nOPS ANALYST"); [print("  +", a) for a in run.actions]

    qa = ShippingQAAgent(systems, ctx, queue)
    print("\nSHIPPING Q&A")
    print("  ", qa.answer("What is our Section 301 exposure on this entry?"))
    print("  ", qa.answer("How do we handle a radioactive cargo claim?"))

    print(f"\nHuman queue: {len(queue.items)} items, {len(queue.pending())} still pending")
    for i in queue.items:
        print(f"  [{i.status}] {i.id} {i.kind} — {i.title}: {i.reason[:80]}")
    print(f"\nWrite-back audit trail: {len(systems.writes)} writes")
    for w in systems.writes:
        print(f"  {w.system}.{w.action} {w.key} by {w.by_agent} under context {w.context_version}")

if __name__ == "__main__":
    main()
