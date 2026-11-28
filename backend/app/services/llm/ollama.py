"""Proveedor local: Ollama (https://ollama.com)."""
import httpx

from app.services.llm.base import LLMError


class OllamaLLM:
    def __init__(self, url: str, modelo: str, timeout: float = 120.0):
        self.url = url.rstrip("/")
        self.modelo = modelo
        self.timeout = timeout
        self.nombre = f"ollama:{modelo}"

    async def generar(self, prompt: str, system: str | None = None, json_mode: bool = False) -> str:
        mensajes = []
        if system:
            mensajes.append({"role": "system", "content": system})
        mensajes.append({"role": "user", "content": prompt})

        cuerpo = {
            "model": self.modelo,
            "messages": mensajes,
            "stream": False,
            "options": {"temperature": 0},  # respuestas deterministas para extraer datos
        }
        if json_mode:
            cuerpo["format"] = "json"

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(f"{self.url}/api/chat", json=cuerpo)
                r.raise_for_status()
        except httpx.HTTPError as e:
            raise LLMError(f"No se pudo hablar con Ollama ({self.url}): {e}") from e

        return r.json()["message"]["content"]
