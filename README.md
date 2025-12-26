# Sakhi AI — Your body. Your rhythm

Women-centered wellness companion with a **rule-first**, explainable activity suggestion engine and a lightweight web UI.

## Architecture
- **Backend**: FastAPI (`backend/app/`)
  - User state + history stored in SQLite via SQLModel (configurable via `DATABASE_URL`)
  - RSS aggregation with caching + curated fallback (`/content`)
  - **Auth**: Server-side sessions via **HttpOnly cookie** (PIN is never stored client-side)
  - **Multiple check-ins per day**: Each check-in is timestamped; users can log multiple times
  - **Workout logging**: Record completed exercises/workouts with `POST /workouts`
  - **Incremental auto-save**: `POST /checkin/autosave` saves partial state (handles disconnects gracefully)
- **Frontend**: Vanilla HTML/CSS/JS (`frontend/`)
  - Profile gate + chat + check-in + articles + history
  - Cookie-based auth (`credentials: "include"`)
  - **Interactive clock time picker**: Drag, wheel scroll, or type to select check-in time
  - **Auto-save**: Check-in fields auto-save to backend after 1.5s of inactivity (survives disconnects)
  - **Workout recording**: "Log workout" buttons on suggestions to track completed activities

## Local Development

### Run
```bash
# Optional: copy env.example -> .env (start.sh auto-loads it)
./start.sh setup
./start.sh migrate   # optional (recommended for production-style DB setup)
./start.sh start
```

Open:
- Frontend: `http://127.0.0.1:3000` (recommended). `http://localhost:3000` will redirect to `127.0.0.1` to keep cookie sessions working reliably.
- Backend docs: `http://127.0.0.1:8000/docs` (WSL-safe), or `http://localhost:8000/docs`
- Healthcheck: `http://127.0.0.1:8000/healthz`

### Stop
```bash
./start.sh stop
```

## Configuration
Copy `env.example` into your preferred secret manager / `.env` (don’t commit it).

Key env vars:
- **`BACKEND_ALLOWED_ORIGINS`**: comma-separated list (required when using cookies)
- **`BACKEND_API_KEY`**: optional API key for all endpoints (header `X-API-Key`)
- **`BACKEND_REQUIRE_SESSIONS`**: defaults to `true` (production-safe)
- **`DATABASE_URL`**: defaults to local SQLite file under `backend/data/`
- **`BACKEND_CHAT_LOGGING_ENABLED`**: store chat messages in DB (useful for fine-tuning; consider privacy)
- **Retention**: `BACKEND_CHAT_LOG_MAX_PER_USER`, `BACKEND_SUGGESTION_LOG_MAX_PER_USER`, `BACKEND_FEEDBACK_LOG_MAX_PER_USER`

## Production Notes (Important)

### Security defaults you should enable
- **HTTPS**: set `BACKEND_COOKIE_SECURE=true` behind TLS
- **Disable profile enumeration**: set `BACKEND_ENABLE_PROFILE_LISTING=false` for public deployments
- **Use a real database**: prefer Postgres over SQLite (set `DATABASE_URL`)

### CSRF (cookie sessions)
When `BACKEND_REQUIRE_SESSIONS=true`, the backend enables **CSRF protection** by default:
- On login (`POST /profiles/verify`), the backend sets a non-HttpOnly CSRF cookie (`sakhi_csrf`).
- For unsafe requests (POST/PATCH/DELETE) the client must send `X-CSRF-Token: <cookie value>`.

The bundled frontend does this automatically.

### Chat-first check-in (Assistant tab)
The Assistant can apply your chat messages to a specific day’s check-in (so trends/history and the workout engine stay consistent).

The frontend sends:
- `checkin_date` (YYYY-MM-DD)
- `apply_to_checkin: true`

When enabled, the backend:
- updates the user state from the chat message
- saves it into that day’s `DailyCheckinRecord`
- asks one short follow-up question at a time until the quick check-in is complete

### Migrations (Alembic)
This repo includes Alembic migrations under `backend/alembic/`.

Recommended production flow:
1) Run `./start.sh migrate`
2) Set `BACKEND_DB_AUTO_CREATE=false` (so the app doesn’t auto-create tables)

Note: if you set `BACKEND_DB_AUTO_CREATE=false`, `./start.sh start` will automatically run migrations before starting the backend.

### Frontend API base URL
`frontend/app.js` supports:
- `?api=http://your-api-host:8000` query param
- `<meta name="api-base" content="/api" />` (same-origin proxy setups)
- `localStorage.apiBase`

