"""Conexión a la base de datos (SQLite por defecto)."""
from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine

from app.config import settings


def _crear_engine(url: str):
    if url.startswith("sqlite"):
        # Crea la carpeta del archivo .db si no existe (p. ej. ./data/)
        ruta = url.replace("sqlite:///", "", 1)
        if ruta and ruta != ":memory:":
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url)


engine = _crear_engine(settings.database_url)


def init_db() -> None:
    """Crea las tablas si no existen."""
    from app import models  # noqa: F401  (registra los modelos)

    SQLModel.metadata.create_all(engine)


def get_session():
    """Dependencia de FastAPI: una sesión por petición."""
    with Session(engine) as session:
        yield session
