"""Logistics Graph (Phase B1).

The relationship half of the Context Layer: Pedestal calls theirs the
Logistics Graph — not just definitions and rules, but how entities
relate (which carrier serves which customer site, which hub a carrier
runs from). The graph lives inside each ContextVersion, so relationship
changes are versioned and auditable exactly like rule changes, and an
agent's answer can name the graph edge it used.
"""
from __future__ import annotations

def related(ctx_version, entity: str, relation: str) -> str | None:
    return ctx_version.graph.get(entity, {}).get(relation)

def carrier_for(ctx_version, customer: str) -> str | None:
    return related(ctx_version, customer, "served_by_carrier")

def describe_path(ctx_version, entity: str) -> dict:
    """All direct relationships of an entity, for traces/explanations."""
    return dict(ctx_version.graph.get(entity, {}))
