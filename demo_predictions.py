"""Demo: the Predictions agent (W8) — backtest gate, then a human
decides whether the challenger becomes champion.
Usage: python demo_predictions.py"""
import sys
sys.path.insert(0, "src")
from opsgraph.context_layer import default_context
from opsgraph.human_queue import HumanQueue
from opsgraph.predictions import PredictionsAgent
from opsgraph.systems import Systems

def main():
    systems, ctx, queue = Systems.from_seed(), default_context(), HumanQueue()
    agent = PredictionsAgent(systems, ctx, queue)
    print(f"ETA for DEN-DAL (planned 2.0d) before: {agent.predict_eta('DEN-DAL', 2.0)}d (incumbent rule)")
    run = agent.run()
    for a in run.actions:
        print(" ", a)
    item = queue.pending()[0]
    print(f"queued for a human: {item.id} — {item.title}")
    print(f"  reason: {item.reason}")
    queue.decide(item.id, approve=True, by="demo-human")
    agent.apply_approved()
    print(f"approved and promoted: champion is now {agent.store.champion}")
    print(f"ETA for DEN-DAL (planned 2.0d) after:  {agent.predict_eta('DEN-DAL', 2.0)}d (challenger)")
    print(f"audited writes: {[ (w.system, w.action) for w in systems.writes]}")

if __name__ == "__main__":
    main()
