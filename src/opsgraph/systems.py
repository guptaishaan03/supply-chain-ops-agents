"""Simulated systems of record: ERP, WMS, TMS, and the email inbox.

Pedestal's core premise (from their public product pages) is that agents
must work *on top of* the customer's existing ERP/TMS/WMS and email rather
than replacing them. OpsGraph models those systems as explicit stores with
one rule that makes agent work auditable: **every write goes through
`record_write`**, so the full write-back history of every agent run can be
inspected and graded (see evals/).
"""
from __future__ import annotations
import copy, json, os
from dataclasses import dataclass, field

@dataclass
class WriteRecord:
    system: str
    action: str
    key: str
    detail: dict
    by_agent: str
    context_version: str

@dataclass
class Systems:
    products: dict[str, dict] = field(default_factory=dict)      # ERP price list
    inventory: dict[str, int] = field(default_factory=dict)      # WMS stock
    reorder_points: dict[str, int] = field(default_factory=dict)
    orders: dict[str, dict] = field(default_factory=dict)        # ERP entered orders
    deliveries: dict[str, dict] = field(default_factory=dict)    # TMS deliveries
    shipments_watch: list[dict] = field(default_factory=list)    # TMS watch list
    shifts: list[dict] = field(default_factory=list)             # WMS labour plan
    inbox: list[dict] = field(default_factory=list)              # email
    knowledge: list[dict] = field(default_factory=list)
    fleet: list[dict] = field(default_factory=list)              # CMMS assets + sensors (A1)
    maintenance_records: list[dict] = field(default_factory=list)
    work_orders: list[dict] = field(default_factory=list)        # CMMS work orders (A1)
    manifests: list[dict] = field(default_factory=list)          # customs entries (A4)
    compliance_flags: list[dict] = field(default_factory=list)   # customs flags (A4)
    documents: list[dict] = field(default_factory=list)          # inbound documents (A3)
    doc_schemas: dict = field(default_factory=dict)              # per-customer schemas (A3)
    customers: list[dict] = field(default_factory=list)          # tenants (C5)
    models: dict = field(default_factory=dict)                   # promoted prediction models (A5)
    writes: list[WriteRecord] = field(default_factory=list)

    def snapshot(self) -> "Systems":
        """A deep copy for dry-runs (Phase B3): agents execute against the
        copy, its writes are the would-be writes, the real systems are
        untouched."""
        return copy.deepcopy(self)

    @classmethod
    def from_seed(cls, path: str | None = None) -> "Systems":
        path = path or os.path.join(os.path.dirname(__file__), "..", "..", "data", "seed.json")
        with open(os.path.normpath(path)) as f:
            seed = json.load(f)
        s = cls()
        s.products = {p["sku"]: p for p in seed["products"]}
        s.inventory = dict(seed["inventory"])
        s.reorder_points = dict(seed["reorder_points"])
        s.deliveries = {d["id"]: copy.deepcopy(d) for d in seed["deliveries"]}
        s.shipments_watch = copy.deepcopy(seed["shipments_watch"])
        s.shifts = copy.deepcopy(seed["shifts"])
        s.inbox = copy.deepcopy(seed["po_emails"])
        s.knowledge = copy.deepcopy(seed["knowledge"])
        s.fleet = copy.deepcopy(seed.get("fleet", []))
        s.maintenance_records = copy.deepcopy(seed.get("maintenance_records", []))
        s.manifests = copy.deepcopy(seed.get("manifests", []))
        s.documents = copy.deepcopy(seed.get("documents", []))
        s.doc_schemas = copy.deepcopy(seed.get("doc_schemas", {}))
        s.customers = copy.deepcopy(seed.get("customers", []))
        return s

    def record_write(self, system: str, action: str, key: str, detail: dict,
                     by_agent: str, context_version: str) -> None:
        self.writes.append(WriteRecord(system, action, key, detail, by_agent, context_version))

    # --- ERP ---
    def enter_order(self, po_id: str, lines: list[dict], total: float,
                    by_agent: str, context_version: str) -> dict:
        order = {"po_id": po_id, "lines": lines, "total": round(total, 2), "status": "entered"}
        self.orders[po_id] = order
        for line in lines:
            self.inventory[line["sku"]] -= line["qty"]
        self.record_write("ERP", "enter_order", po_id, {"total": order["total"]}, by_agent, context_version)
        return order

    # --- TMS ---
    def update_delivery(self, shipment_id: str, changes: dict, by_agent: str, context_version: str) -> None:
        self.deliveries[shipment_id].update(changes)
        self.record_write("TMS", "update_delivery", shipment_id, changes, by_agent, context_version)

    # --- CMMS (maintenance) ---
    def create_work_order(self, asset_id: str, title: str, detail: dict,
                          by_agent: str, context_version: str) -> dict:
        wo = {"id": f"WO-{len(self.work_orders) + 1}", "asset": asset_id, "title": title,
              "detail": detail, "status": "open"}
        self.work_orders.append(wo)
        self.record_write("CMMS", "create_work_order", asset_id, {"title": title}, by_agent, context_version)
        return wo

    # --- Customs ---
    def flag_manifest(self, manifest_id: str, flags: list[dict], by_agent: str, context_version: str) -> None:
        self.compliance_flags.append({"manifest": manifest_id, "flags": flags})
        self.record_write("CUSTOMS", "flag_manifest", manifest_id,
                          {"flags": [f["kind"] for f in flags]}, by_agent, context_version)

    # --- TMS route plan ---
    def update_route_plan(self, shipment_id: str, new_route: list[str], by_agent: str, context_version: str) -> None:
        self.deliveries[shipment_id]["route"] = new_route
        self.record_write("TMS", "update_route_plan", shipment_id, {"route": new_route}, by_agent, context_version)

    # --- Predictions (A5) ---
    def save_model(self, name: str, model: dict, by_agent: str, context_version: str) -> None:
        self.models[name] = model
        self.record_write("PREDICTIONS", "promote_model", name,
                          {"kind": model.get("kind")}, by_agent, context_version)

    # --- WMS ---
    def update_shift(self, shift: str, new_staff: int, by_agent: str, context_version: str) -> None:
        for s in self.shifts:
            if s["shift"] == shift:
                s["staff"] = new_staff
        self.record_write("WMS", "update_shift", shift, {"staff": new_staff}, by_agent, context_version)
