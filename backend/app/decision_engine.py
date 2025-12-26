from typing import Iterable, List, Optional, Tuple

from .exercise_catalog import CATALOG, Exercise
from .schemas import ActivityOption, FeedbackPayload, PlanBlock, SessionPlan, Suggestion, UserState
from .strength_plan import build_strength_session_plan
from .trends import TrendSummary, summarize


def _intensity_rank(v: str) -> int:
    v = (v or "").lower()
    return {"very low": 0, "low": 1, "moderate": 2, "high": 3}.get(v, 1)


def _cap_intensity(target: str, cap: str) -> str:
    return target if _intensity_rank(target) <= _intensity_rank(cap) else cap


def _pick_duration(ex: Exercise, time_cap: int) -> int:
    # Aim for default, but keep within both the exercise bounds and user's time.
    t = min(ex.default_duration_min, max(time_cap, 1))
    t = max(ex.min_duration_min, min(ex.max_duration_min, t))
    return min(time_cap, t) if time_cap else t


def _build_session_plan(ex: Exercise, total_min: int, state: Optional[UserState] = None) -> Optional[SessionPlan]:
    """
    Produce a simple warmup/main/cooldown plan. This is intentionally lightweight
    (hackathon-friendly) and stays non-medical.
    """
    total = max(3, int(total_min or 0))
    if total < 5:
        return SessionPlan(total_min=total, blocks=[PlanBlock(name="main", duration_min=total, steps=[ex.name])])

    warm = max(3, min(5, round(total * 0.2)))
    cool = max(2, min(5, round(total * 0.15)))
    main = max(3, total - warm - cool)

    def block(name: str, minutes: int, steps: List[str]) -> PlanBlock:
        return PlanBlock(name=name, duration_min=int(minutes), steps=steps)

    # Per-exercise templates for better “session builder” feel.
    templates: dict = {
        "breath_box": (
            [block("main", total, ["Inhale 4s · hold 4s · exhale 4s · hold 4s", "Repeat calmly for the full time."])],
        ),
        "breath_478": (
            [block("main", total, ["Inhale 4s · hold 7s · exhale 8s", "Repeat calmly for the full time."])],
        ),
        "nsdr_short": (
            [block("main", total, ["Get comfortable (sitting or lying down).", "Slow, easy breathing—let your body soften."])],
        ),
        "pmr": (
            [
                block(
                    "main",
                    total,
                    [
                        "Gently tense then relax: hands/arms, shoulders, face, core, legs.",
                        "Move slowly—comfort over intensity.",
                    ],
                )
            ],
        ),
        "walk_easy": (
            [
                block("warmup", warm, ["Easy pace—should feel effortless."]),
                block("main", main, ["Steady relaxed walk (talk test: you can speak in full sentences)."]),
                block("cooldown", cool, ["Slow down and breathe deeply for the last minutes."]),
            ],
        ),
        "walk_brisk": (
            [
                block("warmup", warm, ["Easy pace for 2–5 minutes."]),
                block("main", main, ["Brisk pace (talk test: short phrases feel OK)."]),
                block("cooldown", cool, ["Slow down—shake out shoulders/arms."]),
            ],
        ),
        "cycle_easy": (
            [
                block("warmup", warm, ["Easy spin (low resistance)."]),
                block("main", main, ["Comfortable steady pace—keep breathing smooth."]),
                block("cooldown", cool, ["Ease off resistance and slow down."]),
            ],
        ),
        "intervals_low_impact": (
            [
                block("warmup", warm, ["Easy marching/step-touch, then a few slightly faster bursts."]),
                block("main", main, ["Repeat: 30s brisk + 60s easy (adjust to comfort)."]),
                block("cooldown", cool, ["Slow walk in place + gentle shoulder rolls."]),
            ],
        ),
        "dance_flow": (
            [
                block("warmup", warm, ["Put on 1 song—start with easy sways and step-touches."]),
                block("main", main, ["2–3 songs of light dance/flow—keep it fun and breathable."]),
                block("cooldown", cool, ["Slow your movement and stretch calves/hips briefly."]),
            ],
        ),
        "dance_cardio": (
            [
                block("warmup", warm, ["1–2 minutes easy step-touch + shoulder rolls."]),
                block("main", main, ["Follow a simple dance combo (or freestyle). Keep it light and joyful."]),
                block("cooldown", cool, ["Slow sway + 3 deep breaths."]),
            ],
        ),
        "swim_easy": (
            [
                block("warmup", warm, ["Easy laps or aqua-walk to warm up."]),
                block("main", main, ["Comfortable steady swim. Rest as needed—smooth breathing."]),
                block("cooldown", cool, ["Very easy lap + gentle shoulder circles."]),
            ],
        ),
        "aqua_walk": (
            [
                block("main", total, ["Walk in the shallow end at an easy pace.", "Optional: add gentle arm swings."]),
            ],
        ),
        "balance_basics": (
            [
                block("warmup", warm, ["Ankle circles + slow weight shifts."]),
                block("main", main, ["Single-leg stand (hold a wall if needed), then heel-to-toe walk."]),
                block("cooldown", cool, ["Easy breathing + gentle calf stretch."]),
            ],
        ),
    }

    if ex.id in templates:
        blocks = list(templates[ex.id][0])
        return SessionPlan(total_min=total, blocks=blocks)

    # Generic templates by category.
    if ex.category == "strength":
        if state is not None:
            return build_strength_session_plan(total, state, focus_hint=ex.focus)
        return SessionPlan(
            total_min=total,
            blocks=[
                block("warmup", warm, ["30–60s easy marching", "Gentle hip/shoulder circles"]),
                block(
                    "main",
                    main,
                    [
                        "Do a comfortable circuit (repeat 2–3x):",
                        "- 8–10 squats or sit-to-stands",
                        "- 8–10 push-ups (wall/elevated ok)",
                        "- 10 glute bridges",
                        "- 20s plank (or dead bug)",
                        "Rest as needed—smooth form over speed.",
                    ],
                ),
                block("cooldown", cool, ["Slow breathing + light stretching for hips/chest."]),
            ],
        )

    if ex.category == "aerobic":
        return SessionPlan(
            total_min=total,
            blocks=[
                block("warmup", warm, ["Easy pace—get warm gradually."]),
                block("main", main, ["Steady pace you can sustain comfortably (talk test)."]),
                block("cooldown", cool, ["Slow down gradually + deep breaths."]),
            ],
        )

    if ex.category in ("mobility", "balance", "skill"):
        return SessionPlan(
            total_min=total,
            blocks=[
                block("warmup", warm, ["Slow breathing + gentle joint circles."]),
                block("main", main, [f"Focus: {ex.focus}", "Move slowly and stop if anything feels sharp."]),
                block("cooldown", cool, ["Easy breathing + one comfortable stretch."]),
            ],
        )

    if ex.category == "recovery":
        return SessionPlan(
            total_min=total,
            blocks=[
                block("main", total, [ex.name, "Keep it easy—this should feel calming."]),
            ],
        )

    return None


