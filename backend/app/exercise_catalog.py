from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Iterable, List, Optional, Set, Tuple


INTENSITIES = ("very low", "low", "moderate", "high")
MET_CATEGORIES = ("light", "moderate", "vigorous")
EQUIPMENT_LEVELS = ("none", "minimal", "portable", "gym_standard", "specialized")
SKILL_LEVELS = ("beginner", "intermediate", "advanced")
IMPACT_LEVELS = ("none", "low", "moderate", "high")
BALANCE_LEVELS = ("low", "moderate", "high")

PRIMARY_MODALITIES = ("cardio", "resistance", "flexibility", "mobility", "neuromotor", "hybrid")
ENERGY_SYSTEMS = ("aerobic", "anaerobic_alactic", "anaerobic_lactic")
SESSION_STRUCTURES = (
    "steady_state",
    "intervals",
    "hiit",
    "circuit",
    "emom",
    "amrap",
    "strength_sets",
    "flow",
    "class_format",
)

LOCATION_TAGS = (
    "home_small_space",
    "home_with_equipment",
    "gym",
    "studio",
    "outdoor_urban",
    "outdoor_nature",
    "pool",
    "field_or_court",
    "workplace",
    "travel",
    "virtual",
)

MOVEMENT_PATTERNS = (
    "squat",
    "hinge",
    "lunge",
    "push_horizontal",
    "push_vertical",
    "pull_horizontal",
    "pull_vertical",
    "rotation",
    "anti_rotation",
    "carry",
    "jump",
    "land",
    "crawl",
    "run",
    "walk",
    "cycle",
    "row",
    "swim",
    "strike",
    "throw",
)

MUSCLE_GROUPS = (
    "quads",
    "hamstrings",
    "glutes",
    "calves",
    "hip_flexors",
    "core",
    "lower_back",
    "chest",
    "upper_back",
    "shoulders",
    "biceps",
    "triceps",
    "forearms",
    "full_body",
)

JOINT_LOAD_FOCUS = ("knees", "hips", "ankles", "shoulders", "spine", "wrists")


@dataclass(frozen=True)
class Exercise:
    """
    Lightweight exercise definition for a rule-first recommendation engine.

    NOTE: This is not medical advice. These are generic movement options meant for
    comfort-first daily suggestions.
    """

    id: str
    name: str
    category: str  # e.g. "mobility","strength","aerobic","recovery","skill","balance"
    intensity: str  # one of INTENSITIES
    default_duration_min: int
    min_duration_min: int
    max_duration_min: int
    focus: str
    tags: Set[str] = field(default_factory=set)
    locations: Set[str] = field(default_factory=lambda: {"any"})  # engine matching: "home","outside","gym","pool","any"
    equipment: Set[str] = field(default_factory=lambda: {"none"})  # engine matching: "none","mat","band","dumbbells","bike","rope","gym"
    contraindications: Set[str] = field(default_factory=set)  # e.g. "cramps_high","bleeding_heavy","injury_knee"

    # --- Universal classification (best-effort) ---
    # These fields map to backend/workout.schema.json and enable richer search + personalization.
    # Not all fields are populated for every exercise yet; defaults are inferred in _ex().
    primary_modalities: Set[str] = field(default_factory=set)
    met_value: Optional[float] = None
    met_category: Optional[str] = None  # "light"|"moderate"|"vigorous"
    rpe_range: Optional[Tuple[int, int]] = None  # [1..10, 1..10]
    heart_rate_zone: Optional[str] = None  # "zone1".."zone5" (optional)
    percent_1rm_range: Optional[Tuple[float, float]] = None  # [0..100, 0..100] (optional)
    energy_system_bias: Set[str] = field(default_factory=set)  # ENERGY_SYSTEMS
    equipment_level: str = "none"  # EQUIPMENT_LEVELS
    equipment_items: Set[str] = field(default_factory=set)
    location_tags: Set[str] = field(default_factory=set)  # LOCATION_TAGS
    movement_patterns: Set[str] = field(default_factory=set)  # MOVEMENT_PATTERNS
    muscle_groups: Set[str] = field(default_factory=set)  # MUSCLE_GROUPS
    impact_level: str = "low"  # IMPACT_LEVELS
    joint_load_focus: Set[str] = field(default_factory=set)  # JOINT_LOAD_FOCUS
    skill_level: str = "beginner"  # SKILL_LEVELS
    balance_requirement: str = "low"  # BALANCE_LEVELS
    session_structure: Set[str] = field(default_factory=set)  # SESSION_STRUCTURES
    compound_or_isolation: str = "mixed"  # "compound"|"isolation"|"mixed"
    kinetic_chain: str = "mixed"  # "open"|"closed"|"mixed"
    population_tags: Set[str] = field(default_factory=set)
    source_reference: Optional[str] = None

    def classification_record(self) -> dict:
        """
        Return a universal classification record (matches backend/workout.schema.json shape).
        This is safe to expose to an LLM or future UI for explainability/search.
        """
        record = {
            "id": self.id,
            "name": self.name,
            "primary_modalities": sorted(self.primary_modalities),
            "intensity": {
                "met_value": self.met_value,
                "met_category": self.met_category,
                "rpe_range": list(self.rpe_range) if self.rpe_range else None,
                "heart_rate_zone": self.heart_rate_zone,
                "percent_1rm_range": list(self.percent_1rm_range) if self.percent_1rm_range else None,
            },
            "energy_system_bias": sorted(self.energy_system_bias),
            "equipment": {
                "equipment_level": self.equipment_level,
                "equipment_items": sorted(self.equipment_items),
            },
            "location": sorted(self.location_tags),
            "movement_patterns": sorted(self.movement_patterns),
            "muscle_groups": sorted(self.muscle_groups),
            "biomechanics": {
                "compound_or_isolation": self.compound_or_isolation,
                "kinetic_chain": self.kinetic_chain,
            },
            "impact_profile": {
                "impact_level": self.impact_level,
                "joint_load_focus": sorted(self.joint_load_focus),
            },
            "skill_and_accessibility": {
                "skill_level": self.skill_level,
                "balance_requirement": self.balance_requirement,
            },
            "population_tags": sorted(self.population_tags),
            "contraindications": sorted(self.contraindications),
            "session_structure": sorted(self.session_structure),
            "typical_duration_minutes": [self.min_duration_min, self.max_duration_min],
            "source_reference": self.source_reference,
        }
        # Prune null/empty values so the output validates against JSON Schema (no nulls for typed fields).
        record["intensity"] = {k: v for k, v in (record.get("intensity") or {}).items() if v is not None}
        if not record["intensity"]:
            record.pop("intensity", None)
        if not record.get("energy_system_bias"):
            record.pop("energy_system_bias", None)
        if not record.get("location"):
            record.pop("location", None)
        if not record.get("movement_patterns"):
            record.pop("movement_patterns", None)
        if not record.get("muscle_groups"):
            record.pop("muscle_groups", None)
        if not record.get("population_tags"):
            record.pop("population_tags", None)
        if not record.get("contraindications"):
            record.pop("contraindications", None)
        if not record.get("session_structure"):
            record.pop("session_structure", None)
        if not record.get("source_reference"):
            record.pop("source_reference", None)
        return record


