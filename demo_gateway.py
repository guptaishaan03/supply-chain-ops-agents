"""Joint demo: OpsGraph agents running THROUGH the llm-gateway.

Starts the gateway as a subprocess, points the agents' GatewayLLM at
it, and shows the whole story live:
  1. agents work (POs entered, shipments coordinated) with their LLM
     calls flowing through the gateway;
  2. /metrics shows the entity-guarded cache absorbing repeat traffic;
  3. a second round repeats the agents' questions — served from cache;
  4. a manager correction publishes Context v3, the InvalidationBridge
     fires, and the gateway drops its cache — the semantic-invalidation
     loop Pedestal's blog asks for, end to end.

Run:  python demo_gateway.py     (needs the sibling llm-gateway repo)
"""
from __future__ import annotations
import json, os, signal, subprocess, sys, time, urllib.request

sys.path.insert(0, "src")
from opsgraph.agents import DeliveryCoordinationAgent, OrderProcessingAgent
from opsgraph.context_layer import default_context
from opsgraph.corrections import draft_from_correction, publish_proposal
from opsgraph.human_queue import HumanQueue
from opsgraph.invalidation import InvalidationBridge
from opsgraph.llm import GatewayLLM
from opsgraph.systems import Systems

GATEWAY_DIR = os.path.expanduser("~/workspace/projects/llm-gateway")
PORT = 8017
BASE = f"http://127.0.0.1:{PORT}"

# localhost only: never route through the environment's proxy (a broken
# proxy/no_proxy setup makes urlopen fail while the gateway is healthy —
# "gateway did not come up" was this client, not the gateway)
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def get(path: str) -> dict:
    with _OPENER.open(BASE + path, timeout=10) as r:
        return json.loads(r.read())

def wait_health() -> None:
    for _ in range(60):
        try:
            if get("/health")["status"] == "ok":
                return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError("gateway did not come up")

def main() -> None:
    env = {**os.environ, "PYTHONPATH": "src"}
    proc = subprocess.Popen(
        [os.path.join(GATEWAY_DIR, ".venv/bin/python"), "-m", "uvicorn",
         "gateway.main:app", "--port", str(PORT)],
        cwd=GATEWAY_DIR, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_health()
        print(f"gateway up on :{PORT}")
        ctx = default_context()
        llm = GatewayLLM(BASE)
        queue = HumanQueue()

        print("\n— round 1: agents work through the gateway")
        r1 = OrderProcessingAgent(Systems.from_seed(), ctx, queue, llm=llm).run()
        r2 = DeliveryCoordinationAgent(Systems.from_seed(), ctx, queue, llm=llm).run()
        print(f"  orders:   {len(r1.actions)} actions, {len(r1.escalations)} escalations, {r1.llm_calls} llm calls")
        print(f"  delivery: {len(r2.actions)} actions, {len(r2.escalations)} escalations, {r2.llm_calls} llm calls")
        m1 = get("/metrics")
        print(f"  gateway: requests={m1['requests_total']} cache={m1['cache']}")

        print("\n— round 2: fresh systems, same agent questions")
        OrderProcessingAgent(Systems.from_seed(), ctx, HumanQueue(), llm=llm).run()
        DeliveryCoordinationAgent(Systems.from_seed(), ctx, HumanQueue(), llm=llm).run()
        m2 = get("/metrics")
        print(f"  gateway: requests={m2['requests_total']} cache={m2['cache']}")
        print("  -> repeat questions absorbed by the entity-guarded cache")

        print("\n— correction publishes Context v3; the bridge invalidates")
        draft_from_correction(ctx, new_version="v3",
                              changelog="Manager correction: expedite threshold clarified.",
                              definition_changes={"expedite": "A delayed shipment whose customer is re-contacted within 2 hours of detection."})
        publish_proposal(ctx, "v3")
        bridge = InvalidationBridge(BASE)
        status = bridge.on_context_published(ctx.events[-1], scope={"all": True})
        m3 = get("/metrics")
        print(f"  bridge: {status}; gateway cache now {m3['cache']}")
        print(f"  gateway totals: verifications={m3['verifications']} catches={m3['verification_catches']} escalations={m3['cascade_escalations']}")
        print("\nDEMO OK — agents, guarded cache, semantic invalidation: one loop, live.")
    finally:
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

if __name__ == "__main__":
    main()