def _adjust_intensity_from_feedback(cap: str, recent_feedback: Optional[Iterable[FeedbackPayload]]) -> str:
    """
    Use recent subjective feedback to be more conservative when needed.
    This never overrides symptom-based safety (i.e., it can only reduce intensity).
    """
    if not recent_feedback:
        return cap
    items = list(recent_feedback)[:5]
    if not items:
        return cap

    # If recent workouts were too hard or caused pain, reduce cap.
    hard = sum(1 for f in items[:3] if (f.perceived_effort or "").lower() == "high")
    pain = sum(1 for f in items[:3] if (f.pain_after or "").lower() not in ("", "none"))
    if pain >= 1:
        return "low" if _intensity_rank(cap) > _intensity_rank("low") else cap
    if hard >= 2:
        return "low" if _intensity_rank(cap) > _intensity_rank("low") else cap
    return cap


def _matches_context(ex: Exercise, location: str, equipment: str) -> bool:
    loc = (location or "").lower()
    eq = (equipment or "").lower()
    has_mat = "mat" in eq
    has_band = "band" in eq
    has_db = "dumb" in eq or "db" in eq
    has_bike = "bike" in eq or "cycle" in eq
    at_gym = "gym" in loc or "studio" in loc or "club" in loc
    outside = any(k in loc for k in ("out", "outside", "park", "trail", "nature", "track", "court", "field"))
    at_pool = any(k in loc for k in ("pool", "swim", "water", "lake", "ocean", "beach"))

    # location check
    if "any" not in ex.locations:
        if at_pool and "pool" not in ex.locations:
            return False
        if outside and "outside" not in ex.locations:
            return False
        if at_gym and "gym" not in ex.locations:
            return False
        if (not outside and not at_gym and not at_pool) and "home" not in ex.locations and "any" not in ex.locations:
            return False

    # equipment check (exercise can accept multiple options; any match is ok)
    if "none" in ex.equipment:
        return True
    if "mat" in ex.equipment and has_mat:
        return True
    if "band" in ex.equipment and has_band:
        return True
    if "dumbbells" in ex.equipment and has_db:
        return True
    if "bike" in ex.equipment and has_bike:
        return True
    if "gym" in ex.equipment and at_gym:
        return True
    return False