def _ex(
    id: str,
    name: str,
    *,
    category: str,
    intensity: str,
    default: int,
    min_m: int,
    max_m: int,
    focus: str,
    tags: Optional[Iterable[str]] = None,
    locations: Optional[Iterable[str]] = None,
    equipment: Optional[Iterable[str]] = None,
    contraindications: Optional[Iterable[str]] = None,
    # classification (optional; inferred when omitted)
    primary_modalities: Optional[Iterable[str]] = None,
    met_value: Optional[float] = None,
    met_category: Optional[str] = None,
    rpe_range: Optional[Tuple[int, int]] = None,
    heart_rate_zone: Optional[str] = None,
    percent_1rm_range: Optional[Tuple[float, float]] = None,
    energy_system_bias: Optional[Iterable[str]] = None,
    equipment_level: Optional[str] = None,
    location_tags: Optional[Iterable[str]] = None,
    movement_patterns: Optional[Iterable[str]] = None,
    muscle_groups: Optional[Iterable[str]] = None,
    impact_level: Optional[str] = None,
    joint_load_focus: Optional[Iterable[str]] = None,
    skill_level: Optional[str] = None,
    balance_requirement: Optional[str] = None,
    session_structure: Optional[Iterable[str]] = None,
    compound_or_isolation: Optional[str] = None,
    kinetic_chain: Optional[str] = None,
    population_tags: Optional[Iterable[str]] = None,
    source_reference: Optional[str] = None,
) -> Exercise:
    tag_set = set(tags or [])
    loc_set = set(locations or ["any"])
    eq_set = set(equipment or ["none"])

    # ---- infer taxonomy defaults ----
    cat = (category or "").lower().strip()
    intensity_l = (intensity or "").lower().strip()

    modal_set = set(primary_modalities or [])
    if not modal_set:
        if cat == "aerobic":
            modal_set = {"cardio"}
        elif cat == "strength":
            modal_set = {"resistance"}
        elif cat == "mobility":
            modal_set = {"mobility", "flexibility"}
        elif cat in ("balance", "skill"):
            modal_set = {"neuromotor"}
        elif cat == "recovery":
            modal_set = {"neuromotor"}
        else:
            modal_set = {"hybrid"}

    met_cat = met_category
    if not met_cat:
        if intensity_l in ("very low", "low"):
            met_cat = "light"
        elif intensity_l == "moderate":
            met_cat = "moderate"
        elif intensity_l == "high":
            met_cat = "vigorous"

    eq_level = equipment_level
    if not eq_level:
        if "gym" in eq_set:
            eq_level = "gym_standard"
        elif any(x in eq_set for x in ("dumbbells", "bike", "kettlebell", "trx", "suspension")):
            eq_level = "portable"
        elif any(x in eq_set for x in ("mat", "band", "rope")):
            eq_level = "minimal"
        elif eq_set == {"none"}:
            eq_level = "none"
        else:
            eq_level = "specialized"

    loc_tags = set(location_tags or [])
    if not loc_tags:
        if "pool" in loc_set:
            loc_tags.add("pool")
        if "gym" in loc_set:
            loc_tags.add("gym")
        if "outside" in loc_set:
            loc_tags.add("outdoor_nature" if "outdoors" in tag_set else "outdoor_urban")
        if "home" in loc_set:
            loc_tags.add("home_with_equipment" if eq_level not in ("none", "minimal") else "home_small_space")
        # When nothing is specified, default to a small-space home-friendly assumption.
        if not loc_tags and "any" in loc_set:
            loc_tags.add("home_small_space")

    move_set = set(movement_patterns or [])
    if not move_set:
        # Simple inference for obvious modalities.
        if "walk" in id:
            move_set.add("walk")
        if "run" in id:
            move_set.add("run")
        if "cycle" in id:
            move_set.add("cycle")
        if "swim" in id or "aqua" in id:
            move_set.add("swim")
        if "row" in id:
            move_set.add("row")
        if "box" in id:
            move_set.add("strike")

    imp = impact_level
    if not imp:
        if "jump" in move_set or "high-impact" in tag_set:
            imp = "high"
        elif cat in ("recovery", "mobility"):
            imp = "none"
        elif cat in ("balance", "skill"):
            imp = "low"
        elif cat == "aerobic" and intensity_l == "high":
            imp = "moderate"
        else:
            imp = "low"

    skill = skill_level or ("beginner" if cat != "skill" else "beginner")
    bal = balance_requirement or ("high" if cat == "balance" else "moderate" if cat == "skill" else "low")

    sess_set = set(session_structure or [])
    if not sess_set:
        if "interval" in id or "hiit" in tag_set:
            sess_set = {"intervals"}
        elif cat == "aerobic":
            sess_set = {"steady_state"}
        elif cat == "mobility":
            sess_set = {"flow"}
        elif cat == "strength":
            sess_set = {"strength_sets"}

    comp = compound_or_isolation or ("compound" if cat in ("strength", "aerobic") else "mixed")
    chain = kinetic_chain or "mixed"
    if chain == "mixed":
        if any(p in move_set for p in ("squat", "hinge", "lunge", "jump", "land", "walk", "run")):
            chain = "closed"
        elif any(p in move_set for p in ("swim", "row", "throw", "strike")):
            chain = "open"

    return Exercise(
        id=id,
        name=name,
        category=category,
        intensity=intensity,
        default_duration_min=default,
        min_duration_min=min_m,
        max_duration_min=max_m,
        focus=focus,
        tags=tag_set,
        locations=loc_set,
        equipment=eq_set,
        contraindications=set(contraindications or []),
        primary_modalities=modal_set,
        met_value=met_value,
        met_category=met_cat,
        rpe_range=rpe_range,
        heart_rate_zone=heart_rate_zone,
        percent_1rm_range=percent_1rm_range,
        energy_system_bias=set(energy_system_bias or []),
        equipment_level=eq_level,
        equipment_items=set((eq_set - {"none"}) if not eq_set == {"none"} else set()),
        location_tags=loc_tags,
        movement_patterns=move_set,
        muscle_groups=set(muscle_groups or []),
        impact_level=imp,
        joint_load_focus=set(joint_load_focus or []),
        skill_level=skill,
        balance_requirement=bal,
        session_structure=sess_set,
        compound_or_isolation=comp,
        kinetic_chain=chain,
        population_tags=set(population_tags or []),
        source_reference=source_reference,
    )


