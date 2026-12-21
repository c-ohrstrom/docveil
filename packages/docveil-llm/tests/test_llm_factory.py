import pytest

from docveil_llm import (
    AuthenticationError,
    InvalidProviderSpecError,
    LLMError,
    LLMProvider,
    get_provider,
    parse_provider_spec,
)
from docveil_llm.factory import DEFAULT_CONTEXT_TOKENS
from docveil_llm.providers.openai_compat import OpenAICompatProvider


@pytest.mark.parametrize("name", ["lmstudio:m", "llamacpp", "ollama:m"])
async def test_local_defaults(name: str) -> None:
    provider = get_provider(name, env={})
    assert isinstance(provider, LLMProvider)
    caps = provider.capabilities
    assert caps.structured_output is True
    assert caps.is_local is True
    assert caps.context_tokens == DEFAULT_CONTEXT_TOKENS
    await provider.close()


async def test_llamacpp_default_model_name() -> None:
    provider = get_provider("llamacpp", env={})
    assert provider.capabilities.model == "default"
    assert provider.capabilities.provider == "llamacpp"
    await provider.close()


async def test_openai_with_key() -> None:
    provider = get_provider("openai:gpt-x", env={"OPENAI_API_KEY": "sk-1"})
    assert isinstance(provider, OpenAICompatProvider)
    assert provider.capabilities.structured_output is True
    assert provider.capabilities.is_local is False
    assert provider.capabilities.model == "gpt-x"
    assert provider._headers == {"Authorization": "Bearer sk-1"}
    await provider.close()


@pytest.mark.parametrize("env", [{}, {"OPENAI_API_KEY": ""}, {"ANTHROPIC_API_KEY": "x"}])
def test_openai_missing_key(env: dict[str, str]) -> None:
    with pytest.raises(AuthenticationError) as info:
        get_provider("openai:gpt-x", env=env)
    assert "OPENAI_API_KEY" in str(info.value)


def test_env_mapping_used_instead_of_os_environ(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "from-os")
    with pytest.raises(AuthenticationError):
        get_provider("openai:gpt-x", env={})


async def test_os_environ_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "from-os")
    provider = get_provider("openai:gpt-x")
    assert isinstance(provider, OpenAICompatProvider)
    assert provider._headers == {"Authorization": "Bearer from-os"}
    await provider.close()


def test_anthropic_not_implemented() -> None:
    with pytest.raises(LLMError) as info:
        get_provider("anthropic:claude-x", env={"ANTHROPIC_API_KEY": "k"})
    assert type(info.value) is LLMError


def test_anthropic_not_implemented_even_without_key() -> None:
    with pytest.raises(LLMError, match="not implemented") as info:
        get_provider("anthropic:claude-x", env={})
    assert not isinstance(info.value, AuthenticationError)


async def test_openai_compat_defaults_and_optional_key() -> None:
    provider = get_provider("openai-compat:http://example.com/v1#m", env={})
    caps = provider.capabilities
    assert caps.structured_output is False
    assert caps.is_local is False
    assert caps.model == "m"
    await provider.close()

    keyed = get_provider(
        "openai-compat:http://example.com/v1", env={"DOCVEIL_OPENAI_COMPAT_API_KEY": "k"}
    )
    assert isinstance(keyed, OpenAICompatProvider)
    assert keyed._headers == {"Authorization": "Bearer k"}
    await keyed.close()


async def test_openai_compat_does_not_use_openai_key() -> None:
    provider = get_provider(
        "openai-compat:http://example.com/v1", env={"OPENAI_API_KEY": "sk-secret"}
    )
    assert isinstance(provider, OpenAICompatProvider)
    assert provider._headers == {}
    await provider.close()


async def test_openai_compat_localhost_is_local() -> None:
    provider = get_provider("openai-compat:http://localhost:5/v1", env={})
    assert provider.capabilities.is_local is True
    await provider.close()


async def test_trusted_marks_remote_as_local() -> None:
    provider = get_provider("openai-compat:http://nas.lan:5/v1", trusted=True, env={})
    assert provider.capabilities.is_local is True
    await provider.close()


async def test_structured_output_override_and_context_tokens() -> None:
    off = get_provider("lmstudio:m", structured_output=False, context_tokens=32000, env={})
    assert off.capabilities.structured_output is False
    assert off.capabilities.context_tokens == 32000
    await off.close()
    on = get_provider("openai-compat:http://h/v1", structured_output=True, env={})
    assert on.capabilities.structured_output is True
    await on.close()


async def test_accepts_parsed_spec() -> None:
    provider = get_provider(parse_provider_spec("ollama:m"), env={})
    assert provider.capabilities.provider == "ollama"
    await provider.close()


def test_invalid_spec_propagates() -> None:
    with pytest.raises(InvalidProviderSpecError):
        get_provider("bogus:x", env={})
