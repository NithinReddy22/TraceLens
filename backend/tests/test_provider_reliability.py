import httpx
import pytest

from app.providers.base import ProviderError
from app.providers.mock_provider import MockLLMProvider
from app.providers.openai_compat import OpenAICompatibleProvider


@pytest.mark.asyncio
async def test_mock_provider_error_classification():
    p = MockLLMProvider(simulate_error="rate_limit")
    with pytest.raises(ProviderError) as exc:
        await p.generate(model="gpt-4o-mini", system_prompt="", user_prompt="hi")
    assert exc.value.error_type == "rate_limit_error"
    assert exc.value.retryable is True


@pytest.mark.asyncio
async def test_openai_compat_retries_transient_429_and_succeeds(monkeypatch):
    calls = {"count": 0}

    class FakeResponse:
        def __init__(self, status_code, json_data=None, text=""):
            self.status_code = status_code
            self._json = json_data or {}
            self.text = text

        def json(self):
            return self._json

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            calls["count"] += 1
            if calls["count"] == 1:
                return FakeResponse(429, text="rate limit")
            return FakeResponse(200, json_data={
                "model": "gpt-4o-mini",
                "choices": [{"message": {"content": "Recovered after retry"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            })

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    provider = OpenAICompatibleProvider(api_key="sk-test", max_retries=2)
    resp = await provider.generate(model="gpt-4o-mini", system_prompt="", user_prompt="hello")
    assert resp.text == "Recovered after retry"
    assert resp.attempts == 2


@pytest.mark.asyncio
async def test_openai_compat_does_not_retry_401(monkeypatch):
    calls = {"count": 0}

    class FakeResponse:
        status_code = 401
        text = "unauthorized"

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            calls["count"] += 1
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    provider = OpenAICompatibleProvider(api_key="sk-bad", max_retries=2)
    with pytest.raises(ProviderError) as exc:
        await provider.generate(model="gpt-4o-mini", system_prompt="", user_prompt="hello")
    assert exc.value.error_type == "authentication_error"
    assert calls["count"] == 1
