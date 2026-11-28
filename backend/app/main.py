"""Punto de entrada de la API."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import init_db
from app.routers import gastos, ia


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # crea las tablas al arrancar
    yield


app = FastAPI(
    title="Gastos IA",
    description="Gestor de gastos personal con extracción de tickets mediante LLM.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(gastos.router)
app.include_router(ia.router)


@app.get("/health", tags=["sistema"])
def health():
    return {"estado": "ok"}
