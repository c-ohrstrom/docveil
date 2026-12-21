"""Build a ready provider from a provider string."""

import os
from collections.abc import Mapping

from docveil_llm.provider import LLMProvider
from docveil_llm.providers.openai_compat import OpenAICompatProvider
from docveil_llm.spec import ProviderSpec, parse_provider_spec
from docveil_llm.types import AuthenticationError, Capabilities, LLMError

DEFAULT_CONTEXT_TOKENS = 8192
"""Conservative default until context size is read from the runtime (M4)."""

# Providers known to accept ``response_format: json_schema``. Generic endpoints are not
# assumed to; pass ``structured_output=True`` when you know they do.
_NATIVE_STRUCTURED_OUTPUT = frozenset({"lmstudio", "llamacpp", "ollama", "openai"})


def get_provider(
    spec: str | ProviderSpec,
    *,
    context_tokens: int | None = None,
    structured_output: bool | None = None,
    trusted: bool = False,
    timeout: float = 120.0,
    env: Mapping[str, str] | None = None,
) -> LLMProvider:
    """Create a provider from a string such as ``"lmstudio:<model>"``.

    ``trusted`` marks a self-hosted remote endpoint as local (data stays under your control).
    API keys are read from environment variables, never from arguments or config files.
    """
    parsed = spec if isinstance(spec, ProviderSpec) else parse_provider_spec(spec)
    if parsed.adapter != "openai_compat":
        raise LLMError(f"the {parsed.name!r} adapter is not implemented yet (roadmap M7)")
    environ = os.environ if env is None else env

    api_key = environ.get(parsed.api_key_env) if parsed.api_key_env else None
    if parsed.api_key_required and not api_key:
        raise AuthenticationError(
            f"provider {parsed.name!r} needs an API key in the {parsed.api_key_env} "
            "environment variable"
        )

    capabilities = Capabilities(
        provider=parsed.name,
        model=parsed.model or "default",
        context_tokens=context_tokens or DEFAULT_CONTEXT_TOKENS,
        structured_output=(
            structured_output
            if structured_output is not None
            else parsed.name in _NATIVE_STRUCTURED_OUTPUT
        ),
        is_local=parsed.is_local or trusted,
    )

    assert parsed.base_url is not None
    return OpenAICompatProvider(
        base_url=parsed.base_url,
        capabilities=capabilities,
        model=parsed.model,
        api_key=api_key,
        timeout=timeout,
    )
