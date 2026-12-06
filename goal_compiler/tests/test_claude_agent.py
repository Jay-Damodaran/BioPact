"""The Claude wrapper, tested against a fake API client: checks what we send, and how
refusals, fallbacks, cut-off answers and bad JSON are handled. No network."""
import json
from types import SimpleNamespace

import pytest
from goal_helpers import make_rule

import configs
from goal_compiler.agent import llm
from goal_compiler.agent.llm import AgentError, AgentRefused, AgentUnavailable, ClaudeAgent
from goal_compiler.catalogue import default_catalogue


def block(type_, text=""):
    return SimpleNamespace(type=type_, text=text)


class FakeMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


def fake_client(*responses):
    messages = FakeMessages(responses)
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


def response(text, stop="end_turn", extra_blocks=()):
    return SimpleNamespace(stop_reason=stop, content=[*extra_blocks, block("text", text)])


def test_compile_sends_schema_effort_and_fallbacks():
    client, messages = fake_client(response(make_rule().model_dump_json()))
    agent = ClaudeAgent(client=client, model="claude-opus-5-5", fast_model="claude-haiku-5-5")
    rule = agent.compile("walk more", default_catalogue(), ["a note"])
    assert rule.conditions[0].metric == "steps"
    call = messages.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["output_config"]["effort"] == "medium"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert call["fallbacks"] == "default" and call["betas"] == [llm.FALLBACK_BETA]
    assert "a note" in call["messages"][0]["content"]
    assert "steps" in call["system"]  # the catalogue is in the prompt


def test_pick_saved_uses_fast_model_without_fallbacks():
    client, messages = fake_client(response(json.dumps({"match_id": "7"})))
    agent = ClaudeAgent(client=client, model="m", fast_model="claude-haiku-5-5")
    assert agent.pick_saved("walk more", [(7, "Beat my normal step count")]) == 7
    call = messages.calls[0]
    assert call["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in call and call["output_config"]["effort"] == "low"


@pytest.mark.parametrize("answer", ["none", "99", "seven"])
def test_pick_saved_ignores_unknown_ids(answer):
    client, _ = fake_client(response(json.dumps({"match_id": answer})))
    assert ClaudeAgent(client=client).pick_saved("x", [(7, "y")]) is None


def test_refusal_raises():
    client, _ = fake_client(response("", stop="refusal"))
    with pytest.raises(AgentRefused):
        ClaudeAgent(client=client).compile("x", default_catalogue(), [])


def test_cut_off_or_bad_json_raises():
    client, _ = fake_client(response('{"status": "ok"', stop="max_tokens"), response("not json"))
    agent = ClaudeAgent(client=client)
    with pytest.raises(AgentError):
        agent.compile("x", default_catalogue(), [])
    with pytest.raises(AgentError):
        agent.compile("x", default_catalogue(), [])


def test_only_text_after_a_fallback_counts():
    declined = block("text", "partial answer from the first model")
    switch = SimpleNamespace(type="fallback")
    client, _ = fake_client(response(make_rule().model_dump_json(), extra_blocks=(declined, switch)))
    assert ClaudeAgent(client=client).compile("x", default_catalogue(), []).status == "ok"


def test_research_resumes_paused_search():
    paused = SimpleNamespace(stop_reason="pause_turn", content=[block("text", "")])
    done = response("Aim for 7-9 hours.")
    client, messages = fake_client(paused, done)
    notes = ClaudeAgent(client=client).research("sleep better")
    assert notes == "Aim for 7-9 hours."
    assert len(messages.calls) == 2
    assert messages.calls[0]["tools"][0]["type"] == "web_search_20260209"
    assert messages.calls[1]["messages"][1]["role"] == "assistant"


def test_missing_key_is_unavailable(monkeypatch):
    monkeypatch.setattr(configs, "ANTHROPIC_API_KEY", None)
    with pytest.raises(AgentUnavailable):
        ClaudeAgent().compile("x", default_catalogue(), [])


def test_strict_schema_is_closed_and_fully_required():
    from goal_compiler.schema import DebriefText, Rule

    for model in (Rule, DebriefText, llm.SavedGoalChoice):
        schema = llm.strict_schema(model)
        assert schema["additionalProperties"] is False
        assert schema["required"] == list(schema["properties"])
    assert "title" in llm.strict_schema(Rule)["properties"]  # a field named "title" survives cleanup
