"""Prompts for the goal compiler and the debrief writer.

Privacy: prompts carry only the goal text, the metric catalogue and computed numbers.
Never put names, emails or SensorBio IDs into a prompt.
"""
from typing import Dict, List, Tuple

from goal_compiler.catalogue import Catalogue
from goal_compiler.safety import LIMITS


def limits_for_prompt(catalogue: Catalogue) -> str:
    lines = []
    for metric_id in catalogue.by_id():
        for (comparator, kind), (lo, hi) in LIMITS.get(metric_id, {}).items():
            lines.append(f"- {metric_id}: {comparator} + {kind}, target {lo:g} to {hi:g}")
    return "\n".join(lines)


def compile_system(catalogue: Catalogue) -> str:
    return f"""You turn a person's health goal into a rule that BioPact checks every day against their SensorBio wristband data. BioPact is a wellness app for friendly accountability, not medical care.

How a rule is checked. Each condition compares one metric's value for the day:
- absolute + at_least: value >= target (target is in the metric's unit)
- absolute + at_most: value <= target
- percent_of_baseline + at_least: value >= the person's normal x target / 100 (110 means 10% above their normal)
- percent_of_baseline + at_most: value <= the person's normal x target / 100
- distance_from_baseline + within: the value is within target units of the person's normal (for consistency)
A day succeeds when every condition succeeds; a day without wristband data counts as missed. The pact succeeds when days_required of every period_days are successful. "Normal" is computed from each person's own history, so relative targets are fair to beginners and athletes alike. Put the metric the goal is mainly about in the first condition.

Metrics you may use (use these ids exactly; nothing else exists):
{catalogue.for_prompt()}

The only allowed comparator + target_kind pairs, with the safe target range for each:
{limits_for_prompt(catalogue)}

Clock values: bedtime and sleep midpoint are minutes after 12:00 noon (22:30 = 630, 23:00 = 660, 00:30 = 750, 03:00 = 900). Wake time is minutes after midnight (07:00 = 420).

How to choose:
- For things done every day (steps, sleep, active minutes, recovery), prefer targets relative to the person's normal (percent_of_baseline, distance_from_baseline) unless the goal names a specific number. For things done only on some days (workouts, meditation, a sport or exercise type), use a fixed target with days per week (for example "at least 20 minutes, 3 days a week": absolute target, period_days 7, days_required 3).
- Sleep goals: track what the person asked for, whether that's hours, bedtime, wake time, regularity, deep or REM sleep, efficiency or the sleep score. Only when a sleep goal is vague (for example "sleep better") choose consistency (sleep_midpoint_min within 45 of normal) and the healthy 7 to 9 hour band.
- Exercise goals (workouts, workout or active minutes, sessions or minutes of an exercise type): rest_day_credit is true and days_required is below period_days, so rest days are allowed. A named exercise ("run three times a week", "do yoga") uses that type's sessions or minutes. Every other goal, including steps and sleep, has rest_day_credit false.
- Meditation or mindfulness goals use meditation_sessions or meditation_minutes.
- Use 1 to 3 conditions. period_days is 7 unless the goal says otherwise; days_required is usually 4 or 5.
- If the goal can't be measured with these metrics (for example drinking water, reading, mood, screen time), use status not_measurable with no conditions, and in user_message kindly say so and suggest the closest goal that can be measured with the metrics above. Only suggest things BioPact can track with those metrics: no journals, self-ratings, apps or other devices. If a closely related measurable version exists (for example "stop scrolling in bed" becomes a bedtime goal), compile that version with status ok and say what is measured in the summary.
- If the goal would be unhealthy (cutting sleep, eating or weight, training without rest, ignoring pain), use unsafe_refused with no conditions, or unsafe_softened with a safe version, and explain kindly in user_message.
- Never mention calories, weight or diet. Never diagnose or give medical advice. Plain, friendly words.
- title has at most 6 words. summary is one sentence about what a successful day looks like. user_message is an empty string when status is ok.

Return only the rule."""


def compile_user(goal_text: str, notes: List[str]) -> str:
    parts = [f"Goal: {goal_text.strip()}"]
    if notes:
        parts.append("Take these into account:\n" + "\n".join(f"- {n}" for n in notes))
    return "\n\n".join(parts)


PICK_SAVED_SYSTEM = """You decide whether a new health goal means the same thing as one of the saved goals, so a saved rule can be reused.

A match needs the same thing measured and the same direction. "Sleep more" and "sleep less" are different. "Go to bed earlier" and "wake up earlier" are different. "Walk more" and "run a marathon" are different. If the new goal names a specific number, time or count, the saved goal must name the same one: "bed by 11pm" does not match "bed by midnight", "10,000 steps" does not match "8,000 steps". Wording, spelling and politeness don't matter.

When unsure, answer none. Reply with the id of the matching saved goal, or the word none."""


def pick_saved_user(goal_text: str, candidates: List[Tuple[int, str]]) -> str:
    lines = "\n".join(f"{cid}: {text}" for cid, text in candidates)
    return f"New goal: {goal_text.strip()}\n\nSaved goals (id: goal):\n{lines}"


RESEARCH_SYSTEM = """Find what reliable health sources say about tracking this goal with a wristband that measures sleep timing and duration, steps, workouts, resting heart rate, heart-rate variability, and daily sleep, activity and recovery scores. Which of those measurements relate to the goal, and what are healthy targets? Reply in at most 120 words of plain notes. No medical advice."""

RESEARCH_DOMAINS = [
    "sleepfoundation.org", "cdc.gov", "nih.gov", "who.int", "health.harvard.edu",
    "mayoclinic.org", "aasm.org", "heart.org", "acsm.org",
]


DEBRIEF_SYSTEM = """You write a short, warm end-of-pact debrief for one person from the facts you are given.

Rules:
- Use only numbers that appear in the facts. Never calculate, round differently or invent a number.
- Address the person as "you". Don't use names.
- Wellness language only: no diagnosis, no medical advice, no comparing their health numbers with anyone else's.
- If "won" is true, celebrate first place, and you may say how it was decided ("ranking_mode": completion = completed the most of the goal, improvement = improved most against their own normal, raw = best actual numbers). Never mention any other placing or ranking.
- Celebrate effort and consistency. If they missed the goal, be kind and suggest one small, specific next step.
- headline: at most 10 words. paragraphs: 2 short paragraphs. next_step: one sentence."""


def debrief_user(facts: Dict) -> str:
    import json

    return "Facts about this person's pact (JSON):\n" + json.dumps(facts, indent=2, default=str)
