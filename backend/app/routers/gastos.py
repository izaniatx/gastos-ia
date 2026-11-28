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


class TotalMes(BaseModel):
    mes: str  # "2026-11"
    total: Decimal
    num_gastos: int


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


@router.get("/por-mes", response_model=list[TotalMes])
def totales_por_mes(
    meses: int = Query(default=12, ge=1, le=60),
    session: Session = Depends(get_session),
):
    """Total gastado en cada uno de los últimos N meses (incluido el actual).

    Los meses sin gastos aparecen con total 0, para que la gráfica no tenga huecos.
    """
    hoy = date.today()
    anio, mes = hoy.year, hoy.month - (meses - 1)
    while mes <= 0:
        mes += 12
        anio -= 1

    # Preparamos todos los meses a 0
    totales: dict[str, list] = {}
    a, m = anio, mes
    for _ in range(meses):
        totales[f"{a}-{m:02d}"] = [Decimal("0"), 0]
        m += 1
        if m == 13:
            m, a = 1, a + 1

    # Sumamos en Python para que funcione igual en SQLite y en PostgreSQL
    filas = session.exec(
        select(Gasto.fecha, Gasto.importe).where(Gasto.fecha >= date(anio, mes, 1))
    ).all()
    for fecha, importe in filas:
        clave = f"{fecha.year}-{fecha.month:02d}"
        if clave in totales:
            totales[clave][0] += Decimal(str(importe))
            totales[clave][1] += 1

    return [
        TotalMes(mes=k, total=v[0].quantize(Decimal("0.01")), num_gastos=v[1])
        for k, v in totales.items()
    ]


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
