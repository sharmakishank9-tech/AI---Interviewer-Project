"""Offline synthetic smoke test. This does NOT train an interview model."""
import tempfile
import torch
from datasets import Dataset
from peft import LoraConfig
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import Whitespace
from transformers import GPT2Config, GPT2LMHeadModel, PreTrainedTokenizerFast
from trl import SFTConfig, SFTTrainer


def main():
    torch.set_num_threads(2)
    torch.manual_seed(42)
    words = ["[UNK]", "[PAD]", "[EOS]", "system", "user", "assistant", "Interview", "I", "built", "an", "API", "How", "did", "you", "test", "it", "?"]
    raw = Tokenizer(WordLevel({word: index for index, word in enumerate(words)}, unk_token="[UNK]"))
    raw.pre_tokenizer = Whitespace()
    tokenizer = PreTrainedTokenizerFast(tokenizer_object=raw, unk_token="[UNK]", pad_token="[PAD]", eos_token="[EOS]")
    tokenizer.chat_template = "{% for message in messages %}{{ message['role'] + ' ' + message['content'] + ' ' }}{% endfor %}{% if add_generation_prompt %}{{ 'assistant ' }}{% else %}{{ eos_token }}{% endif %}"
    model = GPT2LMHeadModel(GPT2Config(vocab_size=len(words), n_positions=64, n_embd=16, n_layer=1, n_head=2, bos_token_id=2, eos_token_id=2, pad_token_id=1))
    dataset = Dataset.from_list([{"prompt": [{"role": "system", "content": "Interview"}, {"role": "user", "content": "I built an API"}],
                                  "completion": [{"role": "assistant", "content": "How did you test it ?"}]}])
    with tempfile.TemporaryDirectory(prefix="interviewer-smoke-") as output:
        trainer = SFTTrainer(model=model, processing_class=tokenizer, train_dataset=dataset, eval_dataset=dataset,
            peft_config=LoraConfig(r=2, lora_alpha=4, target_modules="all-linear", task_type="CAUSAL_LM"),
            args=SFTConfig(output_dir=output, max_steps=1, max_length=64, completion_only_loss=True,
                           per_device_train_batch_size=1, per_device_eval_batch_size=1,
                           report_to="none", save_strategy="no", use_cpu=True, bf16=False, fp16=False))
        batch = next(iter(trainer.get_train_dataloader()))
        assert (batch["labels"] == -100).any(), "Prompt tokens must be masked"
        assert (batch["labels"] != -100).any(), "Interviewer target tokens must be supervised"
        candidate_positions = batch["input_ids"] == words.index("built")
        assert (batch["labels"][candidate_positions] == -100).all(), "Candidate answer must not be a target"
        initial = {name: parameter.detach().clone() for name, parameter in trainer.model.named_parameters() if parameter.requires_grad}
        before = trainer.evaluate()["eval_loss"]
        trainer.train()
        assert any(not torch.equal(initial[name], parameter.detach()) for name, parameter in trainer.model.named_parameters() if name in initial), "LoRA weights must change"
        after = trainer.evaluate()["eval_loss"]
        assert torch.isfinite(torch.tensor([before, after])).all()
        print(f"Synthetic one-step LoRA smoke test passed; loss before={before:.4f}, after={after:.4f}.")
        print("No recording data or production model used; no interview adapter created.")


if __name__ == "__main__":
    main()
