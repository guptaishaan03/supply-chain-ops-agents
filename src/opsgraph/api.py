"""OpsGraph API: run agents, inspect the human queue, approve work,
and read the write-back audit trail."""
from __future__ import annotations
from fastapi import FastAPI
from pydantic import BaseModel

from .agents import (DeliveryCoordinationAgent, LaborOptimizationAgent,
                     OpsAnalystAgent, OrderProcessingAgent, ShippingQAAgent)
from .context_layer import default_context
from .human_queue import HumanQueue
from .systems import Systems

def create_app() -> FastAPI:
    app = FastAPI(title="OpsGraph — supply-chain ops agents", version="0.1.0")
    systems = Systems.from_seed()
    ctx = default_context()
    queue = HumanQueue()
    labor = LaborOptimizationAgent(systems, ctx, queue)
    state = {"systems": systems, "ctx": ctx, "queue": queue, "labor": labor}
    app.state.opsgraph = state

    @app.get("/health")
    async def health():
        return {"status": "ok", "context_version": ctx.current.version}

    @app.post("/agents/order-processing/run")
    async def run_orders():
        run = OrderProcessingAgent(systems, ctx, queue).run()
        return {"actions": run.actions, "escalations": run.escalations}

    @app.post("/agents/delivery-coordination/run")
    async def run_delivery():
        run = DeliveryCoordinationAgent(systems, ctx, queue).run()
        return {"actions": run.actions, "llm_calls": run.llm_calls}

    @app.post("/agents/labor/propose")
    async def propose_labor():
        run = labor.propose()
        return {"actions": run.actions, "awaiting_approval": run.escalations}

    @app.get("/queue")
    async def get_queue():
        return [{"id": i.id, "kind": i.kind, "agent": i.agent, "title": i.title,
                 "reason": i.reason, "status": i.status} for i in queue.items]

    class Decision(BaseModel):
        approve: bool

    @app.post("/queue/{item_id}/decide")
    async def decide(item_id: str, d: Decision):
        item = queue.decide(item_id, d.approve)
        applied = labor.apply_approved() if item.kind == "approval" else []
        return {"id": item.id, "status": item.status, "applied": applied}

    @app.post("/agents/ops-analyst/run")
    async def run_analyst():
        run, findings = OpsAnalystAgent(systems, ctx, queue).run()
        return {"findings": findings}

    class Question(BaseModel):
        question: str

    @app.post("/agents/shipping-qa/ask")
    async def ask(q: Question):
        return ShippingQAAgent(systems, ctx, queue).answer(q.question)

    @app.get("/audit")
    async def audit():
        return [{"system": w.system, "action": w.action, "key": w.key,
                 "by_agent": w.by_agent, "context_version": w.context_version}
                for w in systems.writes]

    return app

app = create_app()
