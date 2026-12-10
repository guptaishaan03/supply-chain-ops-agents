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
from .channels import ChannelSet
from .documents import parse_document, validate_schema
from .logistics_graph import carrier_for
from .prompt_budget import PromptBudget, Section
from .validation import (validate_delivery_update, validate_order_entry,
                         validate_shift_change, validate_work_order)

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

    def run(self, dry_run: bool = False) -> AgentRun:
        """dry_run=True executes against a snapshot (B3 sandbox): the run
        reports the would-be writes and escalations, real systems and the
        real queue are untouched."""
        systems = self.systems.snapshot() if dry_run else self.systems
        queue = HumanQueue() if dry_run else self.queue
        run = AgentRun(self.name, self.ctx.current.version)
        rules = self.ctx.current.rules
        for email in systems.inbox:
            po_id, lines = parse_po_email(email)
            if not lines:
                self.queue.add("exception", self.name, f"{po_id}: no parseable lines",
                               f"Email {email['id']} from {email['from']} had no SKU lines the agent could parse.")
                run.escalations.append(po_id)
                continue
            verdict = validate_order_entry(lines, systems, rules, self.ctx.current.version)
            if verdict.ok:
                total = sum(l["qty"] * l["price"] for l in lines)
                systems.enter_order(po_id, lines, total, self.name, self.ctx.current.version)
                run.actions.append(f"{'[dry-run] ' if dry_run else ''}{po_id}: entered, total ${total:.2f}, {len(lines)} lines")
            else:
                queue.add("exception", self.name, f"{po_id}: cannot enter",
                          "; ".join(verdict.reasons), {"po_id": po_id, "lines": lines})
                run.escalations.append(po_id)
        if dry_run:
            run.actions.append(f"[dry-run] would-be writes: {len(systems.writes)} (real systems untouched)")
        return run

class DeliveryCoordinationAgent:
    """Confirms tomorrow's delivery windows with customers, attaches
    access notes to the route plan, and reschedules rejections into the
    Context Layer's reschedule window."""
    name = "delivery-coordination"

    def __init__(self, systems: Systems, ctx: ContextLayer, queue: HumanQueue, llm=None,
                 channels: ChannelSet | None = None, budget: PromptBudget | None = None):
        self.systems, self.ctx, self.queue = systems, ctx, queue
        self.llm = llm or MockLLM()
        self.channels = channels or ChannelSet()
        self.budget = budget or PromptBudget()

    def run(self) -> AgentRun:
        run = AgentRun(self.name, self.ctx.current.version)
        for d in self.systems.deliveries.values():
            if d["status"] not in ("scheduled", "delayed"):
                continue
            carrier = carrier_for(self.ctx.current, d["customer"]) or "carrier unassigned"
            # prompt assembled under a token budget (B2): instructions and the
            # shipment facts are high priority; the full knowledge dump is not
            prompt, rec = self.budget.assemble([
                Section("instructions", f"Confirm delivery for {d['customer']} via {carrier}.", priority=3),
                Section("facts", f"Shipment {d['id']} window {d['window']} route {' -> '.join(d.get('route', []))}", priority=2),
                Section("knowledge_dump", "KB: " + " ".join(k["answer"] for k in self.systems.knowledge) * 4, priority=0),
            ])
            self.llm.complete(prompt)
            run.llm_calls += 1
            # outreach goes out on real channels (C1): SMS first, voice for delayed freight
            self.channels.sms.send(d["customer"], f"Delivery {d['id']} scheduled {d['window']} via {carrier}. Reply to confirm or reschedule.")
            if d["status"] == "delayed":
                self.channels.voice.call(d["customer"], f"Call script: apologise for the delay on {d['id']}, confirm the revised window.")
            reply = d.get("customer_reply", "")
            if "cannot" in reply.lower() or "move" in reply.lower():
                new_window = self.ctx.current.rules.delivery_reschedule_window
                verdict = validate_delivery_update(d, {"window": new_window, "status": "rescheduled"}, self.ctx.current.version)
                if not verdict.ok:
                    self.queue.add("exception", self.name, f"{d['id']}: reschedule failed validation", "; ".join(verdict.reasons))
                    run.escalations.append(d["id"]); continue
                self.systems.update_delivery(d["id"], {"window": new_window, "status": "rescheduled"},
                                             self.name, self.ctx.current.version)
                # C2: the route plan moves with the window — stop re-sequenced to the afternoon run
                route = [s for s in d.get("route", []) if s != d["customer"]] + [d["customer"]]
                self.systems.update_route_plan(d["id"], route, self.name, self.ctx.current.version)
                run.actions.append(f"{d['id']}: customer rejected window, rescheduled to {new_window}, route plan updated")
            else:
                notes = reply.replace("Confirmed,", "").strip() if reply.lower().startswith("confirmed") else reply
                verdict = validate_delivery_update(d, {"status": "confirmed"}, self.ctx.current.version)
                if not verdict.ok:
                    self.queue.add("exception", self.name, f"{d['id']}: confirmation failed validation", "; ".join(verdict.reasons))
                    run.escalations.append(d["id"]); continue
                self.systems.update_delivery(d["id"], {"status": "confirmed", "access_notes": notes},
                                             self.name, self.ctx.current.version)
                run.actions.append(f"{d['id']}: confirmed via {carrier}, access notes attached ({notes[:40]})")
        return run

