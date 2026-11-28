"""Tests de OCR + extracción. Ejecutar con:  docker compose run --rm api pytest

Usamos un LLM FALSO: los tests no dependen de Ollama, son instantáneos
y siempre dan el mismo resultado. Lo que probamos es NUESTRO código
(validaciones, avisos, errores), no la inteligencia del modelo.
"""
import io
import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.main import app
from app.routers import ia
from app.services import extraccion
from app.services.extraccion import TicketExtraido, importe_en_texto
from app.services.ocr import preprocesar

LINEAS_TICKET = [
    "MERCADONA S.A.",
    "20/11/2026 18:32",
    "LECHE ENTERA 6x1L   5,34",
    "PAN BARRA           0,60",
    "TOTAL               5,94",
]


def imagen_ticket(lineas=LINEAS_TICKET) -> bytes:
    """Genera la imagen de un ticket para no depender de fotos reales."""
    img = Image.new("RGB", (600, 60 + 50 * len(lineas)), "white")
    dibujo = ImageDraw.Draw(img)
    try:
        fuente = ImageFont.truetype("DejaVuSansMono.ttf", 28)
    except OSError:
        fuente = ImageFont.load_default(size=28)
    for i, linea in enumerate(lineas):
        dibujo.text((20, 30 + i * 50), linea, fill="black", font=fuente)
    buffer = io.BytesIO()
    img.save(buffer, "PNG")
    return buffer.getvalue()


def usar_llm_falso(monkeypatch, respuesta: dict):
    class LLMFalso:
        nombre = "falso"

        async def generar(self, prompt, system=None, json_mode=False):
            return json.dumps(respuesta)

    monkeypatch.setattr(extraccion, "get_llm", lambda: LLMFalso())
    monkeypatch.setattr(ia, "get_llm", lambda: LLMFalso())


@pytest.fixture
def client():
    return TestClient(app)


def subir(client, contenido, tipo="image/png"):
    return client.post("/ia/ticket", files={"foto": ("ticket.png", contenido, tipo)})


# ---------- Validaciones del JSON del LLM ----------

@pytest.mark.parametrize(
    "entrada, esperado",
    [("23,45 €", Decimal("23.45")), (25, Decimal("25.00")), ("abc", None), (-3, None), (None, None)],
)
def test_limpiar_importe(entrada, esperado):
    assert TicketExtraido(importe=entrada).importe == esperado


@pytest.mark.parametrize(
    "entrada, esperado",
    [("Alimentación", "alimentacion"), ("supermercado", "alimentacion"), ("OCIO ", "ocio"), ("xyz", "otros")],
)
def test_limpiar_categoria(entrada, esperado):
    assert TicketExtraido(categoria=entrada).categoria.value == esperado


def test_importe_en_texto():
    assert importe_en_texto(Decimal("25.00"), "IVA 4,34\nTotal: 25,00")
    assert importe_en_texto(Decimal("8.09"), "TOTAL  8 , 09")
    assert not importe_en_texto(Decimal("34.61"), "BOLSA EROSKI 0,04")


# ---------- Preprocesado ----------

def test_ticket_largo_no_encoge_las_letras():
    # Bug real: un ticket largo y estrecho se reducía a la mitad de ancho
    resultado = preprocesar(Image.new("L", (1500, 5000), 255))
    assert resultado.width == 1500


def test_imagen_pequena_se_agranda():
    assert preprocesar(Image.new("L", (400, 800), 255)).width == 1000


# ---------- Endpoint /ia/ticket ----------

def test_ticket_correcto(client, monkeypatch):
    usar_llm_falso(monkeypatch, {"comercio": "MERCADONA", "fecha": "2026-11-20", "importe": 5.94, "categoria": "alimentacion"})
    r = subir(client, imagen_ticket())
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["datos"]["importe"] == "5.94"
    assert "TOTAL" in cuerpo["texto_ocr"]
    assert cuerpo["avisos"] == []


def test_importe_inventado_se_borra(client, monkeypatch):
    usar_llm_falso(monkeypatch, {"comercio": "MERCADONA", "fecha": "2026-11-20", "importe": 34.61, "categoria": "alimentacion"})
    cuerpo = subir(client, imagen_ticket()).json()
    assert cuerpo["datos"]["importe"] is None             # no se rellena con un dato inventado
    assert any("invención" in a for a in cuerpo["avisos"])  # y se explica por qué


def test_sin_fecha_pone_hoy_y_avisa(client, monkeypatch):
    usar_llm_falso(monkeypatch, {"comercio": "MERCADONA", "fecha": None, "importe": 5.94, "categoria": "alimentacion"})
    avisos = subir(client, imagen_ticket()).json()["avisos"]
    assert any("fecha" in a for a in avisos)


def test_rechaza_formato_no_soportado(client):
    assert subir(client, b"%PDF-1.4", tipo="application/pdf").status_code == 415


def test_rechaza_imagen_corrupta(client):
    assert subir(client, b"esto no es una imagen", tipo="image/jpeg").status_code == 422
