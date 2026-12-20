"""Messages, capabilities and the error hierarchy shared by every provider."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Role = Literal["system", "user", "assistant"]


class Message(BaseModel):
    """One chat message."""

    model_config = ConfigDict(frozen=True)

    role: Role
    content: str


class Capabilities(BaseModel):
    """What a provider can do, so callers do not depend on provider names."""

    model_config = ConfigDict(frozen=True)

    provider: str
    """Provider name, e.g. ``"llamacpp"``, ``"lmstudio"``, ``"openai"``."""
    model: str
    context_tokens: int
    """Context window the caller should plan for, in tokens."""
    structured_output: bool
    """Whether the provider accepts a JSON schema natively."""
    is_local: bool
    """Whether data stays on this machine."""


class LLMError(Exception):
    """Base class for every error raised by docveil-llm.

    Messages never contain prompt or document text.
    """


class InvalidProviderSpecError(LLMError, ValueError):
    """A provider string could not be parsed."""


class ProviderUnavailableError(LLMError):
    """The provider could not be reached (not running, connection failed, server error)."""


class AuthenticationError(LLMError):
    """An API key is missing or was rejected."""


class RateLimitError(LLMError):
    """The provider is rate limiting requests."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class ContextLengthError(LLMError):
    """The input is too large for the model's context window."""


class StructuredOutputError(LLMError):
    """The model did not return valid JSON for the schema, even after a retry."""
