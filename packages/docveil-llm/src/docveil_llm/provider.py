"""The provider interface every model adapter implements."""

from collections.abc import Sequence
from typing import Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel

from docveil_llm.types import Capabilities, Message

T = TypeVar("T", bound=BaseModel)


@runtime_checkable
class LLMProvider(Protocol):
    """A ready-to-use model, local or remote."""

    @property
    def capabilities(self) -> Capabilities: ...

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """Return the model's text reply."""
        ...

    async def complete_json(
        self,
        messages: Sequence[Message],
        schema: type[T],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> T:
        """Return the model's reply parsed and validated as ``schema``."""
        ...

    async def close(self) -> None:
        """Release connections and anything the provider started."""
        ...
