import asyncio
import json
import time
from typing import AsyncIterator

from app.providers.base import LLMProvider, ProviderError, ProviderResponse


class MockLLMProvider(LLMProvider):
    """Deterministic mock provider for automated tests and zero-key demo mode."""

    def __init__(self, name: str = "mock", simulate_error: str | None = None, simulated_latency_ms: float = 42.0):
        self.name = name
        self.simulate_error = simulate_error
        self.simulated_latency_ms = simulated_latency_ms

    async def generate(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> ProviderResponse:
        t0 = time.perf_counter()
        if self.simulate_error == "rate_limit":
            raise ProviderError("rate_limit_error", "Simulated 429 rate limit.", retryable=True)
        if self.simulate_error == "timeout":
            raise ProviderError("timeout_error", "Simulated request timeout.", retryable=True)
        if self.simulate_error == "auth":
            raise ProviderError("authentication_error", "Simulated invalid API key.", retryable=False)

        await asyncio.sleep(0.01)
        lower = (system_prompt + "\n" + user_prompt).lower()

        if "hallucination_risk" in lower and "instruction_following" in lower:
            # Structured LLM-as-a-judge deterministic response
            text = json.dumps({
                "correctness": 4.4,
                "relevance": 4.6,
                "groundedness": 4.5,
                "instruction_following": 4.7,
                "hallucination_risk": 0.6,
                "explanation": "Response aligns closely with expected answer and reference context.",
                "issues": [],
            })
        elif "json" in lower and ("extract" in lower or "schema" in lower):
            text = json.dumps({"status": "resolved", "priority": "high", "summary": "Refund processed within SLA."})
        elif "refund" in lower:
            text = "Refunds are processed within 5-7 business days to the original payment method."
        elif "rate limit" in lower or "429" in lower:
            text = "Use exponential backoff with jitter when handling HTTP 429 rate limits."
        else:
            text = f"[Mock:{model}] Processed prompt ({len(user_prompt)} chars) at temp={temperature}."

        in_tokens = max(12, len((system_prompt + " " + user_prompt).split()) * 2)
        out_tokens = max(8, len(text.split()) * 2)
        latency = round(max(self.simulated_latency_ms, (time.perf_counter() - t0) * 1000), 2)
        return ProviderResponse(
            text=text,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            latency_ms=latency,
            model_name=model,
            provider_name=self.name,
            attempts=1,
        )

    async def stream(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> AsyncIterator[str]:
        resp = await self.generate(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        for token in resp.text.split(" "):
            yield token + " "
            await asyncio.sleep(0.01)
