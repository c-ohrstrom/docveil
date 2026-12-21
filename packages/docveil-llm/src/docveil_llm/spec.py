"""Parse provider strings such as ``lmstudio:<model>`` into a provider configuration."""

from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from docveil_llm.types import InvalidProviderSpecError

AdapterKind = Literal["openai_compat", "anthropic"]

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

OPENAI_COMPAT_API_KEY_ENV = "DOCVEIL_OPENAI_COMPAT_API_KEY"
"""Optional key for ``openai-compat:`` endpoints; never the OpenAI key, to avoid sending it
to an arbitrary server."""


@dataclass(frozen=True)
class ProviderSpec:
    """Where and how to reach a model. Holds no secrets: only the name of the key's env var."""

    name: str
    """Provider name as written, e.g. ``"lmstudio"`` or ``"openai-compat"``."""
    adapter: AdapterKind
    model: str | None
    base_url: str | None
    is_local: bool
    api_key_env: str | None = None
    api_key_required: bool = False


@dataclass(frozen=True)
class _Shortcut:
    adapter: AdapterKind
    base_url: str | None
    is_local: bool
    model_required: bool = True
    api_key_env: str | None = None


_SHORTCUTS: dict[str, _Shortcut] = {
    "lmstudio": _Shortcut("openai_compat", "http://localhost:1234/v1", is_local=True),
    "llamacpp": _Shortcut(
        "openai_compat", "http://localhost:8080/v1", is_local=True, model_required=False
    ),
    "ollama": _Shortcut("openai_compat", "http://localhost:11434/v1", is_local=True),
    "openai": _Shortcut(
        "openai_compat", "https://api.openai.com/v1", is_local=False, api_key_env="OPENAI_API_KEY"
    ),
    "anthropic": _Shortcut(
        "anthropic", "https://api.anthropic.com", is_local=False, api_key_env="ANTHROPIC_API_KEY"
    ),
}

SUPPORTED = (*_SHORTCUTS, "openai-compat")


def parse_provider_spec(text: str) -> ProviderSpec:
    """Parse a provider string.

    Forms: ``lmstudio:<model>``, ``llamacpp[:<model>]``, ``ollama:<model>``,
    ``openai:<model>``, ``anthropic:<model>`` and ``openai-compat:<url>[#<model>]``.
    """
    name, _, rest = text.strip().partition(":")
    name = name.strip().lower()

    if name == "openai-compat":
        return _parse_openai_compat(rest)

    shortcut = _SHORTCUTS.get(name)
    if shortcut is None:
        raise InvalidProviderSpecError(
            f"unknown provider {name!r}; expected one of: {', '.join(SUPPORTED)}"
        )
    model = rest.strip() or None
    if model is None and shortcut.model_required:
        raise InvalidProviderSpecError(f"provider {name!r} needs a model: {name}:<model>")
    return ProviderSpec(
        name=name,
        adapter=shortcut.adapter,
        model=model,
        base_url=shortcut.base_url,
        is_local=shortcut.is_local,
        api_key_env=shortcut.api_key_env,
        api_key_required=shortcut.api_key_env is not None,
    )


def _parse_openai_compat(rest: str) -> ProviderSpec:
    url, _, model = rest.strip().partition("#")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise InvalidProviderSpecError(
            "openai-compat needs an http(s) URL: openai-compat:http://host:port/v1#<model>"
        )
    return ProviderSpec(
        name="openai-compat",
        adapter="openai_compat",
        model=model.strip() or None,
        base_url=url.rstrip("/"),
        is_local=parts.hostname in LOCAL_HOSTS,
        api_key_env=OPENAI_COMPAT_API_KEY_ENV,
        api_key_required=False,
    )
