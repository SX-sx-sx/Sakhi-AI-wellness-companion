from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Iterable, List, Optional

from .schemas import UserState


def _score_energy(v: str) -> float:
    v = (v or "").lower()
    return {"low": 0.2, "ok": 0.6, "high": 1.0}.get(v, 0.6)


def _score_sleep(v: str) -> float:
    v = (v or "").lower()
    return {"poor": 0.2, "ok": 0.6, "great": 1.0}.get(v, 0.6)


def _score_stress(v: str) -> float:
    v = (v or "").lower()
    return {"high": 0.2, "med": 0.6, "low": 1.0}.get(v, 0.6)


def _score_cramps(v: str) -> float:
    v = (v or "").lower()
    return {"high": 0.2, "moderate": 0.45, "mild": 0.7, "none": 1.0}.get(v, 1.0)


def _score_bleeding(v: str) -> float:
    v = (v or "").lower()
    return {"heavy": 0.2, "medium": 0.5, "light": 0.75, "none": 1.0}.get(v, 1.0)


def readiness_score(state: UserState) -> float:
    # Simple average of the key daily signals.
    scores = [
        _score_energy(state.energy),
        _score_sleep(state.sleep),
        _score_stress(state.stress),
        _score_cramps(state.cramps),
        _score_bleeding(state.bleeding),
    ]
    return sum(scores) / max(len(scores), 1)


@dataclass(frozen=True)
class TrendSummary:
    days: int
    avg_readiness: float
    last_readiness: float
    trend: str  # "up" | "down" | "flat"
    last_categories: List[str]


def summarize(states: Iterable[UserState], days: int = 14) -> TrendSummary:
    items = list(states)[: max(days, 1)]
    if not items:
        return TrendSummary(days=0, avg_readiness=0.6, last_readiness=0.6, trend="flat", last_categories=[])

    rs = [readiness_score(s) for s in items]
    avg = sum(rs) / len(rs)
    last = rs[0]

    # Compare last 3 vs previous 3 when available.
    if len(rs) >= 6:
        a = sum(rs[:3]) / 3
        b = sum(rs[3:6]) / 3
        delta = a - b
    elif len(rs) >= 2:
        delta = rs[0] - rs[-1]
    else:
        delta = 0.0

    trend = "up" if delta > 0.06 else "down" if delta < -0.06 else "flat"
    cats = []
    for s in items[:5]:
        # Using goal_hint/preference as a proxy for previous suggestions is unreliable,
        # but we keep this list in case future versions persist "last workout category".
        if s.preference:
            cats.append(s.preference.lower().strip())

    return TrendSummary(days=len(items), avg_readiness=avg, last_readiness=last, trend=trend, last_categories=cats)


def states_from_records(records: Iterable, *, dedupe_by_date: bool = True) -> List[UserState]:
    """
    Convert check-in rows into UserState objects.
    Accepts any record with a state_json field.
    """
    out: List[UserState] = []
    seen_dates = set()
    for rec in records:
        payload = getattr(rec, "state_json", None)
        if not payload:
            continue
        if dedupe_by_date:
            d = getattr(rec, "checkin_date", None)
            if d and d in seen_dates:
                continue
        try:
            out.append(UserState(**json.loads(payload)))
            if dedupe_by_date:
                d = getattr(rec, "checkin_date", None)
                if d:
                    seen_dates.add(d)
        except Exception:
            continue
    return out


