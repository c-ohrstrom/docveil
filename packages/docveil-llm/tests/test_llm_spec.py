import pytest

from docveil_llm import InvalidProviderSpecError, parse_provider_spec
from docveil_llm.spec import OPENAI_COMPAT_API_KEY_ENV


@pytest.mark.parametrize(
    ("text", "base_url"),
    [
        ("lmstudio:qwen", "http://localhost:1234/v1"),
        ("ollama:llama3", "http://localhost:11434/v1"),
        ("llamacpp:gemma", "http://localhost:8080/v1"),
    ],
)
def test_local_shortcuts(text: str, base_url: str) -> None:
    spec = parse_provider_spec(text)
    assert spec.base_url == base_url
    assert spec.is_local is True
    assert spec.adapter == "openai_compat"
    assert spec.api_key_env is None
    assert spec.api_key_required is False


def test_llamacpp_model_optional() -> None:
    assert parse_provider_spec("llamacpp").model is None
    assert parse_provider_spec("llamacpp:").model is None
    assert parse_provider_spec("llamacpp:m").model == "m"


@pytest.mark.parametrize("text", ["lmstudio", "lmstudio:", "ollama:  ", "openai", "anthropic:"])
def test_model_required(text: str) -> None:
    with pytest.raises(InvalidProviderSpecError):
        parse_provider_spec(text)


def test_model_may_contain_colons() -> None:
    assert parse_provider_spec("ollama:llama3:8b").model == "llama3:8b"


def test_openai_requires_key_env() -> None:
    spec = parse_provider_spec("openai:gpt-x")
    assert spec.base_url == "https://api.openai.com/v1"
    assert spec.is_local is False
    assert spec.api_key_env == "OPENAI_API_KEY"
    assert spec.api_key_required is True


def test_anthropic() -> None:
    spec = parse_provider_spec("anthropic:claude-x")
    assert spec.adapter == "anthropic"
    assert spec.is_local is False
    assert spec.api_key_env == "ANTHROPIC_API_KEY"
    assert spec.api_key_required is True


def test_name_is_case_insensitive_and_trimmed() -> None:
    spec = parse_provider_spec("  LMStudio : Model-X ")
    assert spec.name == "lmstudio"
    assert spec.model == "Model-X"


@pytest.mark.parametrize("text", ["", "foo:bar", "gpt:4", ":model"])
def test_unknown_provider(text: str) -> None:
    with pytest.raises(InvalidProviderSpecError) as info:
        parse_provider_spec(text)
    assert isinstance(info.value, ValueError)


@pytest.mark.parametrize(
    "url",
    ["http://localhost:9000/v1", "http://127.0.0.1:9/v1", "http://[::1]:9/v1"],
)
def test_openai_compat_local_hosts(url: str) -> None:
    spec = parse_provider_spec(f"openai-compat:{url}#my-model")
    assert spec.is_local is True
    assert spec.base_url == url
    assert spec.model == "my-model"
    assert spec.name == "openai-compat"
    assert spec.api_key_env == OPENAI_COMPAT_API_KEY_ENV
    assert spec.api_key_required is False


@pytest.mark.parametrize(
    "url",
    ["https://example.com/v1", "http://10.0.0.5:8000/v1", "http://localhost.evil.com/v1"],
)
def test_openai_compat_remote_hosts(url: str) -> None:
    assert parse_provider_spec(f"openai-compat:{url}").is_local is False


def test_openai_compat_model_optional_and_trailing_slash_stripped() -> None:
    spec = parse_provider_spec("openai-compat:http://h:1/v1/")
    assert spec.model is None
    assert spec.base_url == "http://h:1/v1"
    assert parse_provider_spec("openai-compat:http://h:1/v1#").model is None


@pytest.mark.parametrize(
    "text",
    ["openai-compat", "openai-compat:", "openai-compat:localhost:1234", "openai-compat:ftp://h/v1"],
)
def test_openai_compat_invalid_url(text: str) -> None:
    with pytest.raises(InvalidProviderSpecError):
        parse_provider_spec(text)
