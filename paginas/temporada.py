"""Temporada: línea de tiempo con competiciones, macro, meso y microciclos de una categoría.

El entrenador puede añadir ciclos y competiciones desde la propia pantalla.
"""
from __future__ import annotations

from datetime import date
from html import escape

import pandas as pd
import streamlit as st

from barbell import auth, servicios
from barbell.esquema import TABLAS
from paginas import linea_temporada as lt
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
        cats = []
        id_cat, nombre_cat = u.deportista["id_categoria"], u.deportista["categoria"]
        st.caption(f"Categoría {nombre_cat}")

    t = ui.ejecutar(servicios.temporada, u, id_cat)
    if t is None:
        return
    if not t["temporadas"]:
        st.info("Esta categoría aún no tiene ninguna temporada asignada. "
                "Créala en Planificación → Temporadas y asígnala en «Categorías en cada temporada».")
        return

    temps = t["temporadas"]
    hoy = date.today()
    actual = next((x for x in temps if x["fecha_inicio"] <= hoy <= x["fecha_fin"]), temps[0])
    temp = st.selectbox("Temporada", temps, index=temps.index(actual), key=f"temp_sel_{id_cat}",
                        format_func=lambda x: f"{x['nombre']} · {ui.fecha_txt(x['fecha_inicio'])} – {ui.fecha_txt(x['fecha_fin'])}")
    inicio, fin = temp["fecha_inicio"], temp["fecha_fin"]
    total = (fin - inicio).days or 1
    avance = min(max((hoy - inicio).days / total, 0.0), 1.0)
    st.progress(avance, text=f"{round(avance * 100)} % de la temporada")

    # ---------------- Línea de tiempo ----------------
    st.markdown("**Planificación de la temporada** · competiciones ⚑, temporada, macrociclos, mesociclos y microciclos")
    st.altair_chart(lt.cronograma(t["niveles"], t["competiciones"], inicio, fin, temp["nombre"]), use_container_width=True)
    st.markdown("**Actividades planificadas por semana** · el número de arriba es el de sesiones")
    st.altair_chart(lt.semanas(t["sesiones"], inicio, fin), use_container_width=True)
    st.markdown("**RPE de cada sesión**" + (" · planificado y el tuyo real" if u.rol == "deportista" else " · planificado"))
    st.altair_chart(lt.rpe(t["sesiones"], t["feedback"], inicio, fin), use_container_width=True)
    st.caption("Pasa el ratón por cualquier barra, bandera o punto para ver sus datos. La franja gris es la semana actual.")

    # ---------------- Añadir (solo entrenador) ----------------
    if u.rol == "entrenador":
        _anadir(u, id_cat, nombre_cat, temp, cats, t)

    # ---------------- Detalle en lista ----------------
    with st.expander("Ver los ciclos en lista"):
        _lista_ciclos(t, hoy)
    st.subheader("Competiciones")
    comps = [c for c in t["competiciones"] if c["id_temporada"] == temp["id_temporada"]]
    if not comps:
        st.caption("Sin competiciones registradas en esta temporada.")
    else:
        st.dataframe(pd.DataFrame([{
            "Fecha": c["fecha"], "Competición": c["nombre"], "Lugar": c["lugar"] or "Desconocido",
            "Distancia": c["distancia"] or "—", "Datos": "Confirmados" if c["estado"] == "confirmada" else "Provisionales",
        } for c in comps]), hide_index=True, use_container_width=True,
            column_config={"Fecha": st.column_config.DateColumn(format="DD/MM/YYYY")})


