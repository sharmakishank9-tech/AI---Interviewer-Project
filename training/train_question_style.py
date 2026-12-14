"""Run the authorized, limited on-screen question-style LoRA experiment."""
import argparse
import gc
import hashlib
import json
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
os.environ.setdefault("HF_HOME", str(BASE / "data/hf-home"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
MODEL_ID = "HuggingFaceTB/SmolLM2-135M-Instruct"


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def probes(preview):
    rows = [{"id": f"training-topic-{i}", "kind": "in_sample_topic", "messages": r["prompt"]}
            for i, r in enumerate(preview["examples"][:3], start=1)]
    recording = preview["proposed_evaluation_recording"]
    transcript = (BASE / "data/transcripts" / (recording + ".txt")).read_text(encoding="utf-8")
    for name, stamps in [("retrieval", ["00:01:50", "00:01:56", "00:02:03"]),
                         ("attention", ["00:06:01", "00:06:06", "00:06:10", "00:06:15", "00:06:19", "00:06:24"])]:
        lines = [line for line in transcript.splitlines() if any(line.startswith(f"[{s}]") for s in stamps)]
        if len(lines) != len(stamps):
            raise ValueError("Held-out source excerpt changed; review probe selection")
        rows.append({"id": name, "kind": "held_out_recording_unscored", "recording_id": recording,
                     "source_excerpt": "\n".join(lines), "role_status": "candidate role inferred; speaker not verified",
                     "messages": [{"role": "system", "content": "You are an interviewer. Ask one concise follow-up question about the provided answer. Do not answer it or invent candidate experience."},
                                  {"role": "user", "content": "Interview answer excerpt (automatic transcription):\n" + "\n".join(lines)}]})
    rows.append({"id": "unseen-topic", "kind": "authored_unscored_probe",
                 "messages": [preview["examples"][0]["prompt"][0],
                              {"role": "user", "content": "Ask an interview question about resolving disagreement during a code review."}]})
    return rows


def generate(model, tokenizer, rows):
    import torch
    model.eval()
    results = []
    for row in rows:
        inputs = tokenizer.apply_chat_template(row["messages"], add_generation_prompt=True,
                                              tokenize=True, return_dict=True, return_tensors="pt")
        with torch.inference_mode():
            tokens = model.generate(**inputs, max_new_tokens=64, do_sample=False,
                                    pad_token_id=tokenizer.pad_token_id, use_cache=True)
        answer = tokenizer.decode(tokens[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        results.append({**row, "response": answer, "question_marks": answer.count("?"),
                        "generated_tokens": int(tokens.shape[1] - inputs["input_ids"].shape[1])})
        print(f"Generated probe: {row['id']}", flush=True)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download-only", action="store_true")
    parser.add_argument("--epochs", type=int, default=3)
    args = parser.parse_args()
    location_file = BASE / "data/question_style/model_location.json"
    if args.download_only:
        from huggingface_hub import snapshot_download
        path = snapshot_download(MODEL_ID, cache_dir=str(BASE / "data/model-cache"),
            allow_patterns=["config.json", "generation_config.json", "model.safetensors", "tokenizer.json",
                            "tokenizer_config.json", "special_tokens_map.json", "vocab.json", "merges.txt", "README.md", "LICENSE*"])
        save(location_file, {"model_id": MODEL_ID, "local_path": path, "revision": Path(path).name})
        print("Model downloaded to project cache", flush=True)
        return
    if args.epochs < 1:
        parser.error("epochs must be positive")
    output = BASE / "output/question_style"
    if (output / "adapter").exists():
        parser.error("An adapter already exists; preserve this run before starting another")
    from prepare_question_style import prepare
    preview = prepare()
    location = json.loads(location_file.read_text(encoding="utf-8"))
    rows = preview["examples"]
    if preview["proposed_training_recording"] == preview["proposed_evaluation_recording"]:
        raise ValueError("Recording leakage")
    probe_rows = probes(preview)
    manifest = {**preview, "status": "authorized_question_style_experiment",
                "authorization": "User approved the limited question-style experiment in this conversation.",
                "model": location, "epochs": args.epochs,
                "source_reference_sha256": hashlib.sha256((BASE / "data/visual_question_reference.json").read_bytes()).hexdigest()}
    save(output / "manifest.json", manifest)
    import torch
    from datasets import Dataset
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import LoraConfig, PeftModel
    from trl import SFTConfig, SFTTrainer
    torch.set_num_threads(2)
    torch.manual_seed(42)
    tokenizer = AutoTokenizer.from_pretrained(location["local_path"], local_files_only=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    dataset = Dataset.from_list([{k: r[k] for k in ("prompt", "completion")} for r in rows])
    if any(len(tokenizer.apply_chat_template(r["prompt"] + r["completion"])) > 256 for r in rows):
        raise ValueError("Example exceeds configured context length")
    model = AutoModelForCausalLM.from_pretrained(location["local_path"], local_files_only=True, dtype=torch.float32)
    trainer = SFTTrainer(model=model, processing_class=tokenizer, train_dataset=dataset, eval_dataset=dataset,
        peft_config=LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05, target_modules=["q_proj", "v_proj"], task_type="CAUSAL_LM"),
        args=SFTConfig(output_dir=str(output), num_train_epochs=args.epochs, learning_rate=2e-4,
                       per_device_train_batch_size=1, per_device_eval_batch_size=1,
                       gradient_accumulation_steps=1, max_length=256, completion_only_loss=True,
                       use_cpu=True, bf16=False, fp16=False, report_to="none", save_strategy="no",
                       seed=42, logging_steps=1, dataloader_pin_memory=False))
    initial = {n: p.detach().clone() for n, p in trainer.model.named_parameters() if p.requires_grad}
    batch = next(iter(trainer.get_train_dataloader()))
    if not (batch["labels"] == -100).any() or not (batch["labels"] != -100).any():
        raise RuntimeError("Invalid completion-only supervision")
    print("Evaluating base model on training examples (not held-out loss)", flush=True)
    before_loss = trainer.evaluate()["eval_loss"]
    before = generate(trainer.model, tokenizer, probe_rows)
    save(output / "before.json", before)
    print("Starting actual question-style LoRA training", flush=True)
    training = trainer.train()
    changed = sum(not torch.equal(initial[n], p.detach()) for n, p in trainer.model.named_parameters() if n in initial)
    if not changed:
        raise RuntimeError("Training did not change adapter weights")
    after_loss = trainer.evaluate()["eval_loss"]
    after = generate(trainer.model, tokenizer, probe_rows)
    save(output / "after.json", after)
    trainer.save_model(str(output / "adapter"))
    tokenizer.save_pretrained(str(output / "adapter"))
    steps = trainer.state.global_step
    del initial, batch, trainer, model
    gc.collect()
    reloaded_base = AutoModelForCausalLM.from_pretrained(location["local_path"], local_files_only=True, dtype=torch.float32)
    reloaded = PeftModel.from_pretrained(reloaded_base, str(output / "adapter"), local_files_only=True)
    replay = generate(reloaded, tokenizer, probe_rows[:1])[0]["response"]
    if replay != after[0]["response"]:
        raise RuntimeError("Reloaded adapter response differs from saved run")
    report = {"model_trained": True, "task": "question_style_generation", "model": location,
              "training_examples": len(rows), "optimizer_steps": steps, "changed_adapter_tensors": changed,
              "in_sample_loss_before": before_loss, "in_sample_loss_after": after_loss,
              "training_metrics": training.metrics, "adapter_reload_verified": True,
              "held_out_recording": preview["proposed_evaluation_recording"],
              "held_out_accuracy": None, "held_out_loss": None,
              "limits": ["Seven question targets from one on-screen document; high memorization risk.",
                         "Training-set loss is not evidence of generalization.",
                         "Held-out video probes have no verified interviewer targets and are unscored.",
                         "This run does not establish adaptive interviewing, speaker accuracy, or candidate assessment."],
              "comparisons": [{"id": a["id"], "kind": a["kind"], "before": b["response"], "after": a["response"]} for b, a in zip(before, after)]}
    save(output / "report.json", report)
    manifest["model_trained"] = True
    manifest["status"] = "completed_limited_question_style_experiment"
    save(output / "manifest.json", manifest)
    print(json.dumps({k: report[k] for k in ["model_trained", "optimizer_steps", "changed_adapter_tensors", "in_sample_loss_before", "in_sample_loss_after", "adapter_reload_verified"]}), flush=True)


if __name__ == "__main__":
    main()
