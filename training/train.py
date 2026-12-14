"""LoRA fine-tuning; completion-only loss teaches interviewer responses."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="Hugging Face model ID or local model directory")
    parser.add_argument("--epochs", type=float, default=1)
    parser.add_argument("--max-length", type=int, default=2048)
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    paths = [base / "data" / (name + ".jsonl") for name in ("train", "eval")]
    if not all(path.exists() for path in paths):
        parser.error("Build reviewed train/eval data with prepare.py first")
    rows = [[json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line] for p in paths]
    if not all(rows) or {r["recording_id"] for r in rows[0]} & {r["recording_id"] for r in rows[1]}:
        parser.error("Empty split or recording leakage")
    from datasets import Dataset
    from peft import LoraConfig
    from transformers import AutoTokenizer
    from trl import SFTConfig, SFTTrainer
    import torch
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    if not tokenizer.chat_template:
        parser.error("Use an instruction model with a chat template")
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    # Fail rather than silently truncate away the candidate answer or target.
    for split in rows:
        for row in split:
            if len(tokenizer.apply_chat_template(row["prompt"] + row["completion"])) > args.max_length:
                parser.error("Example exceeds max length; review context length before training")
    datasets = [Dataset.from_list([{k: r[k] for k in ("prompt", "completion")} for r in split]) for split in rows]
    output = base / "output"
    trainer = SFTTrainer(
        model=args.model, processing_class=tokenizer,
        train_dataset=datasets[0], eval_dataset=datasets[1],
        peft_config=LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05, target_modules="all-linear", task_type="CAUSAL_LM"),
        args=SFTConfig(output_dir=str(output), num_train_epochs=args.epochs,
                       per_device_train_batch_size=1, per_device_eval_batch_size=1,
                       gradient_accumulation_steps=4, learning_rate=5e-5,
                       max_length=args.max_length, completion_only_loss=True,
                       bf16=False, fp16=False, use_cpu=not torch.cuda.is_available(),
                       report_to="none", save_strategy="no", seed=42, logging_steps=1))
    before = trainer.evaluate()
    trainer.train()
    after = trainer.evaluate()
    trainer.save_model(str(output / "adapter"))
    tokenizer.save_pretrained(str(output / "adapter"))
    (output / "evaluation.json").write_text(json.dumps({"base_model": args.model, "before": before, "after": after,
        "note": "Held-out loss is an early diagnostic, not a measure of interview quality. Human mock-interview evaluation is required."}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
