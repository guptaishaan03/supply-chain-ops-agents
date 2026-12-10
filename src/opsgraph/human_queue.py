"""Human-in-the-loop queue: exceptions and approvals.

The agents' contract: anything unusual (price beyond tolerance, stock
shortfall, a plan that changes staffing) is NOT completed by the agent.
It lands here with a reason and the full context needed to decide, and a
write-back only happens after a human approves. Approvals and rejections
are themselves recorded, so the queue is part of the audit trail.
"""
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass
class QueueItem:
    id: str
    kind: str                 # exception | approval
    agent: str
    title: str
    reason: str
    payload: dict = field(default_factory=dict)
    status: str = "pending"   # pending | approved | rejected
    decided_by: str | None = None

class HumanQueue:
    def __init__(self):
        self.items: list[QueueItem] = []
        self._n = 0

    def add(self, kind: str, agent: str, title: str, reason: str, payload: dict | None = None) -> QueueItem:
        self._n += 1
        item = QueueItem(id=f"HQ-{self._n}", kind=kind, agent=agent, title=title,
                         reason=reason, payload=payload or {})
        self.items.append(item)
        return item

    def decide(self, item_id: str, approve: bool, by: str = "human") -> QueueItem:
        for item in self.items:
            if item.id == item_id:
                item.status = "approved" if approve else "rejected"
                item.decided_by = by
                return item
        raise KeyError(item_id)

    def pending(self) -> list[QueueItem]:
        return [i for i in self.items if i.status == "pending"]
