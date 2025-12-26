"""
Merge a LoRA adapter into a base Hugging Face model and save the merged model.

After this step, you can export the merged model to GGUF (llama.cpp) and import into Ollama.
"""

from __future__ import annotations

import argparse
import os


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Merge LoRA adapter into base model.")
    p.add_argument("--base_model", required=True, help="HF base model id or local path.")
    p.add_argument("--adapter_dir", required=True, help="Directory with LoRA adapter (peft).")
    p.add_argument("--output_dir", required=True, help="Where to write the merged HF model.")
    p.add_argument("--dtype", default="float16", choices=["float16", "bfloat16", "float32"])
    return p.parse_args()


def main() -> None:
    args = _parse_args()

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    dtype_map = {
        "float16": torch.float16,
        "bfloat16": torch.bfloat16,
        "float32": torch.float32,
    }
    dtype = dtype_map[args.dtype]

    os.makedirs(args.output_dir, exist_ok=True)

    model = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        device_map="auto",
        torch_dtype=dtype,
    )
    model = PeftModel.from_pretrained(model, args.adapter_dir, device_map="auto")
    model = model.merge_and_unload()
    model.save_pretrained(args.output_dir, safe_serialization=True)

    # Prefer tokenizer saved with the adapter; fall back to base tokenizer.
    try:
        tok = AutoTokenizer.from_pretrained(args.adapter_dir, use_fast=True)
    except Exception:
        tok = AutoTokenizer.from_pretrained(args.base_model, use_fast=True)
    tok.save_pretrained(args.output_dir)

    print(f"Merged model written to: {args.output_dir}")


if __name__ == "__main__":
    main()