def build_catalog() -> List[Exercise]:
    """
    Create a broad but compact catalog.

    We intentionally keep this local and editable (no runtime web scraping).
    You can expand this list as you learn what your users prefer.
    """

    ex: List[Exercise] = []

    # --- Recovery / calming ---
    ex += [
        _ex(
            "breath_box",
            "Box Breathing (4-4-4-4)",
            category="recovery",
            intensity="very low",
            default=5,
            min_m=3,
            max_m=10,
            focus="calming",
            tags=["calming", "stress", "sleep"],
        ),
        _ex(
            "breath_478",
            "4-7-8 Breathing",
            category="recovery",
            intensity="very low",
            default=5,
            min_m=3,
            max_m=10,
            focus="calming",
            tags=["calming", "stress", "sleep"],
        ),
        _ex(
            "nsdr_short",
            "NSDR / Guided Relaxation (short)",
            category="recovery",
            intensity="very low",
            default=10,
            min_m=8,
            max_m=20,
            focus="downshift",
            tags=["calming", "stress", "sleep"],
        ),
        _ex(
            "pmr",
            "Progressive Muscle Relaxation",
            category="recovery",
            intensity="very low",
            default=10,
            min_m=8,
            max_m=20,
            focus="calming",
            tags=["calming", "stress"],
        ),
        _ex(
            "stretch_full",
            "Full-body Stretch (gentle)",
            category="mobility",
            intensity="low",
            default=12,
            min_m=8,
            max_m=25,
            focus="full body",
            tags=["calming", "mobility", "recovery"],
            equipment=["none", "mat"],
            contraindications=["cramps_high", "bleeding_heavy"],
        ),
        _ex(
            "restorative_yoga",
            "Restorative Yoga (props optional)",
            category="mobility",
            intensity="very low",
            default=20,
            min_m=10,
            max_m=40,
            focus="calming mobility",
            tags=["calming", "mobility", "stress"],
            equipment=["none", "mat"],
            contraindications=["cramps_high", "bleeding_heavy"],
        ),
    ]

    # --- Mobility (joint-friendly) ---
    mobility_areas = [
        ("mobility_hips", "Hip Mobility", "hips"),
        ("mobility_spine", "Spine Mobility", "spine"),
        ("mobility_shoulders", "Shoulder Mobility", "shoulders"),
        ("mobility_ankles", "Ankle Mobility", "ankles"),
        ("mobility_neck", "Neck & Upper Back Release", "upper back"),
    ]
    for _id, name, focus in mobility_areas:
        ex.append(
            _ex(
                _id,
                name,
                category="mobility",
                intensity="low",
                default=10,
                min_m=6,
                max_m=20,
                focus=focus,
                tags=["mobility", "joint-friendly"],
                equipment=["none", "mat"],
                contraindications=["bleeding_heavy"] if "neck" not in _id else [],
            )
        )

    ex += [
        _ex(
            "yoga_gentle_flow",
            "Gentle Yoga Flow",
            category="mobility",
            intensity="low",
            default=15,
            min_m=10,
            max_m=30,
            focus="full body",
            tags=["mobility", "calming"],
            equipment=["none", "mat"],
            contraindications=["cramps_high", "bleeding_heavy"],
        ),
        _ex(
            "pilates_gentle",
            "Gentle Pilates Basics",
            category="strength",
            intensity="low",
            default=15,
            min_m=10,
            max_m=30,
            focus="core + posture",
            tags=["core", "posture", "joint-friendly"],
            equipment=["none", "mat"],
            contraindications=["cramps_high", "bleeding_heavy", "injury_back"],
        ),
    ]

    # --- Aerobic (low impact) ---
    ex += [
        _ex(
            "walk_easy",
            "Relaxed Walk",
            category="aerobic",
            intensity="low",
            default=15,
            min_m=10,
            max_m=45,
            focus="light cardio",
            tags=["outdoors", "calming"],
            locations=["outside", "any"],
            contraindications=["bleeding_heavy"],
        ),
        _ex(
            "walk_brisk",
            "Brisk Walk",
            category="aerobic",
            intensity="moderate",
            default=20,
            min_m=12,
            max_m=45,
            focus="steady cardio",
            tags=["outdoors", "energizing"],
            locations=["outside", "any"],
            contraindications=["cramps_high", "bleeding_heavy"],
        ),
        _ex(
            "march_indoor",
            "Indoor March + Step Touch",
            category="aerobic",
            intensity="low",
            default=12,
            min_m=8,
            max_m=25,
            focus="easy cardio",
            tags=["indoor", "joint-friendly"],
            locations=["home", "gym", "any"],
            contraindications=["cramps_high", "bleeding_heavy"],
        ),
        _ex(
            "cycle_easy",
            "Easy Cycling (stationary or outdoors)",
            category="aerobic",
            intensity="low",
            default=20,
            min_m=10,
            max_m=45,
            focus="low-impact cardio",
            tags=["joint-friendly"],
            locations=["gym", "outside", "any"],
            equipment=["bike", "gym"],
            contraindications=["cramps_high", "bleeding_heavy"],
        ),
        _ex(
            "dance_flow",
            "Light Dance / Flow",
            category="skill",
            intensity="low",
            default=15,
            min_m=8,
            max_m=30,
            focus="expressive movement",
            tags=["fun", "energizing"],
            locations=["home", "any"],
            contraindications=["cramps_high", "bleeding_heavy"],
            primary_modalities=["cardio", "neuromotor"],
            session_structure=["flow", "class_format"],
        ),
        _ex(
            "dance_cardio",
            "Dance Cardio (easy)",
            category="aerobic",
            intensity="moderate",
            default=20,
            min_m=12,
            max_m=35,
            focus="fun cardio",
            tags=["fun", "energizing", "joint-friendly"],
            locations=["home", "any"],
            contraindications=["cramps_high", "bleeding_heavy"],
            primary_modalities=["cardio", "neuromotor"],
            session_structure=["steady_state", "class_format"],
        ),
        _ex(
            "aerobics_low_impact",
            "Low-impact Aerobics (follow-along)",
            category="aerobic",
            intensity="moderate",
            default=18,
            min_m=12,
            max_m=30,
            focus="steady cardio",
            tags=["energizing", "joint-friendly"],
            locations=["home", "gym", "any"],
            contraindications=["cramps_high", "bleeding_heavy"],
        ),
        _ex(
            "shadow_boxing",
            "Shadow Boxing (light)",
            category="aerobic",
            intensity="moderate",
            default=15,
            min_m=10,
            max_m=25,
            focus="cardio + coordination",
            tags=["energizing", "fun"],
            locations=["home", "gym", "any"],
            contraindications=["cramps_high", "bleeding_heavy", "injury_shoulder"],
        ),
        _ex(
            "stairs_easy",
            "Stairs / Incline Walk (easy)",
            category="aerobic",
            intensity="moderate",
            default=15,
            min_m=10,
            max_m=25,
            focus="lower-body cardio",
            tags=["energizing", "outdoors"],
            locations=["outside", "gym", "any"],
            contraindications=["cramps_high", "bleeding_heavy", "injury_knee"],
        ),
        _ex(
            "hike_easy",
            "Easy Hike / Nature Walk",
            category="aerobic",
            intensity="moderate",
            default=30,
            min_m=20,
            max_m=60,
            focus="outdoor endurance",
            tags=["outdoors", "calming"],
            locations=["outside", "any"],
            contraindications=["bleeding_heavy", "cramps_high", "injury_knee"],
        ),
        _ex(
            "swim_easy",
            "Easy Swim (laps)",
            category="aerobic",
            intensity="moderate",
            default=20,
            min_m=12,
            max_m=45,
            focus="full-body low-impact cardio",
            tags=["joint-friendly", "energizing"],
            locations=["pool"],
            equipment=["none"],
            contraindications=["cramps_high", "bleeding_heavy"],
            movement_patterns=["swim"],
            session_structure=["steady_state"],
            impact_level="none",
        ),
        _ex(
            "aqua_walk",
            "Aqua Walk (gentle)",
            category="aerobic",
            intensity="low",
            default=15,
            min_m=10,
            max_m=35,
            focus="very low-impact cardio",
            tags=["joint-friendly", "calming", "recovery"],
            locations=["pool"],
            equipment=["none"],
            contraindications=["bleeding_heavy"],
            movement_patterns=["swim"],
            session_structure=["steady_state"],
            impact_level="none",
        ),
        _ex(
            "aqua_aerobics",
            "Aqua Aerobics (light)",
            category="aerobic",
            intensity="moderate",
            default=18,
            min_m=12,
            max_m=35,
            focus="water cardio",
            tags=["joint-friendly", "fun"],
            locations=["pool"],
            equipment=["none"],
            contraindications=["bleeding_heavy", "cramps_high"],
            primary_modalities=["cardio", "neuromotor"],
            movement_patterns=["swim"],
            session_structure=["class_format", "steady_state"],
            impact_level="none",
        ),
        _ex(
            "jump_rope",
            "Jump Rope (short intervals)",
            category="aerobic",
            intensity="high",
            default=12,
            min_m=8,
            max_m=18,
            focus="cardio intervals",
            tags=["energizing"],
            locations=["home", "outside", "any"],
            equipment=["rope"],
            contraindications=["cramps_moderate", "cramps_high", "bleeding_medium", "bleeding_heavy", "injury_knee"],
            primary_modalities=["cardio", "neuromotor"],
            movement_patterns=["jump"],
            session_structure=["intervals", "hiit"],
            impact_level="high",
        ),
    ]

    # --- Strength (bodyweight / band / dumbbells) ---
    ex += [
        _ex(
            "strength_body_easy",
            "Bodyweight Strength (easy circuit)",
            category="strength",
            intensity="moderate",
            default=20,
            min_m=12,
            max_m=35,
            focus="full body",
            tags=["strength", "foundation"],
            equipment=["none", "mat"],
            contraindications=["cramps_high", "bleeding_heavy", "injury_knee", "injury_back"],
        ),
        _ex(
            "strength_glutes_core",
            "Glutes + Core (low-impact)",
            category="strength",
            intensity="moderate",
            default=18,
            min_m=12,
            max_m=30,
            focus="glutes/core",
            tags=["strength", "core", "joint-friendly"],
            equipment=["none", "mat"],
            contraindications=["cramps_high", "bleeding_heavy", "injury_back"],
        ),
        _ex(
            "strength_upper",
            "Upper Body Strength (push/pull)",
            category="strength",
            intensity="moderate",
            default=20,
            min_m=12,
            max_m=35,
            focus="upper body",
            tags=["strength"],
            equipment=["none", "band", "dumbbells", "gym"],
            contraindications=["cramps_high", "bleeding_heavy", "injury_shoulder"],
        ),
        _ex(
            "strength_band_full",
            "Resistance Band Strength (full body)",
            category="strength",
            intensity="moderate",
            default=22,
            min_m=15,
            max_m=40,
            focus="full body",
            tags=["strength", "joint-friendly"],
            equipment=["band"],
            contraindications=["cramps_high", "bleeding_heavy"],
        ),
        _ex(
            "strength_dumbbell_full",
            "Dumbbell Strength (full body)",
            category="strength",
            intensity="moderate",
            default=25,
            min_m=15,
            max_m=45,
            focus="full body",
            tags=["strength"],
            equipment=["dumbbells", "gym"],
            contraindications=["cramps_high", "bleeding_heavy"],
        ),
    ]

    # --- Higher intensity options (only when readiness is high) ---
    ex += [
        _ex(
            "intervals_low_impact",
            "Low-impact Intervals (easy)",
            category="aerobic",
            intensity="high",
            default=18,
            min_m=12,
            max_m=25,
            focus="cardio intervals",
            tags=["energizing"],
            locations=["home", "gym", "any"],
            contraindications=["cramps_moderate", "cramps_high", "bleeding_medium", "bleeding_heavy", "injury_knee"],
        ),
        _ex(
            "strength_circuit",
            "Strength Circuit (moderate)",
            category="strength",
            intensity="high",
            default=25,
            min_m=15,
            max_m=35,
            focus="full body",
            tags=["strength", "energizing"],
            equipment=["none", "gym", "dumbbells"],
            contraindications=["cramps_moderate", "cramps_high", "bleeding_medium", "bleeding_heavy", "injury_knee", "injury_back"],
        ),
    ]

    # --- Balance / posture ---
    ex += [
        _ex(
            "balance_basics",
            "Balance + Posture Basics",
            category="balance",
            intensity="low",
            default=10,
            min_m=6,
            max_m=20,
            focus="balance/posture",
            tags=["posture", "joint-friendly"],
            equipment=["none"],
        ),
        _ex(
            "chess_puzzle",
            "Chess Tactics Puzzle (focus)",
            category="skill",
            intensity="very low",
            default=10,
            min_m=5,
            max_m=25,
            focus="mental focus",
            tags=["calming", "focus"],
            locations=["home", "any"],
            equipment=["none"],
        ),
        _ex(
            "sudoku",
            "Sudoku / Logic Puzzle",
            category="skill",
            intensity="very low",
            default=10,
            min_m=5,
            max_m=25,
            focus="mental focus",
            tags=["calming", "focus"],
            locations=["home", "any"],
            equipment=["none"],
        ),
    ]

    # Safety check: no duplicates, and classification fields are in known enums.
    seen = set()
    for e in ex:
        if e.id in seen:
            raise ValueError(f"Duplicate exercise id: {e.id}")
        if e.intensity not in INTENSITIES:
            raise ValueError(f"Invalid intensity for {e.id}: {e.intensity}")
        if not e.primary_modalities:
            raise ValueError(f"Missing primary_modalities for {e.id}")
        if any(m not in PRIMARY_MODALITIES for m in e.primary_modalities):
            raise ValueError(f"Invalid primary_modalities for {e.id}: {sorted(e.primary_modalities)}")
        if e.met_category and e.met_category not in MET_CATEGORIES:
            raise ValueError(f"Invalid met_category for {e.id}: {e.met_category}")
        if any(es not in ENERGY_SYSTEMS for es in e.energy_system_bias):
            raise ValueError(f"Invalid energy_system_bias for {e.id}: {sorted(e.energy_system_bias)}")
        if e.equipment_level not in EQUIPMENT_LEVELS:
            raise ValueError(f"Invalid equipment_level for {e.id}: {e.equipment_level}")
        if any(lt not in LOCATION_TAGS for lt in e.location_tags):
            raise ValueError(f"Invalid location_tags for {e.id}: {sorted(e.location_tags)}")
        if any(mp not in MOVEMENT_PATTERNS for mp in e.movement_patterns):
            raise ValueError(f"Invalid movement_patterns for {e.id}: {sorted(e.movement_patterns)}")
        if any(mg not in MUSCLE_GROUPS for mg in e.muscle_groups):
            raise ValueError(f"Invalid muscle_groups for {e.id}: {sorted(e.muscle_groups)}")
        if e.impact_level not in IMPACT_LEVELS:
            raise ValueError(f"Invalid impact_level for {e.id}: {e.impact_level}")
        if any(j not in JOINT_LOAD_FOCUS for j in e.joint_load_focus):
            raise ValueError(f"Invalid joint_load_focus for {e.id}: {sorted(e.joint_load_focus)}")
        if e.skill_level not in SKILL_LEVELS:
            raise ValueError(f"Invalid skill_level for {e.id}: {e.skill_level}")
        if e.balance_requirement not in BALANCE_LEVELS:
            raise ValueError(f"Invalid balance_requirement for {e.id}: {e.balance_requirement}")
        if any(ss not in SESSION_STRUCTURES for ss in e.session_structure):
            raise ValueError(f"Invalid session_structure for {e.id}: {sorted(e.session_structure)}")
        seen.add(e.id)

    return ex


