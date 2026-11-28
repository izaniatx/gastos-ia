"""Proveedor en la nube con API compatible con OpenAI.

Sirve para Groq, Gemini (endpoint compatible), OpenRouter, etc.
Solo cambian LLM_API_BASE, LLM_API_KEY y LLM_API_MODEL en el .env.
"""
import httpx

from app.services.llm.base import LLMError


class OpenAICompatLLM:
    def __init__(self, base_url: str, api_key: str, modelo: str, timeout: float = 120.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.modelo = modelo
        self.timeout = timeout
        self.nombre = f"api:{modelo}"

    async def generar(self, prompt: str, system: str | None = None, json_mode: bool = False) -> str:
        mensajes = []
        if system:
            mensajes.append({"role": "system", "content": system})
        mensajes.append({"role": "user", "content": prompt})

        cuerpo = {"model": self.modelo, "messages": mensajes, "temperature": 0}
        if json_mode:
            cuerpo["response_format"] = {"type": "json_object"}

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(
                    f"{self.base_url}/chat/completions",
                    json=cuerpo,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
        except httpx.HTTPError as e:
            raise LLMError(f"No se pudo conectar con la API: {e}") from e

        if r.status_code == 429:
            raise LLMError("Límite de la capa gratuita alcanzado (429). Espera o usa Ollama.")
        if r.status_code >= 400:
            raise LLMError(f"La API respondió {r.status_code}: {r.text[:300]}")

        return r.json()["choices"][0]["message"]["content"]
