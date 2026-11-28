"""Endpoints CRUD de gastos (Fase 1)."""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlmodel import Session, func, select

from app.database import get_session
from app.models import Categoria, Gasto, GastoCreate, GastoRead, GastoUpdate

router = APIRouter(prefix="/gastos", tags=["gastos"])


class ResumenCategoria(BaseModel):
    categoria: Categoria
    total: Decimal
    num_gastos: int


class Resumen(BaseModel):
    total: Decimal
    categorias: list[ResumenCategoria]


@router.post("", response_model=GastoRead, status_code=201)
def crear_gasto(datos: GastoCreate, session: Session = Depends(get_session)):
    gasto = Gasto.model_validate(datos)
    session.add(gasto)
    session.commit()
    session.refresh(gasto)
    return gasto


@router.get("", response_model=list[GastoRead])
def listar_gastos(
    desde: date | None = None,
    hasta: date | None = None,
    categoria: Categoria | None = None,
    limite: int = Query(default=100, le=500),
    session: Session = Depends(get_session),
):
    consulta = select(Gasto)
    if desde:
        consulta = consulta.where(Gasto.fecha >= desde)
    if hasta:
        consulta = consulta.where(Gasto.fecha <= hasta)
    if categoria:
        consulta = consulta.where(Gasto.categoria == categoria)
    consulta = consulta.order_by(Gasto.fecha.desc(), Gasto.id.desc()).limit(limite)
    return session.exec(consulta).all()


@router.get("/resumen", response_model=Resumen)
def resumen_por_categoria(
    desde: date | None = None,
    hasta: date | None = None,
    session: Session = Depends(get_session),
):
    """Total gastado por categoría. Base para el dashboard (Fase 3)."""
    consulta = select(Gasto.categoria, func.sum(Gasto.importe), func.count(Gasto.id))
    if desde:
        consulta = consulta.where(Gasto.fecha >= desde)
    if hasta:
        consulta = consulta.where(Gasto.fecha <= hasta)
    consulta = consulta.group_by(Gasto.categoria)

    filas = session.exec(consulta).all()
    categorias = [
        {"categoria": cat, "total": Decimal(str(total)).quantize(Decimal("0.01")), "num_gastos": n}
        for cat, total, n in filas
    ]
    categorias.sort(key=lambda c: c["total"], reverse=True)
    return {
        "total": sum((c["total"] for c in categorias), Decimal("0")),
        "categorias": categorias,
    }


@router.get("/{gasto_id}", response_model=GastoRead)
def obtener_gasto(gasto_id: int, session: Session = Depends(get_session)):
    gasto = session.get(Gasto, gasto_id)
    if not gasto:
        raise HTTPException(status_code=404, detail="Gasto no encontrado")
    return gasto


@router.patch("/{gasto_id}", response_model=GastoRead)
def editar_gasto(gasto_id: int, datos: GastoUpdate, session: Session = Depends(get_session)):
    gasto = session.get(Gasto, gasto_id)
    if not gasto:
        raise HTTPException(status_code=404, detail="Gasto no encontrado")
    gasto.sqlmodel_update(datos.model_dump(exclude_unset=True))
    session.add(gasto)
    session.commit()
    session.refresh(gasto)
    return gasto


@router.delete("/{gasto_id}", status_code=204)
def borrar_gasto(gasto_id: int, session: Session = Depends(get_session)):
    gasto = session.get(Gasto, gasto_id)
    if not gasto:
        raise HTTPException(status_code=404, detail="Gasto no encontrado")
    session.delete(gasto)
    session.commit()
