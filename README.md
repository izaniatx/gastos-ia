# 💸 Gastos IA

Gestor de gastos personal que extrae los datos de tus tickets con IA.
Backend en FastAPI, LLM local (Ollama) o en la nube (capa gratuita), todo en Docker.

```
gastos-ia/
├── backend/
│   ├── app/
│   │   ├── main.py            # punto de entrada de la API
│   │   ├── config.py          # configuración leída del .env
│   │   ├── database.py        # conexión SQLite
│   │   ├── models.py          # modelos de datos (tabla + validación)
│   │   ├── routers/
│   │   │   ├── gastos.py      # CRUD + resumen por categoría
│   │   │   └── ia.py          # extracción de tickets con LLM
│   │   └── services/
│   │       ├── extraccion.py  # prompt + validación del JSON del LLM
│   │       └── llm/           # capa de proveedor: Ollama u OpenAI-compatible
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
├── bot/                       # Fase 5: bot de Telegram
├── frontend/                  # Fase 3: dashboard
├── data/                      # aquí se guarda la base de datos (fuera de git)
├── docker-compose.yml
├── docker-compose.dev.yml     # modo desarrollo con recarga automática
└── .env.example
```

---

## 1. Instalación en CachyOS (solo una vez)

```bash
# Docker + compose
sudo pacman -S docker docker-compose docker-buildx

# Arrancar Docker y que se inicie solo al encender el PC
sudo systemctl enable --now docker

# Usar docker sin sudo (cierra sesión y vuelve a entrar después)
sudo usermod -aG docker $USER

# Comprobar
docker run --rm hello-world
```

No hace falta instalar Python, Ollama ni Tesseract en tu sistema: van dentro de los contenedores.

## 2. Arrancar el proyecto

```bash
cd gastos-ia
cp .env.example .env

# Construir y levantar todo en segundo plano
docker compose up -d --build

# Descargar el modelo LLM (solo la primera vez, ~2 GB)
docker compose exec ollama ollama pull qwen2.5:3b
```

Abre **http://localhost:8000/docs**: verás la documentación interactiva y podrás probar todos los endpoints desde ahí.

Desde el móvil (mismo WiFi): `http://IP-DEL-PORTATIL:8000/docs` (la IP la ves con `ip -4 a`).

> Si tienes el firewall activo (ufw/firewalld), puede que tengas que permitir el puerto 8000.

## 3. Probar la IA

En `/docs`, abre `POST /ia/extraer` y prueba con:

```json
{
  "texto": "MERCADONA S.A.\nC/ Mayor 12, Valencia\n20/11/2026 18:32\nLECHE ENTERA 6x1L   5,34\nPAN BARRA           0,60\nTOMATE KG           2,15\nTOTAL               8,09\nTARJETA"
}
```

La primera llamada tarda más (el modelo se carga en RAM). Las siguientes, unos segundos.

## Comandos útiles

| Comando | Para qué |
|---|---|
| `docker compose up -d` | Arrancar todo |
| `docker compose down` | Parar todo (los datos se conservan) |
| `docker compose logs -f api` | Ver logs del backend en directo |
| `docker compose run --rm api pytest` | Ejecutar los tests |
| `docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build` | Modo desarrollo (se recarga al guardar) |
| `docker stats` | Ver cuánta RAM gasta cada contenedor |

## Cambiar de LLM local a API gratuita

En el `.env`:

```env
LLM_PROVIDER=openai_compat
LLM_API_BASE=https://api.groq.com/openai/v1     # o el de Gemini
LLM_API_KEY=tu_clave
LLM_API_MODEL=nombre_del_modelo                  # cópialo del panel del servicio
COMPOSE_PROFILES=                                # vacío = no arranca Ollama, ahorras RAM
```

Y `docker compose up -d` de nuevo. El código no cambia.

---

## 🗺️ Hoja de ruta

- [x] **Fase 1**: CRUD de gastos, SQLite, Docker, tests
- [x] Capa de proveedor LLM (Ollama / API) + extracción desde texto
- [ ] **Fase 2**: subir foto → OCR con Tesseract → LLM → formulario para revisar
- [ ] **Fase 3**: dashboard con Streamlit (gráficas por categoría y mes)
- [ ] **Fase 4**: ML propio: clasificador de categorías, predicción de fin de mes, detección de gastos raros
- [ ] **Fase 5**: bot de Telegram + Tailscale para usarlo desde fuera de casa
