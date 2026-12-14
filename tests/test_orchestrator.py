import sys
sys.path.insert(0, "src")
from opsgraph.context_layer import customer_context, default_context
from opsgraph.human_queue import HumanQueue
from opsgraph.orchestrator import Orchestrator
from opsgraph.systems import Systems

def test_full_operation_runs_all_agents_with_outcomes():
    systems, queue = Systems.from_seed(), HumanQueue()
    report = Orchestrator(systems, default_context(), queue).run_operation()
    assert report.roster == Orchestrator.ORDER
    assert len(report.agent_runs) == 9
    o = report.outcomes
    assert o["predictions_promotions_queued"] == 1  # queued for a human, never auto-promoted
    assert o["orders_entered"] == 5            # 3 email POs + 2 document POs
    assert o["work_orders_raised"] == 2        # RF-101 + RF-102
    assert o["customs_flags"] == 3             # MFT-1..3 flagged
    assert o["qa_answered"] == 1 and o["qa_escalated"] == 1
    assert o["audited_writes"] == len(systems.writes) > 0
    assert o["human_escalations"] == len(queue.items)

def test_roster_selects_a_customer_subset():
    systems, queue = Systems.from_seed(), HumanQueue()
    ctx = customer_context("Northwind Retail", 15.0)
    report = Orchestrator(systems, ctx, queue).run_operation(roster=["documents", "orders"])
    assert report.roster == ["documents", "orders"]
    # Northwind's 15% tolerance admits PO-9012, which the default rejects
    assert report.outcomes["orders_entered"] == 7

def test_dependency_order_documents_before_orders():
    systems, queue = Systems.from_seed(), HumanQueue()
    report = Orchestrator(systems, default_context(), queue).run_operation()
    names = [r["agent"] for r in report.agent_runs]
    assert names.index("document-intelligence") < names.index("order-processing")
    assert names.index("order-processing") < names.index("ops-analyst")
