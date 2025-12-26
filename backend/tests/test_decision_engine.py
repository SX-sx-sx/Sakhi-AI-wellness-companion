import sys
from pathlib import Path

# Allow `import app.*` from backend/ directory
sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.decision_engine import decide_activity
from app.schemas import UserState


def test_decide_activity_high_pain_prefers_gentle() -> None:
    state = UserState(user_id="u1", message="")
    state.cramps = "high"
    state.bleeding = "heavy"

    suggestion = decide_activity(state)
    assert suggestion.primary.intensity in ("very low", "low")
    assert "calm" in suggestion.why.lower() or "low" in suggestion.why.lower()


