"""
Strength training exercise directory.

This is a *name* directory used for building richer strength-session plans when the engine
recommends a gym-style strength day.

Notes
-----
- This directory is not “research data”; it’s an exercise name library.
- Intensity/MET for the *session* is still sourced from the Compendium where available (e.g., resistance training codes).
- The engine stays deterministic and safety-first (filters based on injury flags and symptoms).
"""

from __future__ import annotations

from typing import Dict, List, Set


MUSCLE_DIRECTORY: Dict[str, List[str]] = {
    # --- Chest ---
    "chest": [
        "Bench Press",
        "Incline Bench Press",
        "Dumbbell Chest Press",
        "Incline Dumbbell Press",
        "Dumbbell Chest Fly",
        "Cable Chest Press",
        "Standing Cable Chest Fly",
        "Seated Cable Chest Fly",
        "Pec Deck",
        "Machine Chest Press",
        "Machine Chest Fly",
        "Close-Grip Bench Press",
        "Decline Bench Press",
        "Push-Up",
        "Incline Push-Up",
        "Kneeling Push-Up",
        "Ring Dip",
        "Bar Dip",
    ],
    # --- Shoulders ---
    "shoulders": [
        "Overhead Press",
        "Seated Dumbbell Shoulder Press",
        "Dumbbell Shoulder Press",
        "Arnold Press",
        "Dumbbell Lateral Raise",
        "Cable Lateral Raise",
        "Machine Lateral Raise",
        "Face Pull",
        "Banded Face Pull",
        "Band Pull-Apart",
        "Reverse Dumbbell Flyes",
        "Reverse Cable Flyes",
        "Landmine Press",
        "Turkish Get-Up",
    ],
    # --- Back ---
    "back": [
        "Deadlift",
        "Romanian Deadlift",
        "Trap Bar Deadlift With High Handles",
        "Barbell Row",
        "Dumbbell Row",
        "One-Handed Cable Row",
        "T-Bar Row",
        "Seal Row",
        "Lat Pulldown With Neutral Grip",
        "Lat Pulldown With Pronated Grip",
        "Lat Pulldown With Supinated Grip",
        "Machine Lat Pulldown",
        "Pull-Up",
        "Chin-Up",
        "Inverted Row",
        "Back Extension",
        "Good Morning",
        "Kettlebell Swing",
    ],
    # --- Legs (quads/hamstrings/adductors) ---
    "legs": [
        "Squat",
        "Front Squat",
        "Goblet Squat",
        "Leg Press",
        "Leg Extension",
        "Seated Leg Curl",
        "Lying Leg Curl",
        "Romanian Deadlift",
        "Bulgarian Split Squat",
        "Step Up",
        "Barbell Lunge",
        "Dumbbell Lunge",
        "Hack Squat Machine",
        "Smith Machine Squat",
        "Safety Bar Squat",
        "Box Squat",
    ],
    # --- Glutes ---
    "glutes": [
        "Hip Thrust",
        "Hip Thrust Machine",
        "Smith Machine Hip Thrust",
        "Glute Bridge",
        "Romanian Deadlift",
        "Single Leg Romanian Deadlift",
        "Cable Glute Kickback",
        "Machine Glute Kickbacks",
        "Clamshells",
        "Lateral Walk With Band",
        "Step Up",
    ],
    # --- Arms ---
    "biceps": [
        "Barbell Curl",
        "Dumbbell Curl",
        "Hammer Curl",
        "Incline Dumbbell Curl",
        "Cable Curl With Bar",
        "Cable Curl With Rope",
        "Machine Bicep Curl",
        "Concentration Curl",
        "Preacher Curl",
    ],
    "triceps": [
        "Tricep Pushdown With Bar",
        "Tricep Pushdown With Rope",
        "Overhead Cable Triceps Extension",
        "EZ Bar Lying Triceps Extension",
        "Dumbbell Lying Triceps Extension",
        "Close-Grip Bench Press",
        "Bench Dip",
    ],
    # --- Core ---
    "core": [
        "Cable Crunch",
        "Pallof Press",
        "Hanging Knee Raise",
        "Hanging Leg Raise",
        "Plank",
        "Side Plank",
        "Dead Bug",
        "Mountain Climbers",
    ],
    # --- Calves ---
    "calves": [
        "Standing Calf Raise",
        "Seated Calf Raise",
        "Calf Raise in Leg Press",
        "Eccentric Heel Drop",
    ],
}


# Minimal pattern pools used by the session builder.
# These are chosen from the directory above to keep plans recognizable and gym-friendly.
PATTERN_POOLS_GYM: Dict[str, List[str]] = {
    "squat": ["Squat", "Front Squat", "Leg Press", "Hack Squat Machine", "Smith Machine Squat", "Goblet Squat"],
    "hinge": ["Romanian Deadlift", "Deadlift", "Trap Bar Deadlift With High Handles", "Good Morning"],
    "push": ["Bench Press", "Incline Bench Press", "Dumbbell Chest Press", "Overhead Press", "Seated Dumbbell Shoulder Press"],
    "pull": ["Pull-Up", "Chin-Up", "Lat Pulldown With Neutral Grip", "Barbell Row", "Dumbbell Row", "Seated Cable Row"],
    "core": ["Pallof Press", "Cable Crunch", "Plank", "Side Plank", "Dead Bug"],
    "accessory_arms": ["Hammer Curl", "Barbell Curl", "Tricep Pushdown With Rope", "Overhead Cable Triceps Extension"],
    "accessory_glutes": ["Hip Thrust", "Glute Bridge", "Cable Glute Kickback"],
}


PATTERN_POOLS_HOME: Dict[str, List[str]] = {
    "squat": ["Air Squat", "Chair Squat", "Goblet Squat", "Body Weight Lunge", "Bulgarian Split Squat"],
    "hinge": ["Glute Bridge", "Hip Thrust", "Romanian Deadlift", "Single Leg Romanian Deadlift"],
    "push": ["Push-Up", "Incline Push-Up", "Close-Grip Push-Up", "Kneeling Push-Up"],
    "pull": ["Inverted Row", "Towel Row", "Resistance Band Row", "Band Pull-Apart"],
    "core": ["Plank", "Side Plank", "Dead Bug", "Mountain Climbers"],
    "accessory_arms": ["Hammer Curl", "Resistance Band Curl", "Tricep Bodyweight Extension"],
    "accessory_glutes": ["Glute Bridge", "Clamshells", "Lateral Walk With Band"],
}


def all_strength_exercise_names() -> Set[str]:
    out: Set[str] = set()
    for items in MUSCLE_DIRECTORY.values():
        out.update(items)
    return out


