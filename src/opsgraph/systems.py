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
    writes: list[WriteRecord] = field(default_factory=list)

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

    # --- WMS ---
    def update_shift(self, shift: str, new_staff: int, by_agent: str, context_version: str) -> None:
        for s in self.shifts:
            if s["shift"] == shift:
                s["staff"] = new_staff
        self.record_write("WMS", "update_shift", shift, {"staff": new_staff}, by_agent, context_version)
