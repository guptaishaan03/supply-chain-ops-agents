"""Demo: run the full OpsGraph operation and print the trace.
Usage: python demo.py"""
import sys, tempfile
sys.path.insert(0, "src")
from opsgraph.agents import *
from opsgraph.channels import ChannelSet
from opsgraph.context_layer import customer_context, default_context
from opsgraph.corrections import draft_from_correction, publish_proposal
from opsgraph.human_queue import HumanQueue
from opsgraph.improvement import (ContinuousImprovementAgent, RunHistory, RunMetrics)
from opsgraph.invalidation import InvalidationBridge
from opsgraph.systems import Systems

def head(t): print(f"\n=== {t} ===")

def main():
    systems = Systems.from_seed()
    ctx = default_context()
    queue = HumanQueue()
    channels = ChannelSet()
    print(f"Context Layer version in force: {ctx.current.version}")

    head("DRY RUN (B3 sandbox — real systems untouched)")
    run = OrderProcessingAgent(systems, ctx, queue).run(dry_run=True)
    [print("  +", a) for a in run.actions]
    print(f"  real orders after dry run: {len(systems.orders)} (must be 0)")

    head("ORDER PROCESSING")
    run = OrderProcessingAgent(systems, ctx, queue).run()
    [print("  +", a) for a in run.actions]
    [print("  ! escalated:", e) for e in run.escalations]

    head("DOCUMENT INTELLIGENCE (A3)")
    run = DocumentIntelligenceAgent(systems, ctx, queue).run()
    [print("  +", a) for a in run.actions]
    [print("  ! escalated:", e) for e in run.escalations]

    head("DELIVERY COORDINATION (channels C1, route plan C2)")
    run = DeliveryCoordinationAgent(systems, ctx, queue, channels=channels).run()
    [print("  +", a) for a in run.actions]
    print(f"  outbox: {len(channels.outbox.messages)} messages "
          f"(sms {len(channels.outbox.by_channel('sms'))}, voice {len(channels.outbox.by_channel('voice'))})")

    head("LABOR OPTIMISATION (Slack approval C1)")
    labor = LaborOptimizationAgent(systems, ctx, queue, channels=channels)
    run = labor.propose()
    [print("  +", a) for a in run.actions]
    for item in queue.pending():
        if item.kind == "approval":
            queue.decide(item.id, approve=True, by="demo-manager")
    print(f"  manager approved, applied to WMS: {labor.apply_approved()}")

    head("PREDICTIVE MAINTENANCE (A1)")
    run, findings = PredictiveMaintenanceAgent(systems, ctx, queue, channels=channels).run()
    [print("  +", a) for a in run.actions]

    head("CUSTOMS COMPLIANCE (A4)")
    run, flags = CustomsComplianceAgent(systems, ctx, queue).run()
    [print("  +", a) for a in run.actions]

    head("OPS ANALYST v2 (A2 — findings carry root causes)")
    run, findings = OpsAnalystAgent(systems, ctx, queue).run()
    for f in findings:
        print(f"  + {f['severity'].upper()} {f['kind']} {f['entity']}: {f['detail']}")
        print(f"      cause: {f['cause']}")

    head("SHIPPING Q&A")
    qa = ShippingQAAgent(systems, ctx, queue)
    print("  ", qa.answer("What is our Section 301 exposure on this entry?"))
    print("  ", qa.answer("How do we handle a radioactive cargo claim?"))

    head("MULTI-TENANCY (C5 — same PO, two customers, two outcomes)")
    nw_systems = Systems.from_seed()
    nw_ctx = customer_context("Northwind Retail", 15.0)
    nw_queue = HumanQueue()
    nw_docs = DocumentIntelligenceAgent(nw_systems, nw_ctx, nw_queue).run()
    [print("  +", a) for a in nw_docs.actions if "PO-9012" in a]
    print("  (Under the default 2% tolerance PO-9012 escalated; under Northwind's own 15% contract tolerance it enters.)")

    head("CORRECTION-TO-CONTEXT (C4)")
    draft_from_correction(ctx, new_version="v3",
                          changelog="Manager correction: expedite threshold definition clarified after PO-9003 review.",
                          definition_changes={"expedite": "A delayed shipment whose customer is re-contacted within 2 hours of the delay being detected."})
    publish_proposal(ctx, "v3")
    print(f"  proposal published as {ctx.current.version}; v2 remains immutable for old decisions")

    head("INVALIDATION BRIDGE (B4)")
    bridge = InvalidationBridge()
    status = bridge.on_context_published(ctx.events[-1], scope={"all": True})
    print(f"  context v3 publish -> gateway cache invalidation: {status} (pending is kept, never lost, if the gateway is offline)")

    head("CONTINUOUS IMPROVEMENT (C3)")
    hist = RunHistory(path=f"{tempfile.mkdtemp()}/runs.json")
    for i, rate in enumerate([(8, 1), (8, 1), (8, 6)]):
        hist.record(RunMetrics(f"run-{i}", "order-processing", actions=rate[0], escalations=rate[1]))
    findings = ContinuousImprovementAgent(hist, queue).review()
    [print(f"  + {f.kind}: {f.detail}") for f in findings]

    print(f"\nHuman queue: {len(queue.items)} items, {len(queue.pending())} still pending")
    print(f"Write-back audit trail: {len(systems.writes)} writes")
    for w in systems.writes:
        print(f"  {w.system}.{w.action} {w.key} by {w.by_agent} under context {w.context_version}")

if __name__ == "__main__":
    main()