def _contra_flagged(ex: Exercise, state: UserState) -> bool:
    cramps = (state.cramps or "").lower()
    bleeding = (state.bleeding or "").lower()
    injuries = [i.lower().strip() for i in (state.injury_flags or []) if i]

    if "bleeding_heavy" in ex.contraindications and bleeding == "heavy":
        return True
    if "bleeding_medium" in ex.contraindications and bleeding == "medium":
        return True
    if "cramps_high" in ex.contraindications and cramps == "high":
        return True
    if "cramps_moderate" in ex.contraindications and cramps == "moderate":
        return True
    for inj in injuries:
        if inj and f"injury_{inj}" in ex.contraindications:
            return True
        # heuristic mapping
        if "knee" in inj and "injury_knee" in ex.contraindications:
            return True
        if ("back" in inj or "spine" in inj) and "injury_back" in ex.contraindications:
            return True
        if ("shoulder" in inj or "neck" in inj) and "injury_shoulder" in ex.contraindications:
            return True
    return False


def _goal_tags(goal: str, preference: str) -> Tuple[List[str], List[str]]:
    g = (goal or "").lower()
    p = (preference or "").lower()
    want: List[str] = []
    avoid: List[str] = []

    if any(k in g for k in ("calm", "relax", "stress", "sleep", "anx")):
        want += ["calming"]
        avoid += ["energizing"]
    if any(k in g for k in ("energy", "energ", "wake", "motivation")):
        want += ["energizing"]
    if any(k in g for k in ("strength", "strong", "tone")):
        want += ["strength"]
    if any(k in g for k in ("mobility", "flex", "stiff", "sore")):
        want += ["mobility"]
    if "dance" in p:
        want += ["fun"]
    if "gentle" in p:
        want += ["joint-friendly", "calming"]
    if "pilates" in p:
        want += ["core", "posture", "joint-friendly"]
    if "mobility" in p:
        want += ["mobility", "joint-friendly"]
    if "recovery" in p:
        want += ["calming", "recovery"]
    if "cardio" in p or "hiit" in p:
        want += ["energizing"]
    if "boxing" in p:
        want += ["energizing"]
    if "swim" in p:
        want += ["joint-friendly"]
    return want, avoid


def _goal_modalities(goal: str, preference: str) -> List[str]:
    """
    Infer desired top-level modalities from free-text goal + preference.
    Mirrors the schema in backend/workout.schema.json (cardio/resistance/flexibility/mobility/neuromotor).
    """
    g = (goal or "").lower()
    p = (preference or "").lower()
    want = set()

    if any(k in g for k in ("cardio", "aerobic", "endurance", "stamina", "run", "walk", "swim", "cycle", "dance")):
        want.add("cardio")
    if any(k in g for k in ("strength", "strong", "tone", "muscle", "lift", "weights")):
        want.add("resistance")
    if any(k in g for k in ("stretch", "flex", "flexibility")):
        want.add("flexibility")
    if any(k in g for k in ("mobility", "stiff", "tight", "range of motion")):
        want.add("mobility")
    if any(k in g for k in ("balance", "coord", "agility", "skill", "tai chi", "qigong")):
        want.add("neuromotor")

    # Preferences can also imply modalities.
    if "dance" in p:
        want.update({"cardio", "neuromotor"})
    if "yoga" in p:
        want.update({"mobility", "flexibility", "neuromotor"})
    if "pilates" in p:
        want.update({"resistance", "mobility"})
    if "strength" in p:
        want.add("resistance")
    if "cardio" in p or "hiit" in p:
        want.add("cardio")
    if "boxing" in p:
        want.update({"cardio", "neuromotor"})
    if "swim" in p:
        want.add("cardio")
    if "mobility" in p:
        want.update({"mobility", "flexibility"})
    if "recovery" in p:
        want.update({"mobility", "flexibility"})

    return sorted(want)


