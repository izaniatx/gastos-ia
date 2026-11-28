"""Bot de Telegram de Gastos IA.

Seguridad: el bot SOLO responde a tu chat (TELEGRAM_CHAT_ID).
Si todavía no has puesto tu chat_id en el .env, arranca en "modo configuración":
lo único que hace es decirte cuál es tu chat_id.
"""
import logging
import os

import httpx
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

logging.basicConfig(format="%(asctime)s [%(levelname)s] %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)  # si no, llena el log con cada consulta a Telegram
log = logging.getLogger("bot")

TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
API_URL = os.getenv("API_URL", "http://api:8000")


# ---------- Modo configuración (sin TELEGRAM_CHAT_ID) ----------

async def decir_chat_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    log.info("Modo configuración: mensaje recibido del chat %s", chat_id)
    await update.message.reply_text(
        "🔧 Modo configuración\n\n"
        f"Tu chat_id es: {chat_id}\n\n"
        "Añádelo al .env como:\n"
        f"TELEGRAM_CHAT_ID={chat_id}\n\n"
        "y reinicia el bot con: docker compose up -d bot"
    )


# ---------- Modo normal ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "👋 ¡Hola! Soy tu bot de gastos.\n\n"
        "📸 Mándame la foto de un ticket y te digo qué he leído.\n"
        "🩺 /estado: comprobar que todo funciona"
    )


async def estado(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{API_URL}/health")
        ok = r.status_code == 200
    except httpx.HTTPError:
        ok = False
    await update.message.reply_text("✅ API conectada" if ok else f"🚫 No puedo conectar con la API ({API_URL})")


async def foto(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Paso 2: aquí procesaremos el ticket
    await update.message.reply_text("📸 Foto recibida. (En el paso 2 la procesaré 😉)")


async def intruso(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Mensajes de cualquier otro chat: no respondemos nada, solo lo apuntamos."""
    usuario = update.effective_user
    log.warning(
        "Mensaje IGNORADO de un chat no autorizado: chat_id=%s usuario=@%s",
        update.effective_chat.id,
        usuario.username if usuario else "?",
    )


def main() -> None:
    if not TOKEN:
        raise SystemExit("Falta TELEGRAM_TOKEN en el .env")

    app = Application.builder().token(TOKEN).build()

    if not CHAT_ID:
        log.warning("TELEGRAM_CHAT_ID vacío: arrancando en MODO CONFIGURACIÓN")
        app.add_handler(MessageHandler(filters.ALL, decir_chat_id))
    else:
        yo = filters.Chat(chat_id=int(CHAT_ID))
        app.add_handler(CommandHandler("start", start, filters=yo))
        app.add_handler(CommandHandler("estado", estado, filters=yo))
        app.add_handler(MessageHandler(filters.PHOTO & yo, foto))
        app.add_handler(MessageHandler(~yo, intruso))  # todo lo que NO venga de ti
        log.info("Bot arrancado. Solo respondo al chat %s", CHAT_ID)

    # Polling: es el bot el que pregunta a Telegram si hay mensajes nuevos.
    # Por eso no hace falta abrir ningún puerto en tu router.
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
