import pytest
from goal_helpers import debrief_text, make_rule

from goal_compiler import debrief
from goal_compiler.agent.llm import AgentUnavailable
from goal_compiler.rules import evaluate_day, evaluate_period
from goal_compiler.schema import DebriefFacts


def facts(outcome="completed", days_met=5) -> DebriefFacts:
    return DebriefFacts(
        pact_title="Step it up", goal_summary="Beat your normal steps.", period_days=7, days_with_data=7,
        days_met=days_met, days_required=5, completion_percent=round(min(days_met / 5, 1) * 100),
        longest_streak=3, comeback_days=1, rest_days=1, outcome=outcome, team_result="solo",
        metrics=[debrief.metric_change("Steps", "steps", 7400, 8288)],
    )


def test_metric_change_rounds():
    m = debrief.metric_change("Steps", "steps", 7400, 8288)
    assert m.change_percent == 12


def test_facts_for_member_from_period():
    rule = make_rule(kind="absolute", target=8000, days_required=4)
    days = [evaluate_day(rule, {"steps": v}, {}) for v in [9000, 9000, 9000, 100]]
    period = evaluate_period(rule, days)
    f = debrief.facts_for_member(rule, period, [], "Steps", team_result="team_won")
    assert f.outcome == "close" and f.completion_percent == 75 and f.team_result == "team_won"


@pytest.mark.parametrize("outcome,days_met", [("completed", 5), ("close", 4), ("not_yet", 1)])
def test_template_only_uses_fact_numbers(outcome, days_met):
    f = facts(outcome, days_met)
    text = debrief.template_debrief(f)
    assert debrief.unsupported_numbers(text, f) == []


def test_ai_debrief_with_good_numbers():
    from goal_helpers import FakeAgent

    agent = FakeAgent(debriefs=[debrief_text("You hit 5 days and walked 12% more than your normal.")])
    text, source = debrief.write_debrief(facts(), agent)
    assert source == "ai"


def test_invented_number_gets_retry_then_template():
    from goal_helpers import FakeAgent

    agent = FakeAgent(debriefs=[debrief_text("You walked 99999 steps!"), debrief_text("Up 37%!")])
    text, source = debrief.write_debrief(facts(), agent)
    assert source == "template"
    assert "99999" in agent.debrief_calls[1][1]  # the retry was told which number was wrong


def test_retry_can_fix_numbers():
    from goal_helpers import FakeAgent

    agent = FakeAgent(debriefs=[debrief_text("You walked 99999 steps!"), debrief_text("You hit 5 days.")])
    _, source = debrief.write_debrief(facts(), agent)
    assert source == "ai"


def test_ai_unavailable_uses_template():
    from goal_helpers import FakeAgent

    agent = FakeAgent(debriefs=[AgentUnavailable("no key")])
    _, source = debrief.write_debrief(facts(), agent)
    assert source == "template"


def test_first_place_in_template_and_facts():
    from goal_helpers import make_rule as mk

    rule = mk(kind="absolute", target=8000, days_required=4)
    period = evaluate_period(rule, [evaluate_day(rule, {"steps": 9000}, {}) for _ in range(5)])
    winner = debrief.facts_for_member(rule, period, [], "Steps", team_result="team_won", place=1, group_size=4)
    second = debrief.facts_for_member(rule, period, [], "Steps", place=2, group_size=4)
    solo = debrief.facts_for_member(rule, period, [], "Steps", place=1, group_size=1)
    assert winner.won is True and second.won is False and solo.won is False
    text = debrief.template_debrief(winner)
    assert "First place" in text.headline
    assert debrief.unsupported_numbers(text, winner) == []
    assert "place" not in debrief.template_debrief(second).headline.lower()