CATALOG: List[Exercise] = build_catalog()


def _exercise_from_workout_record(rec: dict) -> Optional[Exercise]:
    """
    Convert a schema-shaped workout record (backend/workout.schema.json) into an Exercise.
    This expands the engine's catalog without hand-authoring hundreds of _ex() entries.
    """
    if not isinstance(rec, dict):
        return None
    ex_id = str(rec.get("id") or "").strip()
    name = str(rec.get("name") or "").strip()
    if not ex_id or not name:
        return None

    mods = {str(m).strip() for m in (rec.get("primary_modalities") or []) if m}
    intensity_obj = rec.get("intensity") or {}
    met_cat = (intensity_obj.get("met_category") or "").strip() or None
    rpe = intensity_obj.get("rpe_range") or None
    hr_zone = (intensity_obj.get("heart_rate_zone") or "").strip() or None
    pct_1rm = intensity_obj.get("percent_1rm_range") or None

    # Category (engine-facing) derived from modalities.
    if "resistance" in mods:
        category = "strength"
    elif "cardio" in mods:
        category = "aerobic"
    elif "mobility" in mods or "flexibility" in mods:
        category = "mobility"
    elif "neuromotor" in mods:
        category = "balance" if "balance" in set(rec.get("movement_patterns") or []) else "skill"
    else:
        category = "recovery"

    # Intensity (engine-facing) derived from MET bucket or RPE.
    eng_intensity = "low"
    if met_cat == "light":
        eng_intensity = "low"
    elif met_cat == "moderate":
        eng_intensity = "moderate"
    elif met_cat == "vigorous":
        eng_intensity = "high"
    elif isinstance(rpe, (list, tuple)) and len(rpe) == 2:
        try:
            rpe_max = float(rpe[1])
            if rpe_max <= 2:
                eng_intensity = "very low"
            elif rpe_max <= 4:
                eng_intensity = "low"
            elif rpe_max <= 7:
                eng_intensity = "moderate"
            else:
                eng_intensity = "high"
        except Exception:
            pass

    # Duration defaults.
    dur = rec.get("typical_duration_minutes") or [10, 30]
    try:
        min_m = int(dur[0])
        max_m = int(dur[1])
    except Exception:
        min_m, max_m = 10, 30
    min_m = max(1, min_m)
    max_m = max(min_m, max_m)
    default_m = int(round((min_m + max_m) / 2))

    # Focus text (human-friendly).
    muscles = [str(m) for m in (rec.get("muscle_groups") or []) if m]
    focus = " / ".join(muscles[:3]) if muscles else ("calming" if category in ("mobility", "recovery") else "full body")

    # Engine-matching locations/equipment (coarse).
    loc_tags = {str(l) for l in (rec.get("location") or []) if l}

    engine_locs: Set[str] = set()
    if "pool" in loc_tags:
        engine_locs.add("pool")
    if "gym" in loc_tags or "studio" in loc_tags:
        engine_locs.add("gym")
    if any(l.startswith("outdoor") for l in loc_tags) or "field_or_court" in loc_tags:
        engine_locs.add("outside")
    if any(l.startswith("home") for l in loc_tags) or ("travel" in loc_tags) or ("workplace" in loc_tags) or ("virtual" in loc_tags):
        engine_locs.add("home")
    if not engine_locs:
        engine_locs.add("any")

    eq_obj = rec.get("equipment") or {}
    eq_level = str(eq_obj.get("equipment_level") or "none")
    eq_items = [str(x) for x in (eq_obj.get("equipment_items") or []) if x]
    eq_items_lower = {x.lower() for x in eq_items}

    engine_eq: Set[str] = set()
    if eq_level == "gym_standard":
        engine_eq.add("gym")
    elif any("dumbbell" in x or "kettlebell" in x for x in eq_items_lower):
        engine_eq.add("dumbbells")
    elif any("band" in x for x in eq_items_lower):
        engine_eq.add("band")
    elif any("bike" in x or "cycle" in x for x in eq_items_lower):
        engine_eq.add("bike")
    else:
        # Treat mats/rollers as "none" for matching since many users can improvise on carpet/towel.
        engine_eq.add("none")

    # Optional tags (if present in the record, keep them; otherwise inferred in the engine via _ex()).
    tag_set = {str(t) for t in (rec.get("tags") or []) if t}

    energy_bias = {str(e) for e in (rec.get("energy_system_bias") or []) if e}
    patterns = {str(p) for p in (rec.get("movement_patterns") or []) if p}
    impact_obj = rec.get("impact_profile") or {}
    impact_level = str(impact_obj.get("impact_level") or "low")
    joint_load = {str(j) for j in (impact_obj.get("joint_load_focus") or []) if j}

    skill_obj = rec.get("skill_and_accessibility") or {}
    skill_level = str(skill_obj.get("skill_level") or "beginner")
    bal_req = str(skill_obj.get("balance_requirement") or "low")

    biomech = rec.get("biomechanics") or {}
    comp = str(biomech.get("compound_or_isolation") or "mixed")
    chain = str(biomech.get("kinetic_chain") or "mixed")

    pop_tags = {str(t) for t in (rec.get("population_tags") or []) if t}
    sess = {str(s) for s in (rec.get("session_structure") or []) if s}
    contraindications = {str(c) for c in (rec.get("contraindications") or []) if c}

    met_val = intensity_obj.get("met_value")
    try:
        met_val = float(met_val) if met_val is not None else None
    except Exception:
        met_val = None

    rr: Optional[Tuple[int, int]] = None
    if isinstance(rpe, (list, tuple)) and len(rpe) == 2:
        try:
            rr = (int(rpe[0]), int(rpe[1]))
        except Exception:
            rr = None

    p1: Optional[Tuple[float, float]] = None
    if isinstance(pct_1rm, (list, tuple)) and len(pct_1rm) == 2:
        try:
            p1 = (float(pct_1rm[0]), float(pct_1rm[1]))
        except Exception:
            p1 = None

    return Exercise(
        id=ex_id,
        name=name,
        category=category,
        intensity=eng_intensity,
        default_duration_min=default_m,
        min_duration_min=min_m,
        max_duration_min=max_m,
        focus=focus,
        tags=tag_set,
        locations=engine_locs,
        equipment=engine_eq,
        contraindications=contraindications,
        primary_modalities=set(mods),
        met_value=met_val,
        met_category=met_cat,
        rpe_range=rr,
        heart_rate_zone=hr_zone,
        percent_1rm_range=p1,
        energy_system_bias=energy_bias,
        equipment_level=eq_level if eq_level in EQUIPMENT_LEVELS else "none",
        equipment_items=set(eq_items),
        location_tags=loc_tags,
        movement_patterns=patterns,
        muscle_groups=set(muscles),
        impact_level=impact_level if impact_level in IMPACT_LEVELS else "low",
        joint_load_focus=joint_load,
        skill_level=skill_level if skill_level in SKILL_LEVELS else "beginner",
        balance_requirement=bal_req if bal_req in BALANCE_LEVELS else "low",
        session_structure=sess,
        compound_or_isolation=comp if comp in ("compound", "isolation", "mixed") else "mixed",
        kinetic_chain=chain if chain in ("open", "closed", "mixed") else "mixed",
        population_tags=pop_tags,
        source_reference=str(rec.get("source_reference") or "") or None,
    )


