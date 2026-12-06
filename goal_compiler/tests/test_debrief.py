import pytest
from goal_helpers import debrief_text, make_rule

from goal_compiler import debrief
from goal_compiler.agent.llm import AgentUnavailable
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


def day(met, value=1.0, excused=False):
    return {"met": met, "value": value, "excused": excused}


def test_facts_for_member_from_day_results():
    rule = make_rule(kind="absolute", target=8000, days_required=4, period_days=4)
    days = [day(True), day(True), day(True), day(False)]
    f = debrief.facts_for_member(rule, days, [], "Steps", team_result="team_won")
    assert f.outcome == "close" and f.completion_percent == 75 and f.team_result == "team_won"
    assert f.days_met == 3 and f.days_required == 4 and f.longest_streak == 3


def test_missing_days_count_as_missed_and_rest_days_are_left_out():
    rule = make_rule(metric="workouts", kind="absolute", target=1, days_required=3, period_days=7)
    days = [day(True), day(False, value=None), day(True), day(False, excused=True), day(True),
            day(False), day(False, value=None)]
    f = debrief.facts_for_member(rule, days, [], "Workouts")
    assert f.days_with_data == 5 and f.rest_days == 1
    assert f.days_met == 3 and f.days_required == 3  # 3 of 7, scaled to the 6 counted days
    assert f.comeback_days == 1  # the missing day broke the streak; the rest day did not
    assert f.longest_streak == 2


def test_works_with_scoring_engine_day_results():
    from datetime import date

    from scoring_engine.daily import DayResult

    rule = make_rule(kind="absolute", target=8000, days_required=2, period_days=2)
    days = [DayResult(date(2026, 12, 1), 9000.0, 1.0, 1.0, met=True),
            DayResult(date(2026, 12, 2), None, 0.0, 0.0)]
    f = debrief.facts_for_member(rule, days, [], "Steps")
    assert f.days_met == 1 and f.days_with_data == 1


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
    rule = make_rule(kind="absolute", target=8000, days_required=4)
    days = [day(True) for _ in range(5)]
    winner = debrief.facts_for_member(rule, days, [], "Steps", team_result="team_won", won=True,
                                      group_size=4, ranking_mode="improvement")
    second = debrief.facts_for_member(rule, days, [], "Steps", won=False, group_size=4)
    solo = debrief.facts_for_member(rule, days, [], "Steps", won=True, group_size=1)
    assert winner.won is True and second.won is False and solo.won is False
    text = debrief.template_debrief(winner)
    assert "First place" in text.headline and "own normal" in text.paragraphs[0]
    assert debrief.unsupported_numbers(text, winner) == []
    assert "place" not in debrief.template_debrief(second).headline.lower()
