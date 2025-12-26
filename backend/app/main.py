import json
import secrets
import httpx
from fastapi import FastAPI, HTTPException, Query, Depends, Security, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from datetime import date, datetime, time
from typing import Dict, List, Optional

from .schemas import (
    ChatRequest,
    ChatResponse,
    FeedbackRequest,
    FeedbackResponse,
    WorkoutCreate,
    WorkoutItem,
    WorkoutListResponse,
    SuggestionResponse,
    Profile,
    ProfileCreate,
    ProfileUpdate,
    ProfileUIPrefs,
    ProfileUIPrefsUpdate,
    ProfileVerifyRequest,
    CheckinRequest,
    CheckinResponse,
    HistoryEntry,
    HistoryResponse,
    UserState,
    CheckinPayload,
)
from .decision_engine import decide_activity
from .trends import states_from_records, summarize
from .storage import Store
from .rss import get_latest_articles
from .db import init_db
from .config import settings
from .llm import llm_generate_assistant_reply
from .safety import safety_reply_for_message

app = FastAPI(title="Women-first Wellness Companion", version="0.1.0")

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def require_api_key(key: Optional[str] = Security(api_key_header)) -> None:
    if settings.api_key:
        if not key or key != settings.api_key:
            raise HTTPException(status_code=401, detail="invalid or missing api key")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = Store()

@app.middleware("http")
async def enforce_origin_for_unsafe_methods(request: Request, call_next):
    """
    Minimal CSRF hardening: reject unsafe requests with an Origin header that
    doesn't match our allowlist. (CORS alone doesn't prevent CSRF.)
    """
    if request.method not in SAFE_METHODS:
        origin = request.headers.get("origin")
        if origin and origin not in settings.allowed_origins:
            return JSONResponse(status_code=403, content={"detail": "origin not allowed"})
    return await call_next(request)


@app.on_event("startup")
def startup_event() -> None:
    init_db()


def require_session_user(request: Request) -> Optional[str]:
    """
    Production auth: validate HttpOnly session cookie and return user_id.
    Controlled by BACKEND_REQUIRE_SESSIONS (default true).
    """
    if not settings.require_sessions:
        return None
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise HTTPException(status_code=401, detail="missing session")
    user_id = store.verify_session(token)
    if not user_id:
        raise HTTPException(status_code=401, detail="invalid or expired session")
    return user_id


def require_same_user(expected_user_id: str, actual_user_id: Optional[str]) -> None:
    """
    If sessions are enabled, enforce that callers can only act on their own user_id.
    If sessions are disabled, allow legacy behavior.
    """
    if actual_user_id is None:
        return
    if expected_user_id != actual_user_id:
        raise HTTPException(status_code=403, detail="forbidden")


def require_csrf(
    request: Request,
    session_user_id: Optional[str] = Depends(require_session_user),
) -> None:
    """
    Double-submit CSRF protection for cookie sessions:
    - backend sets a non-HttpOnly CSRF cookie on login
    - frontend echoes it in a header for unsafe requests
    """
    if not settings.csrf_enabled:
        return
    if request.method in SAFE_METHODS:
        return
    # Only enforce CSRF when sessions are enabled & valid.
    if session_user_id is None:
        return
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    header_token = request.headers.get(settings.csrf_header_name)
    if not cookie_token or not header_token or cookie_token != header_token:
        raise HTTPException(status_code=403, detail="csrf token missing or invalid")


