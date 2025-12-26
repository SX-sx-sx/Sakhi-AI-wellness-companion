from typing import Any, Dict, List, Optional
from typing_extensions import Annotated
from datetime import datetime, date
from pydantic import BaseModel, Field


Pin = Annotated[
    str,
    Field(
        min_length=4,
        max_length=4,
        pattern=r"^\d{4}$",
        description="4-digit numeric PIN",
    ),
]


class ActivityOption(BaseModel):
    id: Optional[str] = None
    activity: str
    category: str
    intensity: str
    duration_min: int
    focus: Optional[str] = None
    # Universal classification metadata (optional). Mirrors backend/app/workout.schema.json.
    classification: Optional[Dict[str, Any]] = None


class PlanBlock(BaseModel):
    """
    A lightweight, human-readable session block.
    """

    name: str  # "warmup" | "main" | "cooldown"
    duration_min: int
    steps: List[str] = Field(default_factory=list)


class SessionPlan(BaseModel):
    total_min: int
    blocks: List[PlanBlock] = Field(default_factory=list)


class Suggestion(BaseModel):
    primary: ActivityOption
    backup: ActivityOption
    minimum: ActivityOption
    why: str
    evidence: List[Dict[str, str]] = Field(default_factory=list)
    session: Optional[SessionPlan] = None


class UserState(BaseModel):
    user_id: str
    message: str
    cycle_phase: str = "unknown"
    cycle_day: Optional[int] = None
    bleeding: str = "none"
    cramps: str = "none"
    energy: str = "ok"
    sleep: str = "ok"
    stress: str = "med"
    mood: str = "calm"
    soreness: str = "none"
    motivation: str = "ok"
    time_available_min: int = 20
    location: str = "home"
    equipment: str = "none"
    injury_flags: List[str] = Field(default_factory=list)
    preference: str = "gentle"
    goal_hint: str = "feel better"
    phase_history: List[str] = Field(default_factory=list)
    # Chat-first check-in flow (optional, lightweight)
    checkin_flow_date: Optional[date] = None
    checkin_flow_at: Optional[datetime] = None
    checkin_flow_step: Optional[str] = None


class Article(BaseModel):
    title: str
    link: str
    source: str
    topic: str = "general"
    summary: str = ""
    author: Optional[str] = None
    published_at: Optional[str] = None
    image: Optional[str] = None


class ChatRequest(BaseModel):
    user_id: str
    message: str
    topics: Optional[List[str]] = None
    checkin_date: Optional[date] = None
    checkin_at: Optional[datetime] = None
    apply_to_checkin: bool = False


class ChatResponse(BaseModel):
    assistant_message: str
    suggestion: Suggestion
    articles: List[Article]
    user_state: UserState


class FeedbackPayload(BaseModel):
    perceived_effort: str = "ok"
    enjoyment: str = "ok"
    pain_after: str = "none"
    completed: bool = True


class FeedbackRequest(BaseModel):
    user_id: str
    feedback: FeedbackPayload
    checkin_date: Optional[date] = None


class FeedbackResponse(BaseModel):
    status: str
    user_state: UserState


class SuggestionResponse(BaseModel):
    suggestion: Suggestion
    user_state: UserState


class Profile(BaseModel):
    user_id: str
    name: str
    pin_required: bool = False
    avatar_seed: Optional[str] = None


class ProfileCreate(BaseModel):
    user_id: str
    name: str
    pin: Optional[Pin] = None
    avatar_seed: Optional[str] = None


class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    pin: Optional[Pin] = None


class ProfileUIPrefs(BaseModel):
    avatar_seed: Optional[str] = None
    checkin_layout: Optional[Dict[str, Any]] = None


class ProfileUIPrefsUpdate(BaseModel):
    avatar_seed: Optional[str] = Field(default=None, max_length=128)
    checkin_layout: Optional[Dict[str, Any]] = None


class ProfileVerifyRequest(BaseModel):
    user_id: str
    pin: Optional[Pin] = None


class HistoryEntry(BaseModel):
    timestamp: datetime
    checkin_date: Optional[date] = None
    user_state: UserState


class HistoryResponse(BaseModel):
    items: List[HistoryEntry]


class CheckinPayload(BaseModel):
    message: Optional[str] = None
    cycle_phase: Optional[str] = None
    cycle_day: Optional[int] = None
    bleeding: Optional[str] = None
    cramps: Optional[str] = None
    energy: Optional[str] = None
    sleep: Optional[str] = None
    stress: Optional[str] = None
    mood: Optional[str] = None
    soreness: Optional[str] = None
    motivation: Optional[str] = None
    time_available_min: Optional[int] = None
    location: Optional[str] = None
    equipment: Optional[str] = None
    preference: Optional[str] = None
    goal_hint: Optional[str] = None
    injury_flags: Optional[List[str]] = None


class CheckinRequest(BaseModel):
    user_id: str
    checkin_date: Optional[date] = None
    checkin_at: Optional[datetime] = None
    payload: CheckinPayload
    topics: Optional[List[str]] = None


class CheckinResponse(BaseModel):
    assistant_message: str
    suggestion: Suggestion
    articles: List[Article]
    user_state: UserState
    history: HistoryResponse


class WorkoutCreate(BaseModel):
    user_id: str
    performed_at: Optional[datetime] = None
    activity_id: Optional[str] = None
    activity: str
    category: str
    intensity: str
    duration_min: int
    notes: Optional[str] = None
    source: str = "manual"  # "manual" | "suggestion"


class WorkoutItem(BaseModel):
    id: int
    performed_at: datetime
    activity_id: Optional[str] = None
    activity: str
    category: str
    intensity: str
    duration_min: int
    notes: Optional[str] = None
    source: str = "manual"


class WorkoutListResponse(BaseModel):
    items: List[WorkoutItem]

