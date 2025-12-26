import sys
from datetime import date, datetime
from pathlib import Path

from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

# Allow `import app.*` from backend/ directory
sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.schemas import ChatRequest, CheckinPayload
from app.storage import Store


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


def test_chat_defaults_to_latest_saved_checkin_for_suggestion(monkeypatch) -> None:
    """
    When apply_to_checkin=false, the agent should default to using the latest *saved* check-in
    (by timestamp) for suggestion state — even if a request includes an older checkin_at.
    """
    store = make_store()
    user_id = "u_latest"

    # Older check-in
    store.apply_checkin(
        user_id,
        CheckinPayload(energy="ok", sleep="ok", stress="med", time_available_min=20),
        checkin_at=datetime(2025, 12, 19, 9, 0, 0),
        checkin_date=date(2025, 12, 19),
    )
    # Newer check-in (latest by timestamp)
    store.apply_checkin(
        user_id,
        CheckinPayload(energy="high", sleep="great", stress="low", time_available_min=45),
        checkin_at=datetime(2025, 12, 26, 10, 0, 0),
        checkin_date=date(2025, 12, 26),
    )

    # Patch the app's global store instance for this test.
    import app.main as main

    monkeypatch.setattr(main, "store", store, raising=True)

    req = ChatRequest(
        user_id=user_id,
        message="what should i do today?",
        checkin_date=date(2025, 12, 19),
        checkin_at=datetime(2025, 12, 19, 9, 0, 0),
        apply_to_checkin=False,
    )
    resp = main.chat(req, session_user_id=None, _=None)

    assert resp.user_state.energy == "high"
    assert resp.user_state.time_available_min == 45


def test_suggestion_endpoint_defaults_to_latest_saved_checkin(monkeypatch) -> None:
    store = make_store()
    user_id = "u_latest2"

    store.apply_checkin(
        user_id,
        CheckinPayload(energy="low", sleep="poor", stress="high", time_available_min=10),
        checkin_at=datetime(2025, 12, 24, 8, 0, 0),
        checkin_date=date(2025, 12, 24),
    )
    store.apply_checkin(
        user_id,
        CheckinPayload(energy="ok", sleep="ok", stress="med", time_available_min=30),
        checkin_at=datetime(2025, 12, 25, 9, 0, 0),
        checkin_date=date(2025, 12, 25),
    )

    import app.main as main

    monkeypatch.setattr(main, "store", store, raising=True)

    resp = main.suggestion(user_id=user_id, session_user_id=None)
    assert resp.user_state.energy == "ok"
    assert resp.user_state.time_available_min == 30