@app.post("/chat", response_model=ChatResponse, dependencies=[Depends(require_api_key)])
def chat(
    req: ChatRequest,
    session_user_id: Optional[str] = Depends(require_session_user),
    _: None = Depends(require_csrf),
) -> ChatResponse:
    """
    Chat endpoint: updates user state, runs decision engine, returns suggestion and a friendly reply.
    In a real system, an LLM would produce the assistant text; here we generate a concise placeholder.
    """
    require_same_user(req.user_id, session_user_id)

    # Anchor timestamp is only meaningful when the caller explicitly wants to apply this chat
    # to a specific check-in slot (multi check-ins per day).
    anchor_at = req.checkin_at or datetime.utcnow()
    if req.checkin_date and req.checkin_at is None:
        anchor_at = datetime.combine(req.checkin_date, anchor_at.time())
    anchor_at = anchor_at.replace(second=0, microsecond=0)
    target_date = anchor_at.date()
    # With multiple check-ins per day, fetch a larger window and dedupe by date for trends.
    history_records = store.get_history(req.user_id, limit=200)
    history_states = states_from_records(history_records)

    # Optional learning context (never blocks responses if tables/migrations aren't ready yet).
    recent_suggestion_ids: List[str] = []
    try:
        recent_suggestion_ids = [
            r.primary_id for r in store.get_suggestions(req.user_id, limit=10) if getattr(r, "primary_id", None)
        ]
    except Exception:
        recent_suggestion_ids = []

    recent_feedback: List = []
    try:
        recent_feedback = list(store.get_feedback(req.user_id, limit=10))
    except Exception:
        recent_feedback = []

    safety_reply = safety_reply_for_message(req.message)
    if safety_reply:
        # Avoid calling the LLM on safety-critical messages.
        state = store.get_state(req.user_id) or UserState(user_id=req.user_id, message=req.message)
        state.message = req.message

        # Suggestions default to the latest saved check-in unless the caller is explicitly
        # applying this chat to a specific check-in slot.
        suggestion_state = state
        if not req.apply_to_checkin:
            latest = store.get_latest_checkin_state(req.user_id)
            if latest:
                latest.message = req.message
                suggestion_state = latest

        suggestion = decide_activity(
            suggestion_state,
            history_states,
            recent_suggestion_ids=recent_suggestion_ids,
            recent_feedback=recent_feedback,
        )
        store.log_chat_message(req.user_id, "user", req.message)
        store.log_chat_message(req.user_id, "assistant", safety_reply)
        store.log_suggestion(req.user_id, suggestion, source="chat", checkin_date=target_date)
        return ChatResponse(
            assistant_message=safety_reply,
            suggestion=suggestion,
            articles=[],
            user_state=suggestion_state,
        )

    prev = store.get_state(req.user_id)
    prev_step = getattr(prev, "checkin_flow_step", None) if prev else None

    # Start the chat-first check-in flow only when:
    # - the caller opted in AND there is no saved check-in for that date, OR
    # - we already started the flow for that date and haven't finished yet.
    existing_checkin = None
    try:
        existing_checkin = (
            store.get_checkin_for_timestamp(req.user_id, anchor_at) if req.apply_to_checkin else None
        )
    except Exception:
        existing_checkin = None

    flow_in_progress = bool(
        prev
        and getattr(prev, "checkin_flow_at", None) == anchor_at
        and getattr(prev, "checkin_flow_step", None)
    )
    flow_enabled = bool(req.apply_to_checkin) and (flow_in_progress or existing_checkin is None)

    state = store.update_state(
        req.user_id,
        req.message,
        checkin_date=target_date,
        checkin_at=anchor_at,
        write_daily_checkin=bool(req.apply_to_checkin),
        checkin_flow=flow_enabled,
    )

    # Suggestions default to the latest saved check-in unless the caller is explicitly
    # applying this chat to a specific check-in slot.
    suggestion_state = state
    if not req.apply_to_checkin:
        latest = store.get_latest_checkin_state(req.user_id)
        if latest:
            latest.message = req.message
            suggestion_state = latest

    suggestion = decide_activity(
        suggestion_state,
        history_states,
        recent_suggestion_ids=recent_suggestion_ids,
        recent_feedback=recent_feedback,
    )

    # Friendly response (LLM optional; decision is always deterministic)
    flow_prompt = ""
    if flow_enabled:
        at_label = anchor_at.strftime("%H:%M")
        step = getattr(state, "checkin_flow_step", None)
        if step == "energy":
            flow_prompt = f"Quick check-in for {target_date} at {at_label}: how’s your energy right now (low / ok / high)?"
        elif step == "sleep":
            flow_prompt = "How was your sleep last night (poor / ok / great)?"
        elif step == "stress":
            flow_prompt = "How’s your stress today (low / med / high)?"
        elif step == "time":
            flow_prompt = "How much time do you have today? (e.g. 20 min)"
        elif step == "period":
            flow_prompt = "Are you on your period today? (yes / no)"
        elif step == "cramps":
            flow_prompt = "How are cramps right now (none / mild / moderate / high)?"
        elif step == "bleeding":
            flow_prompt = "How’s bleeding (none / light / medium / heavy)?"
        elif step is None:
            # Completed flow this turn.
            if prev_step is not None:
                flow_prompt = f"Saved your check-in for {target_date}."

    followup = ""
    try:
        # If the user hasn't saved this specific check-in slot yet, invite a quick check-in.
        if not store.get_checkin_for_timestamp(req.user_id, anchor_at):
            followup = (
                "\n\nIf you want me to personalize this more, reply with a quick check-in like:\n"
                "- energy (low/ok/high)\n"
                "- sleep (poor/ok/great)\n"
                "- stress (low/med/high)\n"
                "- time available (e.g. 30 min)"
            )
    except Exception:
        followup = ""

    if flow_prompt:
        reply = (
            f"{flow_prompt}\n\n"
            f"Recommended: {suggestion.primary.activity} for {suggestion.primary.duration_min} min ({suggestion.primary.intensity})."
        )
    else:
        # Provide the LLM with safe, compact historical context (aggregated + small recent window)
        # so it can explain suggestions in a more personalized way.
        trend = summarize(history_states, days=14)
        recent_checkins: List[Dict] = []
        for rec in (history_records or [])[:20]:
            try:
                st = json.loads(rec.state_json or "{}")
            except Exception:
                continue
            recent_checkins.append(
                {
                    "timestamp": rec.timestamp.isoformat() if getattr(rec, "timestamp", None) else None,
                    "checkin_date": rec.checkin_date.isoformat() if getattr(rec, "checkin_date", None) else None,
                    "energy": st.get("energy"),
                    "sleep": st.get("sleep"),
                    "stress": st.get("stress"),
                    "cramps": st.get("cramps"),
                    "bleeding": st.get("bleeding"),
                    "time_available_min": st.get("time_available_min"),
                    "location": st.get("location"),
                    "equipment": st.get("equipment"),
                }
            )
        latest_checkin = recent_checkins[0] if recent_checkins else None
        llm_context = {
            "trend_summary": {
                "days": trend.days,
                "avg_readiness": float(getattr(trend, "avg_readiness", 0.0)),
                "last_readiness": float(getattr(trend, "last_readiness", 0.0)),
                "trend": trend.trend,
            },
            # Preferred default for coaching/suggestions unless the user explicitly asks otherwise.
            "latest_checkin": latest_checkin,
            # Kept for context, but the assistant should default to latest_checkin.
            "recent_checkins": recent_checkins,
        }
        reply = llm_generate_assistant_reply(req.message, suggestion_state, suggestion, context=llm_context) or (
            f"Recommended: {suggestion.primary.activity} for {suggestion.primary.duration_min} min ({suggestion.primary.intensity})."
            f"{followup}"
        )

    # Optional: persist chat logs for training/personalization.
    store.log_chat_message(req.user_id, "user", req.message)
    store.log_chat_message(req.user_id, "assistant", reply)
    store.log_suggestion(req.user_id, suggestion, source="chat", checkin_date=target_date)

    articles = get_latest_articles(limit=3, topics=req.topics or [])

    return ChatResponse(
        assistant_message=reply,
        suggestion=suggestion,
        articles=articles,
        user_state=suggestion_state,
    )


