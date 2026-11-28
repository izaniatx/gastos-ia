FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# -u: que los logs salgan al momento en "docker compose logs"
CMD ["python", "-u", "bot.py"]
