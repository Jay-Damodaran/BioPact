"""The goal compiler pipeline, and the functions other modules call.

Public functions (other modules use only these):
    compile_goal(goal_text, research=False) -> CompileResult
    get_rule(rule_id, session=None) -> Rule | None   Reyan's pact creation (the scoring engine reads GoalRule itself)
    approve(rule_id) / reject(rule_id, reason)
    list_saved(approved_only=True)
    seed_saved_rules()                         loads the demo rules once

compile_goal steps:
    1. precheck: clearly harmful goals are refused before any AI call
    2. saved rule for exactly this goal (normalized text) that nobody rejected -> reuse
    3. a cheap model checks whether a saved, approved goal means the same thing -> reuse
    4. optional web research for unusual goals
    5. compile with Claude -> Rule
    6. safety limits in code; one retry if the rule is structurally wrong
    7. save with user_approved = None (the user tests it on past data, then approves or rejects)
"""
import json
import re
from pathlib import Path
from typing import List, Literal, Optional

from pydantic import BaseModel

from DB.goal_DB.models import GoalRule
from goal_compiler import store
from goal_compiler.agent.llm import AgentError, AgentRefused, ClaudeAgent
from goal_compiler.catalogue import Catalogue, default_catalogue
from goal_compiler.safety import check_rule, precheck_goal
from goal_compiler.schema import Rule

MAX_GOAL_LENGTH = 300
SEED_FILE = Path(__file__).resolve().parent / "agent" / "seed_rules.json"

_agent = None


def get_agent():
    global _agent
    if _agent is None:
        _agent = ClaudeAgent()
    return _agent


def set_agent(agent) -> None:
    """Swap in another agent (tests use a fake; demos could use a recorded one)."""
    global _agent
    _agent = agent


class CompileResult(BaseModel):
    rule_id: Optional[int]
    goal_text: str
    rule: Rule
    source: Literal["saved", "saved_match", "compiled", "precheck"]
    user_approved: Optional[bool]
    issues: List[str]


_FILLER = re.compile(r"^(i\s+(really\s+)?(want|would like|wanna|need|plan|hope)\s+to|i'?d like to|i will|i'll|"
                     r"help me|my goal is to|goal:|please)\s+")


def normalize_goal(text: str) -> str:
    t = text.lower().strip()
    t = re.sub(r"[^\w\s']", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    for _ in range(2):
        t = _FILLER.sub("", t).strip()
    return t


def _refused(message: str) -> Rule:
    return Rule(status="unsafe_refused", category="recovery", title="Not a BioPact goal", summary="",
                conditions=[], days_required=1, period_days=7, rest_day_credit=False, user_message=message)


def _not_measurable(message: str) -> Rule:
    return Rule(status="not_measurable", category="recovery", title="Can't track this yet", summary="",
                conditions=[], days_required=1, period_days=7, rest_day_credit=False, user_message=message)


def _result(row: GoalRule, source: str, issues: Optional[List[str]] = None) -> CompileResult:
    return CompileResult(rule_id=row.id, goal_text=row.goal_text, rule=store.rule_of(row), source=source,
                         user_approved=row.user_approved, issues=issues or [])


def compile_goal(goal_text: str, research: bool = False, agent=None,
                 catalogue: Optional[Catalogue] = None) -> CompileResult:
    """Turn a goal in plain words into a saved rule. Raises ValueError for empty/too long text
    and AgentUnavailable when the Claude API can't be reached."""
    text = (goal_text or "").strip()
    if not text:
        raise ValueError("Type a goal first.")
    if len(text) > MAX_GOAL_LENGTH:
        raise ValueError(f"Keep the goal under {MAX_GOAL_LENGTH} characters.")
    normalized = normalize_goal(text) or text.lower()
    catalogue = catalogue or default_catalogue()

    # 1. precheck
    refusal = precheck_goal(text)
    if refusal:
        row = store.save_rule(text, normalized, _refused(refusal))
        return _result(row, "precheck")

    # 2. exact saved rule
    row = store.find_reusable(normalized)
    if row is not None:
        return _result(row, "saved")

    agent = agent or get_agent()

    # 3. a saved, approved goal that means the same thing
    seen = set()
    candidates = []
    for r in store.list_rows(approved_only=True, limit=100):
        if r.normalized_text not in seen and r.measurable:
            seen.add(r.normalized_text)
            candidates.append((r.id, r.goal_text))
    if candidates:
        try:
            match_id = agent.pick_saved(text, candidates[:60])
        except AgentError:
            match_id = None  # matching is an optimisation; compile instead
        if match_id is not None:
            matched = store.get_row(match_id)
            if matched is not None:
                alias = store.save_rule(text, normalized, store.rule_of(matched), user_approved=None)
                return _result(alias, "saved_match")

    # 4. optional research, plus what users disliked about earlier rules for this goal
    notes = store.rejection_notes(normalized)
    if research:
        try:
            notes.append("Research notes from health sources: " + agent.research(text))
        except AgentError:
            pass  # research is optional

    # 5 + 6. compile, check, retry once if structurally wrong
    issues: List[str] = []
    try:
        rule = agent.compile(text, catalogue, notes)
        fixed, found = check_rule(rule, catalogue)
        if any(i.kind == "structural" for i in found):
            problems = "Problems with your previous answer: " + " ".join(i.message for i in found)
            rule = agent.compile(text, catalogue, notes + [problems])
            fixed, found = check_rule(rule, catalogue)
        if any(i.kind == "structural" for i in found):
            fixed = _not_measurable(
                "We couldn't turn this into something the wristband can track. Try a goal about "
                "sleep timing, sleep length, steps, workouts or recovery."
            )
        issues = [i.message for i in found]
    except AgentRefused:
        fixed = _refused("BioPact can't turn this into a goal. Try a goal about sleep, movement or recovery.")

    # 7. save, waiting for the user's approval
    row = store.save_rule(text, normalized, fixed)
    return _result(row, "compiled", issues)


def get_rule(rule_id: int, session=None) -> Optional[Rule]:
    """The saved rule, or None if there is none (or its JSON isn't a valid rule).
    pact_services can pass its own session so the read happens inside its transaction."""
    row = store.get_row(rule_id, session=session)
    return store.rule_of(row) if row else None


def get_saved(rule_id: int) -> Optional[CompileResult]:
    row = store.get_row(rule_id)
    return _result(row, "saved") if row else None


def approve(rule_id: int) -> Optional[CompileResult]:
    row = store.set_approval(rule_id, True)
    return _result(row, "saved") if row else None


def reject(rule_id: int, reason: str = "") -> Optional[CompileResult]:
    row = store.set_approval(rule_id, False, reason.strip()[:500])
    return _result(row, "saved") if row else None


def list_saved(approved_only: bool = True, limit: int = 100) -> List[CompileResult]:
    return [_result(r, "saved") for r in store.list_rows(approved_only=approved_only, limit=limit)]


def seed_saved_rules(path: Path = SEED_FILE) -> int:
    """Load the pre-approved demo rules (idempotent). Returns how many were added."""
    added = 0
    for item in json.loads(path.read_text())["rules"]:
        normalized = normalize_goal(item["goal_text"])
        if store.find_reusable(normalized) is not None:
            continue
        rule = Rule.model_validate(item["rule"])
        fixed, issues = check_rule(rule, default_catalogue())
        if issues:
            raise ValueError(f"Seed rule '{item['goal_text']}' breaks the safety limits: {issues}")
        store.save_rule(item["goal_text"], normalized, fixed, user_approved=True)
        added += 1
    return added
