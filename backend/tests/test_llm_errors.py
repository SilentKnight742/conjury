"""The LLM layer's error mapping: Gemini 429 -> RateLimited, 503 -> ModelBusy,
both with Retry-After; other failures -> LLMError."""

import pytest

from conjury.llm import LLMError, ModelBusy, RateLimited


def test_gemini_429_maps_to_rate_limited_with_retry_delay():
    from google.genai import errors

    from conjury.llm.gemini import DEFAULT_RETRY_AFTER, retry_after_seconds

    body = {
        "error": {
            "code": 429,
            "status": "RESOURCE_EXHAUSTED",
            "details": [
                {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "36.4s"}
            ],
        }
    }
    assert retry_after_seconds(errors.APIError(429, body)) == 37
    assert retry_after_seconds(errors.APIError(429, {"error": {}})) == DEFAULT_RETRY_AFTER


def test_gemini_client_raises_rate_limited_on_429(monkeypatch):
    from google.genai import errors

    from conjury.llm.gemini import GeminiLLM

    llm = GeminiLLM(api_key="test-key", model="x")
    body = {"error": {"code": 429, "details": [{"retryDelay": "12s"}]}}

    def boom(**_):
        raise errors.APIError(429, body)

    monkeypatch.setattr(llm._client.models, "generate_content", boom)
    with pytest.raises(RateLimited) as caught:
        llm.chat("s", [])
    assert caught.value.retry_after == 12

    def other(**_):
        raise errors.APIError(500, {"error": {"code": 500}})

    monkeypatch.setattr(llm._client.models, "generate_content", other)
    with pytest.raises(LLMError) as caught:
        llm.chat("s", [])
    assert not isinstance(caught.value, RateLimited)


def test_gemini_stream_raises_rate_limited_on_429(monkeypatch):
    from google.genai import errors

    from conjury.llm.gemini import GeminiLLM

    llm = GeminiLLM(api_key="test-key", model="x")

    def boom(**_):
        def gen():
            raise errors.APIError(429, {"error": {"code": 429, "details": [{"retryDelay": "8s"}]}})
            yield  # pragma: no cover

        return gen()

    monkeypatch.setattr(llm._client.models, "generate_content_stream", boom)
    with pytest.raises(RateLimited) as caught:
        next(llm.chat_stream("s", []))
    assert caught.value.retry_after == 8

    class Chunk:
        def __init__(self, text):
            self.text = text

    monkeypatch.setattr(
        llm._client.models,
        "generate_content_stream",
        lambda **_: iter([Chunk("Hal"), Chunk(None), Chunk("lo")]),
    )
    assert list(llm.chat_stream("s", [])) == ["Hal", "lo"]
    monkeypatch.setattr(llm._client.models, "generate_content_stream", lambda **_: iter([]))
    with pytest.raises(LLMError, match="empty"):
        list(llm.chat_stream("s", []))


def test_gemini_503_maps_to_model_busy_with_retry_after(monkeypatch):
    from google.genai import errors

    from conjury.llm.gemini import BUSY_RETRY_AFTER, GeminiLLM

    llm = GeminiLLM(api_key="test-key", model="x")

    def busy(**_):
        raise errors.APIError(503, {"error": {"code": 503, "status": "UNAVAILABLE"}})

    monkeypatch.setattr(llm._client.models, "generate_content", busy)
    with pytest.raises(ModelBusy) as caught:
        llm.chat("s", [])
    assert caught.value.retry_after == BUSY_RETRY_AFTER
    assert not isinstance(caught.value, RateLimited)

    def busy_stream(**_):
        def gen():
            raise errors.APIError(503, {"error": {"code": 503, "details": [{"retryDelay": "4s"}]}})
            yield  # pragma: no cover

        return gen()

    monkeypatch.setattr(llm._client.models, "generate_content_stream", busy_stream)
    with pytest.raises(ModelBusy) as caught:
        next(llm.chat_stream("s", []))
