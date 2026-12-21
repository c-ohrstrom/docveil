import json
from typing import Any

import httpx
import pytest
import respx
from pydantic import BaseModel

from docveil_llm import (
    AuthenticationError,
    Capabilities,
    ContextLengthError,
    LLMError,
    Message,
    ProviderUnavailableError,
    RateLimitError,
    StructuredOutputError,
)
from docveil_llm.providers.openai_compat import OpenAICompatProvider

BASE = "http://llm.test/v1"
URL = f"{BASE}/chat/completions"
SECRET = "SECRET-MARKER-XYZ"
MESSAGES = [Message(role="user", content=f"hello {SECRET}")]


class Out(BaseModel):
    value: int


class Sleeper:
    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)


def reply(content: object = "ok") -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def make(
    *,
    native: bool = False,
    model: str | None = "m1",
    api_key: str | None = None,
    sleeper: Sleeper | None = None,
    **kwargs: Any,
) -> tuple[OpenAICompatProvider, Sleeper]:
    sleeper = sleeper or Sleeper()
    caps = Capabilities(
        provider="testprov",
        model=model or "default",
        context_tokens=1000,
        structured_output=native,
        is_local=True,
    )
    provider = OpenAICompatProvider(
        base_url=BASE + "/",
        capabilities=caps,
        model=model,
        api_key=api_key,
        sleep=sleeper,
        **kwargs,
    )
    return provider, sleeper


def body_of(route: respx.Route, index: int = 0) -> dict[str, Any]:
    body: dict[str, Any] = json.loads(route.calls[index].request.content)
    return body


# -- requests -------------------------------------------------------------------------------


@respx.mock
async def test_complete_request_body_and_result() -> None:
    route = respx.post(URL).mock(return_value=reply("answer"))
    provider, _ = make()
    assert await provider.complete(MESSAGES, temperature=0.2, max_tokens=50) == "answer"
    body = body_of(route)
    assert body == {
        "model": "m1",
        "messages": [{"role": "user", "content": f"hello {SECRET}"}],
        "temperature": 0.2,
        "max_tokens": 50,
    }
    assert "authorization" not in route.calls[0].request.headers
    await provider.close()


@respx.mock
async def test_model_omitted_when_unset_and_optionals_omitted() -> None:
    route = respx.post(URL).mock(return_value=reply())
    provider, _ = make(model=None)
    await provider.complete(MESSAGES)
    assert set(body_of(route)) == {"messages"}


@respx.mock
async def test_authorization_header_with_api_key() -> None:
    route = respx.post(URL).mock(return_value=reply())
    provider, _ = make(api_key="sk-test")
    await provider.complete(MESSAGES)
    assert route.calls[0].request.headers["authorization"] == "Bearer sk-test"


@respx.mock
async def test_native_json_sends_response_format() -> None:
    route = respx.post(URL).mock(return_value=reply('{"value": 4}'))
    provider, _ = make(native=True)
    result = await provider.complete_json(MESSAGES, Out)
    assert result == Out(value=4)
    body = body_of(route)
    assert body["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "Out", "schema": Out.model_json_schema()},
    }
    assert [m["role"] for m in body["messages"]] == ["user"]


@respx.mock
async def test_fallback_json_has_no_response_format_and_system_prompt() -> None:
    route = respx.post(URL).mock(return_value=reply('```json\n{"value": 4}\n```'))
    provider, _ = make(native=False)
    assert (await provider.complete_json(MESSAGES, Out)).value == 4
    body = body_of(route)
    assert "response_format" not in body
    assert body["messages"][0]["role"] == "system"
    assert "value" in body["messages"][0]["content"]


@respx.mock
async def test_complete_json_retry_through_http() -> None:
    route = respx.post(URL).mock(side_effect=[reply("nope"), reply('{"value": 1}')])
    provider, _ = make(native=True)
    assert (await provider.complete_json(MESSAGES, Out)).value == 1
    assert len(body_of(route, 1)["messages"]) == 3


@respx.mock
async def test_complete_json_failure_does_not_leak() -> None:
    bad = json.dumps({"value": SECRET})
    respx.post(URL).mock(return_value=reply(bad))
    provider, _ = make(native=True)
    with pytest.raises(StructuredOutputError) as info:
        await provider.complete_json(MESSAGES, Out)
    assert SECRET not in str(info.value)


@respx.mock
async def test_injected_client_not_closed_by_provider() -> None:
    respx.post(URL).mock(return_value=reply())
    async with httpx.AsyncClient() as client:
        provider, _ = make(client=client)
        await provider.complete(MESSAGES)
        await provider.close()
        assert not client.is_closed


async def test_owned_client_closed_and_context_manager() -> None:
    provider, _ = make()
    async with provider as entered:
        assert entered is provider
    assert provider._client.is_closed


# -- errors ---------------------------------------------------------------------------------


@respx.mock
@pytest.mark.parametrize("status", [401, 403])
async def test_auth_errors_not_retried(status: int) -> None:
    route = respx.post(URL).mock(return_value=httpx.Response(status, text=SECRET))
    provider, sleeper = make(api_key="sk-abc")
    with pytest.raises(AuthenticationError) as info:
        await provider.complete(MESSAGES)
    assert route.call_count == 1
    assert sleeper.delays == []
    assert SECRET not in str(info.value)
    assert "sk-abc" not in str(info.value)


@respx.mock
async def test_connect_error_retried_then_unavailable() -> None:
    route = respx.post(URL).mock(side_effect=httpx.ConnectError("boom"))
    provider, sleeper = make()
    with pytest.raises(ProviderUnavailableError):
        await provider.complete(MESSAGES)
    assert route.call_count == 4
    assert sleeper.delays == [0.5, 1.0, 2.0]


