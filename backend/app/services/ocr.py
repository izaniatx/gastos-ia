"""OCR: convierte la foto de un ticket en texto usando Tesseract.

Las fotos hechas con el móvil suelen venir giradas, con sombras o con
poco contraste. Por eso, antes de pasar la imagen a Tesseract, la
"preparamos" (preprocesado). Es lo que más influye en la calidad del OCR.
"""
import io

import pytesseract
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

# Ajustamos por ANCHO, no por el lado más largo: los tickets de súper son
# muy largos y estrechos, y limitar el alto encogería las letras.
ANCHO_MIN = 1000  # Tesseract lee mal las letras muy pequeñas
ANCHO_MAX = 2000  # más ancho = más RAM y más lento, sin mejorar el resultado


class OCRError(Exception):
    """La imagen no se pudo leer o no contiene texto."""


def preprocesar(imagen: Image.Image) -> Image.Image:
    # 1. Girar según los datos EXIF (el móvil guarda si la foto está en vertical)
    imagen = ImageOps.exif_transpose(imagen)

    # 2. Escala de grises: el color no aporta nada para leer texto
    imagen = imagen.convert("L")

    # 3. Ajustar el tamaño según el ancho (manteniendo la proporción)
    ancho_nuevo = min(max(imagen.width, ANCHO_MIN), ANCHO_MAX)
    if ancho_nuevo != imagen.width:
        factor = ancho_nuevo / imagen.width
        imagen = imagen.resize((ancho_nuevo, int(imagen.height * factor)), Image.LANCZOS)

    # 4. Más contraste (texto más negro, fondo más blanco) y un poco de nitidez
    imagen = ImageOps.autocontrast(imagen, cutoff=2)
    imagen = imagen.filter(ImageFilter.SHARPEN)
    return imagen


def extraer_texto(contenido: bytes) -> str:
    """Recibe los bytes de una imagen (jpg, png...) y devuelve el texto leído."""
    try:
        imagen = Image.open(io.BytesIO(contenido))
        imagen.load()
    except (UnidentifiedImageError, OSError) as e:
        raise OCRError("El archivo no es una imagen válida") from e

    imagen = preprocesar(imagen)

    # --psm 4: "una columna de texto de tamaños variables", que encaja con un ticket
    texto = pytesseract.image_to_string(imagen, lang="spa", config="--psm 4")
    texto = texto.strip()

    if len(texto) < 10:
        raise OCRError("No se ha detectado texto en la imagen. Prueba con una foto más nítida.")
    return texto
