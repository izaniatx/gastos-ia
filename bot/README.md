# Bot de Telegram (Fase 5)

Aquí irá el bot. Recibirá la foto del ticket, llamará a la API (`http://api:8000`)
y te pedirá confirmación con botones antes de guardar.

Reglas de seguridad desde el día 1:
- El token va en el `.env` (`TELEGRAM_TOKEN`), nunca en el código.
- El bot solo responde a tu `TELEGRAM_CHAT_ID` e ignora al resto.
