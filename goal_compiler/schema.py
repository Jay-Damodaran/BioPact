"""The rule format: the contract between goal_compiler, scoring_engine and pact_services.

Bilal owns this file. Jay's scoring engine reads rules in exactly this shape (only in
scoring_engine/rule_adapter.py), so change it only after telling Jay and Reyan.

A rule says which SensorBio metrics to check each day, what counts as success on a
day, and how many successful days a pact period needs. Every field is required (no
optional fields) because the Claude API fills this schema directly.

What a condition means (the scoring engine does all the checking and scoring):

    target_kind              comparator   the day succeeds when
    absolute                 at_least     value >= target
    absolute                 at_most      value <= target
    percent_of_baseline      at_least     value >= normal * target / 100
    percent_of_baseline      at_most      value <= normal * target / 100
    distance_from_baseline   within       |value - normal| <= target

A day succeeds when every condition succeeds. "normal" is the person's own baseline.
The first condition's metric is the primary one (improvement and raw ranking use it).
A day without data counts as missed. Team decisions on scoring: DECISIONS.md.
"""
from typing import List, Literal

from pydantic import BaseModel, Field

Status = Literal["ok", "not_measurable", "unsafe_softened", "unsafe_refused"]
Category = Literal["sleep", "movement", "recovery", "stress"]
Comparator = Literal["at_least", "at_most", "within"]
TargetKind = Literal["absolute", "percent_of_baseline", "distance_from_baseline"]


class Condition(BaseModel):
    """One check on one metric for one day."""

    metric: str = Field(description="A metric id from the metric catalogue, e.g. 'steps'.")
    comparator: Comparator = Field(description="at_least, at_most, or within (within only with distance_from_baseline).")
    target_kind: TargetKind = Field(
        description="absolute: target is in the metric's unit. percent_of_baseline: target is a percent of the "
        "person's normal (110 = 10% above normal). distance_from_baseline: target is the allowed distance "
        "from the person's normal, in the metric's unit."
    )
    target: float = Field(description="The number the comparator uses, interpreted according to target_kind.")


class Rule(BaseModel):
    """A compiled goal. Produced by goal_compiler, evaluated by scoring_engine."""

    status: Status = Field(
        description="ok: trackable as written. not_measurable: the wristband cannot track it. "
        "unsafe_softened: trackable after making it safer. unsafe_refused: not a goal BioPact will track."
    )
    category: Category = Field(description="The kind of goal. Used for matchmaking and for picking sponsor rewards.")
    title: str = Field(description="A short name for the pact, at most 6 words, e.g. 'Consistent bedtime'.")
    summary: str = Field(description="One plain-English sentence saying what counts as a successful day.")
    conditions: List[Condition] = Field(description="All must hold on a day. Empty unless status is ok or unsafe_softened.")
    days_required: int = Field(description="Successful days needed per period, e.g. 5.")
    period_days: int = Field(description="Length of one period in days, usually 7.")
    rest_day_credit: bool = Field(
        description="True only for exercise goals (workouts, workout or activity minutes, sessions of an "
        "exercise type): a low-recovery day when the goal was missed is excused, i.e. left out of the target. "
        "False for every other goal, including steps and sleep."
    )
    user_message: str = Field(
        description="For not_measurable or unsafe statuses, a short kind explanation and the closest "
        "measurable alternative. Empty string when status is ok."
    )

    def metrics_used(self) -> List[str]:
        return sorted({c.metric for c in self.conditions})

    @property
    def trackable(self) -> bool:
        return self.status in ("ok", "unsafe_softened") and bool(self.conditions)


# How first place is decided in a pact. The pact creator picks one (Pact.ranking_mode);
# the scoring engine ranks members with it.
RankingMode = Literal["completion", "improvement", "raw"]
RANKING_MODES = {
    "completion": ("Most of the goal done", "Whoever completes the most of the goal wins."),
    "improvement": ("Biggest improvement", "Whoever improves most against their own normal wins, "
                                           "so a beginner can beat an athlete."),
    "raw": ("Best numbers", "Whoever has the best actual numbers wins."),
}


# --- Debrief contract ----------------------------------------------------------------
# pact_services.settlement builds DebriefFacts for one member at the end of a pact (the
# helper debrief.facts_for_member does most of it, from the scoring engine's day results)
# and gets DebriefText back. All numbers are computed by code; the AI only writes words.

class MetricChange(BaseModel):
    label: str  # e.g. "Steps"
    unit: str
    your_normal: float  # the person's own baseline
    this_pact_average: float
    change_percent: int  # (average - normal) / normal * 100, rounded to a whole number


class DebriefFacts(BaseModel):
    pact_title: str
    goal_summary: str
    period_days: int
    days_with_data: int
    days_met: int
    days_required: int
    completion_percent: int  # 0-100
    longest_streak: int
    comeback_days: int
    rest_days: int  # low-recovery days excused by the scoring engine
    outcome: Literal["completed", "close", "not_yet"]
    team_result: Literal["team_won", "team_missed", "solo"]
    won: bool = False  # rank 1 in a group pact (PactStanding; ties count). Lower ranks are never passed in.
    ranking_mode: RankingMode = "completion"  # how first place was decided
    group_size: int = 1
    metrics: List[MetricChange]  # only this person's own numbers, never other people's


class DebriefText(BaseModel):
    headline: str = Field(description="At most 10 words.")
    paragraphs: List[str] = Field(description="Two short paragraphs.")
    next_step: str = Field(description="One sentence: one small, specific thing to try next.")