def _anadir(u, id_cat: int, nombre_cat: str, temp: dict, cats: list[dict], t: dict):
    """Formularios rápidos para añadir ciclos y competiciones a la temporada que se está viendo."""
    with st.expander("➕ Añadir a la temporada", expanded=False):
        st.caption(f"Se añaden a **{nombre_cat}** · {temp['nombre']}. Para editar o borrar, usa Planificación.")
        pest = st.tabs(["Macrociclo", "Mesociclo", "Microciclo", "Competición ⚑"])
        ref_cat = [(c["id_categoria"], c["nombre"]) for c in cats]
        ref_temp = [(x["id_temporada"], x["nombre"]) for x in t["temporadas"]]
        defecto = {"id_categoria": id_cat, "id_temporada": temp["id_temporada"],
                   "fecha_inicio": max(temp["fecha_inicio"], date.today()) if temp["fecha_inicio"] <= date.today() <= temp["fecha_fin"]
                   else temp["fecha_inicio"], "fecha_fin": None, "estado": "provisional"}
        for pestana, tabla in zip(pest, ["macrociclo", "mesociclo", "microciclo", "competicion"]):
            with pestana:
                _formulario(u, tabla, defecto, {"categoria": ref_cat, "temporada": ref_temp})
                if tabla == "mesociclo" and t["niveles"]["meso"]:
                    st.divider()
                    st.markdown("**Generar semanas (microciclos)** de un mesociclo, de lunes a domingo")
                    mesos = t["niveles"]["meso"]
                    mid = st.selectbox("Mesociclo", [m["id_mesociclo"] for m in mesos], key=f"gen_{id_cat}",
                                       format_func=lambda i: next(f"{m['nombre']} ({ui.fecha_txt(m['fecha_inicio'])} – "
                                                                  f"{ui.fecha_txt(m['fecha_fin'])})" for m in mesos if m["id_mesociclo"] == i))
                    if st.button("Generar semanas", key=f"gen_btn_{id_cat}"):
                        n = ui.ejecutar(servicios.generar_microciclos, u, mid)
                        if n is not None:
                            st.success(f"Se han creado {n} microciclo(s)." if n else "Ya estaban todas las semanas creadas.")
                            st.rerun()


def _formulario(u, tabla: str, defecto: dict, refs: dict):
    tab = TABLAS[tabla]
    clave = f"temp_nuevo_{tabla}"
    with st.form(clave, clear_on_submit=True):
        datos = {c.nombre: ui.campo(c, defecto.get(c.nombre), clave, refs.get(c.ref)) for c in tab.campos}
        if st.form_submit_button(f"Añadir {tab.titulo.lower()[:-1] if tabla != 'competicion' else 'competición'}", type="primary"):
            if ui.ejecutar(servicios.guardar, u, tabla, datos, exito="Añadido"):
                st.rerun()


def _lista_ciclos(t: dict, hoy: date):
    """Vista en lista (la de antes): macro → meso → micro por fechas."""
    macros: dict = {}
    for f in t["ciclos"]:
        m = macros.setdefault(f["id_macrociclo"], {**{k: f[k] for k in ("macro", "macro_objetivo", "macro_inicio", "macro_fin")}, "mesos": {}})
        if f["id_mesociclo"]:
            me = m["mesos"].setdefault(f["id_mesociclo"], {**{k: f[k] for k in ("meso", "meso_objetivo", "meso_inicio", "meso_fin")}, "micros": []})
            if f["id_microciclo"]:
                me["micros"].append(f)
    if not macros:
        st.caption("Aún no hay macrociclos para esta categoría.")
    for m in macros.values():
        actual = m["macro_inicio"] <= hoy <= m["macro_fin"]
        st.markdown(f"**{'▶ ' if actual else ''}{m['macro']}** · {ui.fecha_txt(m['macro_inicio'])} – {ui.fecha_txt(m['macro_fin'])}"
                    + (f"  \n<span class='pequeno'>Objetivo: {escape(m['macro_objetivo'])}</span>" if m["macro_objetivo"] else ""),
                    unsafe_allow_html=True)
        for me in m["mesos"].values():
            ahora = me["meso_inicio"] <= hoy <= me["meso_fin"]
            estado = "en curso" if ahora else ("hecho" if me["meso_fin"] < hoy else "próximo")
            semanas = " · ".join(f"**S{mi['num_semana']}**" if mi["micro_inicio"] <= hoy <= mi["micro_fin"] else f"S{mi['num_semana']}"
                                 for mi in me["micros"])
            st.markdown(f"&nbsp;&nbsp;&nbsp;{me['meso']} ({estado}) · {ui.fecha_txt(me['meso_inicio'])} – {ui.fecha_txt(me['meso_fin'])}"
                        + (f"  \n&nbsp;&nbsp;&nbsp;<span class='pequeno'>{semanas}</span>" if semanas else ""), unsafe_allow_html=True)
