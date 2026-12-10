"""Prompt Budget Manager (Phase B2).

Pedestal's value-framework post is explicit: stuffing knowledge into
prompts grows them from 2K toward 128K tokens, latency and cost explode,
accuracy drops — the fix is compact, signal-dense context in a
"Goldilocks" band (their number: roughly 8K-12K tokens of curated
context). This manager enforces a budget when an agent assembles its
prompt: sections carry priorities, the lowest-priority sections are
trimmed first when the budget would be exceeded, and every assembly is
logged so prompt bloat is visible instead of silent.
"""
from __future__ import annotations
from dataclasses import dataclass, field

def estimate_tokens(text: str) -> int:
    """Cheap deterministic estimate (~4 chars/token). The point is the
    budget discipline and the log, not tokenizer exactness."""
    return max(1, len(text) // 4)

@dataclass
class Section:
    name: str
    text: str
    priority: int = 1        # higher = keep first

@dataclass
class PromptBudget:
    max_tokens: int = 12000
    history: list[dict] = field(default_factory=list)

    def assemble(self, sections: list[Section]) -> tuple[str, dict]:
        ordered = sorted(sections, key=lambda s: -s.priority)
        kept, dropped, total = [], [], 0
        for s in ordered:
            t = estimate_tokens(s.text)
            if total + t <= self.max_tokens:
                kept.append(s); total += t
            else:
                dropped.append(s.name)
        record = {"tokens": total, "kept": [s.name for s in kept], "dropped": dropped,
                  "over_budget_sections": len(dropped)}
        self.history.append(record)
        return "\n".join(s.text for s in kept), record
