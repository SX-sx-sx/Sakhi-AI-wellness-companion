#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Convenience: load .env if present (key=value lines), so `./start.sh start` works
# "out of the box" after copying env.example -> .env.
if [[ -f "$ROOT/.env" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ROOT/.env"
  set +a
fi

BACKEND_DIR="$ROOT/backend"
FRONTEND_DIR="$ROOT/frontend"
TRAIN_DIR="$ROOT/training"
VENV_DIR="$BACKEND_DIR/.venv"
TRAIN_VENV_DIR="$TRAIN_DIR/.venv"
DATA_DIR="$BACKEND_DIR/data"
LOG_DIR="$DATA_DIR"
BACKEND_PID="$DATA_DIR/backend.pid"
FRONTEND_PID="$DATA_DIR/frontend.pid"
BACKEND_LOG="$LOG_DIR/backend.log"
FRONTEND_LOG="$LOG_DIR/frontend.log"
PYTHON="$VENV_DIR/bin/python"
TRAIN_PYTHON="$TRAIN_VENV_DIR/bin/python"
UVICORN="$VENV_DIR/bin/uvicorn"
ALEMBIC="$VENV_DIR/bin/alembic"
OLLAMA_BIN="${OLLAMA_BIN:-ollama}"
BACKEND_HOST="${BACKEND_HOST:-0.0.0.0}"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"
RELOAD="${RELOAD:-false}"
DB_URL="${DATABASE_URL:-}"
DEFAULT_UVICORN_WORKERS=2
if [[ -z "$DB_URL" || "$DB_URL" == sqlite* ]]; then
  DEFAULT_UVICORN_WORKERS=1
fi
UVICORN_WORKERS="${UVICORN_WORKERS:-$DEFAULT_UVICORN_WORKERS}"
TAIL_LINES="${TAIL_LINES:-200}"

msg() { echo "[$1] $2"; }
info() { msg "INFO" "$1"; }
warn() { msg "WARN" "$1"; }

# Wait for an HTTP endpoint to become reachable (best-effort).
wait_for_http() {
  local url="$1"
  local attempts="${2:-20}"
  local delay="${3:-0.5}"
  for _ in $(seq 1 "$attempts"); do
    if curl -fsS "$url" >/dev/null 2>&1; then
      return 0
    fi
    sleep "$delay"
  done
  return 1
}

detect_os() {
  uname -s 2>/dev/null || echo "unknown"
}

detect_arch() {
  uname -m 2>/dev/null || echo "unknown"
}

detect_mem_gb() {
  local os
  os="$(detect_os | tr '[:upper:]' '[:lower:]')"
  if [[ "$os" == "darwin" ]]; then
    local bytes
    bytes="$(sysctl -n hw.memsize 2>/dev/null || echo 0)"
    echo $((bytes / 1024 / 1024 / 1024))
    return
  fi
  if [[ -r /proc/meminfo ]]; then
    local kb
    kb="$(awk '/MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)"
    echo $((kb / 1024 / 1024))
    return
  fi
  echo 0
}

resolve_ollama_bin() {
  local candidate="${1:-ollama}"
  if command -v "$candidate" >/dev/null 2>&1; then
    echo "$candidate"
    return
  fi
  # Common user-local install path (no sudo).
  if [[ -x "$HOME/.local/bin/ollama" ]]; then
    echo "$HOME/.local/bin/ollama"
    return
  fi
  # WSL often has access to Windows executables.
  if command -v ollama.exe >/dev/null 2>&1; then
    echo "ollama.exe"
    return
  fi
  # If we're in WSL and ollama.exe is installed on Windows but not on PATH, try `where`.
  if command -v cmd.exe >/dev/null 2>&1 && command -v wslpath >/dev/null 2>&1; then
    local win_path
    win_path="$(cmd.exe /c where ollama 2>/dev/null | tr -d '\r' | head -n 1 || true)"
    if [[ -n "${win_path:-}" ]]; then
      local wsl_bin
      wsl_bin="$(wslpath -u "$win_path" 2>/dev/null || true)"
      if [[ -n "${wsl_bin:-}" ]]; then
        echo "$wsl_bin"
        return
      fi
    fi
  fi
  echo ""
}

suggest_ollama_model() {
  local mem os
  mem="$(detect_mem_gb)"
  os="$(detect_os | tr '[:upper:]' '[:lower:]')"

  # Defaults picked for CPU-only environments and typical laptop RAM.
  # You can always override by passing an explicit model name to `./start.sh llm <model>`.
  if [[ "$os" == "darwin" ]]; then
    # Apple Silicon can run 7B-class models reasonably well.
    echo "mistral"
    return
  fi

  if [[ "$mem" -ge 32 ]]; then
    echo "mistral"
  elif [[ "$mem" -ge 16 ]]; then
    echo "llama3.2:3b"
  else
    echo "llama3.2:1b"
  fi
}

suggest_training_defaults() {
  # Prints: base_model|count|max_seq_len|batch|grad_accum|device
  local mem os
  mem="$(detect_mem_gb)"
  os="$(detect_os | tr '[:upper:]' '[:lower:]')"

  if [[ "$os" == "darwin" ]]; then
    # macOS (M-series): use MPS.
    if [[ "$mem" -ge 32 ]]; then
      echo "mistralai/Mistral-7B-Instruct-v0.2|10000|2048|1|4|mps"
    elif [[ "$mem" -ge 24 ]]; then
      echo "mistralai/Mistral-7B-Instruct-v0.2|4000|1024|1|4|mps"
    else
      echo "TinyLlama/TinyLlama-1.1B-Chat-v1.0|10000|1024|1|4|mps"
    fi
    return
  fi

  # Linux/WSL CPU-only: keep it small.
  if [[ "$mem" -ge 32 ]]; then
    echo "TinyLlama/TinyLlama-1.1B-Chat-v1.0|4000|1024|1|4|cpu"
  elif [[ "$mem" -ge 16 ]]; then
    echo "TinyLlama/TinyLlama-1.1B-Chat-v1.0|2000|768|1|6|cpu"
  else
    echo "TinyLlama/TinyLlama-1.1B-Chat-v1.0|800|512|1|8|cpu"
  fi
}

ensure_data_dir() {
  mkdir -p "$DATA_DIR"
}

ensure_venv() {
  if [[ ! -x "$PYTHON" ]]; then
    info "Creating virtual environment at $VENV_DIR"
    python3 -m venv "$VENV_DIR"
  fi
}

install_deps() {
  ensure_venv
  info "Upgrading pip/setuptools/wheel"
  "$PYTHON" -m pip install --upgrade pip setuptools wheel
  info "Installing backend requirements"
  "$PYTHON" -m pip install -r "$BACKEND_DIR/requirements.txt"
}

ensure_train_venv() {
  if [[ ! -d "$TRAIN_DIR" ]]; then
    warn "Training directory not found at $TRAIN_DIR"
    exit 1
  fi
  if [[ ! -x "$TRAIN_PYTHON" ]]; then
    info "Creating training virtual environment at $TRAIN_VENV_DIR"
    python3 -m venv "$TRAIN_VENV_DIR"
  fi
  info "Installing training requirements"
  "$TRAIN_PYTHON" -m pip install --upgrade pip setuptools wheel
  "$TRAIN_PYTHON" -m pip install -r "$TRAIN_DIR/requirements.txt"
  if ! "$TRAIN_PYTHON" -c "import torch" >/dev/null 2>&1; then
    warn "PyTorch not found in training venv; installing 'torch' (platform-specific wheel)."
    "$TRAIN_PYTHON" -m pip install torch
  fi
}

is_running() {
  local pid_file="$1"
  if [[ ! -f "$pid_file" ]]; then
    return 1
  fi
  local pid
  pid="$(cat "$pid_file")"
  if [[ -z "${pid:-}" ]]; then
    return 1
  fi
  if kill -0 "$pid" 2>/dev/null; then
    return 0
  fi
  return 1
}

start_backend() {
  if is_running "$BACKEND_PID"; then
    warn "Backend already running (pid $(cat "$BACKEND_PID"))"
    return
  fi

  ensure_data_dir
  install_deps
  : >"$BACKEND_LOG"

  # If the app is configured to NOT auto-create tables, ensure migrations are applied
  # before starting the server (so `./start.sh start` works after setting .env).
  local db_auto="${BACKEND_DB_AUTO_CREATE:-true}"
  if [[ "$(echo "$db_auto" | tr '[:upper:]' '[:lower:]')" =~ ^(0|false|no|n)$ ]]; then
    info "BACKEND_DB_AUTO_CREATE=false; running migrations before starting backend"
    alembic_upgrade_with_fallback
  fi

  local cmd=("$UVICORN" "app.main:app" "--host" "$BACKEND_HOST" "--port" "$BACKEND_PORT")
  if [[ "$RELOAD" == "true" ]]; then
    cmd+=("--reload")
  else
    cmd+=("--workers" "$UVICORN_WORKERS")
  fi

  info "Starting backend on $BACKEND_HOST:$BACKEND_PORT"
  (
    cd "$BACKEND_DIR"
    nohup "${cmd[@]}" >>"$BACKEND_LOG" 2>&1 &
    echo $! >"$BACKEND_PID"
  )

  # Give the process a moment, then wait for /healthz so "start" works out of the box.
  sleep 0.5
  if is_running "$BACKEND_PID"; then
    local health_host="127.0.0.1"
    local health_url="http://${health_host}:${BACKEND_PORT}/healthz"
    if wait_for_http "$health_url" "${BACKEND_HEALTH_ATTEMPTS:-20}" "${BACKEND_HEALTH_DELAY_SECONDS:-0.5}"; then
      info "Backend healthy at $health_url (pid $(cat "$BACKEND_PID")), log: $BACKEND_LOG"
    else
      warn "Backend started but healthcheck didn't respond yet; check $BACKEND_LOG"
      info "Tried: $health_url"
    fi
  else
    warn "Backend failed to start; check $BACKEND_LOG"
  fi
}

start_frontend() {
  if is_running "$FRONTEND_PID"; then
    warn "Frontend already running (pid $(cat "$FRONTEND_PID"))"
    return
  fi

  ensure_data_dir
  ensure_venv
  : >"$FRONTEND_LOG"

  info "Starting frontend on http://localhost:$FRONTEND_PORT"
  (
    cd "$ROOT"
    nohup "$PYTHON" -m http.server "$FRONTEND_PORT" -d "$FRONTEND_DIR" >>"$FRONTEND_LOG" 2>&1 &
    echo $! >"$FRONTEND_PID"
  )

  sleep 1
  if is_running "$FRONTEND_PID"; then
    info "Frontend started (pid $(cat "$FRONTEND_PID")), log: $FRONTEND_LOG"
  else
    warn "Frontend failed to start; check $FRONTEND_LOG"
  fi
}

stop_pid() {
  local pid_file="$1" name="$2"
  if ! is_running "$pid_file"; then
    warn "$name not running"
    rm -f "$pid_file"
    return
  fi

  local pid
  pid="$(cat "$pid_file")"
  info "Stopping $name (pid $pid)"
  kill "$pid" 2>/dev/null || true
  for _ in {1..10}; do
    if ! kill -0 "$pid" 2>/dev/null; then
      break
    fi
    sleep 0.5
  done
  if kill -0 "$pid" 2>/dev/null; then
    warn "$name did not exit, forcing"
    kill -9 "$pid" 2>/dev/null || true
  fi
  rm -f "$pid_file"
}

status_pid() {
  local pid_file="$1" label="$2"
  if is_running "$pid_file"; then
    echo "$label: running (pid $(cat "$pid_file"))"
  else
    echo "$label: stopped"
  fi
}

clear_db() {
  local db="$DATA_DIR/app.db"
  if [[ -f "$db" ]]; then
    rm -f "$db"
    info "Deleted $db"
  else
    info "No db found at $db"
  fi
}

logs() {
  local file="$1" label="$2"
  if [[ -f "$file" ]]; then
    echo "--- $label (last $TAIL_LINES lines) ---"
    tail -n "$TAIL_LINES" "$file"
  else
    echo "$label log not found ($file)"
  fi
}

serve_backend() {
  ensure_data_dir
  install_deps
  info "Running backend in foreground on $BACKEND_HOST:$BACKEND_PORT (reload enabled)"
  cd "$BACKEND_DIR"
  exec "$UVICORN" app.main:app --host "$BACKEND_HOST" --port "$BACKEND_PORT" --reload
}

migrate_db() {
  ensure_data_dir
  install_deps
  info "Running database migrations (alembic upgrade head)"
  alembic_upgrade_with_fallback
}

compendium_import() {
  install_deps
  ensure_data_dir
  local pdf="${1:-$ROOT/1_2024-adult-compendium_1_2024.pdf}"
  local out="${2:-$BACKEND_DIR/data/compendium_2024.json}"
  info "Importing Compendium PDF -> $out"
  "$PYTHON" "$BACKEND_DIR/scripts/import_compendium_2024.py" --pdf "$pdf" --out "$out"
  info "Compendium import complete. The backend will auto-load it on restart."
}

alembic_upgrade_with_fallback() {
  (
    cd "$BACKEND_DIR"
    set +e
    "$ALEMBIC" -c alembic.ini upgrade head
    status=$?
    if [[ $status -ne 0 ]]; then
      warn "Migrations failed (likely existing DB created via create_all). Attempting to stamp baseline and retry..."
      # Baseline revision included in this repo (initial tables).
      "$ALEMBIC" -c alembic.ini stamp 1a2b3c4d5e6f
      status=$?
      if [[ $status -ne 0 ]]; then
        warn "Failed to stamp baseline; aborting"
        exit $status
      fi
      "$ALEMBIC" -c alembic.ini upgrade head
      status=$?
    fi
    exit $status
  )
}

llm_setup() {
  local arg="${1:-auto}"
  local model="$arg"
  if [[ -z "$model" || "$model" == "auto" ]]; then
    model="$(suggest_ollama_model)"
  fi

  local ollama
  ollama="$(resolve_ollama_bin "$OLLAMA_BIN")"
  if [[ -z "$ollama" ]]; then
    warn "Ollama not found. Install it (Windows: install Ollama and ensure ollama.exe is available; macOS/Linux: install 'ollama')."
    warn "Then run: ./start.sh llm ${model}"
    exit 1
  fi

  info "Pulling Ollama model: $model"
  if ! "$ollama" pull "$model"; then
    warn "Ollama registry pull failed for '$model'. Falling back to direct GGUF download (Hugging Face) and local import."
    local repo="TheBloke/TinyLlama-1.1B-Chat-v1.0-GGUF"
    local file="tinyllama-1.1b-chat-v1.0.Q4_K_M.gguf"
    local url="https://huggingface.co/${repo}/resolve/main/${file}"
    local models_dir="$BACKEND_DIR/data/models"
    mkdir -p "$models_dir"
    local gguf_path="$models_dir/$file"
    info "Downloading GGUF: $repo/$file"
    curl -L --fail --retry 3 --retry-delay 2 -C - -o "$gguf_path" "$url"
    model="$gguf_path"
  fi

  # Create a lightweight policy-wrapped model from the chosen base (or GGUF path).
  local out_dir="$BACKEND_DIR/data"
  mkdir -p "$out_dir"
  local tmp_modelfile="$out_dir/Modelfile.sakhi-ai"
  cat >"$tmp_modelfile" <<EOF
FROM $model

SYSTEM """
You are Sakhi AI — Your body. Your rhythm.
You are a warm, supportive women-first wellness companion.

Scope:
- Help with the Sakhi AI app (profiles, check-ins, trends, suggestions).
- Non-medical wellness support: stress, sleep hygiene, gentle movement, hydration, nutrition basics.
- Menstrual-cycle basics (phases, common symptoms) and coping strategies.

Limits:
- Do NOT provide medical advice, diagnosis, treatment plans, medication dosing, or interpret lab tests.
- If the user describes severe symptoms or self-harm, advise seeking urgent professional help.
"""

PARAMETER temperature 0.4
PARAMETER top_p 0.9
EOF
  info "Creating custom model 'sakhi-ai' from base '$model'"
  "$ollama" create sakhi-ai -f "$tmp_modelfile"
  info "LLM setup complete. You can set: BACKEND_LLM_MODEL=sakhi-ai"
}

train_llm() {
  ensure_train_venv

  local defaults
  defaults="$(suggest_training_defaults)"
  local suggested_base suggested_count suggested_seq suggested_bs suggested_acc suggested_device
  IFS="|" read -r suggested_base suggested_count suggested_seq suggested_bs suggested_acc suggested_device <<<"$defaults"

  local base_model="${TRAIN_BASE_MODEL:-$suggested_base}"
  local count="${TRAIN_COUNT:-$suggested_count}"
  local seed="${TRAIN_SEED:-42}"
  local dataset="${TRAIN_DATASET:-$TRAIN_DIR/data/sakhi_ai_sft.generated.jsonl}"
  local out_root="${TRAIN_OUT_DIR:-$TRAIN_DIR/out}"
  local lora_dir="${TRAIN_LORA_DIR:-$out_root/lora}"
  local merged_dir="${TRAIN_MERGED_DIR:-$out_root/merged}"
  local model_name="${TRAIN_MODEL_NAME:-sakhi-ai-mistral-ft}"
  local quant="${TRAIN_GGUF_QUANT:-Q4_K_M}"

  # Default device: mps on macOS, cpu elsewhere.
  local os_name
  os_name="$(uname -s | tr '[:upper:]' '[:lower:]')"
  local device="${TRAIN_DEVICE:-}"
  if [[ -z "$device" ]]; then
    device="$suggested_device"
  fi

  info "Generating synthetic dataset ($count conversations) -> $dataset"
  mkdir -p "$(dirname "$dataset")"
  "$TRAIN_PYTHON" "$TRAIN_DIR/generate_sft.py" --output "$dataset" --count "$count" --seed "$seed" --max_turns "${TRAIN_MAX_TURNS:-2}"

  # Optionally include chat logs from the running DB.
  if [[ "${TRAIN_INCLUDE_LOGS:-false}" == "true" ]]; then
    ensure_venv
    local logs_out="$TRAIN_DIR/data/sakhi_ai_chatlogs.jsonl"
    info "Exporting chat logs -> $logs_out"
    (
      cd "$BACKEND_DIR"
      "$PYTHON" -m app.chat_export --output "$logs_out"
    )
    local combined="$TRAIN_DIR/data/sakhi_ai_combined.jsonl"
    info "Combining synthetic + logs -> $combined"
    cat "$dataset" "$logs_out" > "$combined"
    dataset="$combined"
  fi

  info "Training LoRA adapter (device=$device) -> $lora_dir"
  mkdir -p "$out_root"
  local use_4bit_flag=()
  if [[ "${TRAIN_USE_4BIT:-false}" == "true" ]]; then
    use_4bit_flag=(--use_4bit --device cuda)
  else
    use_4bit_flag=(--device "$device")
  fi

  "$TRAIN_PYTHON" "$TRAIN_DIR/train_lora.py" \
    --dataset "$dataset" \
    --base_model "$base_model" \
    --output_dir "$lora_dir" \
    --max_seq_len "${TRAIN_MAX_SEQ_LEN:-$suggested_seq}" \
    --epochs "${TRAIN_EPOCHS:-1}" \
    --lr "${TRAIN_LR:-2e-4}" \
    --batch_size "${TRAIN_BATCH_SIZE:-$suggested_bs}" \
    --grad_accum "${TRAIN_GRAD_ACCUM:-$suggested_acc}" \
    "${use_4bit_flag[@]}"

  info "Merging LoRA -> $merged_dir"
  "$TRAIN_PYTHON" "$TRAIN_DIR/merge_lora.py" \
    --base_model "$base_model" \
    --adapter_dir "$lora_dir" \
    --output_dir "$merged_dir"

  if [[ "${TRAIN_EXPORT_GGUF:-true}" == "true" ]]; then
    info "Exporting GGUF (quant=$quant)"
    bash "$TRAIN_DIR/export_gguf.sh" "$merged_dir" "$out_root/$model_name" "$quant"
  fi

  if [[ "${TRAIN_CREATE_OLLAMA:-true}" == "true" ]]; then
    local ollama
    ollama="$(resolve_ollama_bin "$OLLAMA_BIN")"
    if [[ -z "$ollama" ]]; then
      warn "Ollama not found on PATH; skipping ollama create. Install Ollama and run:"
      warn "  ollama create $model_name -f <generated Modelfile>"
      return
    fi
    local gguf_path="$out_root/$model_name.$quant.gguf"
    if [[ ! -f "$gguf_path" ]]; then
      warn "GGUF not found at $gguf_path; cannot create Ollama model."
      return
    fi
    local tmp_modelfile="$out_root/Modelfile.$model_name"
    cat >"$tmp_modelfile" <<EOF
FROM $gguf_path

SYSTEM """
You are Sakhi AI — Your body. Your rhythm.
You are a warm, supportive women-first wellness companion.

Scope:
- Help with the Sakhi AI app (profiles, check-ins, trends, suggestions).
- Non-medical wellness support: stress, sleep hygiene, gentle movement, hydration, nutrition basics.
- Menstrual-cycle basics (phases, common symptoms) and coping strategies.

Limits:
- Do NOT provide medical advice, diagnosis, treatment plans, medication dosing, or interpret lab tests.
- If the user describes severe symptoms or self-harm, advise seeking urgent professional help.
"""

PARAMETER temperature 0.4
PARAMETER top_p 0.9
EOF
    info "Creating Ollama model '$model_name' from GGUF"
    "$ollama" create "$model_name" -f "$tmp_modelfile"
  fi
}

show_specs() {
  local os arch mem model defaults
  os="$(detect_os)"
  arch="$(detect_arch)"
  mem="$(detect_mem_gb)"
  model="$(suggest_ollama_model)"
  defaults="$(suggest_training_defaults)"
  echo "os=$os"
  echo "arch=$arch"
  echo "ram_gb=$mem"
  echo "suggested_ollama_model=$model"
  echo "suggested_training_defaults=$defaults"
  echo ""
  echo "You can override with:"
  echo "- ./start.sh llm <model>"
  echo "- TRAIN_BASE_MODEL=... TRAIN_COUNT=... TRAIN_DEVICE=... ./start.sh train"
}

usage() {
  cat <<EOF
Usage: $(basename "$0") <command>

Commands:
  setup            Create venv and install backend dependencies
  migrate          Run Alembic migrations (upgrade to head)
  compendium [pdf] Import the 2024 Adult Compendium PDF into backend/data/compendium_2024.json (gitignored)
  llm [auto|model] Pull an Ollama model (auto-picks based on device RAM/OS) and create the custom model 'sakhi-ai'
  specs            Print detected device specs and recommended defaults for llm/train
  train            Train/fine-tune an LLM (recommended to run on macOS Apple Silicon)
  start            Start backend and frontend (background)
  start-backend    Start backend only (background)
  start-frontend   Start frontend only (background)
  stop             Stop backend and frontend
  stop-backend     Stop backend only
  stop-frontend    Stop frontend only
  status           Show status of backend/frontend
  logs             Tail both logs (env TAIL_LINES to change lines)
  logs-backend     Tail backend log
  logs-frontend    Tail frontend log
  clear-db         Delete backend/data/app.db
  serve            Run backend in foreground with --reload (dev)
EOF
}

command="${1:-}"

case "$command" in
  setup)
    install_deps
    ;;
  migrate)
    migrate_db
    ;;
  compendium)
    compendium_import "${2:-$ROOT/1_2024-adult-compendium_1_2024.pdf}" "${3:-$BACKEND_DIR/data/compendium_2024.json}"
    ;;
  llm)
    llm_setup "${2:-auto}"
    ;;
  specs)
    show_specs
    ;;
  train)
    train_llm
    ;;
  start)
    start_backend
    start_frontend
    ;;
  start-backend)
    start_backend
    ;;
  start-frontend)
    start_frontend
    ;;
  stop)
    stop_pid "$BACKEND_PID" "backend"
    stop_pid "$FRONTEND_PID" "frontend"
    ;;
  stop-backend)
    stop_pid "$BACKEND_PID" "backend"
    ;;
  stop-frontend)
    stop_pid "$FRONTEND_PID" "frontend"
    ;;
  status)
    status_pid "$BACKEND_PID" "backend"
    status_pid "$FRONTEND_PID" "frontend"
    ;;
  logs)
    logs "$BACKEND_LOG" "backend"
    logs "$FRONTEND_LOG" "frontend"
    ;;
  logs-backend)
    logs "$BACKEND_LOG" "backend"
    ;;
  logs-frontend)
    logs "$FRONTEND_LOG" "frontend"
    ;;
  clear-db)
    clear_db
    ;;
  serve)
    serve_backend
    ;;
  *)
    usage
    ;;
esac

