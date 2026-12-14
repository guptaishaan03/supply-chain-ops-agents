"""Operation orchestrator: the multi-agent system as ONE product.

Pedestal sells a platform, not a bag of agents: the "Logistics
Coworker" runs the whole operation — documents in, orders entered,
deliveries coordinated, labor planned, fleet watched, customs checked,
an analyst sweeping for defects — on one shared Context Layer, one
human queue, one audit trail. This module is that shape: a registry of
the off-the-shelf agents, a dependency-ordered full-operation run, a
per-customer roster (a customer buys the agents their operation
needs), and an OperationReport whose headline numbers are OUTCOMES
(orders entered, deliveries coordinated, work orders raised, customs
flags, human escalations) — the unit the business model sells.

The orchestrator changes no agent behaviour; it composes the agents
exactly as their own tests exercise them.
"""
from __future__ import annotations
from dataclasses import dataclass, field

from .agents import (CustomsComplianceAgent, DeliveryCoordinationAgent,
                     DocumentIntelligenceAgent, LaborOptimizationAgent,
                     OpsAnalystAgent, OrderProcessingAgent,
                     PredictiveMaintenanceAgent, ShippingQAAgent)
from .channels import ChannelSet
from .context_layer import ContextLayer
from .human_queue import HumanQueue
from .predictions import PredictionsAgent
from .systems import Systems

# Representative customer questions the Q&A agent fields during an
# operation run (grounded ones cite knowledge; the last must escalate).
QA_QUESTIONS = [
    "What is our Section 301 exposure on this entry?",
    "How do we handle a radioactive cargo claim?",
]

@dataclass
class OperationReport:
    context_version: str
    roster: list[str]
    agent_runs: list[dict] = field(default_factory=list)
    outcomes: dict = field(default_factory=dict)

    def summary(self) -> str:
        o = self.outcomes
        lines = [f"operation on context {self.context_version} — agents: {', '.join(self.roster)}"]
        for r in self.agent_runs:
            lines.append(f"  {r['agent']}: {r['actions']} actions, {r['escalations']} escalations, {r['llm_calls']} llm calls")
        lines.append(f"outcomes: {o['orders_entered']} orders entered, "
                     f"{o['deliveries_touched']} deliveries coordinated, "
                     f"{o['work_orders_raised']} work orders raised, "
                     f"{o['customs_flags']} customs flags, "
                     f"{o['analyst_findings']} analyst findings, "
                     f"{o['qa_answered']} Q&A answered / {o['qa_escalated']} escalated, "
                     f"{o['human_escalations']} human escalations, "
                     f"{o['audited_writes']} audited writes")
        return "\n".join(lines)

def _norm(result):
    """Agents return AgentRun or (AgentRun, findings); normalise."""
    if isinstance(result, tuple):
        return result[0], list(result[1])
    return result, []

class Orchestrator:
    """Runs the full operation. `roster` selects which off-the-shelf
    agents this customer runs (default: all); order is fixed by the
    dependency chain — documents before orders (documents BECOME
    orders), orders before delivery and labor (they size both), the
    analyst last among the watchers (it sweeps what the others did)."""

    ORDER = ["documents", "orders", "delivery", "labor", "maintenance",
             "customs", "analyst", "qa", "predictions"]

    def __init__(self, systems: Systems, ctx: ContextLayer, queue: HumanQueue,
                 llm=None, channels: ChannelSet | None = None):
        self.systems, self.ctx, self.queue = systems, ctx, queue
        self.llm, self.channels = llm, channels or ChannelSet()
        self.findings: list[dict] = []

    def _factories(self) -> dict:
        s, c, q = self.systems, self.ctx, self.queue
        return {
            "documents": lambda: DocumentIntelligenceAgent(s, c, q, llm=self.llm).run(),
            "orders": lambda: OrderProcessingAgent(s, c, q, llm=self.llm).run(),
            "delivery": lambda: DeliveryCoordinationAgent(s, c, q, llm=self.llm, channels=self.channels).run(),
            "labor": lambda: LaborOptimizationAgent(s, c, q, llm=self.llm, channels=self.channels).propose(),
            "maintenance": lambda: PredictiveMaintenanceAgent(s, c, q, llm=self.llm, channels=self.channels).run(),
            "customs": lambda: CustomsComplianceAgent(s, c, q, llm=self.llm).run(),
            "analyst": lambda: OpsAnalystAgent(s, c, q, llm=self.llm).run(),
            "qa": lambda: self._run_qa(),
            "predictions": lambda: PredictionsAgent(s, c, q).run(),
        }

    def _run_qa(self):
        agent = ShippingQAAgent(self.systems, self.ctx, self.queue, llm=self.llm)
        from .agents import AgentRun
        run = AgentRun(agent.name, self.ctx.current.version)
        for question in QA_QUESTIONS:
            res = agent.answer(question)
            if res["escalated"]:
                run.escalations.append(question)
            else:
                run.actions.append(f"answered from {res['source']}: {question}")
        self._qa = (len(run.actions), len(run.escalations))
        return run

    def run_operation(self, roster: list[str] | None = None) -> OperationReport:
        selected = [a for a in self.ORDER if roster is None or a in roster]
        factories = self._factories()
        report = OperationReport(context_version=self.ctx.current.version, roster=selected)
        orders_before = len(self.systems.orders)
        writes_before = len(self.systems.writes)
        wo_before = len(self.systems.work_orders)
        for name in selected:
            run, findings = _norm(factories[name]())
            self.findings.extend(findings)
            report.agent_runs.append({"agent": run.agent, "actions": len(run.actions),
                                      "escalations": len(run.escalations),
                                      "llm_calls": run.llm_calls})
            if name == "analyst":
                report.outcomes["analyst_findings"] = len(findings)
            if name == "customs":
                report.outcomes["customs_flags"] = len(findings)
            if name == "predictions":
                # the agent only ever QUEUES a promotion; a human decides
                report.outcomes["predictions_promotions_queued"] = len(run.escalations)
        qa_answered, qa_escalated = getattr(self, "_qa", (0, 0))
        new_writes = self.systems.writes[writes_before:]
        deliveries = sum(1 for w in new_writes if w.system == "TMS")
        customs_flagged = sum(1 for w in new_writes if w.system == "CUSTOMS")
        report.outcomes.update({
            "orders_entered": len(self.systems.orders) - orders_before,
            "deliveries_touched": deliveries,
            "work_orders_raised": len(self.systems.work_orders) - wo_before,
            "analyst_findings": report.outcomes.get("analyst_findings", 0),
            "customs_flags": customs_flagged,
            "qa_answered": qa_answered, "qa_escalated": qa_escalated,
            "human_escalations": len(self.queue.items),
            "audited_writes": len(self.systems.writes) - writes_before,
        })
        return report