@app.post("/feedback", response_model=FeedbackResponse, dependencies=[Depends(require_api_key)])
def feedback(
    req: FeedbackRequest,
    session_user_id: Optional[str] = Depends(require_session_user),
    _: None = Depends(require_csrf),
) -> FeedbackResponse:
    """
    Store feedback and gently adapt preferences.
    """
    require_same_user(req.user_id, session_user_id)
    updated = store.apply_feedback(req.user_id, req.feedback, checkin_date=req.checkin_date)
    return FeedbackResponse(status="ok", user_state=updated)


@app.post("/workouts", response_model=WorkoutItem, dependencies=[Depends(require_api_key)])
def create_workout(
    req: WorkoutCreate,
    session_user_id: Optional[str] = Depends(require_session_user),
    _: None = Depends(require_csrf),
) -> WorkoutItem:
    """
    Log a performed workout/exercise (manual or from a suggestion).
    """
    require_same_user(req.user_id, session_user_id)
    rec = store.log_workout(req.user_id, req)
    if not rec:
        raise HTTPException(status_code=500, detail="could not log workout")
    return WorkoutItem(
        id=int(rec.id or 0),
        performed_at=rec.performed_at,
        activity_id=rec.activity_id,
        activity=rec.activity,
        category=rec.category,
        intensity=rec.intensity,
        duration_min=int(rec.duration_min),
        notes=rec.notes,
        source=rec.source,
    )


