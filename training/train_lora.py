"""
LoRA/QLoRA SFT trainer for Sakhi AI-style assistant behavior.

This is intentionally optional and not used by the running app.
It produces a LoRA adapter that you can merge + export to GGUF for Ollama.
"""

from __future__ import annotations

import argparse
import os
from typing import Any, Dict, List


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Train a LoRA adapter for a chat model (SFT).")
    p.add_argument("--dataset", required=True, help="Path to JSONL dataset with a 'messages' field.")
    p.add_argument("--base_model", default="mistralai/Mistral-7B-Instruct-v0.2")
    p.add_argument("--output_dir", required=True)
    p.add_argument("--max_seq_len", type=int, default=2048)
    p.add_argument("--epochs", type=int, default=1)
    p.add_argument("--lr", type=float, default=2e-4)
    p.add_argument("--batch_size", type=int, default=1)
    p.add_argument("--grad_accum", type=int, default=4)
    p.add_argument("--warmup_ratio", type=float, default=0.03)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--device", default="auto", choices=["auto", "cpu", "mps", "cuda"])
    p.add_argument("--use_4bit", action="store_true", default=False, help="CUDA-only QLoRA (requires bitsandbytes).")
    p.add_argument("--gradient_checkpointing", action="store_true", default=True)
    p.add_argument("--no_gradient_checkpointing", action="store_false", dest="gradient_checkpointing")
    p.add_argument("--bf16", action="store_true", default=False)
    p.add_argument("--fp16", action="store_true", default=True)
    return p.parse_args()


def main() -> None:
    args = _parse_args()

    # Heavy imports kept inside main so `python -m pydoc` etc stays light.
    import torch
    from datasets import load_dataset
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        TrainingArguments,
    )
    from trl import SFTTrainer

    os.makedirs(args.output_dir, exist_ok=True)

    tokenizer = AutoTokenizer.from_pretrained(args.base_model, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    device = args.device
    if device == "auto":
        if torch.cuda.is_available():
            device = "cuda"
        elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            device = "mps"
        else:
            device = "cpu"

    # Safe defaults per device
    if device == "cpu":
        args.fp16 = False
        args.bf16 = False
        compute_dtype = torch.float32
    else:
        compute_dtype = torch.bfloat16 if args.bf16 else torch.float16
    quant_config = None
    model_kwargs: Dict[str, Any] = {}

    if args.use_4bit:
        if device != "cuda":
            raise SystemExit("ERROR: --use_4bit requires CUDA. On Mac M-series, use --device mps (no 4-bit).")
        quant_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=compute_dtype,
            bnb_4bit_use_double_quant=True,
        )
        model_kwargs["quantization_config"] = quant_config
        model_kwargs["device_map"] = "auto"
    else:
        model_kwargs["torch_dtype"] = compute_dtype

    model = AutoModelForCausalLM.from_pretrained(args.base_model, **model_kwargs)
    model.config.use_cache = False
    if args.gradient_checkpointing:
        model.gradient_checkpointing_enable()
    if device == "mps":
        model.to("mps")
    elif device == "cpu":
        model.to("cpu")

    # Prepare for LoRA fine-tuning.
    if args.use_4bit:
        model = prepare_model_for_kbit_training(model)

    lora = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=[
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
    )
    model = get_peft_model(model, lora)

    ds = load_dataset("json", data_files=args.dataset, split="train")

    def to_text(example: Dict[str, Any]) -> Dict[str, str]:
        messages: List[Dict[str, str]] = example.get("messages") or []
        if hasattr(tokenizer, "apply_chat_template") and messages:
            text = tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=False
            )
        else:
            # Fallback: simple role-prefixed transcript (works, but less ideal).
            parts = []
            for m in messages:
                role = (m.get("role") or "user").upper()
                content = m.get("content") or ""
                parts.append(f"{role}: {content}")
            text = "\n".join(parts)
        return {"text": text}

    ds = ds.map(to_text, remove_columns=ds.column_names)

    train_args = TrainingArguments(
        output_dir=args.output_dir,
        num_train_epochs=args.epochs,
        learning_rate=args.lr,
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        warmup_ratio=args.warmup_ratio,
        logging_steps=10,
        save_steps=200,
        save_total_limit=2,
        bf16=args.bf16,
        fp16=args.fp16 and not args.bf16,
        optim="paged_adamw_8bit" if args.use_4bit else "adamw_torch",
        lr_scheduler_type="cosine",
        seed=args.seed,
        report_to=[],
    )

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        args=train_args,
        train_dataset=ds,
        dataset_text_field="text",
        max_seq_length=args.max_seq_len,
        packing=True,
    )

    trainer.train()
    trainer.save_model(args.output_dir)
    tokenizer.save_pretrained(args.output_dir)

    print(f"Saved LoRA adapter to: {args.output_dir}")


if __name__ == "__main__":
    main()


