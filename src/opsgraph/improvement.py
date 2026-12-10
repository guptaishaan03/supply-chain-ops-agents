"""Continuous Improvement (Phase C3) — the "Beyond Alerts" pattern.

Pedestal's post argues for agents that improve the production system
continuously, not only during incidents: connect telemetry, persist
findings across runs, and watch for drift between incidents. This module
is that loop for OpsGraph: every agent run's metrics are appended to a
persistent history file; the improvement agent compares the latest run
against the rolling baseline and opens human-queue items for drift
(e.g. exception rate climbing) — findings survive restarts because the
history is on disk, not in memory.
"""
from __future__ import annotations
import json, os
from dataclasses import dataclass, field

@dataclass
class RunMetrics:
    run_id: str
    agent: str
    actions: int
    escalations: int
    llm_calls: int = 0

    @property
    def exception_rate(self) -> float:
        total = self.actions + self.escalations
        return (self.escalations / total) if total else 0.0

class RunHistory:
    def __init__(self, path: str):
        self.path = path
        self.runs: list[dict] = []
        if os.path.exists(path):
            with open(path) as f:
                self.runs = json.load(f)

    def record(self, m: RunMetrics) -> None:
        self.runs.append({"run_id": m.run_id, "agent": m.agent, "actions": m.actions,
                          "escalations": m.escalations, "llm_calls": m.llm_calls,
                          "exception_rate": round(m.exception_rate, 4)})
        with open(self.path, "w") as f:
            json.dump(self.runs, f, indent=1)

    def baseline(self, agent: str, exclude_last: bool = True) -> float | None:
        rs = [r for r in self.runs if r["agent"] == agent]
        if exclude_last:
            rs = rs[:-1]
        if not rs:
            return None
        return sum(r["exception_rate"] for r in rs) / len(rs)

@dataclass
class ImprovementFinding:
    agent: str
    kind: str
    detail: str

class ContinuousImprovementAgent:
    """Compares each agent's latest run with its own history and flags
    drift. A finding is only raised with at least 2 prior runs, so a
    first run establishes the baseline instead of alarming on itself."""
    name = "continuous-improvement"
    DRIFT_THRESHOLD = 0.25   # exception rate up by 25 points vs baseline

    def __init__(self, history: RunHistory, queue):
        self.history, self.queue = history, queue

    def review(self) -> list[ImprovementFinding]:
        findings = []
        agents = {r["agent"] for r in self.history.runs}
        for agent in agents:
            rs = [r for r in self.history.runs if r["agent"] == agent]
            if len(rs) < 3:
                continue
            base = self.history.baseline(agent)
            latest = rs[-1]["exception_rate"]
            if base is not None and latest - base >= self.DRIFT_THRESHOLD:
                detail = (f"{agent} exception rate {latest:.0%} vs baseline {base:.0%} "
                          f"over {len(rs) - 1} prior runs")
                findings.append(ImprovementFinding(agent, "exception_rate_drift", detail))
                self.queue.add("exception", self.name, f"Drift: {agent}", detail,
                               {"agent": agent, "latest": latest, "baseline": base})
        return findings