def _met_category(met: float) -> str:
    # Standard Compendium buckets used widely in guidelines.
    if met < 3.0:
        return "light"
    if met <= 6.0:
        return "moderate"
    return "vigorous"


def _intensity_from_met(met: float) -> str:
    # Map Compendium MET to our engine's 4-step intensity labels.
    # (Keep conservative: "very low" is only for extremely light activity.)
    if met < 2.0:
        return "very low"
    if met < 3.0:
        return "low"
    if met <= 6.0:
        return "moderate"
    return "high"


def _default_rpe_for_met(met: float) -> Tuple[int, int]:
    cat = _met_category(met)
    if cat == "light":
        return (2, 4)
    if cat == "moderate":
        return (4, 7)
    return (7, 10)


_COMPENDIUM_WORKOUT_HEADINGS = {
    "Bicycling",
    "Walking",
    "Running",
    "Conditioning Exercise",
    "Dancing",
    "Water Activities",
    "Sports",
    "Winter Activities",
    "Transportation",
    "Video Games",  # includes exergaming in Compendium
}

# Map our curated exercise IDs to Compendium activity codes (2024 adult PDF).
# This lets the engine attach real MET values + citations to the curated “nice UX” options.
_CURATED_TO_COMPENDIUM_CODE = {
    "walk_easy": "17170",  # Walking, 2.5 mph, firm, level surface (MET 3.0)
    "walk_brisk": "17200",  # Walking, 3.5 to 3.9 mph, brisk (MET 4.8)
    "cycle_easy": "01210",  # Stationary cycling, 25-30 watts (MET 3.5)
    "dance_flow": "03070",  # Contemporary dancing, general (MET 3.8)
    "dance_cardio": "03042",  # Ballroom Dance, recreational (MET 6.0)
    "yoga_gentle_flow": "02185",  # Yoga, Vinyasa (MET 2.7)
    "pilates_gentle": "02103",  # Pilates, traditional, mat (MET 1.8)
    "swim_easy": "18240",  # Swimming laps, freestyle, slow recreational (MET 5.8)
    "aqua_walk": "18367",  # Water walking, light effort (MET 2.5)
    "aqua_aerobics": "18356",  # Water aerobics, resistance exercises (MET 3.8)
    "jump_rope": "02069",  # Jumping rope, 120 jumps/min (MET 9.0)
    "shadow_boxing": "15110",  # Boxing, punching bag (MET 5.8)
    "stairs_easy": "17133",  # Stair climbing, slow pace (MET 4.5)
    "hike_easy": "17081",  # Hiking slowly, no load (MET 3.8)

    # Strength sessions (Compendium resistance/circuit training codes).
    "strength_body_easy": "02056",  # Body weight resistance exercises, general (MET 3.0)
    "strength_glutes_core": "02056",  # Body weight resistance exercises, general (MET 3.0)
    "strength_upper": "02054",  # Resistance (weight) training, multiple exercises (MET 3.5)
    "strength_band_full": "02054",  # Resistance (weight) training, multiple exercises (MET 3.5)
    "strength_dumbbell_full": "02054",  # Resistance (weight) training, multiple exercises (MET 3.5)
    "strength_circuit": "02040",  # Circuit training incl kettlebells, vigorous (MET 7.5)
}


