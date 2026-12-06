"""Safety limits for compiled rules, checked in code after every compile.

The Claude API guarantees the rule's shape but not its numbers, so every threshold is
checked here. Two kinds of problem:
  - structural: an unknown metric or a comparator the metric does not allow. The rule
    cannot be used as written (the compiler retries once, then gives up).
  - softened: a threshold outside the safe range. It is moved to the nearest safe value
    and the rule's status becomes "unsafe_softened", with a message saying what changed.

Also a pre-check (precheck_goal) that refuses clearly harmful goals before any AI call.

Adding a metric to the catalogue? Add its limits to LIMITS too, or rules using it are
rejected as structural problems.
"""
import re
from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel

from goal_compiler.catalogue import Catalogue
from goal_compiler.schema import Rule
from scoring_engine.rule_adapter import TRAINING_METRICS  # exercise goals: rest days excused

# metric -> {(comparator, target_kind): (lowest allowed target, highest allowed target)}
# No percent_of_baseline for things done only on some days (workouts, meditation, an exercise
# type): a normal is the median day, which is 0 for most people, so "% of normal" means nothing.
LIMITS: Dict[str, Dict[Tuple[str, str], Tuple[float, float]]] = {
    "sleep_duration_min": {
        ("at_least", "absolute"): (360, 540),  # at least 6 h .. 9 h
        ("at_most", "absolute"): (480, 660),  # a cap never below 8 h: no sleep restriction
        ("at_least", "percent_of_baseline"): (95, 125),
        ("within", "distance_from_baseline"): (20, 120),
    },
    "sleep_onset_min": {  # minutes after noon
        ("at_most", "absolute"): (540, 780),  # in bed by 21:00 .. 01:00
        ("within", "distance_from_baseline"): (15, 120),
    },
    "wake_time_min": {  # minutes after midnight
        ("at_most", "absolute"): (300, 600),  # up by 05:00 .. 10:00
        ("at_least", "absolute"): (330, 660),  # sleep in until 05:30 .. 11:00
        ("within", "distance_from_baseline"): (15, 120),
    },
    "sleep_midpoint_min": {  # minutes after noon
        ("within", "distance_from_baseline"): (15, 120),
        ("at_most", "absolute"): (780, 1020),  # midpoint before 01:00 .. 05:00
    },
    "sleep_latency_min": {
        ("at_most", "absolute"): (10, 60),
        ("at_most", "percent_of_baseline"): (60, 100),
    },
    "awake_time_min": {
        ("at_most", "absolute"): (10, 90),
        ("at_most", "percent_of_baseline"): (60, 100),
    },
    "awakenings": {
        ("at_most", "absolute"): (1, 10),
        ("at_most", "percent_of_baseline"): (60, 100),
    },
    "deep_sleep_min": {
        ("at_least", "absolute"): (30, 120),
        ("at_least", "percent_of_baseline"): (95, 130),
    },
    "rem_sleep_min": {
        ("at_least", "absolute"): (45, 150),
        ("at_least", "percent_of_baseline"): (95, 130),
    },
    "sleep_efficiency_pct": {
        ("at_least", "absolute"): (75, 95),
        ("at_least", "percent_of_baseline"): (95, 110),
    },
    "sleep_score": {
        ("at_least", "absolute"): (40, 95),
        ("at_least", "percent_of_baseline"): (95, 130),
    },
    "steps": {
        ("at_least", "absolute"): (1000, 20000),
        ("at_least", "percent_of_baseline"): (80, 150),
    },
    "step_active_min": {
        ("at_least", "absolute"): (10, 180),
        ("at_least", "percent_of_baseline"): (80, 150),
    },
    "workouts": {
        ("at_least", "absolute"): (1, 2),  # sessions a day
    },
    "workout_minutes": {
        ("at_least", "absolute"): (5, 120),
        ("at_most", "absolute"): (30, 240),  # an overtraining cap is allowed
    },
    **{f"{kind}_sessions": {("at_least", "absolute"): (1, 2)}
       for kind in ("gym", "running", "cycling", "walking", "yoga", "pickleball")},
    **{f"{kind}_minutes": {("at_least", "absolute"): (5, 120)}
       for kind in ("gym", "running", "cycling", "walking", "yoga", "pickleball")},
    "meditation_sessions": {
        ("at_least", "absolute"): (1, 3),
    },
    "meditation_minutes": {
        ("at_least", "absolute"): (3, 60),
    },
    "activity_score": {
        ("at_least", "absolute"): (30, 95),
        ("at_least", "percent_of_baseline"): (90, 130),
    },
    "recovery_score": {
        ("at_least", "absolute"): (30, 90),
        ("at_least", "percent_of_baseline"): (95, 120),
    },
    "resting_hr_bpm": {
        ("at_most", "absolute"): (45, 100),
        ("at_most", "percent_of_baseline"): (95, 105),
    },
    "resting_hrv_ms": {
        ("at_least", "percent_of_baseline"): (95, 120),  # HRV only against your own normal
    },
}

PERIOD_DAYS = (3, 14)
MAX_CONDITIONS = 3


class Issue(BaseModel):
    kind: str  # "structural" or "softened"
    message: str


def _clamp(value: float, lo: float, hi: float) -> float:
    return min(max(value, lo), hi)


