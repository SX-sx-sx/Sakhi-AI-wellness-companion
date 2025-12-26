#!/usr/bin/env python3
"""
Seed an "Audit User" profile and populate the database with realistic check-ins.

Goal
----
- Ensure an Audit User profile exists and its PIN is set to 0000.
- Generate ~3 years worth of check-ins with realistic variability so Trends looks rich.

Notes
-----
- This is for demo/audit purposes only.
- By default, this script RESETS existing check-ins for the audit user to be deterministic and repeatable.
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, time as dtime
from pathlib import Path
from typing import List, Optional, Tuple


# Allow `import app.*` from backend/ directory.
sys.path.append(str(Path(__file__).resolve().parents[1]))

from sqlmodel import select  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app.schemas import UserState  # noqa: E402
from app.storage import DailyCheckinRecord, ProfileRecord, Store  # noqa: E402


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _choice_from_score(score: float, low_cut: float, high_cut: float, low: str, mid: str, high: str) -> str:
    if score <= low_cut:
        return low
    if score >= high_cut:
        return high
    return mid


def _date_range(start: date, end: date) -> List[date]:
    if end < start:
        return []
    days = (end - start).days
    return [start + timedelta(days=i) for i in range(days + 1)]


@dataclass
class CycleModel:
    cycle_length: int = 28
    period_length: int = 5
    day_in_cycle: int = 1

    def advance(self, rng: random.Random) -> None:
        self.day_in_cycle += 1
        if self.day_in_cycle > self.cycle_length:
            # New cycle: vary length a bit for realism.
            self.cycle_length = int(_clamp(rng.normalvariate(28, 2.0), 24, 34))
            self.period_length = int(_clamp(rng.normalvariate(5, 1.0), 3, 7))
            self.day_in_cycle = 1

    def phase_for_day(self) -> str:
        d = self.day_in_cycle
        if d <= self.period_length:
            return "menstrual"
        if d <= 13:
            return "follicular"
        if d == 14:
            return "ovulation"
        return "luteal"

    def bleeding_for_day(self) -> str:
        if self.day_in_cycle > self.period_length:
            return "none"
        # Typical pattern: heavier early, taper off.
        if self.day_in_cycle <= 2:
            return "heavy"
        if self.day_in_cycle == 3:
            return "medium"
        return "light"

    def cramps_for_day(self) -> str:
        if self.day_in_cycle > self.period_length:
            return "none"
        if self.day_in_cycle == 1:
            return "high"
        if self.day_in_cycle == 2:
            return "moderate"
        return "mild"


def _pick_checkin_time(rng: random.Random, dt: date, slot: str = "primary") -> dtime:
    """
    Pick a minute-rounded check-in time.
    """
    weekday = dt.weekday()  # 0=Mon
    is_weekend = weekday >= 5
    if slot == "secondary":
        base_hour = 18 if is_weekend else 20
        hour = int(_clamp(rng.normalvariate(base_hour, 1.5), 12, 23))
    else:
        base_hour = 9 if not is_weekend else 10
        hour = int(_clamp(rng.normalvariate(base_hour, 1.6), 6, 14))
    minute = int(_clamp(rng.normalvariate(20, 18), 0, 59))
    minute = int(round(minute / 5) * 5) % 60
    return dtime(hour=hour, minute=minute)


def _season_factor(dt: date) -> float:
    # Winter dip, summer lift (very mild)
    m = dt.month
    # Map month to angle (approx), peak at July.
    angle = (m - 1) / 12.0 * 2.0 * math.pi
    return 0.10 * math.sin(angle - math.pi / 2.0)  # ~[-0.10, +0.10]


def _workday_factor(dt: date) -> float:
    # Weekdays slightly more stressful.
    return 0.08 if dt.weekday() < 5 else -0.04


def _pick_goal_and_style(
    rng: random.Random,
    energy: str,
    stress: str,
    cycle_phase: str,
    cramps: str,
    bleeding: str,
    location: str,
) -> Tuple[str, str]:
    """
    Return (goal_hint, preference/style).
    """
    if cycle_phase == "menstrual" and (cramps in ("moderate", "high") or bleeding in ("medium", "heavy")):
        return ("feel better", rng.choice(["gentle", "recovery", "yoga"]))
    if stress == "high":
        return ("reduce stress", rng.choice(["recovery", "gentle", "yoga", "mobility"]))
    if energy == "high" and location in ("gym", "studio"):
        return ("build strength", rng.choice(["strength", "cardio"]))
    if energy == "high" and location in ("outside", "park", "trail"):
        return ("build endurance", rng.choice(["cardio", "dance"]))
    if location == "pool":
        return ("build endurance", "swim")
    # Default mix
    if energy == "low":
        return ("feel better", rng.choice(["gentle", "recovery", "mobility"]))
    return (rng.choice(["feel better", "build endurance", "improve mobility"]), rng.choice(["gentle", "yoga", "pilates", "dance", "mobility"]))


def _bucket_location(rng: random.Random, dt: date, energy: str, stress: str, cycle_phase: str) -> str:
    """
    Use the app's location vocabulary: home/outside/park/trail/gym/studio/pool.
    """
    # Period days skew more home.
    if cycle_phase == "menstrual" and rng.random() < 0.70:
        return "home"

    # If stress is high, more home or gentle outdoors.
    if stress == "high":
        return rng.choices(["home", "park", "outside"], weights=[0.55, 0.25, 0.20])[0]

    # Season influences outdoors vs gym.
    season = _season_factor(dt)
    outdoors_bias = 0.15 + season  # summer -> more outdoors
    gym_bias = 0.10 - season
    pool_bias = 0.05 if dt.month in (5, 6, 7, 8) else 0.02

    # Energy influences willingness to go out.
    if energy == "low":
        outdoors_bias *= 0.6
        gym_bias *= 0.6
        pool_bias *= 0.5

    weights = {
        "home": 0.45,
        "outside": max(0.05, outdoors_bias),
        "park": max(0.04, outdoors_bias * 0.7),
        "trail": max(0.03, outdoors_bias * 0.6),
        "gym": max(0.05, gym_bias),
        "studio": max(0.03, gym_bias * 0.6),
        "pool": max(0.02, pool_bias),
    }
    keys = list(weights.keys())
    vals = [weights[k] for k in keys]
    return rng.choices(keys, weights=vals)[0]


def _time_available(rng: random.Random, dt: date, energy: str, stress: str) -> int:
    base = 20
    if dt.weekday() >= 5:
        base += 10
    if energy == "high":
        base += 8
    if stress == "high":
        base -= 8
    mins = int(_clamp(rng.normalvariate(base, 10), 5, 90))
    mins = int(round(mins / 5) * 5)
    return int(_clamp(mins, 5, 180))


def _seed_user_state_for_day(
    rng: random.Random,
    dt: date,
    cycle: CycleModel,
    prev_sleep_score: float,
    prev_stress_score: float,
    prev_soreness_score: float,
) -> Tuple[UserState, float, float, float]:
    # Smooth underlying scores so trends look human.
    season = _season_factor(dt)
    work = _workday_factor(dt)

    sleep_score = _clamp(prev_sleep_score * 0.82 + rng.random() * 0.18 + (0.10 * -work) + season * 0.35, 0.0, 1.0)
    stress_score = _clamp(prev_stress_score * 0.78 + rng.random() * 0.22 + work + (-season * 0.20), 0.0, 1.0)

    phase = cycle.phase_for_day()
    bleeding = cycle.bleeding_for_day()
    cramps = cycle.cramps_for_day()

    # Cycle phase affects energy & stress a bit.
    cycle_energy = 0.0
    if phase == "menstrual":
        cycle_energy -= 0.18
    elif phase == "ovulation":
        cycle_energy += 0.08
    elif phase == "luteal":
        cycle_energy -= 0.06

    soreness_score = _clamp(prev_soreness_score * 0.75 + rng.random() * 0.25 + (0.12 if rng.random() < 0.18 else 0.0), 0.0, 1.0)

    # Energy from sleep - stress - soreness + cycle effects.
    energy_score = _clamp(0.55 * sleep_score + 0.30 * (1.0 - stress_score) + 0.15 * (1.0 - soreness_score) + cycle_energy, 0.0, 1.0)

    sleep = _choice_from_score(sleep_score, 0.35, 0.72, "poor", "ok", "great")
    stress = _choice_from_score(stress_score, 0.33, 0.72, "low", "med", "high")
    energy = _choice_from_score(energy_score, 0.38, 0.72, "low", "ok", "high")

    motivation_score = _clamp(0.60 * energy_score + 0.30 * (1.0 - stress_score) + rng.random() * 0.10, 0.0, 1.0)
    motivation = _choice_from_score(motivation_score, 0.36, 0.72, "low", "ok", "high")

    soreness = _choice_from_score(soreness_score, 0.30, 0.70, "none", "mild", "high")
    if soreness_score >= 0.50 and soreness_score < 0.70:
        soreness = "moderate"

    location = _bucket_location(rng, dt, energy, stress, phase)
    goal_hint, preference = _pick_goal_and_style(rng, energy, stress, phase, cramps, bleeding, location)

    # Equipment is a lightweight string; keep simple for demo consistency.
    equipment = "none"
    if location in ("gym", "studio"):
        equipment = "gym"
    elif preference in ("strength",) and rng.random() < 0.50:
        equipment = "dumbbells"
    elif preference in ("boxing",) and rng.random() < 0.40:
        equipment = "none"

    time_available_min = _time_available(rng, dt, energy, stress)

    st = UserState(
        user_id="",
        message="",
        cycle_phase=phase if phase != "menstrual" else "menstrual",
        cycle_day=cycle.day_in_cycle,
        bleeding=bleeding,
        cramps=cramps,
        energy=energy,
        sleep=sleep,
        stress=stress,
        mood="calm" if stress != "high" else "anxious",
        soreness=soreness,
        motivation=motivation,
        time_available_min=int(time_available_min),
        location=location,
        equipment=equipment,
        injury_flags=[],
        preference=preference,
        goal_hint=goal_hint,
        phase_history=[],
        checkin_flow_date=None,
        checkin_flow_at=None,
        checkin_flow_step=None,
    )
    return st, sleep_score, stress_score, soreness_score


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Seed Audit User + generate 3 years of check-ins.")
    p.add_argument("--years", type=int, default=3, help="How many years of daily check-ins to generate (default: 3).")
    p.add_argument("--end", type=str, default="", help="End date YYYY-MM-DD (default: today).")
    p.add_argument("--user-id", type=str, default="", help="Audit user_id override (default: auto-detect).")
    p.add_argument("--name", type=str, default="Audit User", help="Profile display name (default: Audit User).")
    p.add_argument("--pin", type=str, default="0000", help="PIN to set for Audit User (default: 0000).")
    p.add_argument("--seed", type=str, default="sakhi-audit-v1", help="Deterministic RNG seed.")
    p.add_argument(
        "--reset",
        action="store_true",
        default=True,
        help="Reset (delete) existing check-ins for the audit user before seeding (default: true).",
    )
    p.add_argument(
        "--no-reset",
        dest="reset",
        action="store_false",
        help="Do not delete existing audit check-ins; append only.",
    )
    p.add_argument(
        "--extra-rate",
        type=float,
        default=0.08,
        help="Fraction of days that get a second check-in (default: 0.08).",
    )
    return p.parse_args()


def _resolve_user_id(store: Store, explicit_user_id: str, name: str) -> Optional[str]:
    if explicit_user_id:
        return explicit_user_id
    profiles = store.list_profiles()
    # Prefer an explicit Audit User by name.
    for p in profiles:
        if (p.name or "").strip().lower() == name.strip().lower():
            return p.user_id
    # Otherwise, try common audit ids.
    for p in profiles:
        if (p.user_id or "").lower().startswith("audit"):
            return p.user_id
        if "audit" in (p.name or "").lower():
            return p.user_id
    return None


def main() -> int:
    args = _parse_args()
    store = Store()

    end_date = date.today()
    if args.end:
        end_date = date.fromisoformat(args.end)
    start_date = end_date - timedelta(days=int(args.years) * 365)
    days = _date_range(start_date, end_date)
    if not days:
        print("No dates to seed.")
        return 1

    audit_user_id = _resolve_user_id(store, args.user_id, args.name)
    if not audit_user_id:
        # Create profile if possible (profile limit may apply).
        try:
            audit_user_id = f"audit_{int(datetime.utcnow().timestamp())}"
            store.create_profile(audit_user_id, args.name, pin=args.pin)
            print(f"Created audit profile: {audit_user_id} ({args.name})")
        except Exception as e:
            print("ERROR: could not create audit profile (profile limit or DB issue).")
            print(str(e))
            return 2
    else:
        # Ensure name + PIN
        store.update_profile(audit_user_id, name=args.name, pin=args.pin)

    # Verify PIN setting (best effort)
    try:
        ok = store.verify_profile(audit_user_id, args.pin)
        print(f"Audit profile: {audit_user_id} (pin={'ok' if ok else 'FAILED'})")
    except Exception:
        print(f"Audit profile: {audit_user_id} (pin=unknown)")

    rng = random.Random(args.seed)

    if args.reset:
        with store.session_factory() as session:
            session.exec(delete(DailyCheckinRecord).where(DailyCheckinRecord.user_id == audit_user_id))
            session.commit()
        print("Reset existing audit check-ins.")

    cycle = CycleModel(cycle_length=28, period_length=5, day_in_cycle=1)
    sleep_score = 0.62
    stress_score = 0.48
    soreness_score = 0.32

    # Write records in batches.
    created = 0
    created_secondary = 0
    with store.session_factory() as session:
        batch = 0
        for dt in days:
            # Primary check-in
            st, sleep_score, stress_score, soreness_score = _seed_user_state_for_day(
                rng, dt, cycle, sleep_score, stress_score, soreness_score
            )
            st.user_id = audit_user_id
            st.message = ""
            t1 = _pick_checkin_time(rng, dt, "primary")
            at1 = datetime.combine(dt, t1).replace(second=0, microsecond=0)
            session.add(
                DailyCheckinRecord(
                    user_id=audit_user_id,
                    checkin_date=dt,
                    timestamp=at1,
                    state_json=st.model_dump_json(),
                )
            )
            created += 1
            batch += 1

            # Optional second check-in later in the day (different timestamp) to test multi-checkin UX.
            if rng.random() < float(args.extra_rate):
                st2 = UserState(**st.model_dump())
                # Small, plausible shifts later in the day.
                if st2.stress == "high" and rng.random() < 0.55:
                    st2.stress = "med"
                if st2.energy == "low" and rng.random() < 0.40:
                    st2.energy = "ok"
                if st2.motivation == "low" and rng.random() < 0.40:
                    st2.motivation = "ok"
                # Slight time update (evening might open up time).
                if rng.random() < 0.35:
                    st2.time_available_min = int(_clamp(st2.time_available_min + 10, 5, 180))
                t2 = _pick_checkin_time(rng, dt, "secondary")
                at2 = datetime.combine(dt, t2).replace(second=0, microsecond=0)
                # Ensure no collision with primary minute (rare, but safe).
                if at2 == at1:
                    at2 = (at2 + timedelta(minutes=5)).replace(second=0, microsecond=0)
                session.add(
                    DailyCheckinRecord(
                        user_id=audit_user_id,
                        checkin_date=dt,
                        timestamp=at2,
                        state_json=st2.model_dump_json(),
                    )
                )
                created_secondary += 1
                batch += 1

            # Advance cycle at end of day.
            cycle.advance(rng)

            # Commit in chunks so we don't hold too much in memory.
            if batch >= 400:
                session.commit()
                batch = 0

        session.commit()

    # Update current "state" to the latest check-in so the UI immediately reflects it.
    latest = store.get_latest_checkin_state(audit_user_id)
    if latest:
        latest.user_id = audit_user_id
        latest.message = ""
        store._save_state(latest)

    print(
        f"Seeded {created} primary check-ins + {created_secondary} secondary check-ins "
        f"for {audit_user_id} from {start_date.isoformat()} to {end_date.isoformat()}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


