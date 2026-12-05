"""The only code that calls the Claude API.

Four narrow calls, no agent framework:
  compile     goal text -> Rule (schema-checked JSON)                 CLAUDE_MODEL
  pick_saved  is this goal the same as a saved one? -> id or none    CLAUDE_FAST_MODEL
  research    optional web search for an unusual goal -> short notes CLAUDE_MODEL
  debrief     computed facts -> DebriefText (schema-checked JSON)    CLAUDE_MODEL

Schema-checked calls send a JSON schema in output_config.format and validate the reply
with Pydantic. Web search and schema-checked output can't share one request (search
results carry citations, which the API rejects alongside a format), so research is its
own call that returns plain notes.

Calls on CLAUDE_MODEL opt into server-side fallbacks: if the model declines, the API
re-runs the request on Anthropic's recommended fallback model.

Tests and demos can replace the agent with any object that has the same four methods
(see goal_compiler.service.set_agent).
"""
import copy
from typing import Any, Dict, List, Optional, Tuple, Type

import anthropic
from pydantic import BaseModel, ValidationError

import configs
from goal_compiler.agent import prompts
from goal_compiler.catalogue import Catalogue
from goal_compiler.schema import DebriefText, Rule

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOKENS = 8000
_UNSUPPORTED_KEYS = {
    "title", "default", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
    "multipleOf", "minLength", "maxLength", "minItems", "maxItems", "pattern",
}


class AgentError(Exception):
    """The call failed or returned something unusable."""


class AgentUnavailable(AgentError):
    """No API key, a rejected key, rate limits, or no network. Shown to users as 'try again later'."""


class AgentRefused(AgentError):
    """The model declined the request (stop_reason == 'refusal')."""


class SavedGoalChoice(BaseModel):
    match_id: str  # the id of a saved goal, or "none"


def strict_schema(model: Type[BaseModel]) -> Dict[str, Any]:
    """A Pydantic model's JSON schema in the form structured outputs accept: every object
    closed (additionalProperties false), every property required, no numeric/length limits."""
    schema = copy.deepcopy(model.model_json_schema())

    def fix(node):
        if isinstance(node, list):
            for item in node:
                fix(item)
            return
        if not isinstance(node, dict):
            return
        for key in list(node):
            if key in _UNSUPPORTED_KEYS:
                del node[key]
        if node.get("type") == "object":
            props = node.get("properties", {})
            node["additionalProperties"] = False
            node["required"] = list(props)
            for sub in props.values():
                fix(sub)
        if "$defs" in node:
            for sub in node["$defs"].values():
                fix(sub)
        for key in ("items", "anyOf", "allOf", "prefixItems"):
            if key in node:
                fix(node[key])

    fix(schema)
    return schema


def final_text(response) -> str:
    """Text of the answer. If a fallback happened, only text after the last switch counts."""
    blocks = list(response.content)
    last_fallback = max((i for i, b in enumerate(blocks) if getattr(b, "type", "") == "fallback"), default=-1)
    return "".join(b.text for b in blocks[last_fallback + 1:] if getattr(b, "type", "") == "text")


class ClaudeAgent:
    def __init__(self, client: Optional[anthropic.Anthropic] = None, model: Optional[str] = None,
                 fast_model: Optional[str] = None):
        self._client_obj = client
        self.model = model or configs.CLAUDE_MODEL
        self.fast_model = fast_model or configs.CLAUDE_FAST_MODEL

    @property
    def model_name(self) -> str:
        return self.model

    # --- plumbing -------------------------------------------------------------------

    def _client(self) -> anthropic.Anthropic:
        if self._client_obj is None:
            if not configs.ANTHROPIC_API_KEY:
                raise AgentUnavailable("ANTHROPIC_API_KEY is not set in .env")
            self._client_obj = anthropic.Anthropic(api_key=configs.ANTHROPIC_API_KEY, max_retries=2, timeout=120)
        return self._client_obj

    def _create(self, *, model: str, use_fallbacks: bool, **kwargs):
        client = self._client()
        if use_fallbacks:
            kwargs.update(betas=[FALLBACK_BETA], fallbacks="default")
        try:
            return client.beta.messages.create(model=model, max_tokens=MAX_TOKENS, **kwargs)
        except anthropic.AuthenticationError as e:
            raise AgentUnavailable("the Claude API key was rejected") from e
        except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError) as e:
            raise AgentUnavailable("the Claude API is busy or unreachable") from e
        except anthropic.APIStatusError as e:
            raise AgentError(f"Claude API error {e.status_code}") from e

    def _structured(self, *, model: str, system: str, user: str, output: Type[BaseModel],
                    effort: str, use_fallbacks: bool):
        response = self._create(
            model=model, use_fallbacks=use_fallbacks, system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"format": {"type": "json_schema", "schema": strict_schema(output)}, "effort": effort},
        )
        if response.stop_reason == "refusal":
            raise AgentRefused("the model declined this request")
        if response.stop_reason == "max_tokens":
            raise AgentError("the answer was cut off")
        try:
            return output.model_validate_json(final_text(response))
        except ValidationError as e:
            raise AgentError("the answer did not match the expected format") from e

    # --- the four calls ---------------------------------------------------------------

    def compile(self, goal_text: str, catalogue: Catalogue, notes: List[str]) -> Rule:
        return self._structured(
            model=self.model, system=prompts.compile_system(catalogue),
            user=prompts.compile_user(goal_text, notes), output=Rule, effort="medium", use_fallbacks=True,
        )

    def pick_saved(self, goal_text: str, candidates: List[Tuple[int, str]]) -> Optional[int]:
        if not candidates:
            return None
        choice = self._structured(
            model=self.fast_model, system=prompts.PICK_SAVED_SYSTEM,
            user=prompts.pick_saved_user(goal_text, candidates), output=SavedGoalChoice,
            effort="low", use_fallbacks=False,  # Haiku has no server-side fallback
        )
        valid = {cid for cid, _ in candidates}
        try:
            picked = int(choice.match_id.strip())
        except ValueError:
            return None
        return picked if picked in valid else None

    def research(self, goal_text: str) -> str:
        messages: List[Dict[str, Any]] = [{"role": "user", "content": f"Goal: {goal_text.strip()}"}]
        # Search results are long (about $0.10 per research call at 3 searches), so keep it to 2.
        tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 2,
                  "allowed_domains": prompts.RESEARCH_DOMAINS}]
        response = None
        for _ in range(3):  # a server-side search loop can pause; resume it at most twice
            response = self._create(model=self.model, use_fallbacks=True, system=prompts.RESEARCH_SYSTEM,
                                    messages=messages, tools=tools, output_config={"effort": "low"})
            if response.stop_reason != "pause_turn":
                break
            messages = messages[:1] + [{"role": "assistant", "content": response.content}]
        if response is None or response.stop_reason == "refusal":
            raise AgentRefused("the model declined to research this goal")
        return final_text(response).strip()[:2000]

    def debrief(self, facts: Dict, feedback: str = "") -> DebriefText:
        user = prompts.debrief_user(facts)
        if feedback:
            user += "\n\n" + feedback
        return self._structured(
            model=self.model, system=prompts.DEBRIEF_SYSTEM, user=user, output=DebriefText,
            effort="low", use_fallbacks=True,
        )
