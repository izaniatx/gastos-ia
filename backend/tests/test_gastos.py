"""Tests de la API. Ejecutar con:  docker compose run --rm api pytest"""
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from app.database import get_session
from app.main import app


@pytest.fixture
def client():
    # Base de datos en memoria: cada test empieza limpio y no toca tus datos reales
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)

    def session_test():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[get_session] = session_test
    yield TestClient(app)
    app.dependency_overrides.clear()


GASTO = {"fecha": "2026-11-20", "comercio": "Mercadona", "importe": "23.45", "categoria": "alimentacion"}


def test_crear_y_obtener(client):
    r = client.post("/gastos", json=GASTO)
    assert r.status_code == 201
    gasto_id = r.json()["id"]

    r = client.get(f"/gastos/{gasto_id}")
    assert r.status_code == 200
    assert r.json()["comercio"] == "Mercadona"


def test_importe_negativo_falla(client):
    r = client.post("/gastos", json={**GASTO, "importe": "-5"})
    assert r.status_code == 422


def test_editar_y_borrar(client):
    gasto_id = client.post("/gastos", json=GASTO).json()["id"]

    r = client.patch(f"/gastos/{gasto_id}", json={"importe": "30.00"})
    assert r.json()["importe"] == "30.00"

    assert client.delete(f"/gastos/{gasto_id}").status_code == 204
    assert client.get(f"/gastos/{gasto_id}").status_code == 404


def test_filtrar_y_resumen(client):
    client.post("/gastos", json=GASTO)
    client.post("/gastos", json={**GASTO, "comercio": "Renfe", "importe": "10.00", "categoria": "transporte"})
    client.post("/gastos", json={**GASTO, "comercio": "Lidl", "importe": "6.55"})

    r = client.get("/gastos", params={"categoria": "transporte"})
    assert len(r.json()) == 1

    resumen = client.get("/gastos/resumen").json()
    assert resumen["total"] == "40.00"
    assert resumen["categorias"][0]["categoria"] == "alimentacion"


def test_por_mes(client):
    from datetime import date

    hoy = date.today()
    client.post("/gastos", json={**GASTO, "fecha": hoy.isoformat(), "importe": "10.00"})
    client.post("/gastos", json={**GASTO, "fecha": hoy.isoformat(), "importe": "5.50"})

    meses = client.get("/gastos/por-mes", params={"meses": 6}).json()
    assert len(meses) == 6                                    # siempre N meses, aunque estén vacíos
    assert meses[-1]["mes"] == f"{hoy.year}-{hoy.month:02d}"  # el último es el actual
    assert meses[-1]["total"] == "15.50"
    assert meses[0]["total"] == "0.00"
