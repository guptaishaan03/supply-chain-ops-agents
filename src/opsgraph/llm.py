"""LLM access for the agents — always through the gateway when available.

Agents never call a provider directly. Two implementations behind one
interface:
- GatewayLLM: POSTs to llm-gateway's /v1/chat (entity-guarded cache,
  rate limits, telemetry), so agent traffic gets the gateway's measured
  cost behaviour.
- MockLLM: deterministic local stand-in used in tests/evals/demos with no
  server running. Extraction in v1 is done by deterministic parsers in the
  agents themselves (Pedestal's stance: deterministic computation lives
  outside the LLM); the LLM is used for drafting customer-facing text,
  which is exactly the repetitive, cacheable traffic the gateway optimises.
"""
from __future__ import annotations
import httpx

class MockLLM:
    name = "mock-llm"
    def complete(self, prompt: str, client_id: str = "opsgraph") -> str:
        return f"Draft: {prompt.strip()[:200]}"

class GatewayLLM:
    name = "llm-gateway"
    def __init__(self, base_url: str = "http://127.0.0.1:8000", timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.fallback = MockLLM()
        self.gateway_hits = 0
        self.fallbacks = 0

    def complete(self, prompt: str, client_id: str = "opsgraph") -> str:
        try:
            # trust_env=False: some environments export a malformed no_proxy
            # (bracketed IPv6) that crashes httpx URL parsing
            r = httpx.post(f"{self.base_url}/v1/chat",
                           json={"prompt": prompt, "client_id": client_id},
                           timeout=self.timeout, trust_env=False)
            if r.status_code == 200:
                self.gateway_hits += 1
                return r.json()["response"]
        except Exception:
            pass
        self.fallbacks += 1
        return self.fallback.complete(prompt, client_id)
