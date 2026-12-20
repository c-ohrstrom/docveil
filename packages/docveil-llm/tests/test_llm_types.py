import pytest
from pydantic import ValidationError

from docveil_llm import (
    AuthenticationError,
    Capabilities,
    ContextLengthError,
    InvalidProviderSpecError,
    LLMError,
    Message,
    ProviderUnavailableError,
    RateLimitError,
    StructuredOutputError,
)


def test_message_is_frozen_and_validates_role() -> None:
    message = Message(role="user", content="hi")
    with pytest.raises(ValidationError):
        message.content = "x"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        Message(role="tool", content="x")  # type: ignore[arg-type]


def test_capabilities_frozen() -> None:
    caps = Capabilities(
        provider="p", model="m", context_tokens=1, structured_output=True, is_local=False
    )
    with pytest.raises(ValidationError):
        caps.is_local = True  # type: ignore[misc]


@pytest.mark.parametrize(
    "error_type",
    [
        InvalidProviderSpecError,
        ProviderUnavailableError,
        AuthenticationError,
        ContextLengthError,
        StructuredOutputError,
        RateLimitError,
    ],
)
def test_errors_derive_from_llm_error(error_type: type[LLMError]) -> None:
    assert issubclass(error_type, LLMError)


def test_invalid_spec_is_value_error() -> None:
    assert issubclass(InvalidProviderSpecError, ValueError)


def test_rate_limit_retry_after() -> None:
    assert RateLimitError("x").retry_after is None
    error = RateLimitError("x", 2.5)
    assert error.retry_after == 2.5
    assert str(error) == "x"
