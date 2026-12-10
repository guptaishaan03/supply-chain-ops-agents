"""The five perceptive ops agents.

"Perceptive, not taskative" (the distinction Pedestal's blog series
draws): these agents do not just execute a fixed task — each one watches
its part of the operation, resolves business terms through the Context
Layer, runs its computations deterministically, proposes actions through
the validation layer, writes back to the systems of record, and routes
anything unusual to a human with a reason. Every run returns a trace:
what was seen, decided, written, and escalated, stamped with the context
version in force.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field

from .context_layer import ContextLayer
from .human_queue import HumanQueue
from .llm import MockLLM
from .systems import Systems
from .validation import validate_order_entry

@dataclass
class AgentRun:
    agent: str
    context_version: str
    actions: list[str] = field(default_factory=list)
    escalations: list[str] = field(default_factory=list)
    llm_calls: int = 0

_LINE = re.compile(r"(SKU-\d+)\s*x\s*(\d+)\s*@\s*([0-9.]+)", re.IGNORECASE)
_PO = re.compile(r"(PO-\d+)", re.IGNORECASE)

def parse_po_email(email: dict) -> tuple[str, list[dict]]:
    m = _PO.search(email["subject"] + " " + email["body"])
    po_id = m.group(1).upper() if m else email["id"]
    lines = [{"sku": sku.upper(), "qty": int(qty), "price": float(price)}
             for sku, qty, price in _LINE.findall(email["body"])]
    return po_id, lines

class OrderProcessingAgent:
    """Reads PO emails, checks every line against price and stock,
    enters clean orders in the ERP, routes the rest to a human."""
    name = "order-processing"

    def __init__(self, systems: Systems, ctx: ContextLayer, queue: HumanQueue, llm=None):
        self.systems, self.ctx, self.queue = systems, ctx, queue
        self.llm = llm or MockLLM()

    def run(self) -> AgentRun:
        run = AgentRun(self.name, self.ctx.current.version)
        rules = self.ctx.current.rules
        for email in self.systems.inbox:
            po_id, lines = parse_po_email(email)
            if not lines:
                self.queue.add("exception", self.name, f"{po_id}: no parseable lines",
                               f"Email {email['id']} from {email['from']} had no SKU lines the agent could parse.")
                run.escalations.append(po_id)
                continue
            verdict = validate_order_entry(lines, self.systems, rules, self.ctx.current.version)
            if verdict.ok:
                total = sum(l["qty"] * l["price"] for l in lines)
                self.systems.enter_order(po_id, lines, total, self.name, self.ctx.current.version)
                run.actions.append(f"{po_id}: entered, total ${total:.2f}, {len(lines)} lines")
            else:
                self.queue.add("exception", self.name, f"{po_id}: cannot enter",
                               "; ".join(verdict.reasons), {"po_id": po_id, "lines": lines})
                run.escalations.append(po_id)
        return run

class DeliveryCoordinationAgent:
    """Confirms tomorrow's delivery windows with customers, attaches
    access notes to the route plan, and reschedules rejections into the
    Context Layer's reschedule window."""
    name = "delivery-coordination"

    def __init__(self, systems: Systems, ctx: ContextLayer, queue: HumanQueue, llm=None):
        self.systems, self.ctx, self.queue = systems, ctx, queue
        self.llm = llm or MockLLM()

    def run(self) -> AgentRun:
        run = AgentRun(self.name, self.ctx.current.version)
        for d in self.systems.deliveries.values():
            if d["status"] not in ("scheduled", "delayed"):
                continue
            # the customer-facing confirmation message is drafted via the LLM
            self.llm.complete(f"Confirm delivery window {d['window']} for shipment {d['id']} with {d['customer']}")
            run.llm_calls += 1
            reply = d.get("customer_reply", "")
            if "cannot" in reply.lower() or "move" in reply.lower():
                new_window = self.ctx.current.rules.delivery_reschedule_window
                self.systems.update_delivery(d["id"], {"window": new_window, "status": "rescheduled"},
                                             self.name, self.ctx.current.version)
                run.actions.append(f"{d['id']}: customer rejected window, rescheduled to {new_window}")
            else:
                notes = reply.replace("Confirmed,", "").strip() if reply.lower().startswith("confirmed") else reply
                self.systems.update_delivery(d["id"], {"status": "confirmed", "access_notes": notes},
                                             self.name, self.ctx.current.version)
                run.actions.append(f"{d['id']}: confirmed, access notes attached ({notes[:40]})")
        return run