@app.get("/workouts", response_model=WorkoutListResponse, dependencies=[Depends(require_api_key)])
def list_workouts(
    user_id: str,
    date: Optional[date] = None,
    limit: int = Query(50, ge=1, le=500),
    session_user_id: Optional[str] = Depends(require_session_user),
) -> WorkoutListResponse:
    """
    List logged workouts, optionally filtered by date (YYYY-MM-DD).
    """
    require_same_user(user_id, session_user_id)
    recs = store.get_workouts(user_id, on_date=date, limit=limit)
    items = [
        WorkoutItem(
            id=int(r.id or 0),
            performed_at=r.performed_at,
            activity_id=r.activity_id,
            activity=r.activity,
            category=r.category,
            intensity=r.intensity,
            duration_min=int(r.duration_min),
            notes=r.notes,
            source=r.source,
        )
        for r in recs
    ]
    return WorkoutListResponse(items=items)


@app.post("/checkin/autosave", dependencies=[Depends(require_api_key)])
def autosave_checkin(
    req: CheckinRequest,
    session_user_id: Optional[str] = Depends(require_session_user),
    _: None = Depends(require_csrf),
) -> Dict[str, str]:
    """
    Incremental auto-save for check-in fields (handles disconnects gracefully).
    Saves partial state without running decision engine.
    """
    require_same_user(req.user_id, session_user_id)
    state = store.apply_checkin(
        req.user_id,
        req.payload,
        checkin_at=req.checkin_at,
        checkin_date=req.checkin_date,
    )
    return {"status": "saved", "checkin_at": str(req.checkin_at or datetime.utcnow())}


@app.post("/checkin", response_model=CheckinResponse, dependencies=[Depends(require_api_key)])
def checkin(
    req: CheckinRequest,
    session_user_id: Optional[str] = Depends(require_session_user),
    _: None = Depends(require_csrf),
) -> CheckinResponse:
    """
    Daily check-in endpoint: apply structured state updates, run decision engine, return history.
    """
    require_same_user(req.user_id, session_user_id)
    state = store.apply_checkin(
        req.user_id,
        req.payload,
        checkin_at=req.checkin_at,
        checkin_date=req.checkin_date,
    )
    # With multiple check-ins per day, fetch a larger window and dedupe by date for trends.
    history_records = store.get_history(req.user_id, limit=200)
    history_states = states_from_records(history_records)

    recent_suggestion_ids: List[str] = []
    try:
        recent_suggestion_ids = [
            r.primary_id for r in store.get_suggestions(req.user_id, limit=10) if getattr(r, "primary_id", None)
        ]
    except Exception:
        recent_suggestion_ids = []

    recent_feedback: List = []
    try:
        recent_feedback = list(store.get_feedback(req.user_id, limit=10))
    except Exception:
        recent_feedback = []

    suggestion = decide_activity(
        state,
        history_states,
        recent_suggestion_ids=recent_suggestion_ids,
        recent_feedback=recent_feedback,
    )
    checkin_date_for_log = (req.checkin_at.date() if req.checkin_at else req.checkin_date)
    store.log_suggestion(req.user_id, suggestion, source="checkin", checkin_date=checkin_date_for_log)
    reply = (
        "Logged your check-in. Based on today, here's a gentle plan with options."
    )
    articles = get_latest_articles(limit=3, topics=req.topics or [])
    history_records = store.get_history(req.user_id, limit=30)
    history = HistoryResponse(
        items=[
            HistoryEntry(
                timestamp=rec.timestamp,
                checkin_date=getattr(rec, "checkin_date", None),
                user_state=UserState(**json.loads(rec.state_json)),
            )
            for rec in history_records
        ]
    )
    return CheckinResponse(
        assistant_message=reply,
        suggestion=suggestion,
        articles=articles,
        user_state=state,
        history=history,
    )