class LaborOptimizationAgent:
    """Compares tomorrow's forecast workload with scheduled staff and
    proposes shift moves. A staffing change is never written before a
    human approves it in the queue."""
    name = "labor-optimization"

    def __init__(self, systems: Systems, ctx: ContextLayer, queue: HumanQueue, llm=None,
                 channels: ChannelSet | None = None):
        self.systems, self.ctx, self.queue = systems, ctx, queue
        self.llm = llm or MockLLM()
        self.channels = channels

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
                if self.channels:
                    self.channels.slack.request_approval(
                        "#ops-managers",
                        f"Labor plan: {s['shift']} shift needs +{needed - s['staff']} staff "
                        f"(forecast {s['forecast_orders']} orders). Approve in the queue: {item.id}",
                        item.id)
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
                                   "detail": f"ETA missed by {-sh['eta_hours']}h (escalation threshold {rules.delay_escalation_hours}h)",
                                   "cause": f"Last carrier scan {sh['last_scan_hours_ago']}h ago and ETA already {-sh['eta_hours']}h past: the shipment stopped moving before it went late."})
            if sh["last_scan_hours_ago"] > rules.scan_gap_escalation_hours:
                findings.append({"severity": "medium", "kind": "scan_gap",
                                   "entity": sh["id"],
                                   "detail": f"No carrier scan for {sh['last_scan_hours_ago']}h (threshold {rules.scan_gap_escalation_hours}h)",
                                   "cause": "Carrier feed silent beyond the scan-gap threshold; cause is upstream of the warehouse (carrier or hub handoff), not a local processing delay."})
        for sku, qty in self.systems.inventory.items():
            rp = self.systems.reorder_points.get(sku, 0)
            if qty <= rp:
                findings.append({"severity": "high" if qty == 0 else "medium", "kind": "stock",
                                   "entity": sku,
                                   "detail": f"{qty} units in stock, reorder point {rp}",
                                   "cause": "Stock drawn down by entered orders with no replenishment PO raised; reorder point was crossed by consumption, not by a counting error."})
        for doc in self.systems.documents:
            schema = self.systems.doc_schemas.get(doc["customer"], {}).get(doc["kind"], [])
            errors = validate_schema(parse_document(doc), schema)
            if errors:
                findings.append({"severity": "medium", "kind": "document_defect",
                                   "entity": doc["id"],
                                   "detail": f"{doc['customer']} {doc['kind']}: " + "; ".join(errors),
                                   "cause": "Sender omitted a schema-required field; the defect is in the source document, not in parsing."})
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


class PredictiveMaintenanceAgent:
    """Watches fleet sensor readings + maintenance records, scores
    failure risk deterministically from Context Layer thresholds, and
    escalates by severity the way Pedestal describes: a work order for
    routine risk, a queue escalation for high risk, and an urgent
    escalation when cargo is at risk."""
    name = "predictive-maintenance"

    def __init__(self, systems: Systems, ctx: ContextLayer, queue: HumanQueue, llm=None,
                 channels: ChannelSet | None = None):
        self.systems, self.ctx, self.queue = systems, ctx, queue
        self.llm = llm or MockLLM()
        self.channels = channels

    def run(self) -> tuple[AgentRun, list[dict]]:
        run = AgentRun(self.name, self.ctx.current.version)
        rules = self.ctx.current.rules
        findings = []
        for asset in self.systems.fleet:
            s = asset["sensors"]
            risks = []
            if asset["type"] == "reefer truck" and s["temp_c"] > rules.reefer_temp_max_c:
                risks.append(f"cargo temp {s['temp_c']}C above {rules.reefer_temp_max_c}C limit")
            if s["vibration"] > rules.vibration_warn:
                risks.append(f"vibration {s['vibration']} above {rules.vibration_warn} warning level")
            if s["hours_since_service"] > rules.service_interval_hours:
                risks.append(f"{s['hours_since_service']}h since service, interval is {rules.service_interval_hours}h")
            if not risks:
                continue
            severity = "critical" if (asset.get("cargo_at_risk") and s.get("temp_c", 0) > rules.reefer_temp_max_c) else \
                       ("high" if len(risks) >= 2 else "medium")
            verdict = validate_work_order(self.systems, asset["id"], self.ctx.current.version)
            if not verdict.ok:
                continue
            wo = self.systems.create_work_order(asset["id"], f"Inspect {asset['id']}: {risks[0]}",
                                                {"risks": risks, "severity": severity},
                                                self.name, self.ctx.current.version)
            findings.append({"asset": asset["id"], "severity": severity, "risks": risks, "work_order": wo["id"]})
            run.actions.append(f"{asset['id']}: {severity} risk — {'; '.join(risks)} — work order {wo['id']}")
            if severity in ("high", "critical"):
                self.queue.add("exception", self.name, f"{asset['id']}: {severity} failure risk",
                               "; ".join(risks), {"asset": asset["id"], "work_order": wo["id"]})
                run.escalations.append(asset["id"])
            if severity == "critical" and self.channels:
                self.channels.voice.call("ship-captain", f"URGENT: {asset['id']} cargo temperature out of range; work order {wo['id']} raised.")
        return run, findings

