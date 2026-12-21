"""Optional checks against a real model server.

Skipped unless ``DOCVEIL_TEST_PROVIDER`` names a provider, for example::

    DOCVEIL_TEST_PROVIDER=lmstudio:<model> uv run pytest tests/integration
"""

import os

import pytest
from pydantic import BaseModel

from docveil_llm import Message, get_provider

SPEC = os.environ.get("DOCVEIL_TEST_PROVIDER")

pytestmark = pytest.mark.skipif(not SPEC, reason="DOCVEIL_TEST_PROVIDER is not set")


class Colour(BaseModel):
    name: str
    hex: str


async def test_complete_returns_text() -> None:
    assert SPEC
    provider = get_provider(SPEC)
    try:
        reply = await provider.complete(
            [Message(role="user", content="Reply with the single word: pong")], max_tokens=200
        )
    finally:
        await provider.close()
    assert reply.strip()


async def test_complete_json_validates() -> None:
    assert SPEC
    provider = get_provider(SPEC)
    try:
        colour = await provider.complete_json(
            [Message(role="user", content="Give the name and hex code of the colour of grass.")],
            Colour,
            max_tokens=500,
        )
    finally:
        await provider.close()
    assert colour.name