def decide_activity(
    state: UserState,
    history: Optional[Iterable[UserState]] = None,
    recent_suggestion_ids: Optional[List[str]] = None,
    recent_feedback: Optional[Iterable[FeedbackPayload]] = None,
) -> Suggestion:
    """
    Recommendation engine v2:
    - deterministic scoring
    - uses current user state + optional recent history summary
    - selects from a broader exercise catalog
    """
    time_cap = int(state.time_available_min or 20)
    location = state.location or ""
    equipment = state.equipment or ""

    trend: TrendSummary = summarize(list(history or []), days=14)

    # Safety intensity cap
    cramps = (state.cramps or "").lower()
    bleeding = (state.bleeding or "").lower()
    stress = (state.stress or "").lower()
    sleep = (state.sleep or "").lower()
    energy = (state.energy or "").lower()
    soreness = (state.soreness or "").lower()
    motivation = (state.motivation or "").lower()

    cap = "high"
    if bleeding == "heavy" or cramps in ("moderate", "high"):
        cap = "low"
    if stress == "high":
        cap = "low"
    if sleep == "poor" and energy == "low":
        cap = "low"
    # Soreness is a strong “readiness” signal — keep intensity conservative.
    if soreness in ("high",):
        cap = "low"
    if soreness in ("moderate",) and _intensity_rank(cap) > _intensity_rank("moderate"):
        cap = "moderate"
    if state.injury_flags:
        cap = "moderate" if _intensity_rank(cap) > _intensity_rank("moderate") else cap

    cap = _adjust_intensity_from_feedback(cap, recent_feedback)

    # Target intensity based on readiness.
    r = trend.last_readiness if trend.days else 0.6
    target = "high" if r >= 0.78 else "moderate" if r >= 0.62 else "low"
    target = _cap_intensity(target, cap)
    # Low motivation: bias toward an easier target (better adherence, less friction).
    if motivation in ("low", "none") and target == "high":
        target = "moderate"
    if motivation in ("low", "none") and target == "moderate":
        target = "low"

    want_tags, avoid_tags = _goal_tags(state.goal_hint, state.preference)
    want_modalities = _goal_modalities(state.goal_hint, state.preference)
    injury_text = " ".join([i.lower() for i in (state.injury_flags or []) if i])

    scored: List[Tuple[float, Exercise]] = []
    for ex in CATALOG:
        if _intensity_rank(ex.intensity) > _intensity_rank(cap):
            continue
        if time_cap and time_cap < ex.min_duration_min:
            continue
        if not _matches_context(ex, location, equipment):
            continue
        # Impact filtering (women-first safety): avoid high-impact options when symptoms suggest it.
        impact = getattr(ex, "impact_level", "low")
        if bleeding == "heavy" or cramps == "high":
            if impact in ("high", "moderate"):
                continue
        elif cramps == "moderate":
            if impact == "high":
                continue

        # Injury constraints: avoid exercises that load the flagged joint heavily.
        joints = set(getattr(ex, "joint_load_focus", set()) or [])
        if joints and injury_text:
            if ("knee" in injury_text or "knees" in injury_text) and "knees" in joints:
                continue
            if ("back" in injury_text or "spine" in injury_text) and "spine" in joints:
                continue
            if ("shoulder" in injury_text or "neck" in injury_text) and "shoulders" in joints:
                continue
            if "wrist" in injury_text and "wrists" in joints:
                continue
        if _contra_flagged(ex, state):
            continue

        score = 0.0
        # match target intensity
        if ex.intensity == target:
            score += 2.0
        elif _intensity_rank(ex.intensity) < _intensity_rank(target):
            score += 1.0

        # tags
        for t in want_tags:
            if t in ex.tags:
                score += 1.2
        for t in avoid_tags:
            if t in ex.tags:
                score -= 1.2

        # modality alignment (schema-based): cardio/resistance/flexibility/mobility/neuromotor
        ex_mods = set(getattr(ex, "primary_modalities", set()) or [])
        for m in want_modalities:
            if m in ex_mods:
                score += 1.0

        # Variety: avoid repeating the exact same suggestion if we have suggestion history.
        if recent_suggestion_ids:
            if ex.id in recent_suggestion_ids[:2]:
                score -= 0.9
            elif ex.id in recent_suggestion_ids[:5]:
                score -= 0.4

        # Session structure preference: short windows benefit from "interval/circuit"; longer windows from steady-state.
        sess = set(getattr(ex, "session_structure", set()) or [])
        if time_cap <= 15 and ("intervals" in sess or "hiit" in sess or "circuit" in sess):
            score += 0.25
        if time_cap >= 25 and "steady_state" in sess and ("cardio" in ex_mods):
            score += 0.15

        # tie-breakers
        if ex.category == "recovery" and target in ("low", "very low"):
            score += 0.3
        if "outdoors" in ex.tags and ("out" in (location or "").lower()):
            score += 0.2

        scored.append((score, ex))

    scored.sort(key=lambda x: x[0], reverse=True)

    # Fallbacks if catalog filters too aggressively
    def fallback_by_id(ex_id: str) -> Exercise:
        for e in CATALOG:
            if e.id == ex_id:
                return e
        return CATALOG[0]

    primary_ex = scored[0][1] if scored else fallback_by_id("yoga_gentle_flow")
    backup_ex = None
    for _, e in scored[1:]:
        if e.category != primary_ex.category:
            backup_ex = e
            break
    if not backup_ex:
        backup_ex = fallback_by_id("walk_easy")
    minimum_ex = fallback_by_id("breath_box")

    primary_duration = _pick_duration(primary_ex, time_cap)
    backup_duration = _pick_duration(backup_ex, time_cap)
    minimum_duration = min(10, max(3, min(time_cap, minimum_ex.default_duration_min)))

    primary = ActivityOption(
        id=primary_ex.id,
        activity=primary_ex.name,
        category=primary_ex.category,
        intensity=primary_ex.intensity,
        duration_min=primary_duration,
        focus=primary_ex.focus,
        classification=primary_ex.classification_record(),
    )
    backup = ActivityOption(
        id=backup_ex.id,
        activity=backup_ex.name,
        category=backup_ex.category,
        intensity=backup_ex.intensity,
        duration_min=backup_duration,
        focus=backup_ex.focus,
        classification=backup_ex.classification_record(),
    )
    minimum = ActivityOption(
        id=minimum_ex.id,
        activity=minimum_ex.name,
        category=minimum_ex.category,
        intensity=minimum_ex.intensity,
        duration_min=minimum_duration,
        focus=minimum_ex.focus,
        classification=minimum_ex.classification_record(),
    )

    why_bits = []
    if bleeding == "heavy" or cramps in ("moderate", "high"):
        why_bits.append("symptoms suggest keeping things low-impact")
    if sleep == "poor":
        why_bits.append("sleep is low so we avoid overreaching")
    if stress == "high":
        why_bits.append("stress is high so we prioritize calming movement")
    if trend.days:
        why_bits.append(f"recent readiness trend looks {trend.trend}")
    why = " + ".join(why_bits) if why_bits else "Chosen to match your time, energy, and goals today."

    # Evidence sources (lightweight, not exhaustive)
    evidence = [
        {"title": "WHO physical activity guidelines (general)", "url": "https://www.who.int/news-room/fact-sheets/detail/physical-activity"},
        {"title": "ACSM exercise recommendations (general)", "url": "https://www.acsm.org/education-resources/trending-topics-resources/physical-activity-guidelines"},
    ]

    session = _build_session_plan(primary_ex, primary_duration, state)
    return Suggestion(primary=primary, backup=backup, minimum=minimum, why=why, evidence=evidence, session=session)

