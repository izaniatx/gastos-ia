"""Capa de proveedor LLM.

El resto de la app solo llama a `get_llm()` y usa `.generar(...)`.
No sabe ni le importa si detrás hay Ollama, Groq o Gemini:
eso se decide en el .env con LLM_PROVIDER.
"""
from app.config import settings
from app.services.llm.base import LLMError, ProveedorLLM
from app.services.llm.ollama import OllamaLLM
from app.services.llm.openai_compat import OpenAICompatLLM


def get_llm() -> ProveedorLLM:
    if settings.llm_provider == "ollama":
        return OllamaLLM(settings.ollama_url, settings.ollama_model, settings.llm_timeout)
    if settings.llm_provider == "openai_compat":
        if not settings.llm_api_key or not settings.llm_api_model:
            raise LLMError("Falta LLM_API_KEY o LLM_API_MODEL en el .env")
        return OpenAICompatLLM(
            settings.llm_api_base,
            settings.llm_api_key,
            settings.llm_api_model,
            settings.llm_timeout,
        )
    raise LLMError(f"LLM_PROVIDER desconocido: {settings.llm_provider!r}")


__all__ = ["get_llm", "ProveedorLLM", "LLMError"]
