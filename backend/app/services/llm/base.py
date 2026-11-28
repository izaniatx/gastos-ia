"""Interfaz común que deben cumplir todos los proveedores LLM."""
from typing import Protocol


class LLMError(Exception):
    """Error al hablar con el LLM (caído, timeout, respuesta inválida...)."""


class ProveedorLLM(Protocol):
    nombre: str

    async def generar(self, prompt: str, system: str | None = None, json_mode: bool = False) -> str:
        """Devuelve el texto generado por el modelo."""
        ...
