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
    # predictive maintenance thresholds (Phase A1)
    vibration_warn: float = 7.0               # vibration above this = bearing/drivetrain risk
    reefer_temp_max_c: float = 8.0            # reefer cargo temp above this = cargo at risk
    service_interval_hours: float = 2000.0    # hours since service beyond this = overdue
    # customs compliance lists (Phase A4)
    section301_hts: tuple = ("8471.30", "8504.40")   # HTS codes carrying Section 301 duties
    hts_watchlist: tuple = ("9999.99",)              # placeholder codes = misclassification risk
    fda_categories: tuple = ("food", "pharma")       # categories requiring FDA admissibility review

@dataclass
class ContextVersion:
    version: str
    rules: RuleSet
    definitions: dict[str, str] = field(default_factory=dict)
    changelog: str = ""
    graph: dict = field(default_factory=dict)   # Logistics Graph: entity -> {relation: target} (Phase B1)

LOGISTICS_GRAPH = {
    "RetailCo DC": {"served_by_carrier": "LoneStar Freight", "site": "Austin DC"},
    "FoodMart Denver": {"served_by_carrier": "Rocky Mountain Logistics", "site": "Denver Cross-dock"},
    "HardwareHub Reno": {"served_by_carrier": "Sierra Transport", "site": "Reno Store"},
    "LoneStar Freight": {"hub": "Austin"},
    "Rocky Mountain Logistics": {"hub": "Denver"},
    "Sierra Transport": {"hub": "Reno"},
}

class ContextLayer:
    def __init__(self):
        self._versions: dict[str, ContextVersion] = {}
        self._current: str | None = None
        self.proposals: dict[str, ContextVersion] = {}   # drafted, NOT published (Phase C4)
        self.events: list[dict] = []                     # publish events (Phase B4 invalidation bridge)

    def publish(self, version: ContextVersion, make_current: bool = True) -> None:
        if version.version in self._versions:
            raise ValueError(f"context version {version.version} already published; versions are immutable")
        self._versions[version.version] = version
        if make_current:
            self._current = version.version
        self.events.append({"type": "context_published", "version": version.version,
                            "changelog": version.changelog})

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
        changelog="Delay escalation tightened 12h -> 8h after a missed customer update (worked example of a rule change that must NOT retroactively change v1 decisions).",
        graph=LOGISTICS_GRAPH))
    return layer

def customer_context(customer: str, tolerance_pct: float) -> ContextLayer:
    """A Context Layer scoped to one customer (Phase C5 multi-tenancy):
    same rule shape, that customer's own price tolerance, published as
    that customer's v1 so their decisions audit separately."""
    layer = ContextLayer()
    layer.publish(ContextVersion(
        version=f"{customer}-v1",
        rules=RuleSet(price_tolerance_pct=tolerance_pct, orders_per_staff_per_shift=30,
                      delay_escalation_hours=8.0, scan_gap_escalation_hours=24.0,
                      delivery_reschedule_window="13:00-15:00"),
        definitions={"entered": "Order written to the ERP with stock allocated."},
        changelog=f"Customer-scoped context for {customer} (tolerance {tolerance_pct}%).",
        graph=LOGISTICS_GRAPH))
    return layer
