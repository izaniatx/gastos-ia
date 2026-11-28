"""Cliente de la API para el bot (versión asíncrona, como el propio bot)."""
import os

import httpx

API_URL = os.getenv("API_URL", "http://api:8000")
TIMEOUT = 180  # el LLM local puede tardar


class APIError(Exception):
    """Error de la API con un mensaje legible."""


async def _peticion(metodo: str, ruta: str, **kwargs):
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            r = await client.request(metodo, f"{API_URL}{ruta}", **kwargs)
    except httpx.HTTPError as e:
        raise APIError(f"No puedo conectar con la API ({API_URL})") from e

    if r.status_code >= 400:
        try:
            detalle = r.json().get("detail", r.text)
        except ValueError:
            detalle = r.text
        raise APIError(str(detalle))
    return r.json() if r.content else None


async def salud() -> bool:
    try:
        return (await _peticion("GET", "/health"))["estado"] == "ok"
    except APIError:
        return False


async def procesar_ticket(contenido: bytes, nombre: str = "ticket.jpg", tipo: str = "image/jpeg") -> dict:
    return await _peticion("POST", "/ia/ticket", files={"foto": (nombre, contenido, tipo)})


async def resumen(desde: str, hasta: str) -> dict:
    return await _peticion("GET", "/gastos/resumen", params={"desde": desde, "hasta": hasta})


async def crear_gasto(datos: dict) -> dict:
    return await _peticion("POST", "/gastos", json=datos)
