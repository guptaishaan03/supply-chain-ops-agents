"""Correction-to-Context loop (Phase C4).

Pedestal's accuracy thesis: the last accuracy points are tribal
knowledge in senior staff's heads. The capture mechanism matters as
much as the store: when a human overrides an agent in the queue ("this
supplier's POs are always 12% under list — that's our contract price"),
that correction is drafted into a PROPOSED new Context version. Nothing
auto-applies: a human reviews and publishes the proposal, and only then
does it govern future decisions — with the old version still immutable
for auditing the decisions made under it.
"""
from __future__ import annotations
import copy
from .context_layer import ContextLayer, ContextVersion

def draft_from_correction(layer: ContextLayer, *, new_version: str, changelog: str,
                          rule_changes: dict | None = None,
                          definition_changes: dict | None = None) -> ContextVersion:
    """Draft a proposed version from a human correction. Stored in
    layer.proposals; invisible to agents until published."""
    current = layer.current
    rules = copy.deepcopy(current.rules)
    for k, v in (rule_changes or {}).items():
        object.__setattr__(rules, k, v)   # RuleSet is frozen; a draft may restate it
    definitions = dict(current.definitions)
    definitions.update(definition_changes or {})
    proposal = ContextVersion(version=new_version, rules=rules, definitions=definitions,
                              changelog=changelog, graph=copy.deepcopy(current.graph))
    layer.proposals[new_version] = proposal
    return proposal

def publish_proposal(layer: ContextLayer, version: str) -> ContextVersion:
    proposal = layer.proposals.pop(version)
    layer.publish(proposal)
    return proposal