class LaborOptimizationAgent:
    """Compares tomorrow's forecast workload with scheduled staff and
    proposes shift moves. A staffing change is never written before a
    human approves it in the queue."""
    name = "labor-optimization"

    def __init__(self, systems: Systems, ctx: ContextLayer, queue: HumanQueue, llm=None):
        self.systems, self.ctx, self.queue = systems, ctx, queue
        self.llm = llm or MockLLM()

    def propose(self) -> AgentRun:
        run = AgentRun(self.name, self.ctx.current.version)
        cap = self.ctx.current.rules.orders_per_staff_per_shift
        for s in self.systems.shifts:
            needed = -(-s["forecast_orders"] // cap)  # ceil
            if needed > s["staff"]:
                item = self.queue.add("approval", self.name,
                                      f"{s['shift']} shift: add {needed - s['staff']} staff",
                                      f"Forecast {s['forecast_orders']} orders needs {needed} staff "
                                      f"at {cap}/person; scheduled {s['staff']}.",
                                      {"shift": s["shift"], "new_staff": needed})
                run.escalations.append(item.id)
                run.actions.append(f"{s['shift']}: proposed +{needed - s['staff']} staff (awaiting approval)")
            else:
                run.actions.append(f"{s['shift']}: staffing sufficient ({s['staff']} for {s['forecast_orders']} orders)")
        return run

    def apply_approved(self) -> list[str]:
        applied = []
        for item in self.queue.items:
            if item.kind == "approval" and item.status == "approved" and item.agent == self.name:
                self.systems.update_shift(item.payload["shift"], item.payload["new_staff"],
                                          self.name, self.ctx.current.version)
                applied.append(item.id)
                item.status = "applied"
        return applied

class OpsAnalystAgent:
    """Always-on watch: finds delayed shipments, scan gaps, and stock
    below reorder point, ranks findings by severity, and attaches the
    data that explains each one."""
    name = "ops-analyst"

    def __init__(self, systems: Systems, ctx: ContextLayer, queue: HumanQueue, llm=None):
        self.systems, self.ctx, self.queue = systems, ctx, queue
        self.llm = llm or MockLLM()

    def run(self) -> tuple[AgentRun, list[dict]]:
        run = AgentRun(self.name, self.ctx.current.version)
        rules = self.ctx.current.rules
        findings = []
        for sh in self.systems.shipments_watch:
            if sh["eta_hours"] < -rules.delay_escalation_hours:
                findings.append({"severity": "high", "kind": "delay",
                                   "entity": sh["id"],
                                   "detail": f"ETA missed by {-sh['eta_hours']}h (escalation threshold {rules.delay_escalation_hours}h)"})
            if sh["last_scan_hours_ago"] > rules.scan_gap_escalation_hours:
                findings.append({"severity": "medium", "kind": "scan_gap",
                                   "entity": sh["id"],
                                   "detail": f"No carrier scan for {sh['last_scan_hours_ago']}h (threshold {rules.scan_gap_escalation_hours}h)"})
        for sku, qty in self.systems.inventory.items():
            rp = self.systems.reorder_points.get(sku, 0)
            if qty <= rp:
                findings.append({"severity": "high" if qty == 0 else "medium", "kind": "stock",
                                   "entity": sku,
                                   "detail": f"{qty} units in stock, reorder point {rp}"})
        order = {"high": 0, "medium": 1}
        findings.sort(key=lambda f: order[f["severity"]])
        for f in findings:
            run.actions.append(f"{f['severity'].upper()} {f['kind']} {f['entity']}: {f['detail']}")
        return run, findings

class ShippingQAAgent:
    """Answers customs/shipping questions grounded in the Context
    Layer's knowledge entries, citing the entry used. Anything not in
    the knowledge base is escalated, never improvised."""
    name = "shipping-qa"

    def __init__(self, systems: Systems, ctx: ContextLayer, queue: HumanQueue, llm=None):
        self.systems, self.ctx, self.queue = systems, ctx, queue
        self.llm = llm or MockLLM()

    def answer(self, question: str) -> dict:
        q = question.lower()
        for entry in self.systems.knowledge:
            if entry["topic"] in q:
                return {"answer": entry["answer"], "source": entry["id"], "escalated": False}
        self.queue.add("exception", self.name, "Unanswerable shipping question",
                       f"No knowledge entry covers: {question}", {"question": question})
        return {"answer": None, "source": None, "escalated": True}