@app.get("/suggestion", response_model=SuggestionResponse, dependencies=[Depends(require_api_key)])
def suggestion(
    user_id: str,
    session_user_id: Optional[str] = Depends(require_session_user),
) -> SuggestionResponse:
    """
    Convenience endpoint to request the current suggestion without new chat text.
    """
    require_same_user(user_id, session_user_id)
    # Suggestions should default to the latest *saved check-in* (by timestamp), not "last edited".
    state = store.get_latest_checkin_state(user_id) or store.get_state(user_id)
    if not state:
        # If a profile is new and has no state yet, seed a baseline state
        state = store.apply_checkin(user_id, CheckinPayload())
    # With multiple check-ins per day, fetch a larger window and dedupe by date for trends.
    history_records = store.get_history(user_id, limit=200)
    history_states = states_from_records(history_records)
    recent_suggestion_ids: List[str] = []
    try:
        recent_suggestion_ids = [
            r.primary_id for r in store.get_suggestions(user_id, limit=10) if getattr(r, "primary_id", None)
        ]
    except Exception:
        recent_suggestion_ids = []

    recent_feedback: List = []
    try:
        recent_feedback = list(store.get_feedback(user_id, limit=10))
    except Exception:
        recent_feedback = []

    suggestion = decide_activity(
        state,
        history_states,
        recent_suggestion_ids=recent_suggestion_ids,
        recent_feedback=recent_feedback,
    )
    # Log against the latest saved check-in date if available (else today).
    try:
        latest = store.get_latest_checkin(user_id)
        checkin_date_for_log = latest.checkin_date if latest else date.today()
    except Exception:
        checkin_date_for_log = date.today()
    store.log_suggestion(user_id, suggestion, source="suggestion", checkin_date=checkin_date_for_log)
    return SuggestionResponse(suggestion=suggestion, user_state=state)


@app.get("/content", dependencies=[Depends(require_api_key)])
def content(
    limit: int = Query(5, ge=1, le=50),
    offset: int = Query(0, ge=0),
    topic: Optional[str] = None,
    topics: Optional[List[str]] = Query(None),
) -> Dict:
    topic_values: List[str] = []
    if topic:
        topic_values.append(topic)
    if topics:
        for t in topics:
            if not t:
                continue
            if "," in t:
                topic_values.extend([part.strip() for part in t.split(",") if part.strip()])
            else:
                topic_values.append(t)
    deduped: List[str] = []
    seen = set()
    for t in topic_values:
        key = t.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(t)
    return {
        "items": get_latest_articles(
            limit=limit, offset=offset, topics=deduped
        )
    }


@app.get("/profiles", response_model=List[Profile], dependencies=[Depends(require_api_key)])
def list_profiles() -> List[Profile]:
    if not settings.enable_profile_listing:
        raise HTTPException(status_code=404, detail="not found")
    profiles = store.list_profiles()
    return [
        Profile(
            user_id=p.user_id,
            name=p.name,
            pin_required=bool(p.pin_hash),
            avatar_seed=p.avatar_seed,
        )
        for p in profiles
    ]


