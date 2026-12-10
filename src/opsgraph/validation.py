"""Execution / validation layer.

Every agent-proposed write passes through here before it touches a system
of record (Pedestal describes the same layer in their value-framework
post: generated actions executed in a sandbox with automated evaluations
and traceable outputs). A proposal is checked against the *current
Context Layer rules* and basic schema sanity; the verdict, and the
context version used, are returned with the proposal so the whole chain
— proposal, verdict, write — is traceable.
"""
from __future__ import annotations
from dataclasses import dataclass

@dataclass
class Verdict:
    ok: bool
    reasons: list[str]
    context_version: str

def validate_order_entry(lines: list[dict], systems, rules, context_version: str) -> Verdict:
    reasons = []
    for line in lines:
        product = systems.products.get(line["sku"])
        if product is None:
            reasons.append(f"{line['sku']}: unknown SKU")
            continue
        list_price = product["price"]
        diff_pct = abs(line["price"] - list_price) / list_price * 100 if list_price else 0.0
        if diff_pct > rules.price_tolerance_pct:
            reasons.append(f"{line['sku']}: price {line['price']} differs from list {list_price} "
                           f"by {diff_pct:.1f}% (tolerance {rules.price_tolerance_pct}%)")
        if systems.inventory.get(line["sku"], 0) < line["qty"]:
            reasons.append(f"{line['sku']}: needs {line['qty']}, only "
                           f"{systems.inventory.get(line['sku'], 0)} in stock")
    return Verdict(ok=not reasons, reasons=reasons, context_version=context_version)

def validate_delivery_update(shipment: dict, changes: dict, context_version: str) -> Verdict:
    reasons = []
    if "window" in changes:
        w = changes["window"]
        if not (isinstance(w, str) and "-" in w and ":" in w):
            reasons.append(f"window {w!r} is not a HH:MM-HH:MM range")
    if changes.get("status") == "confirmed" and not shipment.get("customer_reply"):
        reasons.append("cannot confirm a delivery the customer never replied to")
    return Verdict(ok=not reasons, reasons=reasons, context_version=context_version)

def validate_shift_change(shifts: list[dict], shift: str, new_staff: int, context_version: str) -> Verdict:
    reasons = []
    cur = next((x for x in shifts if x["shift"] == shift), None)
    if cur is None:
        reasons.append(f"unknown shift {shift}")
    elif new_staff < 0:
        reasons.append("staff count cannot be negative")
    elif new_staff == cur["staff"]:
        reasons.append("no change proposed")
    return Verdict(ok=not reasons, reasons=reasons, context_version=context_version)

def validate_work_order(systems, asset_id: str, context_version: str) -> Verdict:
    reasons = []
    if not any(a["id"] == asset_id for a in systems.fleet):
        reasons.append(f"unknown asset {asset_id}")
    return Verdict(ok=not reasons, reasons=reasons, context_version=context_version)
