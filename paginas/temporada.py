"""Temporada: temporadas, macro, meso y microciclos (ordenados por fechas) y competiciones de una categoría."""
from __future__ import annotations

from datetime import date
from html import escape

import pandas as pd
import streamlit as st

from barbell import auth, servicios
from paginas import ui


def temporada():
    u = auth.usuario_actual()
    st.title("Temporada")
    if u.rol == "entrenador":
        cats = ui.ejecutar(servicios.categorias) or []
        if not cats:
            st.info("Crea primero una categoría en Planificación.")
            return
        cat = st.selectbox("Categoría", cats, format_func=lambda c: c["nombre"], key="temp_cat")
        id_cat, nombre_cat = cat["id_categoria"], cat["nombre"]
    else:
        id_cat, nombre_cat = u.deportista["id_categoria"], u.deportista["categoria"]
        st.caption(f"Categoría {nombre_cat}")

    t = ui.ejecutar(servicios.temporada, u, id_cat)
    if t is None:
        return
    hoy = date.today()
    if not t["temporadas"]:
        st.info("Esta categoría aún no tiene ninguna temporada asignada.")
    for temp in t["temporadas"]:
        st.markdown(f"**{temp['nombre']}** · {ui.fecha_txt(temp['fecha_inicio'])} – {ui.fecha_txt(temp['fecha_fin'])}")
        total = (temp["fecha_fin"] - temp["fecha_inicio"]).days or 1
        avance = min(max((hoy - temp["fecha_inicio"]).days / total, 0.0), 1.0)
        st.progress(avance, text=f"{round(avance * 100)} % de la temporada")

    # Agrupar las filas macro → meso → micro
    macros: dict = {}
    for f in t["ciclos"]:
        m = macros.setdefault(f["id_macrociclo"], {**{k: f[k] for k in ("macro", "macro_objetivo", "macro_inicio", "macro_fin")}, "mesos": {}})
        if f["id_mesociclo"]:
            me = m["mesos"].setdefault(f["id_mesociclo"], {**{k: f[k] for k in ("meso", "meso_objetivo", "meso_inicio", "meso_fin")}, "micros": []})
            if f["id_microciclo"]:
                me["micros"].append(f)

    st.subheader("Ciclos")
    if not macros:
        st.caption("Aún no hay macrociclos para esta categoría.")
    for m in macros.values():
        actual = m["macro_inicio"] <= hoy <= m["macro_fin"]
        with st.expander(f"{'▶ ' if actual else ''}{m['macro']} · {ui.fecha_txt(m['macro_inicio'])} – {ui.fecha_txt(m['macro_fin'])}", expanded=actual):
            if m["macro_objetivo"]:
                st.caption(f"Objetivo: {m['macro_objetivo']}")
            for me in m["mesos"].values():
                ahora = me["meso_inicio"] <= hoy <= me["meso_fin"]
                estado = "en curso" if ahora else ("hecho" if me["meso_fin"] < hoy else "próximo")
                st.markdown(f"**{me['meso']}** ({estado}) · {ui.fecha_txt(me['meso_inicio'])} – {ui.fecha_txt(me['meso_fin'])}"
                            + (f"  \n<span class='pequeno'>{escape(me['meso_objetivo'])}</span>" if me["meso_objetivo"] else ""), unsafe_allow_html=True)
                if me["micros"]:
                    semanas = " · ".join(
                        f"**S{mi['num_semana']}**" if mi["micro_inicio"] <= hoy <= mi["micro_fin"] else f"S{mi['num_semana']}"
                        for mi in me["micros"])
                    st.markdown(semanas)

    st.subheader("Competiciones")
    if not t["competiciones"]:
        st.caption("Sin competiciones registradas.")
    else:
        st.dataframe(pd.DataFrame([{
            "Fecha": c["fecha"], "Competición": c["nombre"], "Lugar": c["lugar"] or "Desconocido",
            "Distancia": c["distancia"] or "—", "Datos": "Confirmados" if c["estado"] == "confirmada" else "Provisionales",
        } for c in t["competiciones"]]), hide_index=True, use_container_width=True,
            column_config={"Fecha": st.column_config.DateColumn(format="DD/MM/YYYY")})
