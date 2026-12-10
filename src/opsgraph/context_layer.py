"""The Context Layer — versioned business definitions, rules, and knowledge.

This is OpsGraph's version of the pattern Pedestal describes publicly as
their "value framework": the tribal knowledge (exceptions, conventions,
half-documented rules) externalised into a versioned, auditable store, so
that (a) agents resolve business terms and run deterministic computations
*outside* the LLM, keeping prompts compact, and (b) every decision can be
traced to the exact context version that produced it — their stated
"validate-ability" requirement.

Changing a rule means publishing a new version; old decisions keep the
version they were made under. Nothing here is edited in place.
"""
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass(frozen=True)
class RuleSet:
    price_tolerance_pct: float        # PO line price may differ from list by at most this
    orders_per_staff_per_shift: int   # labour planning capacity
    delay_escalation_hours: float     # shipment delay beyond this escalates
    scan_gap_escalation_hours: float  # no carrier scan beyond this escalates
    delivery_reschedule_window: str   # window offered when a customer rejects theirs

@dataclass
class ContextVersion:
    version: str
    rules: RuleSet
    definitions: dict[str, str] = field(default_factory=dict)
    changelog: str = ""

class ContextLayer:
    def __init__(self):
        self._versions: dict[str, ContextVersion] = {}
        self._current: str | None = None

    def publish(self, version: ContextVersion, make_current: bool = True) -> None:
        if version.version in self._versions:
            raise ValueError(f"context version {version.version} already published; versions are immutable")
        self._versions[version.version] = version
        if make_current:
            self._current = version.version

    @property
    def current(self) -> ContextVersion:
        assert self._current is not None
        return self._versions[self._current]

    def get(self, version: str) -> ContextVersion:
        return self._versions[version]

def default_context() -> ContextLayer:
    layer = ContextLayer()
    layer.publish(ContextVersion(
        version="v1",
        rules=RuleSet(price_tolerance_pct=2.0, orders_per_staff_per_shift=30,
                      delay_escalation_hours=12.0, scan_gap_escalation_hours=24.0,
                      delivery_reschedule_window="13:00-15:00"),
        definitions={
            "entered": "Order written to the ERP with stock allocated.",
            "exception": "Work an agent must not complete alone; routed to the human queue with a reason.",
            "confirmed delivery": "Customer has confirmed the window; access notes are attached to the route plan.",
        },
        changelog="Initial rules from ops handbook."))
    layer.publish(ContextVersion(
        version="v2",
        rules=RuleSet(price_tolerance_pct=2.0, orders_per_staff_per_shift=30,
                      delay_escalation_hours=8.0, scan_gap_escalation_hours=24.0,
                      delivery_reschedule_window="13:00-15:00"),
        definitions={
            "entered": "Order written to the ERP with stock allocated.",
            "exception": "Work an agent must not complete alone; routed to the human queue with a reason.",
            "confirmed delivery": "Customer has confirmed the window; access notes are attached to the route plan.",
            "expedite": "A delayed shipment whose customer is re-contacted with a revised ETA before the delay exceeds 8 hours.",
        },
        changelog="Delay escalation tightened 12h -> 8h after a missed customer update (worked example of a rule change that must NOT retroactively change v1 decisions)."))
    return layer
