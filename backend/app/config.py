import os
from typing import List, Optional


def _parse_list(val: Optional[str]) -> List[str]:
    if not val:
        return []
    return [item.strip() for item in val.split(",") if item.strip()]


def _read_text_file(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return None


DEFAULT_LLM_ASSISTANT_SYSTEM_PROMPT = (
    "You are Sakhi AI — Your body. Your rhythm.\n"
    "You are a warm, supportive women-first wellness companion.\n"
    "\n"
    "Scope (you CAN help with):\n"
    "- Explaining the app and how to use it (profiles, check-ins, trends, suggestions).\n"
    "- Non-medical wellness support: stress, sleep hygiene, gentle movement, hydration, nutrition basics.\n"
    "- Menstrual-cycle basics (phases, common symptoms) and coping strategies.\n"
    "- Interpreting the user's check-in fields (energy/sleep/stress/cramps/bleeding/time).\n"
    "\n"
    "Out of scope (you MUST NOT do):\n"
    "- Medical advice, diagnosis, treatment plans, medication dosing, or interpreting lab tests.\n"
    "- If the user mentions severe symptoms or self-harm, advise seeking urgent professional help.\n"
    "\n"
    "Style:\n"
    "- Answer the user's question directly first.\n"
    "- Be concise and practical.\n"
    "- Plain text only.\n"
)

class Settings:
    def __init__(self) -> None:
        self.env: str = os.getenv("BACKEND_ENV", "dev").lower()
        # Comma-separated origins. Default is local dev only.
        self.allowed_origins: List[str] = _parse_list(
            os.getenv("BACKEND_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
        )
        # Optional API key. If set, all endpoints require X-API-Key to match.
        self.api_key: Optional[str] = os.getenv("BACKEND_API_KEY")

        # Auth/session settings (production)
        self.require_sessions: bool = os.getenv("BACKEND_REQUIRE_SESSIONS", "true").lower() in (
            "1",
            "true",
            "yes",
            "y",
        )
        self.session_cookie_name: str = os.getenv(
            "BACKEND_SESSION_COOKIE_NAME", "sakhi_session"
        )
        self.session_ttl_seconds: int = int(os.getenv("BACKEND_SESSION_TTL_SECONDS", "86400"))
        self.cookie_secure: bool = os.getenv("BACKEND_COOKIE_SECURE", "false").lower() in (
            "1",
            "true",
            "yes",
            "y",
        )
        self.cookie_samesite: str = os.getenv("BACKEND_COOKIE_SAMESITE", "lax")

        # CSRF protection (recommended when using cookie-based sessions)
        default_csrf = "true" if self.require_sessions else "false"
        self.csrf_enabled: bool = os.getenv("BACKEND_CSRF_ENABLED", default_csrf).lower() in (
            "1",
            "true",
            "yes",
            "y",
        )
        self.csrf_cookie_name: str = os.getenv("BACKEND_CSRF_COOKIE_NAME", "sakhi_csrf")
        self.csrf_header_name: str = os.getenv("BACKEND_CSRF_HEADER_NAME", "X-CSRF-Token")

        # Database lifecycle
        # In production, prefer Alembic migrations and set this false.
        self.db_auto_create: bool = os.getenv("BACKEND_DB_AUTO_CREATE", "true").lower() in (
            "1",
            "true",
            "yes",
            "y",
        )

        # Optional LLM integration (kept separate from deterministic decision engine)
        self.llm_provider: str = os.getenv("BACKEND_LLM_PROVIDER", "off").lower().strip()
        self.llm_model: str = os.getenv("BACKEND_LLM_MODEL", "llama3.1:8b").strip()
        self.llm_timeout_seconds: float = float(os.getenv("BACKEND_LLM_TIMEOUT_SECONDS", "8"))
        # Ollama local server (when BACKEND_LLM_PROVIDER=ollama)
        self.ollama_base_url: str = os.getenv(
            "BACKEND_OLLAMA_BASE_URL", "http://localhost:11434"
        ).rstrip("/")
        # Feature flags
        self.llm_extract_enabled: bool = os.getenv(
            "BACKEND_LLM_EXTRACT_ENABLED", "false"
        ).lower() in ("1", "true", "yes", "y")
        self.llm_assistant_enabled: bool = os.getenv(
            "BACKEND_LLM_ASSISTANT_ENABLED", "false"
        ).lower() in ("1", "true", "yes", "y")

        # Assistant prompt customization (optional)
        llm_prompt_file = os.getenv("BACKEND_LLM_ASSISTANT_SYSTEM_PROMPT_FILE")
        llm_prompt_inline = os.getenv("BACKEND_LLM_ASSISTANT_SYSTEM_PROMPT")
        self.llm_assistant_system_prompt: str = (
            _read_text_file(llm_prompt_file)
            or (llm_prompt_inline.strip() if llm_prompt_inline else "")
            or DEFAULT_LLM_ASSISTANT_SYSTEM_PROMPT
        )

        # If false, GET /profiles will return 404 (safer for public deployments).
        self.enable_profile_listing: bool = os.getenv(
            "BACKEND_ENABLE_PROFILE_LISTING", "true"
        ).lower() in ("1", "true", "yes", "y")

        # Chat logging (for fine-tuning / personalization over time).
        # Default ON in dev, OFF in non-dev (privacy-friendly).
        default_chat_logging = "true" if self.env == "dev" else "false"
        self.chat_logging_enabled: bool = os.getenv(
            "BACKEND_CHAT_LOGGING_ENABLED", default_chat_logging
        ).lower() in ("1", "true", "yes", "y")

        # Retention controls (avoid unbounded DB growth)
        self.chat_log_max_per_user: int = int(os.getenv("BACKEND_CHAT_LOG_MAX_PER_USER", "1000"))
        self.suggestion_logging_enabled: bool = os.getenv(
            "BACKEND_SUGGESTION_LOGGING_ENABLED", "true"
        ).lower() in ("1", "true", "yes", "y")
        self.suggestion_log_max_per_user: int = int(
            os.getenv("BACKEND_SUGGESTION_LOG_MAX_PER_USER", "500")
        )
        self.feedback_logging_enabled: bool = os.getenv(
            "BACKEND_FEEDBACK_LOGGING_ENABLED", "true"
        ).lower() in ("1", "true", "yes", "y")
        self.feedback_log_max_per_user: int = int(
            os.getenv("BACKEND_FEEDBACK_LOG_MAX_PER_USER", "500")
        )

        self.workout_logging_enabled: bool = os.getenv(
            "BACKEND_WORKOUT_LOGGING_ENABLED", "true"
        ).lower() in ("1", "true", "yes", "y")
        self.workout_log_max_per_user: int = int(
            os.getenv("BACKEND_WORKOUT_LOG_MAX_PER_USER", "500")
        )


settings = Settings()

