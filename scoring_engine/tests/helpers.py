"""Builders for rules (Bilal's JSON format) and specs used across scoring tests."""
from scoring_engine.spec import Comparator, Condition, ScoringSpec, TargetKind


def rule(*conditions, days_required=7, period_days=7, rest_day_credit=False, status="ok") -> dict:
    return {"status": status, "category": "sleep", "title": "t", "summary": "s", "user_message": "",
            "conditions": list(conditions), "days_required": days_required,
            "period_days": period_days, "rest_day_credit": rest_day_credit}


def cond(metric, comparator="at_least", target=1.0, kind="absolute") -> dict:
    return {"metric": metric, "comparator": comparator, "target_kind": kind, "target": target}


def spec(*conditions: Condition, **kwargs) -> ScoringSpec:
    return ScoringSpec(conditions=tuple(conditions), **kwargs)


def at_least(metric, target, kind=TargetKind.ABSOLUTE) -> Condition:
    return Condition(metric, Comparator.AT_LEAST, kind, target)


def at_most(metric, target, kind=TargetKind.ABSOLUTE) -> Condition:
    return Condition(metric, Comparator.AT_MOST, kind, target)


def within(metric, target) -> Condition:
    return Condition(metric, Comparator.WITHIN, TargetKind.DISTANCE_FROM_BASELINE, target)
