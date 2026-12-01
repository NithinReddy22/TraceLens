import asyncio
import json
import logging
import time
from typing import AsyncIterator

import httpx

from app.providers.base import LLMProvider, ProviderError, ProviderResponse

logger = logging.getLogger("tracelens.provider")


class OpenAICompatibleProvider(LLMProvider):
    def __init__(
        self,
        *,
        name: str = "openai_compatible",
        base_url: str = "https://api.openai.com/v1",
        api_key: str = "",
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
    ):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _classify_http_error(self, status_code: int, body: str) -> ProviderError:
        if status_code in (401, 403):
            return ProviderError("authentication_error", f"Invalid or unauthorized API key (HTTP {status_code}).", retryable=False)
        if status_code == 429:
            return ProviderError("rate_limit_error", "Rate limit exceeded by provider (HTTP 429).", retryable=True)
        if status_code == 400:
            return ProviderError("invalid_request_error", f"Provider rejected request (HTTP 400): {body[:300]}", retryable=False)
        if status_code >= 500:
            return ProviderError("provider_server_error", f"Provider server error (HTTP {status_code}).", retryable=True)
        return ProviderError("provider_error", f"Provider error (HTTP {status_code}): {body[:300]}", retryable=False)

    async def generate(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> ProviderResponse:
        if not self.api_key:
            raise ProviderError("authentication_error", "No API key configured for this provider.", retryable=False)

        messages = []
        if system_prompt.strip():
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        last_err: ProviderError | None = None
        for attempt in range(1, self.max_retries + 2):
            t0 = time.perf_counter()
            try:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    resp = await client.post(
                        f"{self.base_url}/chat/completions",
                        headers=self._headers(),
                        json=payload,
                    )
                latency_ms = round((time.perf_counter() - t0) * 1000, 2)
                if resp.status_code != 200:
                    err = self._classify_http_error(resp.status_code, resp.text)
                    if err.retryable and attempt <= self.max_retries:
                        last_err = err
                        await asyncio.sleep(0.5 * (2 ** (attempt - 1)))
                        continue
                    raise err

                data = resp.json()
                choices = data.get("choices") or []
                if not choices:
                    raise ProviderError("invalid_response", "Provider returned no choices.", retryable=False)
                text = (choices[0].get("message") or {}).get("content") or ""
                usage = data.get("usage") or {}
                return ProviderResponse(
                    text=text,
                    input_tokens=int(usage.get("prompt_tokens") or 0),
                    output_tokens=int(usage.get("completion_tokens") or 0),
                    latency_ms=latency_ms,
                    model_name=data.get("model") or model,
                    provider_name=self.name,
                    attempts=attempt,
                )
            except httpx.TimeoutException:
                err = ProviderError("timeout_error", f"Request timed out after {self.timeout_seconds}s.", retryable=True)
                if attempt <= self.max_retries:
                    last_err = err
                    await asyncio.sleep(0.5 * (2 ** (attempt - 1)))
                    continue
                raise err
            except httpx.RequestError as exc:
                err = ProviderError("network_error", f"Network error reaching provider: {exc}", retryable=True)
                if attempt <= self.max_retries:
                    last_err = err
                    await asyncio.sleep(0.5 * (2 ** (attempt - 1)))
                    continue
                raise err
            except ValueError as exc:
                raise ProviderError("invalid_response", f"Malformed JSON from provider: {exc}", retryable=False)

        raise last_err or ProviderError("provider_error", "Execution failed after retries.", retryable=False)

    async def stream(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> AsyncIterator[str]:
        if not self.api_key:
            raise ProviderError("authentication_error", "No API key configured for this provider.", retryable=False)

        messages = []
        if system_prompt.strip():
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }

        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            async with client.stream("POST", f"{self.base_url}/chat/completions", headers=self._headers(), json=payload) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode("utf-8", errors="replace")
                    raise self._classify_http_error(resp.status_code, body)
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    chunk = line[5:].strip()
                    if chunk == "[DONE]":
                        break
                    try:
                        parsed = json.loads(chunk)
                        delta = ((parsed.get("choices") or [{}])[0].get("delta") or {}).get("content")
                        if delta:
                            yield delta
                    except ValueError:
                        continue
