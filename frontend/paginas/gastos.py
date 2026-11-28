"""Página: listado de gastos con filtros."""
from datetime import date

import pandas as pd
import streamlit as st

import api

CATEGORIAS = ["alimentacion", "restauracion", "transporte", "hogar",
              "suministros", "salud", "ropa", "ocio", "otros"]

st.title("📋 Mis gastos")

# ---------- Filtros ----------
hoy = date.today()
col1, col2, col3 = st.columns(3)
desde = col1.date_input("Desde", value=hoy.replace(day=1), format="DD/MM/YYYY")
hasta = col2.date_input("Hasta", value=hoy, format="DD/MM/YYYY")
categoria = col3.selectbox("Categoría", ["Todas"] + CATEGORIAS)

# ---------- Datos ----------
try:
    gastos = api.listar_gastos(
        desde=desde.isoformat(),
        hasta=hasta.isoformat(),
        categoria=None if categoria == "Todas" else categoria,
    )
except api.APIError as e:
    st.error(str(e))
    st.stop()

if not gastos:
    st.info("No hay gastos en este periodo. ¡Sube tu primer ticket!")
    st.stop()

df = pd.DataFrame(gastos)
df["fecha"] = pd.to_datetime(df["fecha"])
df["importe"] = df["importe"].astype(float)  # la API lo envía como texto ("25.00")
df["notas"] = df["notas"].fillna("")

# ---------- Resumen rápido ----------
m1, m2, m3 = st.columns(3)
m1.metric("Total gastado", f"{df['importe'].sum():,.2f} €")
m2.metric("Nº de gastos", len(df))
m3.metric("Gasto medio", f"{df['importe'].mean():,.2f} €")

# ---------- Tabla ----------
st.dataframe(
    df[["fecha", "comercio", "categoria", "importe", "origen", "notas"]],
    hide_index=True,
    width="stretch",
    column_config={
        "fecha": st.column_config.DateColumn("Fecha", format="DD/MM/YYYY"),
        "comercio": "Comercio",
        "categoria": "Categoría",
        "importe": st.column_config.NumberColumn("Importe", format="%.2f €"),
        "origen": "Origen",
        "notas": "Notas",
    },
)
