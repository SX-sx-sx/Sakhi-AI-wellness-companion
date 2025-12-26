import sys
from pathlib import Path

from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine
from sqlmodel import select
from datetime import date, datetime
import json

# Allow `import app.*` from backend/ directory
sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.config import settings
from app.storage import Store, ProfileRecord, DailyCheckinRecord
from app.schemas import CheckinPayload


def make_store() -> Store:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    def session_factory() -> Session:
        return Session(engine)

    return Store(session_factory=session_factory)


def test_profile_pin_is_pbkdf2_hashed() -> None:
    store = make_store()
    store.create_profile("u1", "User One", pin="1234")

    with store.session_factory() as session:
        rec = session.get(ProfileRecord, "u1")
        assert rec is not None
        assert rec.pin_hash is not None
        assert rec.pin_hash.startswith("pbkdf2_sha256$")


def test_legacy_sha256_pin_hash_is_upgraded_on_verify() -> None:
    store = make_store()
    legacy_hash = store._hash_pin_legacy_sha256("1234")

    with store.session_factory() as session:
        session.add(ProfileRecord(user_id="u2", name="User Two", pin_hash=legacy_hash))
        session.commit()

    assert store.verify_profile("u2", "1234") is True

    with store.session_factory() as session:
        rec = session.get(ProfileRecord, "u2")
        assert rec is not None
        assert rec.pin_hash is not None
        assert rec.pin_hash.startswith("pbkdf2_sha256$")


def test_sessions_create_verify_and_delete() -> None:
    store = make_store()
    settings.session_ttl_seconds = 60

    token = store.create_session("u1")
    assert store.verify_session(token) == "u1"

    store.delete_session(token)
    assert store.verify_session(token) is None


def test_daily_checkins_allow_multiple_per_day_by_time() -> None:
    store = make_store()
    day = date(2025, 12, 24)
    store.apply_checkin(
        "u1",
        CheckinPayload(energy="ok"),
        checkin_at=datetime(2025, 12, 24, 8, 0, 0),
        checkin_date=day,
    )
    store.apply_checkin(
        "u1",
        CheckinPayload(energy="high"),
        checkin_at=datetime(2025, 12, 24, 18, 0, 0),
        checkin_date=day,
    )

    with store.session_factory() as session:
        rows = session.exec(select(DailyCheckinRecord).where(DailyCheckinRecord.user_id == "u1")).all()
        assert len(rows) == 2
        assert all(r.checkin_date == day for r in rows)

    # Same timestamp should update the existing check-in (edit).
    store.apply_checkin(
        "u1",
        CheckinPayload(energy="low"),
        checkin_at=datetime(2025, 12, 24, 8, 0, 0),
        checkin_date=day,
    )
    with store.session_factory() as session:
        rows = (
            session.exec(select(DailyCheckinRecord).where(DailyCheckinRecord.user_id == "u1"))
            .all()
        )
        assert len(rows) == 2
        row = session.exec(
            select(DailyCheckinRecord).where(
                DailyCheckinRecord.user_id == "u1",
                DailyCheckinRecord.timestamp == datetime(2025, 12, 24, 8, 0, 0),
            )
        ).first()
        assert row is not None
        payload = json.loads(row.state_json)
        assert payload["energy"] == "low"


def test_update_state_checkin_flow_serializes_dates() -> None:
    store = make_store()
    day = date(2025, 12, 25)
    # This should not crash on JSON serialization (date fields).
    st = store.update_state("u1", "ok", checkin_date=day, write_daily_checkin=True, checkin_flow=True)
    assert st is not None


