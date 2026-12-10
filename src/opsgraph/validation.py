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
