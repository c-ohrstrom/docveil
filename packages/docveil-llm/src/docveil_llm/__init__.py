"""LLM access layer: one provider interface for local and remote models."""

from importlib.metadata import version

__version__ = version("docveil-llm")

__all__ = ["__version__"]
