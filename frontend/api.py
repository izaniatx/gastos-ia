"""Cliente de la API.

Todas las llamadas al backend pasan por aquí. Las páginas de Streamlit
nunca hacen peticiones HTTP directamente: así, si cambia la API, solo
hay que tocar este archivo.
"""
import os

import httpx

# Dentro de Docker el backend se llama "api" (nombre del servicio en docker-compose)
API_URL = os.getenv("API_URL", "http://localhost:8000")
TIMEOUT = 180  # el LLM local puede tardar en procesar un ticket


class APIError(Exception):
    """Error devuelto por la API (o API caída), con un mensaje legible."""


def _peticion(metodo: str, ruta: str, **kwargs):
    try:
        r = httpx.request(metodo, f"{API_URL}{ruta}", timeout=TIMEOUT, **kwargs)
    except httpx.HTTPError as e:
        raise APIError(f"No se puede conectar con la API ({API_URL}). ¿Está levantada?") from e

    if r.status_code >= 400:
        try:
            detalle = r.json().get("detail", r.text)
        except ValueError:
            detalle = r.text
        if isinstance(detalle, list):  # errores de validación de FastAPI
            detalle = "; ".join(f"{'.'.join(map(str, d['loc'][1:]))}: {d['msg']}" for d in detalle)
        raise APIError(detalle)

    return r.json() if r.content else None


def salud() -> bool:
    try:
        return _peticion("GET", "/health")["estado"] == "ok"
    except APIError:
        return False


def listar_gastos(desde=None, hasta=None, categoria=None, limite=500) -> list[dict]:
    params = {"desde": desde, "hasta": hasta, "categoria": categoria, "limite": limite}
    return _peticion("GET", "/gastos", params={k: v for k, v in params.items() if v})


def resumen(desde=None, hasta=None) -> dict:
    params = {"desde": desde, "hasta": hasta}
    return _peticion("GET", "/gastos/resumen", params={k: v for k, v in params.items() if v})


def por_mes(meses: int = 12) -> list[dict]:
    return _peticion("GET", "/gastos/por-mes", params={"meses": meses})


def crear_gasto(datos: dict) -> dict:
    return _peticion("POST", "/gastos", json=datos)


def editar_gasto(gasto_id: int, cambios: dict) -> dict:
    return _peticion("PATCH", f"/gastos/{gasto_id}", json=cambios)


def borrar_gasto(gasto_id: int) -> None:
    _peticion("DELETE", f"/gastos/{gasto_id}")


def procesar_ticket(nombre: str, contenido: bytes, tipo: str) -> dict:
    return _peticion("POST", "/ia/ticket", files={"foto": (nombre, contenido, tipo)})