@app.post("/profiles", response_model=Profile, dependencies=[Depends(require_api_key)])
def create_profile(req: ProfileCreate) -> Profile:
    try:
        store.create_profile(req.user_id, req.name, req.pin, req.avatar_seed)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Profile(
        user_id=req.user_id,
        name=req.name,
        pin_required=bool(req.pin),
        avatar_seed=req.avatar_seed,
    )


@app.get(
    "/profiles/{user_id}/ui",
    response_model=ProfileUIPrefs,
    dependencies=[Depends(require_api_key)],
)
def get_profile_ui_prefs(
    user_id: str,
    session_user_id: Optional[str] = Depends(require_session_user),
) -> ProfileUIPrefs:
    require_same_user(user_id, session_user_id)
    prefs = store.get_profile_ui_prefs(user_id)
    if not prefs:
        raise HTTPException(status_code=404, detail="profile not found")
    return ProfileUIPrefs(**prefs)


@app.put(
    "/profiles/{user_id}/ui",
    response_model=ProfileUIPrefs,
    dependencies=[Depends(require_api_key)],
)
def update_profile_ui_prefs(
    user_id: str,
    payload: ProfileUIPrefsUpdate,
    session_user_id: Optional[str] = Depends(require_session_user),
    _: None = Depends(require_csrf),
) -> ProfileUIPrefs:
    require_same_user(user_id, session_user_id)
    ok = store.update_profile_ui_prefs(
        user_id,
        avatar_seed=payload.avatar_seed,
        checkin_layout=payload.checkin_layout,
    )
    if not ok:
        raise HTTPException(status_code=404, detail="profile not found")
    prefs = store.get_profile_ui_prefs(user_id) or {}
    return ProfileUIPrefs(**prefs)


@app.post("/profiles/verify", dependencies=[Depends(require_api_key)])
def verify_profile(req: ProfileVerifyRequest, response: Response) -> Dict:
    ok = store.verify_profile(req.user_id, req.pin)
    if not ok:
        raise HTTPException(status_code=401, detail="invalid profile or pin")
    # Create a server-side session and set HttpOnly cookie.
    token = store.create_session(req.user_id)
    csrf_token = secrets.token_urlsafe(32)
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.session_ttl_seconds,
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.session_ttl_seconds,
    )
    # Also return the CSRF token so frontends served from a different host (e.g. localhost vs 127.0.0.1)
    # can still send the required header even if they cannot read the backend cookie via document.cookie.
    return {"status": "ok", "csrf_token": csrf_token}


@app.patch("/profiles/{user_id}", dependencies=[Depends(require_api_key)])
def update_profile(
    user_id: str,
    payload: ProfileUpdate,
    session_user_id: Optional[str] = Depends(require_session_user),
    _: None = Depends(require_csrf),
) -> Dict:
    require_same_user(user_id, session_user_id)
    ok = store.update_profile(user_id, payload.name, payload.pin)
    if not ok:
        raise HTTPException(status_code=404, detail="profile not found")
    return {"status": "ok"}


@app.delete("/profiles/{user_id}", dependencies=[Depends(require_api_key)])
def delete_profile(
    user_id: str,
    session_user_id: Optional[str] = Depends(require_session_user),
    _: None = Depends(require_csrf),
) -> Dict:
    require_same_user(user_id, session_user_id)
    ok = store.delete_profile(user_id)
    if not ok:
        raise HTTPException(status_code=404, detail="profile not found")
    return {"status": "deleted"}


@app.get("/history", response_model=HistoryResponse, dependencies=[Depends(require_api_key)])
def history(
    user_id: str,
    limit: int = Query(30, ge=1, le=2000),
    session_user_id: Optional[str] = Depends(require_session_user),
) -> HistoryResponse:
    require_same_user(user_id, session_user_id)
    records = store.get_history(user_id, limit=limit)
    return HistoryResponse(
        items=[
            HistoryEntry(
                timestamp=rec.timestamp,
                checkin_date=getattr(rec, "checkin_date", None),
                user_state=UserState(**json.loads(rec.state_json)),
            )
            for rec in records
        ]
    )


