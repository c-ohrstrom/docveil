"""LLM access layer: one provider interface for local and remote models.

```python
from docveil_llm import get_provider

provider = get_provider("lmstudio:<model>")
answer = await provider.complete_json(messages, schema=MySchema)
```
"""

from importlib.metadata import version

from docveil_llm.factory import get_provider
from docveil_llm.provider import LLMProvider
from docveil_llm.spec import ProviderSpec, parse_provider_spec
from docveil_llm.types import (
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

__version__ = version("docveil-llm")

__all__ = [
    "AuthenticationError",
    "Capabilities",
    "ContextLengthError",
    "InvalidProviderSpecError",
    "LLMError",
    "LLMProvider",
    "Message",
    "ProviderSpec",
    "ProviderUnavailableError",
    "RateLimitError",
    "StructuredOutputError",
    "__version__",
    "get_provider",
    "parse_provider_spec",
]
