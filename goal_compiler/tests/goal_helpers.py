"""Test helpers for goal_compiler: rule builder and a fake Claude agent (no network, no cost)."""
from typing import List, Optional

from goal_compiler.schema import Condition, DebriefText, Rule


def make_rule(metric="steps", comparator="at_least", kind="percent_of_baseline", target=110.0,
              category="movement", status="ok", days_required=5, period_days=7, rest=True) -> Rule:
    return Rule(
        status=status, category=category, title="Test rule", summary="A test rule.",
        conditions=[Condition(metric=metric, comparator=comparator, target_kind=kind, target=target)],
        days_required=days_required, period_days=period_days, rest_day_credit=rest, user_message="",
    )


class FakeAgent:
    model_name = "fake-model"

    def __init__(self, rules: Optional[List] = None, pick=None, research_text="Sleep timing matters.",
                 debriefs: Optional[List] = None):
        self.rules = list(rules or [])
        self.pick = pick
        self.research_text = research_text
        self.debriefs = list(debriefs or [])
        self.compile_calls = []
        self.pick_calls = []
        self.research_calls = []
        self.debrief_calls = []

    def compile(self, goal_text, catalogue, notes):
        self.compile_calls.append((goal_text, list(notes)))
        item = self.rules.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def pick_saved(self, goal_text, candidates):
        self.pick_calls.append((goal_text, candidates))
        if isinstance(self.pick, Exception):
            raise self.pick
        return self.pick(candidates) if callable(self.pick) else self.pick

    def research(self, goal_text):
        self.research_calls.append(goal_text)
        if isinstance(self.research_text, Exception):
            raise self.research_text
        return self.research_text

    def debrief(self, facts, feedback=""):
        self.debrief_calls.append((facts, feedback))
        item = self.debriefs.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def debrief_text(body: str) -> DebriefText:
    return DebriefText(headline="Nice work", paragraphs=[body, "Keep going."], next_step="Try another pact.")
