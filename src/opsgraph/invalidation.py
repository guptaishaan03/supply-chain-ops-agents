"""Cache-invalidation bridge (Phase B4).

Pedestal's sharpest technical critique: provider prompt caching "has no
notion of semantic invalidation — when a business rule changes, a cached
prompt serves stale knowledge until explicitly flushed." OpsGraph
answers it across the two repos: publishing a new Context version emits
an event (ContextLayer.events); this bridge forwards it to llm-gateway's
POST /v1/cache/invalidate, which drops cached answers for the affected
scope. If the gateway is offline the event is kept in `pending` — never
silently lost.
"""
from __future__ import annotations
import httpx

class InvalidationBridge:
    def __init__(self, gateway_url: str = "http://127.0.0.1:8000"):
        self.gateway_url = gateway_url.rstrip("/")
        self.sent: list[dict] = []
        self.pending: list[dict] = []

    def on_context_published(self, event: dict, scope: dict | None = None) -> str:
        payload = {"reason": f"context {event['version']} published: {event.get('changelog', '')}",
                   **(scope or {})}
        try:
            r = httpx.post(f"{self.gateway_url}/v1/cache/invalidate", json=payload, timeout=5.0, trust_env=False)
            if r.status_code == 200:
                self.sent.append(payload)
                return "sent"
        except Exception:
            pass
        self.pending.append(payload)
        return "pending"
