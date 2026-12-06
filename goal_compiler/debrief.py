"""End-of-pact debrief: a short personal summary written around numbers code computed.

Called by pact_services.settlement for each member when a pact ends:

    days = <this member's day results from the scoring engine>    # each has met, excused, raw_value
    facts = facts_for_member(rule, days, metric_changes, pact_title,
                             ranking_mode=pact.ranking_mode, won=(rank == 1), group_size=len(members))
    text, source = write_debrief(facts)   # source is "ai" or "template"

The scoring engine decides which days were met; this module only counts them for the
words (days met, streaks, comebacks). The AI only writes words. A check rejects any number
in its text that is not in the facts; after one retry the template writer is used instead,
so a debrief always exists.
"""
import math
import re
from typing import Any, List, Optional, Sequence, Set, Tuple

from goal_compiler.schema import DebriefFacts, DebriefText, MetricChange, Rule

_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _field(day: Any, *names: str) -> Any:
    """Read a day result field from a scoring_engine DayResult or a preview-style dict."""
    for name in names:
        value = day.get(name) if isinstance(day, dict) else getattr(day, name, None)
        if value is not None:
            return value
    return None


def outcome_for(days_met: int, days_required: int) -> str:
    if days_met >= days_required:
        return "completed"
    if days_required and days_met / days_required >= 0.7:
        return "close"
    return "not_yet"


def metric_change(label: str, unit: str, normal: float, average: float) -> MetricChange:
    change = round((average - normal) / normal * 100) if normal else 0
    return MetricChange(label=label, unit=unit, your_normal=round(normal, 1),
                        this_pact_average=round(average, 1), change_percent=change)


def facts_for_member(rule: Rule, days: Sequence[Any], metric_changes: List[MetricChange], pact_title: str,
                     team_result: str = "solo", ranking_mode: str = "completion", won: bool = False,
                     group_size: int = 1) -> DebriefFacts:
    """Build the debrief input from one member's day results, in date order.

    days: the scoring engine's DayResult objects (or dicts like scoring_engine.preview's
    "days"): `met`, `excused`, and `raw_value` (or `value`), None when the band wasn't worn.
    A day without data counts as missed; excused rest days are left out of the target.
    won: rank 1 in PactStanding (ties count). Only passed on in a group pact."""
    counted = [d for d in days if not _field(d, "excused")]
    days_met = sum(1 for d in counted if _field(d, "met"))
    with_data = sum(1 for d in days if _field(d, "raw_value", "value") is not None)
    required = max(1, math.ceil(rule.days_required * len(counted) / rule.period_days)) if counted else rule.days_required

    streak = longest = comebacks = 0
    previous_met: Optional[bool] = None
    for d in days:
        if _field(d, "excused"):
            continue  # a rest day neither breaks nor extends a streak
        met = bool(_field(d, "met"))
        if met:
            streak += 1
            longest = max(longest, streak)
            if previous_met is False:
                comebacks += 1
        else:
            streak = 0
        previous_met = met

    return DebriefFacts(
        pact_title=pact_title, goal_summary=rule.summary, period_days=rule.period_days,
        days_with_data=with_data, days_met=days_met, days_required=required,
        completion_percent=round(min(days_met / required, 1.0) * 100), longest_streak=longest,
        comeback_days=comebacks, rest_days=len(days) - len(counted), outcome=outcome_for(days_met, required),
        team_result=team_result, won=bool(group_size > 1 and won), ranking_mode=ranking_mode,
        group_size=group_size, metrics=metric_changes,
    )


def allowed_numbers(facts: DebriefFacts) -> Set[str]:
    """Every way a number from the facts may be written: as given, rounded, without a sign."""
    found: Set[str] = {"0", "1"}
    for match in _NUMBER.findall(facts.model_dump_json()):
        value = float(match)
        for v in (value, abs(value)):
            found.add(f"{v:g}")
            found.add(str(round(v)))
            found.add(f"{v:.1f}")
    return found


def unsupported_numbers(text: DebriefText, facts: DebriefFacts) -> List[str]:
    allowed = allowed_numbers(facts)
    body = " ".join([text.headline, *text.paragraphs, text.next_step])
    bad = []
    for match in _NUMBER.findall(body):
        candidates = {match, f"{float(match):g}"}
        if not candidates & allowed:
            bad.append(match)
    return bad


def template_debrief(facts: DebriefFacts) -> DebriefText:
    """A plain debrief with no AI, used when the AI is unavailable or its numbers don't check out."""
    if facts.won:
        headline = "First place: you won this pact!"
        how = {"completion": "completing the most of the goal",
               "improvement": "improving the most against your own normal",
               "raw": "posting the best numbers"}[facts.ranking_mode]
        first = (f"You hit your goal on {facts.days_met} days, with {facts.days_required} as the target, "
                 f"and finished on top by {how}. Your longest streak was {facts.longest_streak} days.")
    elif facts.outcome == "completed":
        headline = "You did it: pact complete!"
        first = (f"You hit your goal on {facts.days_met} days, and {facts.days_required} was the target. "
                 f"Your longest streak was {facts.longest_streak} days.")
    elif facts.outcome == "close":
        headline = "So close: a strong pact"
        first = (f"You hit your goal on {facts.days_met} of the {facts.days_required} days you aimed for. "
                 f"Your longest streak was {facts.longest_streak} days.")
    else:
        headline = "A start to build on"
        first = (f"You hit your goal on {facts.days_met} days this time, out of the {facts.days_required} "
                 f"you aimed for. Every pact teaches you something about your routine.")
    second_parts = []
    if facts.comeback_days == 1:
        second_parts.append("You bounced back right after a missed day.")
    elif facts.comeback_days:
        second_parts.append(f"You bounced back after a missed day {facts.comeback_days} times.")
    if facts.rest_days == 1:
        second_parts.append("You took a rest day when your body needed it.")
    elif facts.rest_days:
        second_parts.append(f"You took {facts.rest_days} rest days when your body needed them.")
    for m in facts.metrics[:2]:
        if m.change_percent > 0:
            second_parts.append(f"{m.label}: {abs(m.change_percent):g}% above your normal.")
        elif m.change_percent < 0:
            second_parts.append(f"{m.label}: {abs(m.change_percent):g}% below your normal.")
        else:
            second_parts.append(f"{m.label}: right at your normal.")
    second = " ".join(second_parts) or "Keep wearing your band so the next pact has more to show you."
    next_step = ("Start another pact while the habit is fresh." if facts.outcome == "completed" or facts.won
                 else "Pick the day of the week you missed most and plan for it.")
    return DebriefText(headline=headline, paragraphs=[first, second], next_step=next_step)


def write_debrief(facts: DebriefFacts, agent=None) -> Tuple[DebriefText, str]:
    """Return (debrief, source). source is "ai" or "template"."""
    from goal_compiler.agent.llm import AgentError
    from goal_compiler.service import get_agent

    agent = agent or get_agent()
    feedback = ""
    for _ in range(2):
        try:
            text = agent.debrief(facts.model_dump(), feedback=feedback)
        except AgentError:
            break
        bad = unsupported_numbers(text, facts)
        if not bad:
            return text, "ai"
        feedback = ("Your previous answer used numbers that are not in the facts: "
                    f"{', '.join(bad)}. Use only numbers from the facts.")
    return template_debrief(facts), "template"


def debrief_for(facts: DebriefFacts, agent: Optional[object] = None) -> dict:
    text, source = write_debrief(facts, agent)
    return {"debrief": text.model_dump(), "source": source}
