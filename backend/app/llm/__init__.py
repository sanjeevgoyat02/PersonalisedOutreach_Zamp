from ..config import Settings
from .base import LLM, SourceRef, render_prompt
from .cache import CachedLLM


def build_llm(settings: Settings) -> LLM:
    """The live client for the configured provider, wrapped in the record/replay cache."""
    if settings.llm_provider == "gemini":
        from .gemini_llm import GeminiLLM

        inner: LLM = GeminiLLM(settings)
    elif settings.llm_provider == "anthropic":
        from .anthropic_llm import AnthropicLLM

        inner = AnthropicLLM(settings)
    else:
        raise ValueError(f"Unknown LLM_PROVIDER '{settings.llm_provider}' (expected gemini|anthropic)")
    if settings.llm_cache == "off":
        return inner
    return CachedLLM(inner, settings.cache_dir, settings.llm_cache, settings.replay_delay_ms)


__all__ = ["LLM", "SourceRef", "build_llm", "render_prompt"]
