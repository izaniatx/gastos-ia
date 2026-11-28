"""Modelos de datos.

Con SQLModel, una misma clase sirve como tabla de la base de datos
y como esquema de validación de la API (Pydantic).
"""
from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum

from sqlmodel import Field, SQLModel


class Categoria(str, Enum):
    alimentacion = "alimentacion"
    restauracion = "restauracion"
    transporte = "transporte"
    hogar = "hogar"
    suministros = "suministros"
    salud = "salud"
    ropa = "ropa"
    ocio = "ocio"
    otros = "otros"


class Origen(str, Enum):
    manual = "manual"
    ticket = "ticket"
    telegram = "telegram"


class GastoBase(SQLModel):
    fecha: date
    comercio: str = Field(min_length=1, max_length=120)
    # Decimal y no float: con dinero los float dan errores de redondeo
    importe: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    categoria: Categoria = Categoria.otros
    notas: str | None = Field(default=None, max_length=500)


class Gasto(GastoBase, table=True):
    """Tabla en la base de datos."""

    id: int | None = Field(default=None, primary_key=True)
    origen: Origen = Origen.manual
    creado_en: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class GastoCreate(GastoBase):
    """Lo que envía el cliente para crear un gasto."""

    origen: Origen = Origen.manual


class GastoUpdate(SQLModel):
    """Para editar: todos los campos son opcionales."""

    fecha: date | None = None
    comercio: str | None = Field(default=None, min_length=1, max_length=120)
    importe: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    categoria: Categoria | None = None
    notas: str | None = Field(default=None, max_length=500)


class GastoRead(GastoBase):
    """Lo que devuelve la API."""

    id: int
    origen: Origen
    creado_en: datetime
