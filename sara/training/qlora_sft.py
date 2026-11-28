"""Optional QLoRA SFT entry point. Invoked only by TrainingManager.run_training."""
from __future__ import annotations
import json, os
from pathlib import Path


def main() -> None:
    # Optional dependencies are imported only when the user explicitly starts training.
    import torch
    from datasets import load_dataset
    from transformers import (AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig,
                              TrainingArguments, Trainer, DataCollatorForSeq2Seq)
    from peft import LoraConfig, prepare_model_for_kbit_training, get_peft_model

    cfg = json.loads(os.environ["SARA_TRAIN_CONFIG"])
    data_path = os.environ["SARA_TRAIN_DATASET"]
    output_dir = Path(os.environ["SARA_TRAIN_OUTPUT"])
    if not torch.cuda.is_available(): raise RuntimeError("CUDA is required for this initial QLoRA profile")
    major, _ = torch.cuda.get_device_capability(0)
    compute_dtype = torch.bfloat16 if major >= 8 and torch.cuda.is_bf16_supported() else torch.float16
    bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                             bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=compute_dtype)
    tokenizer = AutoTokenizer.from_pretrained(cfg["base_model"], use_fast=True)
    if tokenizer.pad_token is None: tokenizer.pad_token = tokenizer.eos_token
    model = AutoModelForCausalLM.from_pretrained(cfg["base_model"], quantization_config=bnb,
                                                  device_map="auto", torch_dtype=compute_dtype)
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    lora = LoraConfig(r=cfg["lora_rank"], lora_alpha=cfg["lora_alpha"],
                      lora_dropout=cfg["lora_dropout"], bias="none", task_type="CAUSAL_LM",
                      target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
    model = get_peft_model(model, lora)
    raw = load_dataset("json", data_files=data_path, split="train")
    max_len = int(cfg["max_seq_length"])

    def tokenize(row):
        prompt = row["prompt"] + "\n"
        full = prompt + row["completion"] + tokenizer.eos_token
        p = tokenizer(prompt, add_special_tokens=True, truncation=True, max_length=max_len)
        f = tokenizer(full, add_special_tokens=True, truncation=True, max_length=max_len)
        labels = list(f["input_ids"])
        mask_len = min(len(p["input_ids"]), len(labels))
        labels[:mask_len] = [-100] * mask_len
        f["labels"] = labels
        return f

    tokenized = raw.map(tokenize, remove_columns=raw.column_names)
    args = TrainingArguments(output_dir=str(output_dir), per_device_train_batch_size=1,
        gradient_accumulation_steps=int(cfg["gradient_accumulation_steps"]), max_steps=int(cfg["max_steps"]),
        learning_rate=float(cfg["learning_rate"]), logging_steps=5, save_steps=int(cfg["save_steps"]),
        save_total_limit=3, fp16=compute_dtype == torch.float16, bf16=compute_dtype == torch.bfloat16,
        gradient_checkpointing=True, optim="paged_adamw_8bit", lr_scheduler_type="cosine",
        warmup_ratio=0.03, report_to="none", seed=int(cfg["seed"]),
        dataloader_pin_memory=True, remove_unused_columns=False)
    trainer = Trainer(model=model, args=args, train_dataset=tokenized,
                      data_collator=DataCollatorForSeq2Seq(tokenizer=tokenizer, padding=True))
    trainer.train()
    model.save_pretrained(output_dir / "adapter")
    tokenizer.save_pretrained(output_dir / "adapter")
    (output_dir / "training_metadata.json").write_text(json.dumps({"base_model": cfg["base_model"],
        "method": "QLoRA", "adapter": "adapter", "steps": int(cfg["max_steps"]),
        "warning": "This is an adapter, not a standalone merged model."}, indent=2), encoding="utf-8")

if __name__ == "__main__": main()
