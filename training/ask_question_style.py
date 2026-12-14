"""Try the experimental question-style adapter; not a validated live interviewer."""
import argparse
import json
from pathlib import Path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("topic", help="Interview topic such as technical problem-solving")
    args = parser.parse_args()
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel
    root = Path(__file__).resolve().parent
    location = json.loads((root / "data/question_style/model_location.json").read_text())
    adapter = root / "output/question_style/adapter"
    torch.set_num_threads(2)
    tokenizer = AutoTokenizer.from_pretrained(str(adapter), local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(location["local_path"], local_files_only=True, dtype=torch.float32)
    model = PeftModel.from_pretrained(model, str(adapter), local_files_only=True).eval()
    messages = [{"role": "system", "content": "You are an interviewer. Ask one concise interview question about the requested topic. Do not answer the question or invent candidate experience."},
                {"role": "user", "content": f"Ask an interview question about {args.topic}."}]
    inputs = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt")
    with torch.inference_mode():
        result = model.generate(**inputs, max_new_tokens=64, do_sample=False, pad_token_id=tokenizer.pad_token_id)
    print(tokenizer.decode(result[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True))
