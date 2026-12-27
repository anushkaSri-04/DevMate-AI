
"""Local Ollama generation service for DevMate AI."""

from typing import Any
from urllib import response

from ollama import Client

from devmate.config import settings


class OllamaLLM:
    """Generate repository answers using a local Ollama model."""

    def __init__(self, client: Any | None = None):
        self.client = client or Client(
            host=settings.ollama_base_url,
            timeout=180.0,
        )

        self.model = settings.ollama_model

    def generate(
        self,
        prompt: str,
        system_instruction: str,
    ) -> str:

        response = self.client.chat(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": system_instruction,
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
            options={
                "temperature": settings.ollama_temperature,
                "num_ctx": settings.ollama_num_ctx,
                "num_predict": settings.ollama_max_tokens,
            },
            keep_alive=settings.ollama_keep_alive,
            stream=False,
        )

        answer = response.message.content

        if not answer or not answer.strip():
            raise ValueError(
                "Ollama returned an empty response."
            )

        # Performance metrics
        total_duration = response.total_duration or 0
        load_duration = response.load_duration or 0
        eval_count = response.eval_count or 0
        eval_duration = response.eval_duration or 0

        tokens_per_second = (
            eval_count / (eval_duration / 1e9)
            if eval_duration > 0
            else 0
        )

        print(
            f"[OLLAMA] Total: {total_duration / 1e9:.2f}s",
            flush=True,
        )

        print(
            f"[OLLAMA] Model loading: {load_duration / 1e9:.2f}s",
            flush=True,
        )

        print(
            f"[OLLAMA] Input tokens: {response.prompt_eval_count}",
            flush=True,
        )

        print(
            f"[OLLAMA] Output tokens: {eval_count}",
            flush=True,
        )

        print(
            f"[OLLAMA] Generation speed: "
            f"{tokens_per_second:.2f} tokens/sec",
            flush=True,
        )

        prompt_duration = response.prompt_eval_duration or 0
        prompt_count = response.prompt_eval_count or 0

        prompt_speed = (
            prompt_count / (prompt_duration / 1e9)
            if prompt_duration > 0
            else 0
        )

        print(
            f"[OLLAMA] Prompt processing: "
            f"{prompt_duration / 1e9:.2f}s",
            flush=True,
        )

        print(
            f"[OLLAMA] Prompt processing speed: "
            f"{prompt_speed:.2f} tokens/sec",
            flush=True,
        )

        cached_tokens = getattr(
            response,
            "prompt_eval_cached_count",
            None,
        )

        prompt_tokens = response.prompt_eval_count or 0

        if cached_tokens is not None:
            cache_hit_rate = (
                cached_tokens / prompt_tokens * 100
                if prompt_tokens > 0
                else 0
            )

            print(
                f"[CACHE] Cached tokens: {cached_tokens}",
                flush=True,
            )

            print(
                f"[CACHE] Cache hit rate: {cache_hit_rate:.2f}%",
                flush=True,
            )

        else:
            print(
                "[CACHE] Cache metrics unavailable.",
                flush=True,
            )

        return answer