@respx.mock
@pytest.mark.parametrize("exc", [httpx.ConnectTimeout("t"), httpx.ReadTimeout("t")])
async def test_timeouts_retried_then_unavailable(exc: httpx.TimeoutException) -> None:
    route = respx.post(URL).mock(side_effect=exc)
    provider, sleeper = make(max_retries=2)
    with pytest.raises(ProviderUnavailableError):
        await provider.complete(MESSAGES)
    assert route.call_count == 3
    assert sleeper.delays == [0.5, 1.0]


@respx.mock
async def test_other_http_error_becomes_unavailable() -> None:
    respx.post(URL).mock(side_effect=httpx.RemoteProtocolError("x"))
    provider, _ = make(max_retries=0)
    with pytest.raises(ProviderUnavailableError):
        await provider.complete(MESSAGES)


@respx.mock
async def test_retry_then_succeed() -> None:
    route = respx.post(URL).mock(
        side_effect=[httpx.ConnectError("x"), httpx.Response(503), reply("fine")]
    )
    provider, sleeper = make()
    assert await provider.complete(MESSAGES) == "fine"
    assert route.call_count == 3
    assert sleeper.delays == [0.5, 1.0]


@respx.mock
@pytest.mark.parametrize("status", [408, 500, 502, 503, 504])
async def test_retryable_statuses(status: int) -> None:
    route = respx.post(URL).mock(return_value=httpx.Response(status, text=SECRET))
    provider, sleeper = make()
    with pytest.raises(ProviderUnavailableError) as info:
        await provider.complete(MESSAGES)
    assert route.call_count == 4
    assert len(sleeper.delays) == 3
    assert SECRET not in str(info.value)


@respx.mock
async def test_backoff_capped() -> None:
    respx.post(URL).mock(return_value=httpx.Response(500))
    provider, sleeper = make(max_retries=4, backoff=10.0, max_backoff=15.0)
    with pytest.raises(ProviderUnavailableError):
        await provider.complete(MESSAGES)
    assert sleeper.delays == [10.0, 15.0, 15.0, 15.0]


@respx.mock
async def test_rate_limit_honours_retry_after_then_raises() -> None:
    route = respx.post(URL).mock(
        return_value=httpx.Response(429, headers={"Retry-After": "7"}, text=SECRET)
    )
    provider, sleeper = make()
    with pytest.raises(RateLimitError) as info:
        await provider.complete(MESSAGES)
    assert route.call_count == 4
    assert sleeper.delays == [7.0, 7.0, 7.0]
    assert info.value.retry_after == 7.0
    assert SECRET not in str(info.value)


@respx.mock
async def test_rate_limit_without_header_uses_backoff() -> None:
    respx.post(URL).mock(return_value=httpx.Response(429))
    provider, sleeper = make()
    with pytest.raises(RateLimitError) as info:
        await provider.complete(MESSAGES)
    assert sleeper.delays == [0.5, 1.0, 2.0]
    assert info.value.retry_after is None


@respx.mock
async def test_rate_limit_retry_after_capped_and_bad_values() -> None:
    respx.post(URL).mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "999"}),
            httpx.Response(429, headers={"Retry-After": "soon"}),
            httpx.Response(429, headers={"Retry-After": "-5"}),
            reply(),
        ]
    )
    provider, sleeper = make()
    await provider.complete(MESSAGES)
    assert sleeper.delays == [30.0, 1.0, 0.0]


@respx.mock
async def test_rate_limit_then_success() -> None:
    respx.post(URL).mock(
        side_effect=[httpx.Response(429, headers={"Retry-After": "1.5"}), reply("x")]
    )
    provider, sleeper = make()
    assert await provider.complete(MESSAGES) == "x"
    assert sleeper.delays == [1.5]


@respx.mock
@pytest.mark.parametrize("status", [400, 413])
@pytest.mark.parametrize(
    "payload",
    [
        {"error": {"code": "context_length_exceeded", "message": "too big"}},
        {"error": {"message": "This model's maximum context length is 4096"}},
        {"error": "Context window exceeded"},
    ],
)
async def test_context_length(status: int, payload: dict[str, Any]) -> None:
    route = respx.post(URL).mock(return_value=httpx.Response(status, json=payload))
    provider, sleeper = make()
    with pytest.raises(ContextLengthError):
        await provider.complete(MESSAGES)
    assert route.call_count == 1
    assert sleeper.delays == []


@respx.mock
async def test_context_length_plain_text_body() -> None:
    respx.post(URL).mock(return_value=httpx.Response(400, text="the context length is exceeded"))
    provider, _ = make()
    with pytest.raises(ContextLengthError):
        await provider.complete(MESSAGES)


@respx.mock
@pytest.mark.parametrize("status", [400, 404, 422, 418])
async def test_other_status_is_llm_error_without_body(status: int) -> None:
    route = respx.post(URL).mock(
        return_value=httpx.Response(status, json={"error": {"message": f"echo {SECRET}"}})
    )
    provider, sleeper = make()
    with pytest.raises(LLMError) as info:
        await provider.complete(MESSAGES)
    assert type(info.value) is LLMError
    assert str(status) in str(info.value)
    assert SECRET not in str(info.value)
    assert route.call_count == 1
    assert sleeper.delays == []


@respx.mock
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"nope": 1}),
        httpx.Response(200, json=[1]),
        reply(None),
    ],
)
async def test_malformed_success_response(response: httpx.Response) -> None:
    respx.post(URL).mock(return_value=response)
    provider, _ = make()
    with pytest.raises(LLMError):
        await provider.complete(MESSAGES)
