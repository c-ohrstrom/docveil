"""Provider-independent ``complete_json`` logic: native schema or prompt fallback."""

import json
import re
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from docveil_llm.types import Message, StructuredOutputError

T = TypeVar("T", bound=BaseModel)

ChatFn = Callable[[Sequence[Message], dict[str, Any] | None], Awaitable[str]]
"""Send messages, optionally with a JSON schema for native structured output."""

_FENCE = re.compile(r"^\s*```(?:json)?\s*\n(.*?)\n?\s*```\s*$", re.DOTALL)


def schema_instruction(schema: dict[str, Any]) -> str:
    return (
        "Respond with a single JSON object that matches this JSON schema. "
        "Output only the JSON, with no explanation and no code fences.\n\n"
        f"JSON schema:\n{json.dumps(schema, ensure_ascii=False)}"
    )


def strip_code_fence(text: str) -> str:
    """Remove a surrounding Markdown code fence, which many models add anyway."""
    match = _FENCE.match(text)
    return match.group(1) if match else text.strip()


def _describe(error: ValidationError) -> str:
    """Describe validation errors without echoing input values (they may be document text)."""
    parts = []
    for err in error.errors(include_input=False, include_url=False):
        location = ".".join(str(p) for p in err["loc"]) or "<root>"
        parts.append(f"{location}: {err['msg']}")
    return "; ".join(parts)


async def complete_json(
    chat: ChatFn,
    messages: Sequence[Message],
    schema: type[T],
    *,
    native: bool,
) -> T:
    """Ask for JSON matching ``schema``; retry once with the validation error, then raise.

    With ``native``, the schema is passed to ``chat`` for the provider to enforce.
    Otherwise it is described in a system message.
    """
    json_schema = schema.model_json_schema()
    conversation = list(messages)
    if not native:
        conversation.insert(0, Message(role="system", content=schema_instruction(json_schema)))
    native_schema = json_schema if native else None

    problem = ""
    for attempt in range(2):
        reply = await chat(conversation, native_schema)
        try:
            return schema.model_validate_json(strip_code_fence(reply))
        except ValidationError as exc:
            problem = _describe(exc)
        if attempt == 0:
            conversation += [
                Message(role="assistant", content=reply),
                Message(
                    role="user",
                    content=(
                        "That reply was not valid JSON for the schema. "
                        f"Problems: {problem}. Reply again with only the corrected JSON."
                    ),
                ),
            ]
    raise StructuredOutputError(f"no valid JSON for {schema.__name__} after a retry: {problem}")
