import json
import hashlib
import base64
import hmac
import secrets
from datetime import datetime, date, timedelta, time
from typing import Callable, Optional, List, Tuple
from sqlmodel import SQLModel, Field, select
from sqlalchemy import delete, UniqueConstraint
from .schemas import UserState, FeedbackPayload, CheckinPayload, Suggestion, WorkoutCreate
from .db import get_session
from .config import settings
from .llm import llm_extract_state_updates


class StateRecord(SQLModel, table=True):
    user_id: str = Field(primary_key=True)
    state_json: str


class ProfileRecord(SQLModel, table=True):
    user_id: str = Field(primary_key=True)
    name: str
    pin_hash: Optional[str] = None
    avatar_seed: Optional[str] = None
    ui_prefs_json: Optional[str] = None


class HistoryRecord(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str
    timestamp: datetime
    state_json: str


class DailyCheckinRecord(SQLModel, table=True):
    """
    Check-in events. Multiple per day are allowed; each check-in is keyed by its timestamp.
    """

    __table_args__ = (UniqueConstraint("user_id", "timestamp", name="uix_checkin_user_time"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(index=True)
    checkin_date: date = Field(index=True)
    timestamp: datetime = Field(index=True)
    state_json: str


class SessionRecord(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(index=True)
    token_hash: str = Field(index=True, unique=True)
    created_at: datetime
    expires_at: datetime
    last_used_at: Optional[datetime] = None


class ChatMessageRecord(SQLModel, table=True):
    """
    Persist user/assistant chat messages so the system can learn over time.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(index=True)
    timestamp: datetime = Field(index=True)
    role: str  # "user" | "assistant"
    content: str


class SuggestionRecord(SQLModel, table=True):
    """
    Persist suggested workouts so the engine can avoid repetition and learn from outcomes.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(index=True)
    timestamp: datetime = Field(index=True)
    checkin_date: Optional[date] = Field(default=None, index=True)
    source: str  # "chat" | "checkin" | "suggestion"
    primary_id: Optional[str] = Field(default=None, index=True)
    primary_category: str
    primary_intensity: str
    primary_duration_min: int
    suggestion_json: str


class FeedbackRecord(SQLModel, table=True):
    """
    Persist user feedback after a suggested activity.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(index=True)
    timestamp: datetime = Field(index=True)
    checkin_date: Optional[date] = Field(default=None, index=True)
    perceived_effort: str
    enjoyment: str
    pain_after: str
    completed: bool = True


class WorkoutRecord(SQLModel, table=True):
    """
    Logged workouts/exercises (manual or from suggestions).
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(index=True)
    performed_at: datetime = Field(index=True)
    performed_date: date = Field(index=True)
    performed_time_min: int = Field(index=True)
    activity_id: Optional[str] = Field(default=None, index=True)
    activity: str
    category: str
    intensity: str
    duration_min: int
    notes: Optional[str] = None
    source: str = "manual"


class Store:
    """
    SQLite-backed store for cross-platform persistence (Windows/macOS).
    """

    def __init__(self, session_factory: Callable = get_session) -> None:
        self.session_factory = session_factory

    # --------------------
    # PIN hashing (prod-grade)
    # --------------------
    @staticmethod
    def _hash_pin_legacy_sha256(pin: str) -> str:
        return hashlib.sha256(pin.encode("utf-8")).hexdigest()

    @staticmethod
    def _pbkdf2_sha256(pin: str, salt: bytes, iterations: int) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, iterations)

    @classmethod
    def _hash_pin_pbkdf2(cls, pin: str, iterations: int = 210_000) -> str:
        salt = secrets.token_bytes(16)
        digest = cls._pbkdf2_sha256(pin, salt=salt, iterations=iterations)
        salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii").rstrip("=")
        digest_b64 = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
        return f"pbkdf2_sha256${iterations}${salt_b64}${digest_b64}"

    @staticmethod
    def _parse_pbkdf2_hash(stored: str) -> Optional[Tuple[int, bytes, bytes]]:
        try:
            scheme, iter_s, salt_b64, digest_b64 = stored.split("$", 3)
            if scheme != "pbkdf2_sha256":
                return None
            iterations = int(iter_s)
            # pad base64
            salt_pad = "=" * ((4 - len(salt_b64) % 4) % 4)
            dig_pad = "=" * ((4 - len(digest_b64) % 4) % 4)
            salt = base64.urlsafe_b64decode((salt_b64 + salt_pad).encode("ascii"))
            digest = base64.urlsafe_b64decode((digest_b64 + dig_pad).encode("ascii"))
            return iterations, salt, digest
        except Exception:
            return None

    @classmethod
    def _verify_pin_hash(cls, stored: str, pin: str) -> bool:
        if not stored:
            return False
        if stored.startswith("pbkdf2_sha256$"):
            parsed = cls._parse_pbkdf2_hash(stored)
            if not parsed:
                return False
            iterations, salt, expected = parsed
            actual = cls._pbkdf2_sha256(pin, salt=salt, iterations=iterations)
            return hmac.compare_digest(actual, expected)
        # legacy sha256 hex
        return hmac.compare_digest(stored, cls._hash_pin_legacy_sha256(pin))

    def _load_state(self, user_id: str):
        with self.session_factory() as session:
            rec = session.get(StateRecord, user_id)
            if rec:
                data = json.loads(rec.state_json)
                return UserState(**data)
            return None

    def _save_state(self, state: UserState) -> UserState:
        with self.session_factory() as session:
            rec = session.get(StateRecord, state.user_id)
            # Use Pydantic JSON serialization so date/datetime fields are handled safely.
            payload = state.model_dump_json()
            if rec:
                rec.state_json = payload
            else:
                rec = StateRecord(user_id=state.user_id, state_json=payload)
                session.add(rec)
            # NOTE: We used to append every state change into HistoryRecord, but the app now uses
            # DailyCheckinRecord + ChatMessageRecord for “history/trends”. Keeping the history table
            # (migration/back-compat), but avoiding unbounded growth by not writing to it.
            session.commit()
        return state

    @classmethod
    def _hash_pin(cls, pin: Optional[str]) -> Optional[str]:
        if not pin:
            return None
        return cls._hash_pin_pbkdf2(pin)

    def create_profile(
        self,
        user_id: str,
        name: str,
        pin: Optional[str] = None,
        avatar_seed: Optional[str] = None,
    ) -> None:
        with self.session_factory() as session:
            total = len(session.exec(select(ProfileRecord)).all())
            if total >= 5:
                raise ValueError("profile limit reached")
            rec = session.get(ProfileRecord, user_id)
            if rec:
                rec.name = name
                rec.pin_hash = self._hash_pin(pin)
                if avatar_seed is not None:
                    rec.avatar_seed = avatar_seed
            else:
                rec = ProfileRecord(
                    user_id=user_id,
                    name=name,
                    pin_hash=self._hash_pin(pin),
                    avatar_seed=avatar_seed,
                )
                session.add(rec)
            session.commit()

    def list_profiles(self) -> List[ProfileRecord]:
        with self.session_factory() as session:
            return list(session.exec(select(ProfileRecord)).all())

    def verify_profile(self, user_id: str, pin: Optional[str]) -> bool:
        with self.session_factory() as session:
            rec = session.get(ProfileRecord, user_id)
            if not rec:
                return False
            if rec.pin_hash is None:
                return True
            if pin is None:
                return False
            ok = self._verify_pin_hash(rec.pin_hash, pin)
            # Upgrade legacy hash on successful verify
            if ok and rec.pin_hash and not rec.pin_hash.startswith("pbkdf2_sha256$"):
                rec.pin_hash = self._hash_pin_pbkdf2(pin)
                session.add(rec)
                session.commit()
            return ok

    def update_profile(self, user_id: str, name: Optional[str], pin: Optional[str]) -> bool:
        with self.session_factory() as session:
            rec = session.get(ProfileRecord, user_id)
            if not rec:
                return False
            if name:
                rec.name = name
            if pin is not None:
                rec.pin_hash = self._hash_pin(pin)
            session.commit()
            return True

    def get_profile_ui_prefs(self, user_id: str) -> Optional[dict]:
        with self.session_factory() as session:
            rec = session.get(ProfileRecord, user_id)
            if not rec:
                return None
            prefs: dict = {}
            if rec.ui_prefs_json:
                try:
                    prefs = json.loads(rec.ui_prefs_json) or {}
                except Exception:
                    prefs = {}
            return {
                "avatar_seed": rec.avatar_seed,
                "checkin_layout": prefs.get("checkin_layout"),
            }

    def update_profile_ui_prefs(
        self,
        user_id: str,
        *,
        avatar_seed: Optional[str] = None,
        checkin_layout: Optional[dict] = None,
    ) -> bool:
        with self.session_factory() as session:
            rec = session.get(ProfileRecord, user_id)
            if not rec:
                return False
            if avatar_seed is not None:
                rec.avatar_seed = avatar_seed
            prefs: dict = {}
            if rec.ui_prefs_json:
                try:
                    prefs = json.loads(rec.ui_prefs_json) or {}
                except Exception:
                    prefs = {}
            if checkin_layout is not None:
                prefs["checkin_layout"] = checkin_layout
            rec.ui_prefs_json = json.dumps(prefs) if prefs else None
            session.add(rec)
            session.commit()
            return True

    def delete_profile(self, user_id: str) -> bool:
        with self.session_factory() as session:
            rec = session.get(ProfileRecord, user_id)
            if not rec:
                return False
            # remove state/history
            state = session.get(StateRecord, user_id)
            if state:
                session.delete(state)
            session.exec(delete(HistoryRecord).where(HistoryRecord.user_id == user_id))
            session.exec(delete(DailyCheckinRecord).where(DailyCheckinRecord.user_id == user_id))
            session.exec(delete(SessionRecord).where(SessionRecord.user_id == user_id))
            session.exec(delete(ChatMessageRecord).where(ChatMessageRecord.user_id == user_id))
            session.exec(delete(SuggestionRecord).where(SuggestionRecord.user_id == user_id))
            session.exec(delete(FeedbackRecord).where(FeedbackRecord.user_id == user_id))
            session.exec(delete(WorkoutRecord).where(WorkoutRecord.user_id == user_id))
            session.delete(rec)
            session.commit()
            return True

    def update_state(
        self,
        user_id: str,
        message: str,
        checkin_date: Optional[date] = None,
        checkin_at: Optional[datetime] = None,
        *,
        explicit_updates: Optional[dict] = None,
        write_daily_checkin: bool = False,
        checkin_flow: bool = False,
    ) -> UserState:
        state = self._load_state(user_id) or UserState(user_id=user_id, message=message)
        before = state.model_dump(exclude={"user_id", "message"})
        state.message = message

        # Prefer explicit updates (chat-first check-in), else LLM extraction, else heuristics.
        llm_updates = None
        if explicit_updates is not None:
            self._apply_extracted_updates(state, explicit_updates)
        else:
            llm_updates = llm_extract_state_updates(message, state)
            if isinstance(llm_updates, dict) and llm_updates:
                self._apply_extracted_updates(state, llm_updates)
            else:
                self._apply_message_heuristics(state, message)

        # --------------------
        # Chat-first check-in flow (optional)
        # --------------------
        # We store lightweight flow markers on the user's state so the assistant can ask one
        # question at a time and still feel conversational.
        # Choose an anchor timestamp for multi-check-in (minute resolution).
        anchor_at = checkin_at or datetime.utcnow()
        if checkin_date and checkin_at is None:
            anchor_at = datetime.combine(checkin_date, anchor_at.time())
        anchor_at = anchor_at.replace(second=0, microsecond=0)

        if checkin_flow:
            # Reset flow when the target check-in time changes.
            if getattr(state, "checkin_flow_at", None) != anchor_at:
                state.checkin_flow_at = anchor_at
                state.checkin_flow_date = anchor_at.date()
                state.checkin_flow_step = "energy"

            step = getattr(state, "checkin_flow_step", None) or "energy"
            text = (message or "").strip().lower()

            def _parse_choice(mapping):
                for k, v in mapping.items():
                    if k in text:
                        return v
                t2 = text.strip()
                return mapping.get(t2)

            def _parse_minutes():
                if "half hour" in text or "half an hour" in text:
                    return 30
                if "an hour" in text:
                    return 60
                import re

                m = re.search(r"(\d{1,3})", text)
                if not m:
                    return None
                try:
                    val = int(m.group(1))
                except Exception:
                    return None
                return val if 0 < val <= 240 else None

            answered = False
            order = ["energy", "sleep", "stress", "time", "period", "cramps", "bleeding"]
            if step not in order:
                # Back-compat: older builds may have stored deprecated steps (e.g., "cycle_day").
                # Treat as flow-complete.
                step = None
            # These parsers accept short direct answers (e.g. "ok") so the flow works without an LLM.
            if step == "energy":
                v = _parse_choice(
                    {
                        "low": "low",
                        "tired": "low",
                        "exhaust": "low",
                        "ok": "ok",
                        "okay": "ok",
                        "fine": "ok",
                        "high": "high",
                        "energ": "high",
                    }
                )
                if v:
                    state.energy = v
                    answered = True
            elif step == "sleep":
                v = _parse_choice(
                    {
                        "poor": "poor",
                        "bad": "poor",
                        "terrible": "poor",
                        "ok": "ok",
                        "okay": "ok",
                        "fine": "ok",
                        "great": "great",
                        "good": "great",
                    }
                )
                if v:
                    state.sleep = v
                    answered = True
            elif step == "stress":
                v = _parse_choice(
                    {
                        "low": "low",
                        "calm": "low",
                        "med": "med",
                        "medium": "med",
                        "ok": "med",
                        "high": "high",
                        "stressed": "high",
                        "anx": "high",
                    }
                )
                if v:
                    state.stress = v
                    answered = True
            elif step == "time":
                mins = _parse_minutes()
                if mins is not None:
                    state.time_available_min = int(mins)
                    answered = True
            elif step == "period":
                if text in ("yes", "y", "on", "true") or "on my period" in text or "period" == text:
                    state.cycle_phase = "menstrual"
                    answered = True
                elif text in ("no", "n", "off", "false") or "not on" in text:
                    state.cycle_phase = "unknown"
                    state.cramps = "none"
                    state.bleeding = "none"
                    state.cycle_day = None
                    answered = True
            elif step == "cramps":
                v = _parse_choice({"none": "none", "mild": "mild", "moderate": "moderate", "mod": "moderate", "high": "high"})
                if v:
                    state.cramps = v
                    answered = True
            elif step == "bleeding":
                v = _parse_choice({"none": "none", "light": "light", "medium": "medium", "med": "medium", "heavy": "heavy"})
                if v:
                    state.bleeding = v
                    answered = True

            def _next_step(cur: str) -> Optional[str]:
                try:
                    idx = order.index(cur)
                except ValueError:
                    return None
                is_on = (state.cycle_phase or "").lower() == "menstrual"
                for nxt in order[idx + 1 :]:
                    if not is_on and nxt in ("cramps", "bleeding"):
                        continue
                    return nxt
                return None

            if answered:
                state.checkin_flow_step = _next_step(step)
            else:
                state.checkin_flow_step = step

        saved = self._save_state(state)

        # Optional: sync the check-in event (explicitly requested by caller).
        try:
            after = saved.model_dump(exclude={"user_id", "message"})
            if write_daily_checkin:
                self._upsert_checkin(user_id=user_id, checkin_at=anchor_at, state_json=saved.model_dump_json())
        except Exception:
            # Never let check-in syncing break chat.
            pass

        return saved

    @staticmethod
    def _apply_message_heuristics(state: UserState, message: str) -> None:
        lower = (message or "").lower()
        if "cramp" in lower or "pain" in lower:
            state.cramps = "moderate"
            state.bleeding = "medium"
        if "tired" in lower or "low energy" in lower:
            state.energy = "low"
        if "sleep" in lower:
            state.sleep = "poor"
        if "stress" in lower or "stressed" in lower:
            state.stress = "high"
        if "period" in lower or "bleeding" in lower:
            state.cycle_phase = "menstrual"
        # Lightweight context hints when LLM extraction is disabled.
        if "pool" in lower or "swim" in lower:
            state.location = "pool"
        elif "gym" in lower:
            state.location = "gym"
        elif "outside" in lower or "park" in lower or "outdoor" in lower:
            state.location = "outside"

    @staticmethod
    def _apply_extracted_updates(state: UserState, updates: dict) -> None:
        # Small alias set for common variants.
        aliases = {
            "time_available": "time_available_min",
            "time_available_minutes": "time_available_min",
            "cycle": "cycle_phase",
        }
        normalized: dict = {}
        for k, v in (updates or {}).items():
            if not isinstance(k, str):
                continue
            key = aliases.get(k, k)
            normalized[key] = v

        allowed_enums = {
            "cycle_phase": {"unknown", "menstrual", "follicular", "ovulation", "luteal"},
            "bleeding": {"none", "light", "medium", "heavy"},
            "cramps": {"none", "mild", "moderate", "high"},
            "energy": {"low", "ok", "high"},
            "sleep": {"poor", "ok", "great"},
            "stress": {"low", "med", "high"},
            "mood": {"calm", "anxious", "low", "irritable", "energetic"},
        }

        for field, allowed in allowed_enums.items():
            value = normalized.get(field)
            if value is None:
                continue
            if isinstance(value, str):
                v = value.strip().lower()
                if v in allowed:
                    setattr(state, field, v)

        # Integers (best-effort parsing + bounds)
        def _parse_int(val):
            if isinstance(val, bool):
                return None
            if isinstance(val, int):
                return val
            if isinstance(val, str) and val.strip().isdigit():
                try:
                    return int(val.strip())
                except Exception:
                    return None
            return None

        cycle_day = _parse_int(normalized.get("cycle_day"))
        if cycle_day is not None and 0 < cycle_day <= 60:
            state.cycle_day = cycle_day

        time_available = _parse_int(normalized.get("time_available_min"))
        if time_available is not None and 0 < time_available <= 240:
            state.time_available_min = time_available

        # Lists
        injury_flags = normalized.get("injury_flags")
        if isinstance(injury_flags, list):
            state.injury_flags = [str(x).strip() for x in injury_flags if str(x).strip()]

        # Free-form strings (keep short-ish)
        for field in ("preference", "goal_hint", "equipment", "location", "motivation", "soreness"):
            value = normalized.get(field)
            if isinstance(value, str):
                v = value.strip()
                if v:
                    setattr(state, field, v[:80])

    def apply_checkin(
        self,
        user_id: str,
        payload: CheckinPayload,
        *,
        checkin_at: Optional[datetime] = None,
        checkin_date: Optional[date] = None,
    ) -> UserState:
        state = self._load_state(user_id) or UserState(user_id=user_id, message=payload.message or "")
        # apply provided fields only
        for field, value in payload.model_dump(exclude_none=True).items():
            setattr(state, field, value)
        state = self._save_state(state)

        # Determine the check-in timestamp (minute-resolution).
        at = checkin_at or datetime.utcnow()
        if checkin_date and checkin_at is None:
            at = datetime.combine(checkin_date, at.time())
        at = at.replace(second=0, microsecond=0)

        self._upsert_checkin(
            user_id=user_id,
            checkin_at=at,
            state_json=state.model_dump_json(),
        )
        return state

    def get_state(self, user_id: str):
        return self._load_state(user_id)

    def apply_feedback(self, user_id: str, feedback: FeedbackPayload, checkin_date: Optional[date] = None) -> UserState:
        state = self._load_state(user_id) or UserState(user_id=user_id, message="")
        if feedback.perceived_effort == "high":
            state.energy = "low"
        if feedback.enjoyment == "high":
            state.motivation = "high"
        if feedback.pain_after not in ("none",):
            state.cramps = "moderate"
        saved = self._save_state(state)

        # Persist feedback for learning (if enabled).
        self.log_feedback(user_id, feedback, checkin_date=checkin_date or date.today())
        return saved

    def get_history(self, user_id: str, limit: int = 30) -> List[DailyCheckinRecord]:
        with self.session_factory() as session:
            statement = (
                select(DailyCheckinRecord)
                .where(DailyCheckinRecord.user_id == user_id)
                .order_by(DailyCheckinRecord.timestamp.desc())
                .limit(limit)
            )
            return list(session.exec(statement).all())

    def get_latest_checkin(self, user_id: str) -> Optional[DailyCheckinRecord]:
        """
        Return the latest check-in by timestamp (not "last edited").
        """
        with self.session_factory() as session:
            return session.exec(
                select(DailyCheckinRecord)
                .where(DailyCheckinRecord.user_id == user_id)
                .order_by(DailyCheckinRecord.timestamp.desc())
                .limit(1)
            ).first()

    def get_latest_checkin_state(self, user_id: str) -> Optional[UserState]:
        """
        Convenience: parse the latest check-in record into a UserState.
        """
        rec = self.get_latest_checkin(user_id)
        if not rec or not getattr(rec, "state_json", None):
            return None
        try:
            data = json.loads(rec.state_json or "{}")
            if isinstance(data, dict):
                return UserState(**data)
        except Exception:
            return None
        return None

    def get_checkin_for_date(self, user_id: str, checkin_date: date) -> Optional[DailyCheckinRecord]:
        """
        Latest check-in for a given date.
        """
        with self.session_factory() as session:
            return session.exec(
                select(DailyCheckinRecord)
                .where(
                    DailyCheckinRecord.user_id == user_id,
                    DailyCheckinRecord.checkin_date == checkin_date,
                )
                .order_by(DailyCheckinRecord.timestamp.desc())
            ).first()

    def get_checkins_for_date(self, user_id: str, checkin_date: date) -> List[DailyCheckinRecord]:
        with self.session_factory() as session:
            return list(
                session.exec(
                    select(DailyCheckinRecord)
                    .where(
                        DailyCheckinRecord.user_id == user_id,
                        DailyCheckinRecord.checkin_date == checkin_date,
                    )
                    .order_by(DailyCheckinRecord.timestamp.asc())
                ).all()
            )

    def get_checkin_for_timestamp(self, user_id: str, checkin_at: datetime) -> Optional[DailyCheckinRecord]:
        with self.session_factory() as session:
            return session.exec(
                select(DailyCheckinRecord).where(
                    DailyCheckinRecord.user_id == user_id,
                    DailyCheckinRecord.timestamp == checkin_at,
                )
            ).first()

    def _upsert_checkin(self, user_id: str, checkin_at: datetime, state_json: str) -> None:
        at = (checkin_at or datetime.utcnow()).replace(second=0, microsecond=0)
        checkin_date = at.date()
        with self.session_factory() as session:
            existing = session.exec(
                select(DailyCheckinRecord).where(
                    DailyCheckinRecord.user_id == user_id,
                    DailyCheckinRecord.timestamp == at,
                )
            ).first()
            if existing:
                existing.checkin_date = checkin_date
                existing.state_json = state_json
                session.add(existing)
            else:
                session.add(
                    DailyCheckinRecord(
                        user_id=user_id,
                        checkin_date=checkin_date,
                        timestamp=at,
                        state_json=state_json,
                    )
                )
            session.commit()

    # --------------------
    # Sessions (server-side, HttpOnly cookie on client)
    # --------------------
    @staticmethod
    def _hash_session_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def create_session(self, user_id: str) -> str:
        token = secrets.token_urlsafe(32)
        now = datetime.utcnow()
        expires_at = now + timedelta(seconds=max(settings.session_ttl_seconds, 60))
        with self.session_factory() as session:
            rec = SessionRecord(
                user_id=user_id,
                token_hash=self._hash_session_token(token),
                created_at=now,
                expires_at=expires_at,
                last_used_at=now,
            )
            session.add(rec)
            session.commit()
        return token

    def verify_session(self, token: str) -> Optional[str]:
        if not token:
            return None
        token_hash = self._hash_session_token(token)
        now = datetime.utcnow()
        with self.session_factory() as session:
            rec = session.exec(
                select(SessionRecord).where(SessionRecord.token_hash == token_hash)
            ).first()
            if not rec:
                return None
            if rec.expires_at <= now:
                session.delete(rec)
                session.commit()
                return None
            rec.last_used_at = now
            session.add(rec)
            session.commit()
            return rec.user_id

    def delete_session(self, token: str) -> None:
        if not token:
            return
        token_hash = self._hash_session_token(token)
        with self.session_factory() as session:
            rec = session.exec(
                select(SessionRecord).where(SessionRecord.token_hash == token_hash)
            ).first()
            if not rec:
                return
            session.delete(rec)
            session.commit()

    # --------------------
    # Chat logging (for fine-tuning / personalization over time)
    # --------------------
    def log_chat_message(self, user_id: str, role: str, content: str) -> None:
        if not user_id or not content:
            return
        if role not in ("user", "assistant"):
            return
        if not getattr(settings, "chat_logging_enabled", False):
            return
        now = datetime.utcnow()
        try:
            with self.session_factory() as session:
                session.add(
                    ChatMessageRecord(user_id=user_id, timestamp=now, role=role, content=content)
                )
                session.commit()
                self._prune_records(
                    session,
                    ChatMessageRecord,
                    user_id=user_id,
                    max_rows=getattr(settings, "chat_log_max_per_user", 0),
                )
        except Exception:
            # Logging should never break chat. This can happen if migrations haven't been applied yet.
            return

    def get_chat_messages(self, user_id: str, limit: int = 500) -> List[ChatMessageRecord]:
        with self.session_factory() as session:
            statement = (
                select(ChatMessageRecord)
                .where(ChatMessageRecord.user_id == user_id)
                .order_by(ChatMessageRecord.timestamp.asc())
                .limit(limit)
            )
            return list(session.exec(statement).all())

    # --------------------
    # Suggestion logging (for personalization + variety)
    # --------------------
    def log_suggestion(
        self,
        user_id: str,
        suggestion: Suggestion,
        *,
        source: str,
        checkin_date: Optional[date] = None,
    ) -> None:
        if not user_id or not suggestion:
            return
        if not getattr(settings, "suggestion_logging_enabled", True):
            return
        now = datetime.utcnow()
        try:
            primary = suggestion.primary
            with self.session_factory() as session:
                session.add(
                    SuggestionRecord(
                        user_id=user_id,
                        timestamp=now,
                        checkin_date=checkin_date,
                        source=source,
                        primary_id=getattr(primary, "id", None),
                        primary_category=primary.category,
                        primary_intensity=primary.intensity,
                        primary_duration_min=int(primary.duration_min),
                        suggestion_json=json.dumps(suggestion.model_dump()),
                    )
                )
                session.commit()
                self._prune_records(
                    session,
                    SuggestionRecord,
                    user_id=user_id,
                    max_rows=getattr(settings, "suggestion_log_max_per_user", 0),
                )
        except Exception:
            return

    def get_suggestions(self, user_id: str, limit: int = 30) -> List[SuggestionRecord]:
        with self.session_factory() as session:
            statement = (
                select(SuggestionRecord)
                .where(SuggestionRecord.user_id == user_id)
                .order_by(SuggestionRecord.timestamp.desc())
                .limit(limit)
            )
            return list(session.exec(statement).all())

    # --------------------
    # Feedback logging (for personalization)
    # --------------------
    def log_feedback(self, user_id: str, feedback: FeedbackPayload, *, checkin_date: Optional[date] = None) -> None:
        if not user_id or not feedback:
            return
        if not getattr(settings, "feedback_logging_enabled", True):
            return
        now = datetime.utcnow()
        try:
            with self.session_factory() as session:
                session.add(
                    FeedbackRecord(
                        user_id=user_id,
                        timestamp=now,
                        checkin_date=checkin_date,
                        perceived_effort=(feedback.perceived_effort or "ok"),
                        enjoyment=(feedback.enjoyment or "ok"),
                        pain_after=(feedback.pain_after or "none"),
                        completed=bool(getattr(feedback, "completed", True)),
                    )
                )
                session.commit()
                self._prune_records(
                    session,
                    FeedbackRecord,
                    user_id=user_id,
                    max_rows=getattr(settings, "feedback_log_max_per_user", 0),
                )
        except Exception:
            return

    def get_feedback(self, user_id: str, limit: int = 30) -> List[FeedbackRecord]:
        with self.session_factory() as session:
            statement = (
                select(FeedbackRecord)
                .where(FeedbackRecord.user_id == user_id)
                .order_by(FeedbackRecord.timestamp.desc())
                .limit(limit)
            )
            return list(session.exec(statement).all())

    # --------------------
    # Workout logging
    # --------------------
    def log_workout(self, user_id: str, payload: WorkoutCreate) -> Optional[WorkoutRecord]:
        if not user_id or not payload:
            return None
        if not getattr(settings, "workout_logging_enabled", True):
            return None

        performed_at = payload.performed_at or datetime.utcnow()
        performed_at = performed_at.replace(second=0, microsecond=0)
        performed_date = performed_at.date()
        performed_time_min = performed_at.hour * 60 + performed_at.minute

        try:
            with self.session_factory() as session:
                rec = WorkoutRecord(
                    user_id=user_id,
                    performed_at=performed_at,
                    performed_date=performed_date,
                    performed_time_min=int(performed_time_min),
                    activity_id=payload.activity_id,
                    activity=payload.activity,
                    category=payload.category,
                    intensity=payload.intensity,
                    duration_min=int(payload.duration_min),
                    notes=payload.notes,
                    source=(payload.source or "manual"),
                )
                session.add(rec)
                session.commit()
                session.refresh(rec)
                self._prune_records(
                    session,
                    WorkoutRecord,
                    user_id=user_id,
                    max_rows=getattr(settings, "workout_log_max_per_user", 0),
                    time_column="performed_at",
                )
                return rec
        except Exception:
            return None

    def get_workouts(
        self,
        user_id: str,
        *,
        on_date: Optional[date] = None,
        limit: int = 50,
    ) -> List[WorkoutRecord]:
        with self.session_factory() as session:
            statement = select(WorkoutRecord).where(WorkoutRecord.user_id == user_id)
            if on_date:
                statement = statement.where(WorkoutRecord.performed_date == on_date)
            statement = statement.order_by(WorkoutRecord.performed_at.desc()).limit(limit)
            return list(session.exec(statement).all())

    # --------------------
    # Retention helpers
    # --------------------
    @staticmethod
    def _prune_records(
        session,
        table_cls,
        *,
        user_id: str,
        max_rows: int,
        time_column: str = "timestamp",
    ) -> None:
        if not max_rows or max_rows <= 0:
            return
        # Delete rows older than the newest max_rows.
        try:
            time_col = getattr(table_cls, time_column)
            ids = list(
                session.exec(
                    select(table_cls.id)
                    .where(table_cls.user_id == user_id)
                    .order_by(time_col.desc())
                    .offset(max_rows)
                ).all()
            )
            if ids:
                session.exec(delete(table_cls).where(table_cls.id.in_(ids)))
                session.commit()
        except Exception:
            return

