# Fine-tuning (Optional, Advanced)

This repo supports **policy + prompt** control (already in the backend), and also an **optional LoRA/QLoRA fine-tuning pipeline** so the model:
- answers questions more reliably in the Sakhi AI style
- learns “what it can talk about” via examples (in addition to the system prompt)

## Important notes
- Fine-tuning is fastest with a GPU, but this repo supports:
  - **CPU** (slow, but works for small runs / smoke tests)
  - **macOS Apple Silicon (MPS)** (recommended for laptop training on a MacBook Pro)
  - **CUDA** (optional, best throughput if you have an NVIDIA GPU)
- Do **NOT** train on real user data unless you have explicit consent and a privacy plan.
- Keep the runtime **system prompt** enabled even after fine-tuning (defense-in-depth).

## 1) Setup a training environment

Install PyTorch for your CUDA version first (see PyTorch install docs), then:

```bash
python3 -m venv .venv-train
source .venv-train/bin/activate
pip install -U pip
pip install -r training/requirements.txt
```

## 2) Create a dataset

Dataset format is **JSONL**. Each line should contain:

```json
{"messages":[{"role":"system","content":"..."},{"role":"user","content":"..."},{"role":"assistant","content":"..."}]}
```

For this project, the assistant replies in **plain text** (the backend still enforces a safety + scope system prompt at runtime).

Start from:
- `training/data/sakhi_ai_sft.example.jsonl` (tiny example)

### Generate 10k synthetic conversations (recommended first step)

```bash
python training/generate_sft.py \
  --output training/data/sakhi_ai_sft.generated.jsonl \
  --count 10000
```

## 3) Train a LoRA adapter (QLoRA)

Example (Mistral 7B Instruct):

```bash
python training/train_lora.py \
  --dataset training/data/sakhi_ai_sft.generated.jsonl \
  --base_model mistralai/Mistral-7B-Instruct-v0.2 \
  --output_dir training/out/lora \
  --max_seq_len 2048
```

Outputs:
- `training/out/lora/` (adapter weights + tokenizer)

### CUDA-only QLoRA (optional)
If you have an NVIDIA GPU and want 4-bit QLoRA:
- install: `pip install -r training/requirements-cuda.txt`
- run training with: `--use_4bit --device cuda`

## 4) Merge the adapter into the base model

```bash
python training/merge_lora.py \
  --base_model mistralai/Mistral-7B-Instruct-v0.2 \
  --adapter_dir training/out/lora \
  --output_dir training/out/merged
```

## 5) Export to GGUF and import into Ollama

Ollama works best with **GGUF** models. Use `llama.cpp` for conversion + quantization.

```bash
bash training/export_gguf.sh training/out/merged training/out/sakhi-ai-mistral-ft
```

This produces something like:
- `training/out/sakhi-ai-mistral-ft.Q4_K_M.gguf`

Then create an Ollama model:

```bash
ollama create sakhi-ai-mistral-ft -f training/ollama/Modelfile.sakhi-ai-mistral-ft
```

Finally, point the backend at it:

```bash
export BACKEND_LLM_PROVIDER=ollama
export BACKEND_LLM_MODEL=sakhi-ai-mistral-ft
export BACKEND_LLM_EXTRACT_ENABLED=true
export BACKEND_LLM_ASSISTANT_ENABLED=true
./start.sh start
```

## Recommendation
If you only need “stays on-topic + safe”, prefer **prompt/policy only**.
Fine-tuning is best when you have:
- a clear target style
- many high-quality examples
- a test set to detect regressions (hallucinations/safety/formatting).

## Convenience command
You can run an end-to-end fine-tune via `start.sh` (auto-detects sensible defaults):

```bash
./start.sh train
```

Useful overrides:
- `TRAIN_BASE_MODEL` (HuggingFace model id)
- `TRAIN_COUNT` (synthetic conversation count)
- `TRAIN_DEVICE` (`cpu` | `mps` | `cuda`)
- `TRAIN_EXPORT_GGUF=true|false`
- `TRAIN_CREATE_OLLAMA=true|false`


