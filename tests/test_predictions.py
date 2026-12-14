import sys
sys.path.insert(0, "src")
from opsgraph.context_layer import default_context
from opsgraph.human_queue import HumanQueue
from opsgraph.predictions import (PredictionsAgent, backtest, load_history,
                                  split_by_time)
from opsgraph.systems import Systems

def fresh_agent(history=None):
    systems, queue = Systems.from_seed(), HumanQueue()
    return PredictionsAgent(systems, default_context(), queue, history=history), systems, queue

def test_backtest_challenger_beats_incumbent_on_held_out_months():
    result = backtest(load_history())
    assert result["beats_incumbent"] is True
    assert result["challenger_mae_days"] < result["incumbent_mae_days"]
    assert result["train_rows"] == 540 and result["test_rows"] == 180

def test_split_is_by_time_with_disjoint_months():
    train, test = split_by_time(load_history())
    assert not ({r["month"] for r in train} & {r["month"] for r in test})
    assert max(r["month"] for r in train) < min(r["month"] for r in test)

def test_gate_discards_a_challenger_that_loses_on_held_out_months():
    history = [dict(r, actual_days=r["planned_days"]) if r["month"] >= "2026-04" else dict(r)
               for r in load_history()]
    agent, systems, queue = fresh_agent(history)
    agent.run()
    assert queue.pending() == [] and systems.models == {}
    assert agent.store.champion == "incumbent:planned-days"

def test_promotion_only_after_human_approval_and_is_audited():
    agent, systems, queue = fresh_agent()
    # before any run: incumbent serves
    assert agent.predict_eta("DEN-DAL", 2.0) == 2.0
    agent.run()
    item = [i for i in queue.items if i.agent == "predictions" and i.kind == "approval"][0]
    # backtest alone promotes nothing
    assert agent.apply_approved() == [] and systems.models == {}
    queue.decide(item.id, approve=True)
    assert agent.apply_approved() == [item.id]
    assert agent.store.champion == "challenger:lane_mean_delay"
    assert "challenger:lane_mean_delay" in systems.models
    assert any(w.system == "PREDICTIONS" and w.action == "promote_model" for w in systems.writes)
    # after promotion the challenger serves: DEN-DAL carries a learned delay
    assert agent.predict_eta("DEN-DAL", 2.0) > 3.0

def test_rejection_keeps_the_incumbent():
    agent, systems, queue = fresh_agent()
    agent.run()
    item = [i for i in queue.items if i.agent == "predictions"][0]
    queue.decide(item.id, approve=False)
    assert agent.apply_approved() == []
    assert agent.store.champion == "incumbent:planned-days" and systems.models == {}
