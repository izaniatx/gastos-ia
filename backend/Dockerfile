FROM python:3.12-slim

# Tesseract (OCR) + idioma español, preparado para la Fase 2
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-spa \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Primero solo requirements: así Docker cachea las dependencias
# y no las reinstala cada vez que cambias una línea de código
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY tests ./tests

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
