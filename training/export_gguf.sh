#!/usr/bin/env bash
set -euo pipefail

# Convert a merged HF model directory into GGUF and quantize it for Ollama.
#
# Usage:
#   bash training/export_gguf.sh <MERGED_HF_DIR> <OUTPUT_PREFIX> [QUANT]
#
# Example:
#   bash training/export_gguf.sh training/out/merged training/out/sakhi-ai-mistral-ft Q4_K_M

MERGED_DIR="${1:-}"
OUT_PREFIX="${2:-}"
QUANT="${3:-Q4_K_M}"

if [[ -z "$MERGED_DIR" || -z "$OUT_PREFIX" ]]; then
  echo "Usage: $0 <MERGED_HF_DIR> <OUTPUT_PREFIX> [QUANT]" >&2
  exit 1
fi

if [[ ! -d "$MERGED_DIR" ]]; then
  echo "Merged HF model dir not found: $MERGED_DIR" >&2
  exit 1
fi

LLAMA_DIR="${LLAMA_DIR:-training/llama.cpp}"

if [[ ! -d "$LLAMA_DIR" ]]; then
  echo "[info] Cloning llama.cpp into $LLAMA_DIR"
  git clone https://github.com/ggerganov/llama.cpp "$LLAMA_DIR"
fi

# Build llama.cpp tools (CPU by default; set LLAMA_CUDA=1 to build with CUDA)
if [[ ! -x "$LLAMA_DIR/build/bin/llama-quantize" && ! -x "$LLAMA_DIR/build/bin/quantize" ]]; then
  echo "[info] Building llama.cpp"
  CUDA_FLAG="OFF"
  if [[ "${LLAMA_CUDA:-0}" == "1" ]]; then
    CUDA_FLAG="ON"
  fi
  cmake -S "$LLAMA_DIR" -B "$LLAMA_DIR/build" -DGGML_CUDA="$CUDA_FLAG"
  cmake --build "$LLAMA_DIR/build" -j
fi

F16_GGUF="${OUT_PREFIX}.f16.gguf"
OUT_GGUF="${OUT_PREFIX}.${QUANT}.gguf"

echo "[info] Converting HF -> GGUF (f16): $F16_GGUF"
python3 "$LLAMA_DIR/convert_hf_to_gguf.py" "$MERGED_DIR" --outfile "$F16_GGUF" --outtype f16

QUANT_BIN=""
if [[ -x "$LLAMA_DIR/build/bin/llama-quantize" ]]; then
  QUANT_BIN="$LLAMA_DIR/build/bin/llama-quantize"
elif [[ -x "$LLAMA_DIR/build/bin/quantize" ]]; then
  QUANT_BIN="$LLAMA_DIR/build/bin/quantize"
fi

if [[ -z "$QUANT_BIN" ]]; then
  echo "Could not find quantize binary in $LLAMA_DIR/build/bin" >&2
  exit 1
fi

echo "[info] Quantizing -> $OUT_GGUF ($QUANT)"
"$QUANT_BIN" "$F16_GGUF" "$OUT_GGUF" "$QUANT"

echo "[done] Wrote: $OUT_GGUF"


