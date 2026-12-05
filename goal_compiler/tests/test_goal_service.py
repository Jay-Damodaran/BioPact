import pytest
from goal_helpers import FakeAgent, make_rule

from goal_compiler import service, store
from goal_compiler.agent.llm import AgentError, AgentRefused, AgentUnavailable


def test_normalize_goal():
    assert service.normalize_goal("I want to Go to bed at a consistent time!!") == "go to bed at a consistent time"
    assert service.normalize_goal("  Please help me   walk more. ") == "walk more"


def test_empty_and_long_goals_rejected(fake_agent):
    with pytest.raises(ValueError):
        service.compile_goal("   ")
    with pytest.raises(ValueError):
        service.compile_goal("x" * 301)


def test_precheck_never_calls_ai(fake_agent):
    result = service.compile_goal("I want to lose 15 pounds")
    assert result.source == "precheck"
    assert result.rule.status == "unsafe_refused"
    assert fake_agent.compile_calls == [] and fake_agent.pick_calls == []


def test_seeded_goal_is_reused_without_ai(fake_agent):
    assert service.seed_saved_rules() == 9
    assert service.seed_saved_rules() == 0  # idempotent
    result = service.compile_goal("I want to go to bed at a consistent time!")
    assert result.source == "saved"
    assert result.user_approved is True
    assert fake_agent.compile_calls == []


def test_similar_goal_reuses_saved_rule(fake_agent):
    service.seed_saved_rules()
    fake_agent.pick = lambda candidates: next(cid for cid, text in candidates if "step" in text)
    result = service.compile_goal("walk more than I usually do")
    assert result.source == "saved_match"
    assert result.rule.conditions[0].metric == "steps"
    assert result.user_approved is None  # this wording still needs the user's OK
    assert fake_agent.compile_calls == []
    # the same wording next time is an exact hit
    assert service.compile_goal("walk more than I usually do").source == "saved"


def test_new_goal_is_compiled_and_waits_for_approval(fake_agent):
    fake_agent.rules = [make_rule()]
    result = service.compile_goal("move more than my normal")
    assert result.source == "compiled"
    assert result.user_approved is None
    assert result.rule_id is not None
    assert service.get_rule(result.rule_id).conditions[0].metric == "steps"


def test_structural_problem_gets_one_retry(fake_agent):
    fake_agent.rules = [make_rule(metric="water_glasses"), make_rule()]
    result = service.compile_goal("move more")
    assert result.rule.status == "ok"
    assert len(fake_agent.compile_calls) == 2
    assert any("Problems with your previous answer" in n for n in fake_agent.compile_calls[1][1])


def test_still_broken_after_retry_is_not_measurable(fake_agent):
    fake_agent.rules = [make_rule(metric="water_glasses"), make_rule(metric="water_glasses")]
    result = service.compile_goal("drink more water")
    assert result.rule.status == "not_measurable"
    assert result.rule.conditions == []


def test_refusal_becomes_unsafe_refused(fake_agent):
    fake_agent.rules = [AgentRefused("no")]
    assert service.compile_goal("something odd").rule.status == "unsafe_refused"


def test_unavailable_is_raised(fake_agent):
    fake_agent.rules = [AgentUnavailable("no key")]
    with pytest.raises(AgentUnavailable):
        service.compile_goal("walk more")


def test_rejection_feedback_reaches_next_compile(fake_agent):
    fake_agent.rules = [make_rule(target=150), make_rule(target=110)]
    first = service.compile_goal("walk a lot more")
    service.reject(first.rule_id, "150% is way too much for me")
    second = service.compile_goal("walk a lot more")
    assert second.rule_id != first.rule_id  # the rejected rule is not reused
    notes = fake_agent.compile_calls[1][1]
    assert any("way too much" in n for n in notes)


def test_approve_and_list(fake_agent):
    fake_agent.rules = [make_rule()]
    result = service.compile_goal("move more")
    assert service.list_saved(approved_only=True) == []
    service.approve(result.rule_id)
    assert [r.rule_id for r in service.list_saved(approved_only=True)] == [result.rule_id]


def test_matching_failure_falls_back_to_compiling(fake_agent):
    service.seed_saved_rules()
    fake_agent.pick = AgentError("timeout")
    fake_agent.rules = [make_rule()]
    assert service.compile_goal("stroll around more").source == "compiled"


def test_research_notes_are_used_and_optional(fake_agent):
    fake_agent.rules = [make_rule(), make_rule()]
    service.compile_goal("be a better walker", research=True)
    assert any("Research notes" in n for n in fake_agent.compile_calls[0][1])
    fake_agent.research_text = AgentError("search failed")
    assert service.compile_goal("be a stronger walker", research=True).source == "compiled"


def test_rows_record_model_and_source(fake_agent):
    fake_agent.rules = [make_rule()]
    result = service.compile_goal("move more")
    row = store.get_row(result.rule_id)
    assert row.model == "fake-model" and row.source == "compiled"
