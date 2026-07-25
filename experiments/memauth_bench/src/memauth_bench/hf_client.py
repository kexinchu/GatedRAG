from __future__ import annotations

from dataclasses import dataclass

from .json_utils import normalize_model_text


@dataclass
class HFChatClient:
    model_path: str
    max_new_tokens_default: int = 512

    def __post_init__(self) -> None:
        from transformers import AutoModelForCausalLM, AutoTokenizer

        import torch

        self._torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_path,
            local_files_only=True,
            trust_remote_code=True,
        )
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_path,
            torch_dtype="auto",
            device_map="auto",
            local_files_only=True,
            trust_remote_code=True,
        )
        self.model.eval()

    def chat(self, messages: list[dict[str, str]], temperature: float = 0.2, max_tokens: int = 512) -> str:
        try:
            prompt = self.tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
        except TypeError:
            prompt = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = self.tokenizer(prompt, return_tensors="pt").to(self.model.device)
        do_sample = temperature > 0
        with self._torch.inference_mode():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=max_tokens or self.max_new_tokens_default,
                do_sample=do_sample,
                temperature=temperature if do_sample else None,
                pad_token_id=self.tokenizer.eos_token_id,
            )
        generated = outputs[0][inputs["input_ids"].shape[-1] :]
        return normalize_model_text(self.tokenizer.decode(generated, skip_special_tokens=True)).strip()