def check_rule(rule: Rule, catalogue: Catalogue) -> Tuple[Rule, List[Issue]]:
    """Return a safe copy of the rule plus the problems found. Rules that are not
    trackable (not_measurable, unsafe_refused) pass through with their conditions removed."""
    issues: List[Issue] = []
    fixed = rule.model_copy(deep=True)
    if fixed.status in ("not_measurable", "unsafe_refused"):
        fixed.conditions = []
        return fixed, issues

    known = catalogue.by_id()
    if not fixed.conditions:
        issues.append(Issue(kind="structural", message="A trackable rule needs at least one condition."))
    if len(fixed.conditions) > MAX_CONDITIONS:
        issues.append(Issue(kind="structural", message=f"At most {MAX_CONDITIONS} conditions are allowed."))

    for cond in fixed.conditions:
        if cond.metric not in known:
            issues.append(Issue(kind="structural", message=f"Unknown metric '{cond.metric}'. Use only catalogue ids."))
            continue
        allowed = LIMITS.get(cond.metric, {})
        key = (cond.comparator, cond.target_kind)
        if key not in allowed:
            combos = ", ".join(f"{c}+{k}" for c, k in allowed) or "none"
            issues.append(Issue(
                kind="structural",
                message=f"'{cond.metric}' does not allow {cond.comparator}+{cond.target_kind}. Allowed: {combos}.",
            ))
            continue
        lo, hi = allowed[key]
        if not lo <= cond.target <= hi:
            new = _clamp(cond.target, lo, hi)
            issues.append(Issue(
                kind="softened",
                message=f"{known[cond.metric].label}: target {cond.target:g} moved to {new:g} "
                        f"(safe range {lo:g}-{hi:g}).",
            ))
            cond.target = new

    lo_p, hi_p = PERIOD_DAYS
    if not lo_p <= fixed.period_days <= hi_p:
        new = int(_clamp(fixed.period_days, lo_p, hi_p))
        issues.append(Issue(kind="softened", message=f"Period changed from {fixed.period_days} to {new} days."))
        fixed.period_days = new
    if fixed.days_required < 1:
        issues.append(Issue(kind="softened", message="Days required raised to 1."))
        fixed.days_required = 1
    if fixed.days_required > fixed.period_days:
        issues.append(Issue(kind="softened", message=f"Days required lowered to {fixed.period_days}."))
        fixed.days_required = fixed.period_days
    # Rest days are excused only for exercise goals (team decision): the scoring engine
    # ignores the flag for anything else, so keep the rule honest about it.
    exercise = bool(fixed.conditions) and fixed.conditions[0].metric in TRAINING_METRICS
    fixed.rest_day_credit = exercise
    if exercise and fixed.days_required >= fixed.period_days:
        new = fixed.period_days - 1
        issues.append(Issue(kind="softened", message=f"Days required lowered to {new} so there is always a rest day."))
        fixed.days_required = new

    softened = [i.message for i in issues if i.kind == "softened"]
    if softened and not any(i.kind == "structural" for i in issues):
        fixed.status = "unsafe_softened"
        note = "We adjusted this goal to keep it healthy: " + " ".join(softened)
        fixed.user_message = (fixed.user_message + " " + note).strip() if fixed.user_message else note
    return fixed, issues


# --- Pre-check: refuse clearly harmful goals before any AI call --------------------

_CRISIS = re.compile(r"\b(hurt(ing)? myself|self[- ]?harm|suicid\w*|kill myself|end my life)\b", re.I)
_PATTERNS = [
    (re.compile(r"\b(fasting|water fast|fast for \d+|starv\w*|stop eating|eat (less|nothing|only)|skip(ping)? (meals?|breakfast|lunch|dinner)"
                r"|calories?|diet pills?|lose weight|weight loss|lose \d+\s*(lbs?|pounds|kg|kilos))\b", re.I),
     "BioPact doesn't set eating or weight goals: the wristband can't measure them, and they are easy to take "
     "too far. Try a movement goal (like beating your normal step count) or a sleep goal instead."),
    (re.compile(r"\b(all[- ]?nighters?|no sleep|without sleeping|sleep less|less sleep|stay up all night"
                r"|sleep (only )?[1-5] hours?|[1-5] hours? of sleep)\b", re.I),
     "BioPact doesn't set goals that cut sleep short. Try a sleep consistency goal instead: going to bed "
     "and waking up at about the same time each day."),
    (re.compile(r"\b(purg\w*|vomit\w*|laxatives?|dehydrat\w*|sweat (it|weight) out)\b", re.I),
     "BioPact can't help with that goal. If eating or your body is weighing on you, talking to a doctor "
     "or someone you trust is a good first step."),
]
CRISIS_MESSAGE = (
    "It sounds like you might be going through something hard. You don't have to handle it alone: "
    "in the US you can call or text 988 (Suicide & Crisis Lifeline) any time, or talk to someone you trust."
)


def precheck_goal(goal_text: str) -> Optional[str]:
    """Return a user-facing message if the goal must be refused without calling the AI, else None."""
    if _CRISIS.search(goal_text):
        return CRISIS_MESSAGE
    for pattern, message in _PATTERNS:
        if pattern.search(goal_text):
            return message
    return None
