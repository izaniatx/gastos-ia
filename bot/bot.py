"""Bot de Telegram de Gastos IA.

Seguridad: el bot SOLO responde a tu chat (TELEGRAM_CHAT_ID).
Si todavía no has puesto tu chat_id en el .env, arranca en "modo configuración":
lo único que hace es decirte cuál es tu chat_id.

Estado de la conversación (context.user_data):
- "pendiente": {"datos": {...}, "avisos": [...]}  ticket leído y aún sin guardar
- "mensaje_id": id del mensaje con los botones del ticket pendiente
- "editando":   campo que el usuario va a escribir ("importe", "fecha" o "comercio")
"""
import html
import logging
import os
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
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

# Qué le pedimos al usuario cuando quiere cambiar un campo escribiendo
PREGUNTAS = {
    "importe": "💶 Escribe el importe total (ej. 34,61)",
    "fecha": "📅 Escribe la fecha: hoy, ayer, 23/11 o 23/11/2026",
    "comercio": "🏪 Escribe el nombre del comercio",
}

# Al corregir un campo, quitamos los avisos que hablaban de él
PALABRAS_AVISO = {
    "importe": ("importe", "total"),
    "fecha": ("fecha",),
    "comercio": ("comercio",),
    "categoria": ("categoría",),
}


# =====================================================================
# Utilidades de formato
# =====================================================================

def es_mi_chat(update: Update) -> bool:
    return bool(CHAT_ID) and str(update.effective_chat.id) == CHAT_ID


def euros(valor: float) -> str:
    """1234.5 -> '1.234,50 €' (formato español)"""
    return f"{valor:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def barra(fraccion: float, ancho: int = 10) -> str:
    llenos = round(fraccion * ancho)
    if fraccion > 0 and llenos == 0:
        llenos = 1  # que una categoría pequeña no parezca vacía
    return "▰" * llenos + "▱" * (ancho - llenos)


def formatear_ticket(datos: dict, avisos: list[str]) -> str:
    """Texto (HTML de Telegram) con los datos del ticket."""
    importe = euros(float(datos["importe"])) if datos.get("importe") else "❓ falta"
    fecha = date.fromisoformat(datos["fecha"]).strftime("%d/%m/%Y") if datos.get("fecha") else "❓ falta"
    comercio = html.escape(datos.get("comercio") or "❓ falta")
    icono, nombre = ICONOS.get(datos.get("categoria"), ("📦", "Otros"))

    lineas = [
        "🧾 <b>Ticket leído</b>",
        "",
        f"🏪 {comercio}",
        f"📅 {fecha}",
        f"💶 <b>{importe}</b>",
        f"{icono} {nombre}",
    ]
    if avisos:
        lineas.append("")
        lineas += [f"⚠️ {html.escape(a)}" for a in avisos]
    return "\n".join(lineas)


def teclado_ticket(datos: dict) -> InlineKeyboardMarkup:
    principal = []
    if datos.get("importe"):  # sin importe no dejamos guardar
        principal.append(InlineKeyboardButton("✅ Guardar", callback_data="guardar"))
    principal.append(InlineKeyboardButton("❌ Cancelar", callback_data="cancelar"))
    return InlineKeyboardMarkup([
        principal,
        [InlineKeyboardButton("💶 Importe", callback_data="editar:importe"),
         InlineKeyboardButton("🏷️ Categoría", callback_data="editar:categoria")],
        [InlineKeyboardButton("🏪 Comercio", callback_data="editar:comercio"),
         InlineKeyboardButton("📅 Fecha", callback_data="editar:fecha")],
    ])


def teclado_categorias() -> InlineKeyboardMarkup:
    botones = [InlineKeyboardButton(f"{icono} {nombre}", callback_data=f"cat:{clave}")
               for clave, (icono, nombre) in ICONOS.items()]
    filas = [botones[i:i + 2] for i in range(0, len(botones), 2)]  # 2 por fila
    filas.append([InlineKeyboardButton("↩️ Volver", callback_data="volver")])
    return InlineKeyboardMarkup(filas)


