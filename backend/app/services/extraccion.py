"""Extracción de datos de un ticket con el LLM (adelanto de la Fase 2).

Flujo completo en la Fase 2:  foto -> OCR (Tesseract) -> texto -> ESTE MÓDULO -> JSON
De momento recibe el texto directamente para que puedas probar el LLM ya.
"""
import json
import logging
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, field_validator

from app.models import Categoria
from app.services.llm import LLMError, get_llm

logger = logging.getLogger("uvicorn.error")

# Explicar cada categoría con ejemplos ayuda MUCHO a los modelos pequeños
DESCRIPCION_CATEGORIAS = """\
- alimentacion: supermercados y tiendas de comida (Mercadona, Lidl, Carrefour, Dia, Eroski, fruterías, carnicerías)
- restauracion: bares, restaurantes, cafeterías, comida a domicilio
- transporte: gasolina, transporte público, taxi, parking, peajes
- hogar: muebles, ferretería, menaje, limpieza (Ikea, Leroy Merlin)
- suministros: luz, agua, gas, internet, teléfono
- salud: farmacia, médico, dentista, óptica
- ropa: ropa y calzado (Zara, Decathlon ropa, Primark)
- ocio: cine, conciertos, videojuegos, libros, suscripciones, viajes
- otros: solo si no encaja en ninguna de las anteriores"""

PROMPT_SISTEMA = f"""Eres un asistente que extrae datos de tickets de compra de España.
El texto viene de un OCR y puede tener errores de lectura (O por 0, letras cortadas...).

Responde ÚNICAMENTE con un objeto JSON con estas claves:
- "comercio": la TIENDA o MARCA donde se compró. No es el centro comercial ni la
  empresa matriz. A veces el nombre aparece al final ("Gracias por su compra en X").
- "fecha": fecha de la compra en formato YYYY-MM-DD (o null si no aparece)
- "importe": el TOTAL FINAL pagado (con IVA incluido), NO el subtotal ni la base
  imponible. Número con punto decimal (ej. 23.45). Debe ser un número que aparezca
  escrito en el ticket. NUNCA lo calcules sumando productos ni te lo inventes:
  si no ves la línea del total, usa null.
- "categoria": EXACTAMENTE una de estas palabras, en minúsculas y sin tildes:

{DESCRIPCION_CATEGORIAS}

No inventes datos: si algo no aparece en el ticket, usa null.

Ejemplo de respuesta:
{{"comercio": "LIDL", "fecha": "2026-03-14", "importe": 15.20, "categoria": "alimentacion"}}"""

# Sinónimos que los modelos suelen devolver en vez de la categoría exacta
SINONIMOS = {
    "supermercado": Categoria.alimentacion,
    "comida": Categoria.alimentacion,
    "alimentos": Categoria.alimentacion,
    "compra": Categoria.alimentacion,
    "restaurante": Categoria.restauracion,
    "bar": Categoria.restauracion,
    "cafeteria": Categoria.restauracion,
    "gasolina": Categoria.transporte,
    "combustible": Categoria.transporte,
    "farmacia": Categoria.salud,
    "facturas": Categoria.suministros,
    "entretenimiento": Categoria.ocio,
}


def normalizar(texto: str) -> str:
    """'Alimentación ' -> 'alimentacion'"""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sin_tildes.lower().strip()


class TicketExtraido(BaseModel):
    comercio: str | None = None
    fecha: date | None = None
    importe: Decimal | None = None
    categoria: Categoria = Categoria.otros

    @field_validator("importe", mode="before")
    @classmethod
    def limpiar_importe(cls, v):
        # Los modelos pequeños a veces devuelven "23,45 €" en vez de 23.45
        if v is None:
            return None
        if isinstance(v, str):
            v = v.replace("€", "").replace(",", ".").strip()
        try:
            importe = Decimal(str(v)).quantize(Decimal("0.01"))  # siempre 2 decimales
        except InvalidOperation:
            return None
        return importe if importe > 0 else None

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
        if not isinstance(v, str):
            return Categoria.otros
        valor = normalizar(v)
        if valor in Categoria._value2member_map_:
            return valor
        if valor in SINONIMOS:
            return SINONIMOS[valor]
        logger.warning("Categoría no reconocida devuelta por el LLM: %r", v)
        return Categoria.otros


def importe_en_texto(importe: Decimal, texto: str) -> bool:
    """¿Aparece este importe escrito en el texto del ticket?

    Sirve para detectar alucinaciones: si el LLM devuelve un total que no
    está en el ticket, probablemente se lo ha inventado.
    """
    con_punto = f"{importe:.2f}"            # "34.61"
    con_coma = con_punto.replace(".", ",")  # "34,61"
    texto_limpio = texto.replace(" ", "")
    return con_coma in texto_limpio or con_punto in texto_limpio


async def extraer_ticket(texto: str) -> TicketExtraido:
    llm = get_llm()
    respuesta = await llm.generar(texto, system=PROMPT_SISTEMA, json_mode=True)
    logger.info("Respuesta cruda de %s: %s", llm.nombre, respuesta)
    try:
        datos = json.loads(respuesta)
    except json.JSONDecodeError as e:
        raise LLMError(f"El modelo no devolvió JSON válido: {respuesta[:200]}") from e
    return TicketExtraido.model_validate(datos)
