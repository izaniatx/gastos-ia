"""Punto de entrada del frontend (Streamlit).

Arrancar:  streamlit run app.py
"""
import streamlit as st

import api

st.set_page_config(page_title="Gastos IA", page_icon="💸", layout="wide")

# Navegación entre páginas. En los próximos pasos añadiremos más.
paginas = [
    st.Page("paginas/resumen.py", title="Resumen", icon="📊", default=True),
    st.Page("paginas/gastos.py", title="Mis gastos", icon="📋"),
]
navegacion = st.navigation(paginas)

with st.sidebar:
    if api.salud():
        st.success("API conectada", icon="✅")
    else:
        st.error(f"API no disponible en {api.API_URL}", icon="🚫")

navegacion.run()
