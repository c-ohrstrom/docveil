"""Adapter for OpenAI-compatible chat APIs.

Covers llama.cpp server, MLX server, LM Studio, Ollama (``/v1``), vLLM, OpenAI and other
compatible endpoints.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel

from docveil_llm import structured
from docveil_llm.types import (
    AuthenticationError,
    Capabilities,
    ContextLengthError,
    LLMError,
    Message,
    ProviderUnavailableError,
    RateLimitError,
)

T = TypeVar("T", bound=BaseModel)

Sleep = Callable[[float], Awaitable[None]]

_RETRYABLE_STATUS = frozenset({408, 500, 502, 503, 504})
_CONTEXT_HINTS = ("context_length", "context length", "context window", "maximum context")


class _Retryable(Exception):
    def __init__(self, error: LLMError, delay: float | None = None) -> None:
        super().__init__(str(error))
        self.error = error
        self.delay = delay


class OpenAICompatProvider:
    """Talk to an OpenAI-compatible ``/chat/completions`` endpoint."""

    def __init__(
        self,
        *,
        base_url: str,
        capabilities: Capabilities,
        model: str | None = None,
        api_key: str | None = None,
        timeout: float = 120.0,
        max_retries: int = 3,
        backoff: float = 0.5,
        max_backoff: float = 30.0,
        client: httpx.AsyncClient | None = None,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._capabilities = capabilities
        self._model = model
        self._max_retries = max_retries
        self._backoff = backoff
        self._max_backoff = max_backoff
        self._sleep = sleep
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=timeout)
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._headers = headers

    @property
    def capabilities(self) -> Capabilities:
        return self._capabilities

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        return await self._chat(messages, None, temperature, max_tokens)

    async def complete_json(
        self,
        messages: Sequence[Message],
        schema: type[T],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> T:
        async def chat(msgs: Sequence[Message], json_schema: dict[str, Any] | None) -> str:
            return await self._chat(msgs, json_schema, temperature, max_tokens, schema.__name__)

        return await structured.complete_json(
            chat, messages, schema, native=self._capabilities.structured_output
        )

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> "OpenAICompatProvider":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    # -- internals ---------------------------------------------------------------------------

    async def _chat(
        self,
        messages: Sequence[Message],
        json_schema: dict[str, Any] | None,
        temperature: float | None,
        max_tokens: int | None,
        schema_name: str = "response",
    ) -> str:
        body: dict[str, Any] = {
            "messages": [m.model_dump() for m in messages],
        }
        if self._model:
            body["model"] = self._model
        if temperature is not None:
            body["temperature"] = temperature
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        if json_schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "schema": json_schema},
            }

        attempt = 0
        while True:
            try:
                return await self._post_once(body)
            except _Retryable as retry:
                if attempt >= self._max_retries:
                    raise retry.error from None
                delay = retry.delay
                if delay is None:
                    delay = self._backoff * 2**attempt
                await self._sleep(min(delay, self._max_backoff))
                attempt += 1

    async def _post_once(self, body: dict[str, Any]) -> str:
        provider = self._capabilities.provider
        try:
            response = await self._client.post(self._url, json=body, headers=self._headers)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise _Retryable(
                ProviderUnavailableError(f"cannot connect to {provider} at {self._url}")
            ) from exc
        except httpx.TimeoutException as exc:
            raise _Retryable(
                ProviderUnavailableError(f"{provider} timed out at {self._url}")
            ) from exc
        except httpx.HTTPError as exc:
            raise _Retryable(
                ProviderUnavailableError(f"request to {provider} failed: {type(exc).__name__}")
            ) from exc

        status = response.status_code
        if status == 200:
            return _extract_content(response, provider)
        detail = _error_detail(response)
        if status in (401, 403):
            raise AuthenticationError(f"{provider} rejected the API key (HTTP {status})")
        if status == 429:
            retry_after = _retry_after(response)
            raise _Retryable(
                RateLimitError(f"{provider} is rate limiting requests", retry_after),
                retry_after,
            )
        if status in (400, 413) and any(hint in detail.lower() for hint in _CONTEXT_HINTS):
            raise ContextLengthError(f"input is too long for {provider} model")
        if status in _RETRYABLE_STATUS:
            raise _Retryable(ProviderUnavailableError(f"{provider} returned HTTP {status}"))
        # The error body is left out on purpose: some servers echo the request in it.
        raise LLMError(f"{provider} returned HTTP {status}")


def _extract_content(response: httpx.Response, provider: str) -> str:
    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMError(f"unexpected response format from {provider}") from exc
    if not isinstance(content, str):
        raise LLMError(f"{provider} returned no text content")
    return content


def _error_detail(response: httpx.Response) -> str:
    """The provider's error text, used only to classify the error, never in messages."""
    try:
        data = response.json()
    except ValueError:
        return response.text
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            return " ".join(str(error.get(k, "")) for k in ("code", "type", "message")).strip()
        if isinstance(error, str):
            return error
    return response.text


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None