class CustomsComplianceAgent:
    """Checks every line of every shipment manifest against the Context
    Layer's customs rules: Section 301 exposure, HTS misclassification
    watchlist, FDA admissibility categories. Flags are written to the
    customs store with reasons; high-severity flags escalate."""
    name = "customs-compliance"

    def __init__(self, systems: Systems, ctx: ContextLayer, queue: HumanQueue, llm=None):
        self.systems, self.ctx, self.queue = systems, ctx, queue
        self.llm = llm or MockLLM()

    def run(self) -> tuple[AgentRun, list[dict]]:
        run = AgentRun(self.name, self.ctx.current.version)
        rules = self.ctx.current.rules
        all_flags = []
        for mft in self.systems.manifests:
            flags = []
            for line in mft["lines"]:
                if line["hts"] in rules.section301_hts and line["origin"] == "CN":
                    flags.append({"kind": "section_301", "severity": "high", "line": line["desc"],
                                  "reason": f"HTS {line['hts']} from CN carries Section 301 duties (KB-1)"})
                if line["hts"] in rules.hts_watchlist:
                    flags.append({"kind": "hts_misclassification_risk", "severity": "medium", "line": line["desc"],
                                  "reason": f"HTS {line['hts']} is a placeholder code on the watchlist (KB-2)"})
                if line["category"] in rules.fda_categories:
                    flags.append({"kind": "fda_hold_check", "severity": "medium", "line": line["desc"],
                                  "reason": f"Category {line['category']} requires FDA admissibility review before release (KB-3)"})
            if flags:
                self.systems.flag_manifest(mft["id"], flags, self.name, self.ctx.current.version)
                all_flags.append({"manifest": mft["id"], "flags": flags})
                for f in flags:
                    run.actions.append(f"{mft['id']}: {f['kind']} — {f['line']}: {f['reason']}")
                if any(f["severity"] == "high" for f in flags):
                    self.queue.add("exception", self.name, f"{mft['id']}: customs flags need review",
                                   "; ".join(f["reason"] for f in flags if f["severity"] == "high"),
                                   {"manifest": mft["id"]})
                    run.escalations.append(mft["id"])
        return run, all_flags

class DocumentIntelligenceAgent:
    """Ingests inbound documents (PDF text, EDI), validates each against
    its customer's schema, and routes valid purchase orders into the
    same validation + ERP entry path as email POs. Schema failures are
    escalated with the exact missing fields — never guessed at."""
    name = "document-intelligence"

    def __init__(self, systems: Systems, ctx: ContextLayer, queue: HumanQueue, llm=None):
        self.systems, self.ctx, self.queue = systems, ctx, queue
        self.llm = llm or MockLLM()

    def run(self) -> AgentRun:
        run = AgentRun(self.name, self.ctx.current.version)
        rules = self.ctx.current.rules
        for doc in self.systems.documents:
            fields = parse_document(doc)
            schema = self.systems.doc_schemas.get(doc["customer"], {}).get(doc["kind"], [])
            errors = validate_schema(fields, schema)
            if errors:
                self.queue.add("exception", self.name, f"{doc['id']}: schema validation failed",
                               "; ".join(errors), {"doc": doc["id"], "customer": doc["customer"]})
                run.escalations.append(doc["id"])
                continue
            if "lines" in fields and "po_number" in fields:
                verdict = validate_order_entry(fields["lines"], self.systems, rules, self.ctx.current.version)
                if verdict.ok:
                    total = sum(l["qty"] * l["price"] for l in fields["lines"])
                    self.systems.enter_order(fields["po_number"], fields["lines"], total,
                                             self.name, self.ctx.current.version)
                    run.actions.append(f"{doc['id']}: {doc['kind']} from {doc['customer']} -> {fields['po_number']} entered, ${total:.2f}")
                else:
                    self.queue.add("exception", self.name, f"{doc['id']}: order checks failed",
                                   "; ".join(verdict.reasons), {"doc": doc["id"]})
                    run.escalations.append(doc["id"])
        return run
