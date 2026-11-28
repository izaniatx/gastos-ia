"""Endpoints de IA."""
from datetime import date

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.config import settings
from app.models import Categoria
from app.services.extraccion import TicketExtraido, extraer_ticket, importe_en_texto
from app.services.llm import LLMError, get_llm
from app.services.ocr import OCRError, extraer_texto

router = APIRouter(prefix="/ia", tags=["ia"])

TIPOS_PERMITIDOS = {"image/jpeg", "image/png", "image/webp"}
TAMANO_MAX = 10 * 1024 * 1024  # 10 MB


class TextoTicket(BaseModel):
    texto: str = Field(min_length=5, max_length=5000)


class ResultadoOCR(BaseModel):
    texto_ocr: str


class ResultadoTicket(BaseModel):
    datos: TicketExtraido        # lo que hay que revisar y luego guardar
    texto_ocr: str               # para ver qué leyó Tesseract si algo sale mal
    avisos: list[str] = []       # campos que el usuario debería revisar
    modelo: str                  # qué LLM lo ha procesado


async def leer_imagen(foto: UploadFile) -> bytes:
    """Valida el archivo subido y devuelve su contenido."""
    if foto.content_type not in TIPOS_PERMITIDOS:
        raise HTTPException(
            status_code=415,
            detail=f"Formato no soportado ({foto.content_type}). Usa JPG, PNG o WEBP.",
        )
    contenido = await foto.read()
    if len(contenido) > TAMANO_MAX:
        raise HTTPException(status_code=413, detail="La imagen supera los 10 MB")
    return contenido


@router.get("/proveedor")
def proveedor_actual():
    """Qué LLM está configurado ahora mismo."""
    modelo = settings.ollama_model if settings.llm_provider == "ollama" else settings.llm_api_model
    return {"proveedor": settings.llm_provider, "modelo": modelo}


@router.post("/ocr", response_model=ResultadoOCR)
async def ocr(foto: UploadFile = File(..., description="Foto del ticket")):
    """Sube la foto de un ticket y devuelve el texto leído por Tesseract."""
    contenido = await leer_imagen(foto)
    try:
        # Tesseract es lento y bloqueante: lo ejecutamos en otro hilo
        # para que la API pueda seguir atendiendo otras peticiones mientras tanto
        texto = await run_in_threadpool(extraer_texto, contenido)
    except OCRError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return ResultadoOCR(texto_ocr=texto)


@router.post("/ticket", response_model=ResultadoTicket)
async def procesar_ticket(foto: UploadFile = File(..., description="Foto del ticket")):
    """Foto -> OCR -> LLM -> datos listos para revisar.

    NO guarda nada: el usuario revisa los datos y luego hace POST /gastos
    (con "origen": "ticket").
    """
    contenido = await leer_imagen(foto)

    # 1. OCR
    try:
        texto = await run_in_threadpool(extraer_texto, contenido)
    except OCRError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e

    # 2. LLM
    try:
        datos = await extraer_ticket(texto)
    except LLMError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e

    # 3. Revisar qué ha salido mal o incompleto
    avisos = []
    if datos.fecha is None:
        datos.fecha = date.today()
        avisos.append("No se detectó la fecha: se ha puesto la de hoy.")
    elif datos.fecha > date.today():
        avisos.append("La fecha detectada es futura: probablemente el OCR la leyó mal.")
    if datos.importe is None:
        avisos.append("No se detectó el importe total.")
    elif not importe_en_texto(datos.importe, texto):
        # Más vale vacío que inventado: con dinero preferimos que lo escriba el usuario
        avisos.append(
            f"El modelo propuso {datos.importe} €, pero ese importe no aparece en el "
            "ticket (posible invención). Escribe el total a mano."
        )
        datos.importe = None
    if not datos.comercio:
        avisos.append("No se detectó el comercio.")
    if datos.categoria == Categoria.otros:
        avisos.append("Categoría no clara: revísala.")

    return ResultadoTicket(
        datos=datos,
        texto_ocr=texto,
        avisos=avisos,
        modelo=get_llm().nombre,
    )


@router.post("/extraer", response_model=TicketExtraido)
async def extraer(datos: TextoTicket):
    """Pega el texto de un ticket y el LLM devuelve los datos estructurados.

    Ojo: NO guarda nada. La idea es que el usuario revise y luego haga POST /gastos.
    """
    try:
        return await extraer_ticket(datos.texto)
    except LLMError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
