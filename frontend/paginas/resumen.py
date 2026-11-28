"""Página: resumen visual de los gastos."""
from datetime import date, timedelta

import altair as alt
import pandas as pd
import streamlit as st

import api

AZUL = "#2370cd"  # un solo color: cada gráfica tiene una sola serie
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

st.title("📊 Resumen")


# ---------- Periodo ----------
def calcular_periodo(opcion: str) -> tuple[date, date]:
    hoy = date.today()
    if opcion == "Este mes":
        return hoy.replace(day=1), hoy
    if opcion == "Mes pasado":
        fin = hoy.replace(day=1) - timedelta(days=1)
        return fin.replace(day=1), fin
    if opcion == "Últimos 3 meses":
        return hoy - timedelta(days=90), hoy
    return hoy.replace(month=1, day=1), hoy  # Este año


opcion = st.segmented_control(
    "Periodo", ["Este mes", "Mes pasado", "Últimos 3 meses", "Este año"], default="Este mes"
) or "Este mes"
desde, hasta = calcular_periodo(opcion)

# Periodo anterior de la misma duración, para comparar
duracion = hasta - desde
ant_hasta = desde - timedelta(days=1)
ant_desde = ant_hasta - duracion

try:
    actual = api.resumen(desde.isoformat(), hasta.isoformat())
    anterior = api.resumen(ant_desde.isoformat(), ant_hasta.isoformat())
    meses = api.por_mes(12)
except api.APIError as e:
    st.error(str(e))
    st.stop()

# ---------- Métricas ----------
total = float(actual["total"])
total_ant = float(anterior["total"])
num = sum(c["num_gastos"] for c in actual["categorias"])

m1, m2, m3 = st.columns(3)
m1.metric(
    "Total gastado",
    f"{total:,.2f} €",
    delta=f"{total - total_ant:+,.2f} € vs periodo anterior" if total_ant else None,
    delta_color="inverse",  # gastar MÁS es malo -> rojo
)
m2.metric("Nº de gastos", num)
m3.metric("Gasto medio", f"{total / num:,.2f} €" if num else "—")

st.caption(f"Del {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}")

if not actual["categorias"]:
    st.info("No hay gastos en este periodo.")
else:
    # ---------- Por categoría ----------
    st.subheader("Por categoría")
    df_cat = pd.DataFrame(actual["categorias"])
    df_cat["total"] = df_cat["total"].astype(float)
    df_cat["porcentaje"] = df_cat["total"] / total

    grafica_cat = (
        alt.Chart(df_cat)
        .mark_bar(color=AZUL, cornerRadiusEnd=4, size=22)
        .encode(
            x=alt.X("total:Q", title="€", axis=alt.Axis(grid=True, gridOpacity=0.3)),
            y=alt.Y("categoria:N", title=None, sort="-x"),
            tooltip=[
                alt.Tooltip("categoria:N", title="Categoría"),
                alt.Tooltip("total:Q", title="Total (€)", format=",.2f"),
                alt.Tooltip("porcentaje:Q", title="% del total", format=".0%"),
                alt.Tooltip("num_gastos:Q", title="Nº gastos"),
            ],
        )
        .properties(height=max(120, 40 * len(df_cat)))
    )
    st.altair_chart(grafica_cat, width="stretch")

# ---------- Evolución mensual ----------
st.subheader("Últimos 12 meses")
df_mes = pd.DataFrame(meses)
df_mes["total"] = df_mes["total"].astype(float)
# Etiquetas en español ("nov 26"): el formato de fechas de Altair saldría en inglés
anio_mes = df_mes["mes"].str.split("-", expand=True).astype(int)
df_mes["etiqueta"] = [f"{MESES[m - 1]} {a % 100:02d}" for a, m in zip(anio_mes[0], anio_mes[1])]

grafica_mes = (
    alt.Chart(df_mes)
    .mark_bar(color=AZUL, cornerRadiusEnd=4, size=28)
    .encode(
        x=alt.X("etiqueta:O", title=None, sort=list(df_mes["etiqueta"]), axis=alt.Axis(labelAngle=0)),
        y=alt.Y("total:Q", title="€", axis=alt.Axis(grid=True, gridOpacity=0.3)),
        tooltip=[
            alt.Tooltip("etiqueta:O", title="Mes"),
            alt.Tooltip("total:Q", title="Total (€)", format=",.2f"),
            alt.Tooltip("num_gastos:Q", title="Nº gastos"),
        ],
    )
    .properties(height=280)
)
st.altair_chart(grafica_mes, width="stretch")

with st.expander("Ver datos en tabla"):
    st.dataframe(
        df_mes[["mes", "total", "num_gastos"]],
        hide_index=True,
        column_config={
            "mes": "Mes",
            "total": st.column_config.NumberColumn("Total", format="%.2f €"),
            "num_gastos": "Nº gastos",
        },
    )
