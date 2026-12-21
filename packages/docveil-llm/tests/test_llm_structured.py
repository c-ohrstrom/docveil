import json
from collections.abc import Sequence
from typing import Any

import pytest
from pydantic import BaseModel

from docveil_llm import Message, StructuredOutputError
from docveil_llm.structured import complete_json, strip_code_fence

SECRET = "SECRET-DOC-TEXT-123"


class Person(BaseModel):
    name: str
    age: int


class FakeChat:
    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[list[Message], dict[str, Any] | None]] = []

    async def __call__(self, messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        self.calls.append((list(messages), schema))
        return self.replies.pop(0)


USER = [Message(role="user", content="extract")]
GOOD = '{"name": "Ann", "age": 3}'


async def test_native_passes_schema_without_system_message() -> None:
    chat = FakeChat([GOOD])
    result = await complete_json(chat, USER, Person, native=True)
    assert result == Person(name="Ann", age=3)
    messages, schema = chat.calls[0]
    assert messages == USER
    assert schema == Person.model_json_schema()


async def test_fallback_prepends_system_message_with_schema() -> None:
    chat = FakeChat([GOOD])
    await complete_json(chat, USER, Person, native=False)
    messages, schema = chat.calls[0]
    assert schema is None
    assert messages[0].role == "system"
    assert json.dumps(Person.model_json_schema(), ensure_ascii=False) in messages[0].content
    assert messages[1:] == USER


async def test_input_messages_not_mutated() -> None:
    original = list(USER)
    chat = FakeChat(["bad", GOOD])
    await complete_json(chat, USER, Person, native=False)
    assert original == USER


@pytest.mark.parametrize(
    "reply",
    [f"```json\n{GOOD}\n```", f"```\n{GOOD}\n```", f"  ```json\n{GOOD}```  ", f"\n{GOOD}\n"],
)
async def test_fences_and_whitespace_stripped(reply: str) -> None:
    chat = FakeChat([reply])
    assert await complete_json(chat, USER, Person, native=True) == Person(name="Ann", age=3)
    assert len(chat.calls) == 1


def test_strip_code_fence() -> None:
    assert strip_code_fence("```json\n{}\n```") == "{}"
    assert strip_code_fence("  {} ") == "{}"


async def test_retry_then_succeed_appends_assistant_and_user() -> None:
    chat = FakeChat(["not json", GOOD])
    result = await complete_json(chat, USER, Person, native=True)
    assert result.name == "Ann"
    assert len(chat.calls) == 2
    retry_messages = chat.calls[1][0]
    assert retry_messages[: len(USER)] == USER
    assert retry_messages[-2] == Message(role="assistant", content="not json")
    assert retry_messages[-1].role == "user"
    assert "Problems:" in retry_messages[-1].content


async def test_retry_message_describes_fields_without_values() -> None:
    bad = json.dumps({"name": SECRET, "age": SECRET})
    chat = FakeChat([bad, GOOD])
    await complete_json(chat, USER, Person, native=True)
    feedback = chat.calls[1][0][-1].content
    assert "age" in feedback
    assert SECRET not in feedback


async def test_retry_then_fail_raises_without_values() -> None:
    bad = json.dumps({"name": SECRET, "age": SECRET})
    chat = FakeChat([bad, bad])
    with pytest.raises(StructuredOutputError) as info:
        await complete_json(chat, USER, Person, native=True)
    assert len(chat.calls) == 2
    assert "Person" in str(info.value)
    assert "age" in str(info.value)
    assert SECRET not in str(info.value)


async def test_invalid_json_syntax_error_does_not_leak() -> None:
    chat = FakeChat([f"{SECRET} {{", f"{SECRET} {{"])
    with pytest.raises(StructuredOutputError) as info:
        await complete_json(chat, USER, Person, native=True)
    assert SECRET not in str(info.value)
    assert SECRET not in chat.calls[1][0][-1].content


async def test_only_one_retry() -> None:
    chat = FakeChat(["x", "y", GOOD])
    with pytest.raises(StructuredOutputError):
        await complete_json(chat, USER, Person, native=True)
    assert len(chat.calls) == 2