def _exercise_from_compendium_row(row: dict) -> Optional[Exercise]:
    """
    Convert one Compendium row into an Exercise entry.
    The Compendium provides: major heading, activity code, MET, and description.
    """
    if not isinstance(row, dict):
        return None
    heading = str(row.get("major_heading") or "").strip()
    code = str(row.get("activity_code") or "").strip()
    desc = str(row.get("description") or "").strip()
    met = row.get("met")
    if not heading or not code or not desc:
        return None
    try:
        met_f = float(met)
    except Exception:
        return None

    # Category + modalities
    lower_desc = desc.lower()
    if heading in ("Walking", "Running", "Bicycling", "Dancing", "Water Activities", "Sports", "Winter Activities", "Transportation"):
        category = "aerobic"
        modalities = {"cardio"}
    elif heading == "Conditioning Exercise":
        if any(k in lower_desc for k in ("yoga", "pilates", "stretch", "tai chi", "qigong")):
            category = "mobility"
            modalities = {"mobility", "flexibility", "neuromotor"}
        elif any(k in lower_desc for k in ("resistance", "weight training", "weightlifting", "barbell", "dumbbell", "kettlebell", "calisthenics")):
            category = "strength"
            modalities = {"resistance"}
        else:
            category = "aerobic"
            modalities = {"cardio"}
    elif heading == "Video Games":
        category = "skill"
        modalities = {"neuromotor"}
    else:
        # Keep non-workout headings out of the recommendation pool by default.
        category = "aerobic"
        modalities = {"cardio"}

    met_cat = _met_category(met_f)
    intensity = _intensity_from_met(met_f)
    rpe = _default_rpe_for_met(met_f)

    # Location + equipment heuristics for our context matcher.
    # Engine location values are coarse: home/outside/gym/pool.
    locs: Set[str] = set()
    eq: Set[str] = set()

    if heading == "Water Activities" or "pool" in lower_desc or "water " in lower_desc or "swimming" in lower_desc:
        locs.add("pool")
        eq.add("none")
    if "treadmill" in lower_desc or "ergometer" in lower_desc or "stationary" in lower_desc or "health club" in lower_desc:
        locs.add("gym")
        eq.add("gym")
    if heading in ("Walking", "Running", "Sports", "Winter Activities", "Transportation", "Bicycling", "Dancing"):
        # Default outdoors-friendly unless overridden above.
        locs.add("outside")
    if not locs:
        locs.add("any")

    # Bikes: only suggest when user context indicates bike (equipment or gym).
    if heading == "Bicycling" and "stationary" not in lower_desc and "e-bike" not in lower_desc:
        eq = {"bike"}
    elif heading == "Bicycling":
        eq.add("gym")  # stationary bike

    # Movement patterns (coarse)
    patterns: Set[str] = set()
    if heading == "Walking":
        patterns.add("walk")
    if heading == "Running" or "run" in lower_desc or "jog" in lower_desc:
        patterns.add("run")
    if heading == "Bicycling" or "bike" in lower_desc:
        patterns.add("cycle")
    if heading == "Water Activities" or "swim" in lower_desc:
        patterns.add("swim")
    if heading == "Dancing" or "dance" in lower_desc:
        patterns.update({"rotation", "balance"})
    if "rowing" in lower_desc:
        patterns.add("row")
    if "jump" in lower_desc or "burpee" in lower_desc:
        patterns.add("jump")
    if category == "strength":
        patterns.update({"squat", "hinge", "push_horizontal", "pull_horizontal", "core"})

    # Impact/joints heuristics (used by injury filtering).
    impact = "low"
    joints: Set[str] = set()
    if "swim" in patterns:
        impact = "none"
    elif "run" in patterns or "jump" in patterns:
        impact = "high"
        joints.update({"knees", "ankles", "hips"})
    elif heading == "Walking":
        impact = "low"
        joints.update({"knees", "hips"})
    elif heading == "Bicycling":
        impact = "low"
        joints.update({"knees", "hips"})
    elif category == "mobility":
        impact = "none"

    # Duration defaults: Compendium doesn't encode it, so we keep conservative ranges.
    min_m = 10 if met_cat != "vigorous" else 8
    max_m = 60 if met_cat != "vigorous" else 30
    default_m = 20 if met_cat != "vigorous" else 15

    return Exercise(
        id=f"comp_{code}",
        name=desc,
        category=category,
        intensity=intensity,
        default_duration_min=default_m,
        min_duration_min=min_m,
        max_duration_min=max_m,
        focus=heading,
        tags={heading.lower()},
        locations=locs,
        equipment=eq or {"none"},
        contraindications=set(),
        primary_modalities=set(modalities),
        met_value=met_f,
        met_category=met_cat,
        rpe_range=rpe,
        energy_system_bias={"aerobic"} if category != "strength" else {"anaerobic_alactic"},
        equipment_level="specialized" if "pool" in locs else ("gym_standard" if "gym" in eq else "none"),
        equipment_items=set(eq - {"none"}) if eq else set(),
        location_tags={"pool"} if "pool" in locs else ({"gym"} if "gym" in locs else ({"outdoor_urban"} if "outside" in locs else set())),
        movement_patterns=patterns,
        muscle_groups={"full_body"},
        impact_level=impact,
        joint_load_focus=joints,
        skill_level="beginner" if heading in ("Walking", "Conditioning Exercise") else "intermediate",
        balance_requirement="moderate" if heading in ("Dancing", "Sports", "Winter Activities") else "low",
        session_structure={"steady_state"} if category == "aerobic" else ({"flow"} if category in ("mobility", "skill") else {"strength_sets"}),
        compound_or_isolation="compound",
        kinetic_chain="closed" if category in ("aerobic", "strength") else "mixed",
        population_tags={"women_focused", "beginner_friendly"},
        source_reference=f"Compendium 2024 (adult) · code {code} · MET {met_f}",
    )


