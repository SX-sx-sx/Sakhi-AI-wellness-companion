# Project Overview
- Purpose: Local, privacy-first women-centered wellness companion that chats, suggests cycle/symptom/readiness-aware activities/workouts, explains choices, and can surface RSS-based or curated wellness articles.
- Design: Rule-first decision engine (explainable) + optional LLM for conversational tone/state extraction.
- Scope: Comfort/safety oriented; not medical/diagnostic advice.

# What’s Done
- Backend (FastAPI): `/chat`, `/checkin`, `/suggestion`, `/feedback`, `/content`, `/profiles`, `/history`
- Health: `GET /healthz`
- Decision engine: Catalog-backed scoring engine with primary/backup/minimum + optional session plan (warmup/main/cooldown), using trends + recent feedback/suggestion history when available
- Persistence: SQLModel + configurable `DATABASE_URL` (SQLite for local dev, Postgres recommended for prod)
- Auth: Server-side sessions via HttpOnly cookie; optional `BACKEND_API_KEY` gate for all endpoints
- Security: 4-digit PIN is stored as salted PBKDF2 hash (legacy SHA-256 upgraded on successful verify)
- Security: CSRF protection for cookie sessions (double-submit cookie)
- Content: RSS aggregation from multiple sources + caching + curated fallback
- LLM (optional): Ollama integration for state extraction and assistant tone (decision engine remains deterministic)
- Logging (optional): Chat log storage for fine-tuning; suggestion + feedback logs for personalization/variety (with retention caps)
- Frontend (vanilla HTML/CSS/JS): Profile gate (up to 5 profiles), optional PIN, chat + check-in UI, articles tab with infinite scroll, trends/history spark bars
- Frontend: Suggestion cards show a session plan (when available) and provide quick feedback buttons
- Demo: `backend/scripts/seed_audit_user_checkins.py` can create/update an **Audit User** (PIN `0000`) and seed ~3 years of realistic check-ins for a showcase
- Lifecycle script: `start.sh` supports setup/start/stop/status/logs/clear-db and also `start-frontend` / `start-backend` / `migrate` / `llm` / `train` / `specs`
- Tests: minimal pytest suite for decision engine + store security

# Known Issues / Gaps
- **Migrations**: Alembic is included (`backend/alembic/`). For production, run `./start.sh migrate` and set `BACKEND_DB_AUTO_CREATE=false`. If `BACKEND_DB_AUTO_CREATE=false`, `./start.sh start` will auto-run migrations before starting the backend.
- **CSRF**: double-submit CSRF protection is implemented for cookie sessions. Clients must send `X-CSRF-Token` matching the `sakhi_csrf` cookie (frontend does this automatically).
- **Profile enumeration**: `GET /profiles` can be disabled via `BACKEND_ENABLE_PROFILE_LISTING=false` for public deployments.

# What’s Pending / Next
- Personalization: Expand “chat-first check-in” UX so the assistant can gather missing fields conversationally (not just extract them), and persist more structured workout outcomes.
- Reliability: Add CI, structured logging/metrics, and validate concurrency with Postgres.
- Product UX: Settings screen (tone/verbosity, privacy toggles, API base URL, RSS opt-in), better trends visualizations, and improved error states.
- Packaging: Add a production deploy guide for your target platform (VM/K8s/PaaS).

# How to Run (dev)
1) `./start.sh setup`
2) `./start.sh migrate` (recommended)
3) `./start.sh start`
4) Open `http://127.0.0.1:3000` (recommended; `localhost` redirects to keep cookie sessions reliable)

Optional env:
- `BACKEND_API_KEY`: require `X-API-Key` header. In the frontend, set `localStorage.apiKey` to the same value.
- `BACKEND_ALLOWED_ORIGINS`: comma-separated list (default `http://localhost:3000,http://127.0.0.1:3000`)
- `DATABASE_URL`: set to Postgres in production (example: `postgresql+psycopg://user:pass@host:5432/dbname`)

# Notes
- Local data (SQLite default) lives at `backend/data/app.db` when `DATABASE_URL` is unset.