### Data & logs
Runtime files are intentionally ignored by git:
- `backend/data/` (SQLite db, logs, pid files)

## Demo / audit data (recommended for showcases)
To populate the UI with realistic multi-year data, you can seed an **Audit User** profile with ~3 years of check-ins.

```bash
# Creates/updates "Audit User" and sets PIN=0000, then seeds ~3 years of check-ins
./backend/.venv/bin/python backend/scripts/seed_audit_user_checkins.py --years 3 --pin 0000 --reset
```

Then log in as **Audit User** with PIN **0000** and open the **Trends** tab.

## Postgres (recommended)
Install Postgres locally and set `DATABASE_URL`, for example:

```bash
export DATABASE_URL="postgresql+psycopg://USER:PASS@localhost:5432/DBNAME"
./start.sh start
```

## Testing
```bash
python -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
pytest -q
```

## Optional: Local LLM (Ollama)
You can optionally enable an LLM for:
- **state extraction** (turns free-form text into structured fields)
- **assistant tone** (friendly reply while keeping decisions deterministic)

## Workout recommendation engine (v2)
The backend uses a **rule-first** recommendation engine backed by an exercise catalog:
- Catalog: `backend/app/exercise_catalog.py`
- Trends summary (from daily check-ins): `backend/app/trends.py`
- Scoring/selection: `backend/app/decision_engine.py`

The engine:
- uses **today’s check-in** + **recent history** (Trends) to set an intensity cap
- filters workouts by **time available**, **location**, and **equipment**
- returns **primary / backup / minimum** options
- includes an optional **session plan** (warmup/main/cooldown) for the primary option
- uses recent **suggestion history** + **feedback** (if available) to avoid repetition and be more conservative when workouts feel “too hard”
- can optionally let the **LLM explain** the chosen plan (but the plan itself stays deterministic)

### Workout catalog sources (important)
- The default workout catalog is **curated** (safe, explainable options).
- You can enrich it with **real MET values** from the **2024 Adult Compendium of Physical Activities** by importing the PDF into a local JSON file (kept out of git by default):
  - `./start.sh compendium ./1_2024-adult-compendium_1_2024.pdf` (recommended), or
  - `python3 backend/scripts/import_compendium_2024.py --pdf <path-to-pdf> --out backend/data/compendium_2024.json`
  - Set (optional): `BACKEND_COMPENDIUM_ENABLED=true` (default), `BACKEND_COMPENDIUM_MODE=workouts`

### Quick setup (Mistral)
1) Install Ollama, then pull a model:

```bash
./start.sh llm mistral
```

2) Enable LLM features:

```bash
export BACKEND_LLM_PROVIDER=ollama
export BACKEND_LLM_MODEL=sakhi-ai
export BACKEND_LLM_EXTRACT_ENABLED=true
export BACKEND_LLM_ASSISTANT_ENABLED=true
./start.sh start
```

### Assistant “scope” / policy prompt (optional)
The backend ships with a default assistant prompt that:
- answers the user’s question
- stays within wellness + app features
- avoids medical advice

You can override it with:
- `BACKEND_LLM_ASSISTANT_SYSTEM_PROMPT` (inline), or
- `BACKEND_LLM_ASSISTANT_SYSTEM_PROMPT_FILE` (recommended)

### Fine-tuning (optional, advanced)
If you want both:
- strict “what I can talk about” behavior **and**
- better instruction-following in your app’s tone,

you can fine-tune a small adapter (LoRA/QLoRA) and then import the result into Ollama.

See `training/README.md`.

#### macOS (Apple Silicon) quickstart
On a Mac, you can run an end-to-end fine-tune via:

```bash
# 1) Generate 10k synthetic conversations, train a LoRA adapter, merge, export GGUF
./start.sh train
```

You can override defaults using env vars like:
- `TRAIN_BASE_MODEL` (HuggingFace model id)
- `TRAIN_COUNT` (default 10000)
- `TRAIN_DEVICE` (default `mps` on macOS)
- `TRAIN_EXPORT_GGUF=true|false`
- `TRAIN_CREATE_OLLAMA=true|false`

Env:
- `BACKEND_LLM_PROVIDER=ollama`
- `BACKEND_LLM_EXTRACT_ENABLED=true`
- `BACKEND_LLM_ASSISTANT_ENABLED=true`
- `BACKEND_OLLAMA_BASE_URL` (default `http://localhost:11434`)
- `BACKEND_LLM_MODEL` (default `llama3.1:8b`)


