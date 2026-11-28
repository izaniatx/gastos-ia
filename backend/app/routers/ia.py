"""Endpoints de IA."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.config import settings
from app.services.extraccion import TicketExtraido, extraer_ticket
from app.services.llm import LLMError

router = APIRouter(prefix="/ia", tags=["ia"])


class TextoTicket(BaseModel):
    texto: str = Field(min_length=5, max_length=5000)


@router.get("/proveedor")
def proveedor_actual():
    """Qué LLM está configurado ahora mismo."""
    modelo = settings.ollama_model if settings.llm_provider == "ollama" else settings.llm_api_model
    return {"proveedor": settings.llm_provider, "modelo": modelo}


@router.post("/extraer", response_model=TicketExtraido)
async def extraer(datos: TextoTicket):
    """Pega el texto de un ticket y el LLM devuelve los datos estructurados.

    Ojo: NO guarda nada. La idea es que el usuario revise y luego haga POST /gastos.
    """
    try:
        return await extraer_ticket(datos.texto)
    except LLMError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
