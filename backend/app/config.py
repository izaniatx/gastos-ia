"""Configuración central de la app.

Todos los valores se leen de variables de entorno (archivo .env).
Así el MISMO código sirve en local, en Docker o en un servidor:
solo cambias el .env.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Base de datos ---
    database_url: str = "sqlite:///./data/gastos.db"

    # --- LLM ---
    # "ollama"        -> modelo local con Ollama (gratis, privado)
    # "openai_compat" -> cualquier API compatible con OpenAI (Groq, Gemini, OpenRouter...)
    llm_provider: str = "ollama"
    llm_timeout: float = 120.0

    # Ollama
    ollama_url: str = "http://ollama:11434"
    ollama_model: str = "qwen2.5:3b"

    # API compatible con OpenAI
    llm_api_base: str = "https://api.groq.com/openai/v1"
    llm_api_key: str = ""
    llm_api_model: str = ""


settings = Settings()