# =====================================================================
# Leer lo que escribe el usuario (cada función lanza ValueError si no es válido)
# =====================================================================

def leer_importe(texto: str) -> str:
    """'34,61' / '34.61 €' / '1.234,56' -> '34.61'"""
    t = texto.replace("€", "").replace(" ", "")
    if "," in t and "." in t:  # 1.234,56 -> 1234.56
        t = t.replace(".", "").replace(",", ".")
    else:
        t = t.replace(",", ".")
    try:
        valor = Decimal(t).quantize(Decimal("0.01"))
        valido = 0 < valor < 100_000
    except InvalidOperation:
        valido = False
    if not valido:
        raise ValueError("Eso no parece un importe válido.")
    return str(valor)


def leer_fecha(texto: str, hoy: date | None = None) -> str:
    """'hoy' / 'ayer' / '23/11' / '23-11-26' / '23/11/2026' -> '2026-11-23'"""
    hoy = hoy or date.today()
    t = texto.lower().strip()
    if t == "hoy":
        return hoy.isoformat()
    if t == "ayer":
        return (hoy - timedelta(days=1)).isoformat()

    partes = re.split(r"[/\-.]", t)
    try:
        numeros = [int(p) for p in partes]
        if len(numeros) == 2:
            dia, mes = numeros
            fecha = date(hoy.year, mes, dia)
            if fecha > hoy:  # "23/12" escrito en enero -> diciembre del año pasado
                fecha = date(hoy.year - 1, mes, dia)
        elif len(numeros) == 3:
            dia, mes, anio = numeros
            fecha = date(anio + 2000 if anio < 100 else anio, mes, dia)
        else:
            raise ValueError
    except ValueError:
        raise ValueError("No entiendo esa fecha.") from None

    if fecha > hoy:
        raise ValueError("La fecha no puede ser futura.")
    return fecha.isoformat()


def leer_comercio(texto: str) -> str:
    t = texto.strip()
    if not 1 <= len(t) <= 120:
        raise ValueError("El nombre debe tener entre 1 y 120 caracteres.")
    return t


LECTORES = {"importe": leer_importe, "fecha": leer_fecha, "comercio": leer_comercio}


def quitar_avisos(pendiente: dict, campo: str) -> None:
    palabras = PALABRAS_AVISO[campo]
    pendiente["avisos"] = [a for a in pendiente["avisos"]
                           if not any(p in a.lower() for p in palabras)]


# =====================================================================
# Resumen
# =====================================================================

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


# =====================================================================
# Gestión del ticket pendiente
# =====================================================================

