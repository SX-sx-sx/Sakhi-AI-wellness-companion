from __future__ import annotations

import hashlib
from typing import Iterable, List, Optional, Sequence, Set

from .schemas import PlanBlock, SessionPlan, UserState
from .strength_directory import PATTERN_POOLS_GYM, PATTERN_POOLS_HOME


def _stable_pick(options: Sequence[str], seed: str) -> Optional[str]:
    if not options:
        return None
    h = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    idx = int(h[:8], 16) % len(options)
    return options[idx]


def _stable_take(options: Sequence[str], seed: str, k: int = 3) -> List[str]:
    if not options or k <= 0:
        return []
    h = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    start = int(h[:8], 16) % len(options)
    out: List[str] = []
    for i in range(min(k, len(options))):
        out.append(options[(start + i) % len(options)])
    return out


def _has_flag(flags: Optional[Iterable[str]], key: str) -> bool:
    if not flags:
        return False
    k = key.lower()
    return any(k in (f or "").lower() for f in flags)


def _safe_filter_for_injuries(options: Sequence[str], injury_flags: Optional[Iterable[str]]) -> List[str]:
    """
    Very lightweight filters to avoid obviously risky selections.
    This is not medical logic; it just avoids common high-load movements when user flags pain/injury.
    """
    if not options:
        return []
    if not injury_flags:
        return list(options)

    knee = _has_flag(injury_flags, "knee")
    back = _has_flag(injury_flags, "back")
    shoulder = _has_flag(injury_flags, "shoulder")
    wrist = _has_flag(injury_flags, "wrist")
    ankle = _has_flag(injury_flags, "ankle")
    hip = _has_flag(injury_flags, "hip")

    out: List[str] = []
    for name in options:
        n = (name or "").lower()
        if knee and any(k in n for k in ("squat", "lunge", "jump", "leg press", "step up", "stairs")):
            continue
        if ankle and any(k in n for k in ("jump", "run", "lunge")):
            continue
        if hip and any(k in n for k in ("deep squat", "lunge")):
            continue
        if back and any(k in n for k in ("deadlift", "good morning", "row")):
            continue
        if shoulder and any(k in n for k in ("overhead", "press", "dip", "pull-up", "chin-up")):
            continue
        if wrist and any(k in n for k in ("push-up", "dip", "plank")):
            continue
        out.append(name)

    # Never return empty; if everything was filtered, fall back to the original list.
    return out or list(options)


def _sets_for_time(total_min: int) -> int:
    if total_min <= 15:
        return 2
    if total_min <= 30:
        return 3
    return 4


def build_strength_session_plan(total_min: int, state: UserState, focus_hint: Optional[str] = None) -> SessionPlan:
    """
    Build a strength session plan made of recognizable gym/home movements.
    Output is compatible with the frontend session renderer.
    """
    total = max(12, int(total_min or 0))
    warm = 5 if total >= 20 else 4
    cool = 4 if total >= 20 else 3
    main = max(6, total - warm - cool)

    loc = (state.location or "").lower()
    at_gym = any(k in loc for k in ("gym", "studio"))
    pools = PATTERN_POOLS_GYM if at_gym else PATTERN_POOLS_HOME

    injury_flags = state.injury_flags
    sets = _sets_for_time(total)

    # Present a few options per fundamental movement (so the user can pick what fits their body/equipment).
    squat_opts = _stable_take(
        _safe_filter_for_injuries(pools["squat"], injury_flags),
        f"{state.user_id}|squat|{loc}",
        k=3,
    )
    hinge_opts = _stable_take(
        _safe_filter_for_injuries(pools["hinge"], injury_flags),
        f"{state.user_id}|hinge|{loc}",
        k=3,
    )
    push_opts = _stable_take(
        _safe_filter_for_injuries(pools["push"], injury_flags),
        f"{state.user_id}|push|{loc}",
        k=3,
    )
    pull_opts = _stable_take(
        _safe_filter_for_injuries(pools["pull"], injury_flags),
        f"{state.user_id}|pull|{loc}",
        k=3,
    )
    core_opts = _stable_take(
        _safe_filter_for_injuries(pools["core"], injury_flags),
        f"{state.user_id}|core|{loc}",
        k=2,
    )

    # Optional accessories when time allows (and based on focus).
    focus = (focus_hint or state.goal_hint or state.preference or "").lower()
    want_arms = any(k in focus for k in ("arms", "upper", "push", "pull", "toning"))
    want_glutes = any(k in focus for k in ("glute", "lower", "legs", "hips"))
    acc: List[str] = []
    if total >= 25 and want_arms:
        acc.extend(
            _stable_take(
                _safe_filter_for_injuries(pools["accessory_arms"], injury_flags),
                f"{state.user_id}|arms|{loc}",
                k=2,
            )
        )
    if total >= 25 and want_glutes:
        acc.extend(
            _stable_take(
                _safe_filter_for_injuries(pools["accessory_glutes"], injury_flags),
                f"{state.user_id}|glutes|{loc}",
                k=2,
            )
        )

    # Build human-readable steps.
    rep_range = "6–10 reps" if at_gym else "8–12 reps"
    rest = "60–90s rest" if total >= 20 else "45–60s rest"

    warm_steps = [
        "4–5 min easy warm-up (treadmill incline walk, bike, or rowing machine)."
        if at_gym
        else "4–5 min easy warm-up (marching in place + gentle joint circles).",
        "1 light warm-up set for the first main movement (very easy weight).",
    ]

    main_steps: List[str] = []
    main_steps.append(f"Do {sets} sets each ({rep_range}) · {rest}:")
    if squat_opts:
        main_steps.append(f"- Squat pattern: {' / '.join(squat_opts)}")
    if hinge_opts:
        main_steps.append(f"- Hinge pattern: {' / '.join(hinge_opts)}")
    if push_opts:
        main_steps.append(f"- Push: {' / '.join(push_opts)}")
    if pull_opts:
        main_steps.append(f"- Pull: {' / '.join(pull_opts)}")
    if core_opts:
        main_steps.append(f"- Core finisher: {' / '.join(core_opts)}")
    if acc:
        main_steps.append(f"- Optional accessories (if time): {' / '.join(acc)}")
    main_steps.append("Keep form clean; stop if anything feels sharp.")

    cool_steps = [
        "2–3 min easy cooldown pace.",
        "Light stretch: hips, chest, and upper back.",
        "Hydrate and note how it felt (easy / ok / hard).",
    ]

    blocks = [
        PlanBlock(name="warmup", duration_min=warm, steps=warm_steps),
        PlanBlock(name="main", duration_min=main, steps=main_steps),
        PlanBlock(name="cooldown", duration_min=cool, steps=cool_steps),
    ]
    return SessionPlan(total_min=total, blocks=blocks)