@app.get("/checkin/day", dependencies=[Depends(require_api_key)])
def get_checkin_day(
    user_id: str,
    date: date,
    checkin_time: Optional[str] = None,
    session_user_id: Optional[str] = Depends(require_session_user),
) -> Dict:
    """
    Fetch a saved check-in for a specific date. If `checkin_time` (HH:MM) is provided,
    fetch that exact check-in. Otherwise, return the latest check-in for that date.
    """
    require_same_user(user_id, session_user_id)
    rec = None
    if checkin_time:
        try:
            parts = checkin_time.split(":")
            hh = int(parts[0])
            mm = int(parts[1]) if len(parts) > 1 else 0
            at = datetime.combine(date, time(hour=hh, minute=mm)).replace(second=0, microsecond=0)
        except Exception:
            raise HTTPException(status_code=400, detail="invalid checkin_time; expected HH:MM")
        rec = store.get_checkin_for_timestamp(user_id, at)
    else:
        rec = store.get_checkin_for_date(user_id, date)
    if not rec:
        raise HTTPException(status_code=404, detail="not found")
    return {"user_state": UserState(**json.loads(rec.state_json))}


@app.get("/checkins/day", response_model=HistoryResponse, dependencies=[Depends(require_api_key)])
def list_checkins_day(
    user_id: str,
    date: date,
    session_user_id: Optional[str] = Depends(require_session_user),
) -> HistoryResponse:
    """
    List all saved check-ins for a specific date (YYYY-MM-DD), ordered by time ascending.
    """
    require_same_user(user_id, session_user_id)
    records = store.get_checkins_for_date(user_id, date)
    return HistoryResponse(
        items=[
            HistoryEntry(
                timestamp=rec.timestamp,
                checkin_date=getattr(rec, "checkin_date", None),
                user_state=UserState(**json.loads(rec.state_json)),
            )
            for rec in records
        ]
    )


@app.post("/auth/logout", dependencies=[Depends(require_api_key)])
def logout(
    request: Request,
    response: Response,
    _: Optional[str] = Depends(require_session_user),
    __: None = Depends(require_csrf),
) -> Dict:
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        store.delete_session(token)
    response.delete_cookie(settings.session_cookie_name)
    response.delete_cookie(settings.csrf_cookie_name)
    return {"status": "ok"}


@app.get("/auth/whoami", dependencies=[Depends(require_api_key)])
def whoami(session_user_id: Optional[str] = Depends(require_session_user)) -> Dict:
    return {"user_id": session_user_id}


@app.get("/llm/status", dependencies=[Depends(require_api_key)])
def llm_status() -> Dict:
    """
    Operational endpoint to confirm whether the configured local LLM is reachable.
    This does NOT send user data; it only pings the provider.
    """
    out: Dict[str, object] = {
        "provider": settings.llm_provider,
        "model": settings.llm_model,
        "extract_enabled": bool(settings.llm_extract_enabled),
        "assistant_enabled": bool(settings.llm_assistant_enabled),
    }

    # Always attempt to detect a local Ollama server (helps debug when provider is still "off").
    out["ollama_base_url"] = settings.ollama_base_url
    try:
        resp = httpx.get(
            f"{settings.ollama_base_url}/api/tags",
            timeout=min(2.0, float(settings.llm_timeout_seconds or 2.0)),
        )
        resp.raise_for_status()
        data = resp.json() or {}
        models = [m.get("name") for m in (data.get("models") or []) if isinstance(m, dict) and m.get("name")]
        out["ollama_reachable"] = True
        out["ollama_available_models"] = models[:50]
    except Exception as exc:
        out["ollama_reachable"] = False
        out["ollama_error"] = str(exc)
    return out


@app.get("/healthz")
def healthz() -> Dict:
    return {"status": "ok"}

