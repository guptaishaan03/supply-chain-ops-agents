import sys
sys.path.insert(0, "src")
from opsgraph.agents import *
from opsgraph.context_layer import ContextLayer, ContextVersion, RuleSet, default_context
from opsgraph.human_queue import HumanQueue
from opsgraph.systems import Systems

def fresh():
    return Systems.from_seed(), default_context(), HumanQueue()

def test_clean_pos_entered_with_correct_totals():
    s, ctx, q = fresh()
    OrderProcessingAgent(s, ctx, q).run()
    assert s.orders["PO-9001"]["total"] == 4880.00
    assert s.orders["PO-9002"]["total"] == 3350.00
    assert s.orders["PO-9005"]["total"] == 1845.00

def test_price_mismatch_is_escalated_not_entered():
    s, ctx, q = fresh()
    OrderProcessingAgent(s, ctx, q).run()
    assert "PO-9003" not in s.orders
    assert any("price" in i.reason for i in q.items if i.payload.get("po_id") == "PO-9003")

def test_out_of_stock_is_escalated_not_entered():
    s, ctx, q = fresh()
    OrderProcessingAgent(s, ctx, q).run()
    assert "PO-9004" not in s.orders
    assert any("stock" in i.reason for i in q.items if i.payload.get("po_id") == "PO-9004")

def test_stock_is_allocated_on_entry():
    s, ctx, q = fresh()
    before = s.inventory["SKU-5001"]
    OrderProcessingAgent(s, ctx, q).run()
    assert s.inventory["SKU-5001"] == before - 100  # only PO-9001 entered for this SKU

def test_delivery_reschedule_and_access_notes():
    s, ctx, q = fresh()
    DeliveryCoordinationAgent(s, ctx, q).run()
    assert s.deliveries["SHP-3002"]["status"] == "rescheduled"
    assert s.deliveries["SHP-3002"]["window"] == "13:00-15:00"
    assert "gate code 4417" in s.deliveries["SHP-3001"]["access_notes"]

def test_labor_plan_not_written_before_approval():
    s, ctx, q = fresh()
    labor = LaborOptimizationAgent(s, ctx, q)
    labor.propose()
    assert s.shifts[0]["staff"] == 6  # unchanged while pending
    item = [i for i in q.items if i.kind == "approval"][0]
    q.decide(item.id, approve=True)
    labor.apply_approved()
    assert s.shifts[0]["staff"] == 7

def test_labor_plan_rejection_leaves_wms_unchanged():
    s, ctx, q = fresh()
    labor = LaborOptimizationAgent(s, ctx, q)
    labor.propose()
    item = [i for i in q.items if i.kind == "approval"][0]
    q.decide(item.id, approve=False)
    assert labor.apply_approved() == []
    assert s.shifts[0]["staff"] == 6

def test_analyst_flags_delay_scan_gap_and_stock():
    s, ctx, q = fresh()
    _, findings = OpsAnalystAgent(s, ctx, q).run()
    kinds = {(f["kind"], f["entity"]) for f in findings}
    assert ("delay", "SHP-3004") in kinds
    assert ("scan_gap", "SHP-3005") in kinds
    assert ("stock", "SKU-5003") in kinds

def test_context_versions_are_immutable_and_audited():
    layer = default_context()
    assert layer.current.version == "v2"
    assert layer.get("v1").rules.delay_escalation_hours == 12.0
    try:
        layer.publish(ContextVersion(version="v2", rules=layer.current.rules))
        assert False, "republishing v2 must fail"
    except ValueError:
        pass

def test_qa_answers_from_knowledge_and_escalates_unknown():
    s, ctx, q = fresh()
    qa = ShippingQAAgent(s, ctx, q)
    a = qa.answer("What is our Section 301 exposure?")
    assert a["source"] == "KB-1" and a["escalated"] is False
    b = qa.answer("How do we handle a radioactive cargo claim?")
    assert b["escalated"] is True and b["answer"] is None

def test_every_write_is_in_the_audit_trail():
    s, ctx, q = fresh()
    OrderProcessingAgent(s, ctx, q).run()
    assert len(s.writes) == 3
    assert all(w.context_version == "v2" for w in s.writes)
