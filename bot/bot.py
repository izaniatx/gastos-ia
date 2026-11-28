"""Bot de Telegram de Gastos IA.

Seguridad: el bot SOLO responde a tu chat (TELEGRAM_CHAT_ID).
Si todavía no has puesto tu chat_id en el .env, arranca en "modo configuración":
lo único que hace es decirte cuál es tu chat_id.
"""
import html
import logging
import os
from datetime import date, timedelta

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import api

logging.basicConfig(format="%(asctime)s [%(levelname)s] %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)  # si no, llena el log con cada consulta a Telegram
log = logging.getLogger("bot")

TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()


# ---------- Utilidades ----------

def es_mi_chat(update: Update) -> bool:
    return bool(CHAT_ID) and str(update.effective_chat.id) == CHAT_ID


def formatear_ticket(datos: dict, avisos: list[str]) -> str:
    """Texto (HTML de Telegram) con los datos leídos del ticket."""
    importe = f"{float(datos['importe']):.2f} €".replace(".", ",") if datos.get("importe") else "❓ falta"
    fecha = date.fromisoformat(datos["fecha"]).strftime("%d/%m/%Y") if datos.get("fecha") else "❓ falta"
    comercio = html.escape(datos.get("comercio") or "❓ falta")

    lineas = [
        "🧾 <b>Ticket leído</b>",
        "",
        f"🏪 {comercio}",
        f"📅 {fecha}",
        f"💶 <b>{importe}</b>",
        f"🏷️ {datos.get('categoria', 'otros')}",
    ]
    if avisos:
        lineas.append("")
        lineas += [f"⚠️ {html.escape(a)}" for a in avisos]
    return "\n".join(lineas)


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

ICONOS = {
    "alimentacion": ("🛒", "Alimentación"),
    "restauracion": ("🍽️", "Restauración"),
    "transporte": ("🚗", "Transporte"),
    "hogar": ("🏠", "Hogar"),
    "suministros": ("💡", "Suministros"),
    "salud": ("💊", "Salud"),
    "ropa": ("👕", "Ropa"),
    "ocio": ("🎬", "Ocio"),
    "otros": ("📦", "Otros"),
}


def euros(valor: float) -> str:
    """1234.5 -> '1.234,50 €' (formato español)"""
    return f"{valor:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def barra(fraccion: float, ancho: int = 10) -> str:
    llenos = round(fraccion * ancho)
    if fraccion > 0 and llenos == 0:
        llenos = 1  # que una categoría pequeña no parezca vacía
    return "▰" * llenos + "▱" * (ancho - llenos)


def periodo_resumen(argumento: str, hoy: date) -> tuple[date, date, str]:
    """Devuelve (desde, hasta, título) según lo que pida el usuario."""
    argumento = argumento.lower()
    if "semana" in argumento:
        return hoy - timedelta(days=6), hoy, "los últimos 7 días"
    if "año" in argumento or "ano" in argumento.split():
        return hoy.replace(month=1, day=1), hoy, f"{hoy.year}"
    return hoy.replace(day=1), hoy, f"{MESES[hoy.month - 1]}"


def formatear_resumen(actual: dict, anterior: dict, titulo: str, desde: date, hasta: date) -> str:
    total = float(actual["total"])
    total_ant = float(anterior["total"])
    categorias = actual["categorias"]
    num = sum(c["num_gastos"] for c in categorias)

    lineas = [
        f"📊 <b>Resumen de {titulo}</b>",
        f"<i>Del {desde:%d/%m} al {hasta:%d/%m/%Y}</i>",
        "",
    ]

    if not categorias:
        lineas.append("No hay gastos en este periodo. 🎉")
        return "\n".join(lineas)

    lineas.append(f"💶 Total: <b>{euros(total)}</b>")
    if total_ant:
        diferencia = total - total_ant
        porcentaje = abs(diferencia) / total_ant * 100
        if diferencia > 0:
            lineas.append(f"📈 {euros(diferencia)} más que el periodo anterior (+{porcentaje:.0f}%)")
        elif diferencia < 0:
            lineas.append(f"📉 {euros(-diferencia)} menos que el periodo anterior (−{porcentaje:.0f}%)")
        else:
            lineas.append("➖ Igual que el periodo anterior")
    lineas.append(f"🧾 {num} gasto{'s' if num != 1 else ''} · media {euros(total / num)}")
    lineas += ["", "<b>Por categoría</b>"]

    for c in categorias:  # la API ya las devuelve ordenadas de mayor a menor
        icono, nombre = ICONOS.get(c["categoria"], ("📦", c["categoria"]))
        importe = float(c["total"])
        fraccion = importe / total
        lineas.append(f"{icono} {nombre} · <b>{euros(importe)}</b>")
        lineas.append(f"{barra(fraccion)} {fraccion * 100:.0f}%")

    return "\n".join(lineas)


def teclado(datos: dict) -> InlineKeyboardMarkup:
    botones = []
    if datos.get("importe"):  # sin importe no dejamos guardar
        botones.append(InlineKeyboardButton("✅ Guardar", callback_data="guardar"))
    botones.append(InlineKeyboardButton("❌ Cancelar", callback_data="cancelar"))
    return InlineKeyboardMarkup([botones])


# ---------- Modo configuración (sin TELEGRAM_CHAT_ID) ----------

async def decir_chat_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    log.info("Modo configuración: mensaje recibido del chat %s", chat_id)
    await update.effective_message.reply_text(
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
        "💡 Para mejor calidad, mándala como <b>archivo</b> (📎 → Archivo): "
        "Telegram comprime las fotos y eso empeora la lectura.\n\n"
        "📊 /resumen: lo que llevas gastado este mes\n"
        "     (también /resumen semana o /resumen año)\n"
        "🩺 /estado: comprobar que todo funciona",
        parse_mode=ParseMode.HTML,
    )


async def resumen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/resumen [semana|mes|año]  o escribir "resumen ..." sin barra."""
    if context.args is not None:  # vino como comando /resumen
        argumento = " ".join(context.args)
    else:  # vino como texto: "resumen año", "dame un resumen de la semana"...
        argumento = update.message.text

    desde, hasta, titulo = periodo_resumen(argumento, date.today())
    # Periodo anterior de la misma duración, para comparar
    ant_hasta = desde - timedelta(days=1)
    ant_desde = ant_hasta - (hasta - desde)

    try:
        actual = await api.resumen(desde.isoformat(), hasta.isoformat())
        anterior = await api.resumen(ant_desde.isoformat(), ant_hasta.isoformat())
    except api.APIError as e:
        await update.message.reply_text(f"😕 No he podido obtener el resumen: {e}")
        return

    await update.message.reply_text(
        formatear_resumen(actual, anterior, titulo, desde, hasta),
        parse_mode=ParseMode.HTML,
    )


async def estado(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    ok = await api.salud()
    await update.message.reply_text("✅ API conectada" if ok else f"🚫 No puedo conectar con la API ({api.API_URL})")


async def recibir_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Foto (comprimida) o imagen enviada como archivo -> API -> datos + botones."""
    mensaje = update.message
    if mensaje.photo:
        archivo = await mensaje.photo[-1].get_file()  # [-1] = la de mayor resolución
        nombre, tipo = "ticket.jpg", "image/jpeg"
    else:
        archivo = await mensaje.document.get_file()
        nombre = mensaje.document.file_name or "ticket.jpg"
        tipo = mensaje.document.mime_type or "image/jpeg"

    espera = await mensaje.reply_text("⏳ Leyendo el ticket... (puede tardar unos segundos)")
    contenido = bytes(await archivo.download_as_bytearray())

    try:
        resultado = await api.procesar_ticket(contenido, nombre, tipo)
    except api.APIError as e:
        await espera.edit_text(f"😕 No he podido leer el ticket:\n{e}")
        return

    datos = resultado["datos"]
    # Guardamos el ticket pendiente de confirmar (uno a la vez: el último sustituye al anterior)
    context.user_data["pendiente"] = datos
    log.info("Ticket leído: %s", datos)

    await espera.edit_text(
        formatear_ticket(datos, resultado["avisos"]),
        parse_mode=ParseMode.HTML,
        reply_markup=teclado(datos),
    )


async def boton(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Pulsación de ✅ Guardar o ❌ Cancelar."""
    consulta = update.callback_query
    if not es_mi_chat(update):  # los botones no pasan por los filtros de chat: comprobamos aquí
        log.warning("Botón IGNORADO de un chat no autorizado: %s", update.effective_chat.id)
        await consulta.answer()
        return

    await consulta.answer()  # quita el "relojito" del botón en Telegram
    datos = context.user_data.pop("pendiente", None)

    if datos is None:
        await consulta.edit_message_reply_markup(reply_markup=None)
        await consulta.message.reply_text("Ese ticket ya no está pendiente. Mándame la foto otra vez.")
        return

    if consulta.data == "cancelar":
        await consulta.edit_message_text(consulta.message.text_html + "\n\n❌ <i>Cancelado</i>", parse_mode=ParseMode.HTML)
        return

    try:
        gasto = await api.crear_gasto({**datos, "origen": "telegram"})
    except api.APIError as e:
        context.user_data["pendiente"] = datos  # para poder reintentar
        await consulta.message.reply_text(f"😕 No he podido guardarlo: {e}")
        return

    await consulta.edit_message_text(
        consulta.message.text_html + f"\n\n✅ <b>Guardado</b> (gasto #{gasto['id']})",
        parse_mode=ParseMode.HTML,
    )


async def intruso(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Mensajes de cualquier otro chat: no respondemos nada, solo lo apuntamos."""
    usuario = update.effective_user
    log.warning(
        "Mensaje IGNORADO de un chat no autorizado: chat_id=%s usuario=@%s",
        update.effective_chat.id,
        usuario.username if usuario else "?",
    )


async def error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Cualquier error inesperado: lo registramos y avisamos, en vez de quedarnos callados."""
    log.exception("Error no controlado", exc_info=context.error)
    if isinstance(update, Update) and es_mi_chat(update) and update.effective_message:
        await update.effective_message.reply_text("💥 Ha ocurrido un error inesperado. Mira los logs del bot.")


def main() -> None:
    if not TOKEN:
        raise SystemExit("Falta TELEGRAM_TOKEN en el .env")

    app = Application.builder().token(TOKEN).build()

    if not CHAT_ID:
        log.warning("TELEGRAM_CHAT_ID vacío: arrancando en MODO CONFIGURACIÓN")
        app.add_handler(MessageHandler(filters.ALL, decir_chat_id))
    else:
        yo = filters.Chat(chat_id=int(CHAT_ID))
        imagen = filters.PHOTO | filters.Document.IMAGE
        app.add_handler(CommandHandler("start", start, filters=yo))
        app.add_handler(CommandHandler("estado", estado, filters=yo))
        app.add_handler(CommandHandler("resumen", resumen, filters=yo))
        # También sin barra y en frases: "resumen", "dame un resumen de la semana"...
        app.add_handler(MessageHandler(filters.Regex(r"(?i)\bresumen\b") & ~filters.COMMAND & yo, resumen))
        app.add_handler(MessageHandler(imagen & yo, recibir_ticket))
        app.add_handler(CallbackQueryHandler(boton, pattern="^(guardar|cancelar)$"))
        app.add_handler(MessageHandler(~yo, intruso))  # todo lo que NO venga de ti
        app.add_error_handler(error)
        log.info("Bot arrancado. Solo respondo al chat %s", CHAT_ID)

    # Polling: es el bot el que pregunta a Telegram si hay mensajes nuevos.
    # Por eso no hace falta abrir ningún puerto en tu router.
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