async def quitar_botones(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    """Quita los botones del último mensaje de ticket (para que no se pulsen botones viejos)."""
    mensaje_id = context.user_data.pop("mensaje_id", None)
    if mensaje_id:
        try:
            await context.bot.edit_message_reply_markup(chat_id, mensaje_id, reply_markup=None)
        except BadRequest:
            pass  # el mensaje ya no tenía botones o es muy antiguo


async def mostrar_ticket(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    """Envía la ficha del ticket pendiente como mensaje nuevo (al final del chat)."""
    pendiente = context.user_data["pendiente"]
    await quitar_botones(context, chat_id)
    mensaje = await context.bot.send_message(
        chat_id,
        formatear_ticket(pendiente["datos"], pendiente["avisos"]),
        parse_mode=ParseMode.HTML,
        reply_markup=teclado_ticket(pendiente["datos"]),
    )
    context.user_data["mensaje_id"] = mensaje.message_id


def solo_yo(funcion):
    """Decorador para los botones: no pasan por los filtros de chat, así que comprobamos aquí."""
    @wraps(funcion)
    async def envoltorio(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not es_mi_chat(update):
            log.warning("Botón IGNORADO de un chat no autorizado: %s", update.effective_chat.id)
            await update.callback_query.answer()
            return
        return await funcion(update, context)
    return envoltorio


async def ticket_activo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> dict | None:
    """Devuelve el ticket pendiente si el botón pulsado es el del ticket actual."""
    consulta = update.callback_query
    pendiente = context.user_data.get("pendiente")
    if pendiente is None or consulta.message.message_id != context.user_data.get("mensaje_id"):
        await consulta.answer("Este ticket ya no está activo")
        try:
            await consulta.edit_message_reply_markup(reply_markup=None)
        except BadRequest:
            pass
        return None
    await consulta.answer()  # quita el "relojito" del botón en Telegram
    return pendiente


# =====================================================================
# Modo configuración (sin TELEGRAM_CHAT_ID)
# =====================================================================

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


# =====================================================================
# Comandos
# =====================================================================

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


async def estado(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    ok = await api.salud()
    await update.message.reply_text("✅ API conectada" if ok else f"🚫 No puedo conectar con la API ({api.API_URL})")


async def resumen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/resumen [semana|mes|año]  o una frase que contenga "resumen"."""
    if context.args is not None:  # vino como comando /resumen
        argumento = " ".join(context.args)
    else:  # vino como texto: "dame un resumen de la semana"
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


# =====================================================================
# Fotos de tickets
# =====================================================================

async def recibir_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Foto (comprimida) o imagen enviada como archivo -> API -> ficha + botones."""
    mensaje = update.message
    if mensaje.photo:
        archivo = await mensaje.photo[-1].get_file()  # [-1] = la de mayor resolución
        nombre, tipo = "ticket.jpg", "image/jpeg"
    else:
        archivo = await mensaje.document.get_file()
        nombre = mensaje.document.file_name or "ticket.jpg"
        tipo = mensaje.document.mime_type or "image/jpeg"

    # Si había otro ticket a medias, lo descartamos
    await quitar_botones(context, update.effective_chat.id)
    context.user_data.pop("pendiente", None)
    context.user_data.pop("editando", None)

    espera = await mensaje.reply_text("⏳ Leyendo el ticket... (puede tardar unos segundos)")
    contenido = bytes(await archivo.download_as_bytearray())

    try:
        resultado = await api.procesar_ticket(contenido, nombre, tipo)
    except api.APIError as e:
        await espera.edit_text(f"😕 No he podido leer el ticket:\n{e}")
        return

    pendiente = {"datos": resultado["datos"], "avisos": resultado["avisos"]}
    context.user_data["pendiente"] = pendiente
    context.user_data["mensaje_id"] = espera.message_id
    log.info("Ticket leído: %s", pendiente["datos"])

    await espera.edit_text(
        formatear_ticket(pendiente["datos"], pendiente["avisos"]),
        parse_mode=ParseMode.HTML,
        reply_markup=teclado_ticket(pendiente["datos"]),
    )


# =====================================================================
# Botones
# =====================================================================

@solo_yo
async def boton_guardar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    pendiente = await ticket_activo(update, context)
    if pendiente is None:
        return
    consulta = update.callback_query

    try:
        gasto = await api.crear_gasto({**pendiente["datos"], "origen": "telegram"})
    except api.APIError as e:
        await consulta.message.reply_text(f"😕 No he podido guardarlo: {e}")
        return  # el ticket sigue pendiente: se puede corregir y reintentar

    context.user_data.pop("pendiente", None)
    context.user_data.pop("mensaje_id", None)
    context.user_data.pop("editando", None)
    await consulta.edit_message_text(
        formatear_ticket(pendiente["datos"], []) + f"\n\n✅ <b>Guardado</b> (gasto #{gasto['id']})",
        parse_mode=ParseMode.HTML,
    )


@solo_yo
async def boton_cancelar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    pendiente = await ticket_activo(update, context)
    if pendiente is None:
        return
    context.user_data.pop("pendiente", None)
    context.user_data.pop("mensaje_id", None)
    context.user_data.pop("editando", None)
    await update.callback_query.edit_message_text(
        formatear_ticket(pendiente["datos"], []) + "\n\n❌ <i>Cancelado</i>",
        parse_mode=ParseMode.HTML,
    )


@solo_yo
async def boton_editar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await ticket_activo(update, context) is None:
        return
    consulta = update.callback_query
    campo = consulta.data.split(":", 1)[1]

    if campo == "categoria":
        await consulta.edit_message_reply_markup(reply_markup=teclado_categorias())
        return

    context.user_data["editando"] = campo
    await consulta.message.reply_text(f"{PREGUNTAS[campo]}\n<i>(o escribe «cancelar» para dejarlo como está)</i>",
                                      parse_mode=ParseMode.HTML)


@solo_yo
async def boton_categoria(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    pendiente = await ticket_activo(update, context)
    if pendiente is None:
        return
    categoria = update.callback_query.data.split(":", 1)[1]
    if categoria not in ICONOS:
        return
    pendiente["datos"]["categoria"] = categoria
    quitar_avisos(pendiente, "categoria")
    await update.callback_query.edit_message_text(
        formatear_ticket(pendiente["datos"], pendiente["avisos"]),
        parse_mode=ParseMode.HTML,
        reply_markup=teclado_ticket(pendiente["datos"]),
    )


@solo_yo
async def boton_volver(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    pendiente = await ticket_activo(update, context)
    if pendiente is None:
        return
    await update.callback_query.edit_message_reply_markup(reply_markup=teclado_ticket(pendiente["datos"]))


# =====================================================================
# Texto libre
# =====================================================================

async def texto(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Todo el texto que no es un comando: respuesta a una corrección, resumen o ayuda."""
    escrito = update.message.text.strip()
    chat_id = update.effective_chat.id
    campo = context.user_data.get("editando")

    # 1. Estamos esperando que el usuario escriba un campo
    if campo:
        pendiente = context.user_data.get("pendiente")
        if pendiente is None:
            context.user_data.pop("editando", None)
            await update.message.reply_text("Ese ticket ya no está pendiente. Mándame la foto otra vez.")
            return
        if escrito.lower() in ("cancelar", "nada", "no"):
            context.user_data.pop("editando", None)
            await update.message.reply_text("👌 Lo dejo como estaba.")
            await mostrar_ticket(context, chat_id)
            return
        try:
            valor = LECTORES[campo](escrito)
        except ValueError as e:
            await update.message.reply_text(f"🤔 {e}\n{PREGUNTAS[campo]}")
            return  # seguimos esperando ese campo

        pendiente["datos"][campo] = valor
        quitar_avisos(pendiente, campo)
        context.user_data.pop("editando", None)
        await mostrar_ticket(context, chat_id)
        return

    # 2. Quiere un resumen
    if re.search(r"\bresumen\b", escrito, re.IGNORECASE):
        await resumen(update, context)
        return

    # 3. No sabemos qué quiere
    await update.message.reply_text(
        "No te he entendido 🤔\n📸 Mándame la foto de un ticket o escribe «resumen»."
    )


# =====================================================================
# Otros
# =====================================================================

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

        # Comandos
        app.add_handler(CommandHandler("start", start, filters=yo))
        app.add_handler(CommandHandler("estado", estado, filters=yo))
        app.add_handler(CommandHandler("resumen", resumen, filters=yo))
        # Fotos y texto
        app.add_handler(MessageHandler(imagen & yo, recibir_ticket))
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & yo, texto))
        # Botones
        app.add_handler(CallbackQueryHandler(boton_guardar, pattern="^guardar$"))
        app.add_handler(CallbackQueryHandler(boton_cancelar, pattern="^cancelar$"))
        app.add_handler(CallbackQueryHandler(boton_editar, pattern="^editar:"))
        app.add_handler(CallbackQueryHandler(boton_categoria, pattern="^cat:"))
        app.add_handler(CallbackQueryHandler(boton_volver, pattern="^volver$"))
        # Todo lo que NO venga de ti
        app.add_handler(MessageHandler(~yo, intruso))
        app.add_error_handler(error)
        log.info("Bot arrancado. Solo respondo al chat %s", CHAT_ID)

    # Polling: es el bot el que pregunta a Telegram si hay mensajes nuevos.
    # Por eso no hace falta abrir ningún puerto en tu router.
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
