"""Tests for the Pedestal coverage build (Phases A, B, C). One test per
coverage item, asserting end state — see docs/PEDESTAL_COVERAGE_PLAN.md."""
import sys, tempfile
sys.path.insert(0, "src")
from opsgraph.agents import *
from opsgraph.channels import ChannelSet
from opsgraph.context_layer import customer_context, default_context
from opsgraph.corrections import draft_from_correction, publish_proposal
from opsgraph.documents import parse_document, parse_edi_850, validate_schema
from opsgraph.human_queue import HumanQueue
from opsgraph.improvement import ContinuousImprovementAgent, RunHistory, RunMetrics
from opsgraph.invalidation import InvalidationBridge
from opsgraph.logistics_graph import carrier_for
from opsgraph.mcp_server import OpsGraphMCP
from opsgraph.prompt_budget import PromptBudget, Section
from opsgraph.systems import Systems

def fresh():
    return Systems.from_seed(), default_context(), HumanQueue()

# A1 — predictive maintenance
def test_maintenance_critical_and_high_with_work_orders():
    s, ctx, q = fresh()
    ch = ChannelSet()
    _, findings = PredictiveMaintenanceAgent(s, ctx, q, channels=ch).run()
    by_asset = {f["asset"]: f for f in findings}
    assert by_asset["RF-101"]["severity"] == "critical"
    assert by_asset["RF-102"]["severity"] == "high"
    assert len(s.work_orders) == 2
    assert any(m.kind == "call" and m.to == "ship-captain" for m in ch.outbox.messages)
    assert "FL-201" not in by_asset  # healthy asset, no finding

# A2 — analyst root causes + document defects
def test_analyst_findings_carry_causes_and_doc_defects():
    s, ctx, q = fresh()
    _, findings = OpsAnalystAgent(s, ctx, q).run()
    assert all(f.get("cause") for f in findings)
    assert any(f["kind"] == "document_defect" and f["entity"] == "DOC-3" for f in findings)

# A3 — document intelligence
def test_edi_parser():
    f = parse_edi_850("ST*850*0001~BEG*00*SA*PO-9011~PO1*1*10*EA*61.50**SK*SKU-5002~CTT*1~")
    assert f["po_number"] == "PO-9011" and f["lines"][0]["sku"] == "SKU-5002"

def test_documents_entered_and_schema_failure_escalated():
    s, ctx, q = fresh()
    DocumentIntelligenceAgent(s, ctx, q).run()
    assert s.orders["PO-9010"]["total"] == 1240.00
    assert s.orders["PO-9011"]["total"] == 615.00
    assert any(i.payload.get("doc") == "DOC-3" for i in q.items)

# A4 — customs compliance
def test_customs_flags_all_three_kinds():
    s, ctx, q = fresh()
    _, flags = CustomsComplianceAgent(s, ctx, q).run()
    kinds = {f["kind"] for m in flags for f in m["flags"]}
    assert kinds == {"section_301", "hts_misclassification_risk", "fda_hold_check"}
    assert len(s.compliance_flags) == 3

# B1 — logistics graph
def test_graph_resolves_carrier():
    ctx = default_context()
    assert carrier_for(ctx.current, "RetailCo DC") == "LoneStar Freight"
    assert carrier_for(ctx.current, "FoodMart Denver") == "Rocky Mountain Logistics"

# B2 — prompt budget trims lowest priority first and logs
def test_prompt_budget_trims_and_logs():
    b = PromptBudget(max_tokens=50)
    text, rec = b.assemble([
        Section("core", "x" * 120, priority=3),
        Section("dump", "y" * 400, priority=0)])
    assert rec["kept"] == ["core"] and rec["dropped"] == ["dump"]
    assert b.history[-1]["tokens"] <= 50

# B3 — dry run leaves real systems and queue untouched
def test_dry_run_is_a_sandbox():
    s, ctx, q = fresh()
    run = OrderProcessingAgent(s, ctx, q).run(dry_run=True)
    assert len(s.orders) == 0 and len(s.writes) == 0 and len(q.items) == 0
    assert any("would-be writes: 3" in a for a in run.actions)

# B4 — invalidation bridge keeps events when gateway is offline
def test_invalidation_bridge_never_loses_events():
    bridge = InvalidationBridge(gateway_url="http://127.0.0.1:9")
    status = bridge.on_context_published({"version": "v3", "changelog": "test"}, scope={"all": True})
    assert status == "pending" and len(bridge.pending) == 1

# C1 + C2 — channels used, route plan moves on reschedule
def test_delivery_channels_and_route_plan():
    s, ctx, q = fresh()
    ch = ChannelSet()
    DeliveryCoordinationAgent(s, ctx, q, channels=ch).run()
    assert len(ch.outbox.by_channel("sms")) == 4
    assert len(ch.outbox.by_channel("voice")) == 1  # delayed SHP-3004 only
    assert s.deliveries["SHP-3002"]["route"][-1] == "FoodMart Denver"  # moved to end of run

def test_labor_approval_surfaces_in_slack():
    s, ctx, q = fresh()
    ch = ChannelSet()
    LaborOptimizationAgent(s, ctx, q, channels=ch).propose()
    approvals = [m for m in ch.outbox.by_channel("slack") if m.kind == "approval_request"]
    assert len(approvals) == 1 and approvals[0].meta["queue_item_id"]

# C3 — continuous improvement detects drift, persists across instances
def test_improvement_drift_detection_and_persistence():
    path = f"{tempfile.mkdtemp()}/runs.json"
    h = RunHistory(path)
    for i, esc in enumerate([1, 1, 6]):
        h.record(RunMetrics(f"r{i}", "order-processing", actions=8, escalations=esc))
    q = HumanQueue()
    findings = ContinuousImprovementAgent(h, q).review()
    assert any(f.kind == "exception_rate_drift" for f in findings)
    h2 = RunHistory(path)  # reloaded from disk
    assert len(h2.runs) == 3

# C4 — correction drafts a proposal; publishing makes it current; old version immutable
def test_correction_to_context_loop():
    ctx = default_context()
    draft_from_correction(ctx, new_version="v3", changelog="correction",
                          rule_changes={"price_tolerance_pct": 5.0})
    assert ctx.current.version == "v2"  # draft does not govern yet
    publish_proposal(ctx, "v3")
    assert ctx.current.rules.price_tolerance_pct == 5.0
    assert ctx.get("v2").rules.price_tolerance_pct == 2.0

# C5 — multi-tenancy: the same PO passes under the customer's own tolerance
def test_customer_scoped_context_changes_outcome():
    s = Systems.from_seed()
    nw_ctx = customer_context("Northwind Retail", 15.0)
    q = HumanQueue()
    DocumentIntelligenceAgent(s, nw_ctx, q).run()
    assert "PO-9012" in s.orders  # 12.5% under list passes at 15% tolerance

# C6 — MCP server: tools/list and tools/call over the protocol handler
def test_mcp_tools():
    mcp = OpsGraphMCP()
    listing = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    names = {t["name"] for t in listing["result"]["tools"]}
    assert {"run_order_processing", "get_inventory", "ask_shipping_qa"} <= names
    resp = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                       "params": {"name": "run_order_processing", "arguments": {}}})
    import json
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert any("PO-9001" in a for a in payload["actions"])
