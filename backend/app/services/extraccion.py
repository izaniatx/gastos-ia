"""Extracción de datos de un ticket con el LLM (adelanto de la Fase 2).

Flujo completo en la Fase 2:  foto -> OCR (Tesseract) -> texto -> ESTE MÓDULO -> JSON
De momento recibe el texto directamente para que puedas probar el LLM ya.
"""
import json
from datetime import date
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, field_validator

from app.models import Categoria
from app.services.llm import LLMError, get_llm

CATEGORIAS = ", ".join(c.value for c in Categoria)

PROMPT_SISTEMA = f"""Eres un asistente que extrae datos de tickets de compra de España.
Responde ÚNICAMENTE con un objeto JSON con estas claves:
- "comercio": nombre de la tienda (string)
- "fecha": fecha de la compra en formato YYYY-MM-DD (o null si no aparece)
- "importe": el TOTAL pagado, como número con punto decimal (ej. 23.45)
- "categoria": una de [{CATEGORIAS}]
No inventes datos: si algo no aparece en el ticket, usa null."""


class TicketExtraido(BaseModel):
    comercio: str | None = None
    fecha: date | None = None
    importe: Decimal | None = None
    categoria: Categoria = Categoria.otros

    @field_validator("importe", mode="before")
    @classmethod
    def limpiar_importe(cls, v):
        # Los modelos pequeños a veces devuelven "23,45 €" en vez de 23.45
        if isinstance(v, str):
            v = v.replace("€", "").replace(",", ".").strip()
            try:
                return Decimal(v)
            except InvalidOperation:
                return None
        return v

    @field_validator("fecha", mode="before")
    @classmethod
    def limpiar_fecha(cls, v):
        if isinstance(v, str):
            try:
                return date.fromisoformat(v)
            except ValueError:
                return None
        return v

    @field_validator("categoria", mode="before")
    @classmethod
    def limpiar_categoria(cls, v):
        if isinstance(v, str) and v.lower().strip() in Categoria._value2member_map_:
            return v.lower().strip()
        return Categoria.otros


async def extraer_ticket(texto: str) -> TicketExtraido:
    llm = get_llm()
    respuesta = await llm.generar(texto, system=PROMPT_SISTEMA, json_mode=True)
    try:
        datos = json.loads(respuesta)
    except json.JSONDecodeError as e:
        raise LLMError(f"El modelo no devolvió JSON válido: {respuesta[:200]}") from e
    return TicketExtraido.model_validate(datos)
