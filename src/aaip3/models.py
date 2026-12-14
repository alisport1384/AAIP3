from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class TextModel(Protocol):
    def generate(self, prompt: str) -> str:
        ...


@dataclass
class MockTextModel:
    name: str
    prefix: str

    def generate(self, prompt: str) -> str:
        return f"{self.prefix}: {prompt}"


class LlamaCppModel:
    def __init__(self, model_path: str, context_length: int = 2048, threads: int = 4) -> None:
        from llama_cpp import Llama

        self.model = Llama(
            model_path=model_path,
            n_ctx=context_length,
            n_threads=threads,
            n_gpu_layers=0,
            verbose=False,
        )

    def generate(self, prompt: str) -> str:
        result = self.model(
            prompt,
            max_tokens=64,
            temperature=0.2,
            top_p=0.9,
            stop=["</answer>"],
        )
        return result["choices"][0]["text"].strip()