def load_compendium_dataset() -> List[dict]:
    """
    Load a locally-imported Compendium dataset (JSON) from backend/data/.
    The file is intentionally kept out of git (see .gitignore) due to licensing.
    """
    enabled = os.getenv("BACKEND_COMPENDIUM_ENABLED", "true").lower() in ("1", "true", "yes", "y")
    if not enabled:
        return []

    default_path = Path(__file__).resolve().parents[1] / "data" / "compendium_2024.json"
    path = Path(os.getenv("BACKEND_COMPENDIUM_JSON_PATH", str(default_path)))
    if not path.exists():
        return []

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return data if isinstance(data, list) else []


def enrich_curated_catalog_with_compendium() -> None:
    """
    Populate MET fields + source_reference for curated exercises using the imported Compendium dataset.
    """
    rows = load_compendium_dataset()
    if not rows:
        return
    by_code = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        code = str(r.get("activity_code") or "").strip()
        if code:
            by_code[code] = r

    updated: List[Exercise] = []
    for ex in CATALOG:
        code = _CURATED_TO_COMPENDIUM_CODE.get(ex.id)
        if not code or code not in by_code:
            updated.append(ex)
            continue
        row = by_code[code]
        try:
            met_f = float(row.get("met"))
        except Exception:
            updated.append(ex)
            continue
        met_cat = str(row.get("met_category") or _met_category(met_f))
        updated.append(
            replace(
                ex,
                met_value=met_f,
                met_category=met_cat,
                rpe_range=_default_rpe_for_met(met_f),
                source_reference=f"Compendium 2024 (adult) · code {code} · MET {met_f}",
            )
        )

    CATALOG[:] = updated


def extend_catalog_from_compendium() -> None:
    """
    Expand the catalog from Compendium rows (real MET data).
    Default mode includes only workout-like headings; can be widened via env.
    """
    rows = load_compendium_dataset()
    if not rows:
        return

    mode = os.getenv("BACKEND_COMPENDIUM_MODE", "workouts").strip().lower()
    include_all = mode in ("all", "everything", "full")

    existing = {e.id for e in CATALOG}
    added = 0
    for row in rows:
        heading = str((row or {}).get("major_heading") or "").strip()
        if not include_all and heading not in _COMPENDIUM_WORKOUT_HEADINGS:
            continue
        ex = _exercise_from_compendium_row(row)
        if not ex:
            continue
        if ex.id in existing:
            continue
        CATALOG.append(ex)
        existing.add(ex.id)
        added += 1


try:
    enrich_curated_catalog_with_compendium()
    extend_catalog_from_compendium()
except Exception:
    # Never fail startup because optional compendium data couldn't load.
    pass


