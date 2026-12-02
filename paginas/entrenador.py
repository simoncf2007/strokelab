"""Pantallas del entrenador: su grupo (semáforos) y la ficha de cada deportista."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from barbell import auth, reglas, servicios
from barbell.esquema import NOMBRE_TIPO
from paginas import ui

PRIORIDAD = {"rojo": 0, "ambar": 1, "verde": 2, None: 3}


def grupo():
    u = auth.usuario_actual()
    st.title("Mi grupo")
    c1, c2 = st.columns([3, 1])
    c1.caption(f"{ui.fecha_txt(date.today(), True)} · Semáforo según el último feedback de los últimos 7 días.")
    if c2.button("Actualizar", use_container_width=True):
        st.rerun()
    _panel_grupo(u)


def _panel_grupo(u):
    datos = ui.ejecutar(servicios.grupo, u)
    if not datos:
        return
    deps = datos["deportistas"]
    cats = sorted({d["categoria"] for d in deps})
    filtro = st.radio("Categoría", ["Todas"] + cats, horizontal=True, key="filtro_grupo") if cats else "Todas"
    vis = [d for d in deps if filtro == "Todas" or d["categoria"] == filtro]
    vis.sort(key=lambda d: (PRIORIDAD.get(d["color_estado"], 3), d["apellidos"]))

    c = st.columns(4)
    for col, (color, nombre) in zip(c, [("verde", "Verde"), ("ambar", "Ámbar"), ("rojo", "Rojo"), (None, "Sin datos")]):
        col.metric(nombre, sum(d["color_estado"] == color for d in vis))

    if datos["sesiones_hoy"]:
        with st.expander("Sesiones planificadas hoy", expanded=False):
            for s in datos["sesiones_hoy"]:
                st.write(f"**{s['categoria']}** · {s['foco_objetivo']} · RPE {s['rpe_planificado'] or '—'} · {s['duracion'] or '—'} min")

    st.subheader("Deportistas · por prioridad")
    if not vis:
        st.info("Aún no hay deportistas. Pásales el enlace de la app para que creen su cuenta y completen su perfil.")
    for d in vis:
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"**{d['nombre']} {d['apellidos']}** &nbsp; {ui.chip(d['color_estado'])}", unsafe_allow_html=True)
            if d["fecha"]:
                c1.caption(f"{d['categoria']} · {ui.fecha_txt(d['fecha'])} · {d['foco_objetivo']} · RPE {d['rpe_real']} de {d['rpe_planificado'] if d['rpe_planificado'] is not None else '—'}"
                           + (f" · {', '.join(d['indicadores_sobrecarga'])}" if d["indicadores_sobrecarga"] else ""))
            else:
                c1.caption(f"{d['categoria']} · sin feedback en los últimos 7 días")
            if c2.button("Ficha", key=f"ficha_{d['dni']}", use_container_width=True):
                st.session_state["ficha_dni"] = d["dni"]
                st.switch_page(ui.PAGINAS["ficha"])


def ficha():
    u = auth.usuario_actual()
    st.title("Ficha del deportista")
    g = ui.ejecutar(servicios.grupo, u)
    if not g:
        return
    deps = g["deportistas"]
    if not deps:
        st.info("Aún no hay deportistas registrados.")
        return
    dnis = [d["dni"] for d in deps]
    actual = st.session_state.get("ficha_dni")
    dni = st.selectbox("Deportista", dnis, index=dnis.index(actual) if actual in dnis else 0,
                       format_func=lambda x: next(f"{d['apellidos']}, {d['nombre']} ({d['categoria']})" for d in deps if d["dni"] == x))
    st.session_state["ficha_dni"] = dni
    f = ui.ejecutar(servicios.ficha, u, dni)
    if not f:
        return
    d, hist = f["deportista"], f["historial"]

    st.markdown(f"### {d['nombre']} {d['apellidos']}")
    st.caption(f"{d['categoria']} · {d['sexo'].capitalize()} · {reglas.edad(d['fecha_nacimiento'])} años · "
               f"{ui.num(d['peso'], ' kg')} · {ui.num(d['altura'], ' cm')}")

    if hist:
        h = hist[0]
        ui.tarjeta_semaforo(h["color_estado"], f"Último feedback: {ui.fecha_txt(h['fecha'], True)} · {h['foco_objetivo']}",
                            h["indicadores_sobrecarga"])
        c = st.columns(5)
        c[0].metric("RPE real/plan", f"{h['rpe_real']}/{h['rpe_planificado'] if h['rpe_planificado'] is not None else '—'}")
        c[1].metric("Fatiga", f"{h['valoracion_fatiga']}/5")
        c[2].metric("Sueño", f"{h['calidad_sueno']}/5")
        c[3].metric("Estrés", f"{h['estres']}/5")
        c[4].metric("Estado", f"{h['estado']}/5")
        if h["notas_recuperacion"]:
            st.info(f"Notas de recuperación: «{h['notas_recuperacion']}»")

        st.subheader("RPE planificado vs real")
        df = pd.DataFrame([{"Fecha": x["fecha"].strftime("%d/%m"), "Planificado": x["rpe_planificado"], "Real": x["rpe_real"]}
                           for x in reversed(hist[:12])])
        st.bar_chart(df, x="Fecha", y=["Planificado", "Real"], stack=False, height=240)
        c1, c2 = st.columns(2)
        c1.metric("Carga últimos 7 días", f"{f['carga_7d']} UA")
        c2.metric("Media semanal 4 semanas previas", f"{f['carga_4sem']} UA")

        st.subheader("Historial de feedback")
        st.dataframe(pd.DataFrame([{
            "Fecha": x["fecha"], "Sesión": x["foco_objetivo"], "Semáforo": ui.NOMBRE_COLOR[x["color_estado"]],
            "RPE real": x["rpe_real"], "RPE plan.": x["rpe_planificado"], "Fatiga": x["valoracion_fatiga"],
            "Sueño": x["calidad_sueno"], "Estrés": x["estres"], "Estado": x["estado"], "Notas": x["notas_recuperacion"],
        } for x in hist]), hide_index=True, use_container_width=True,
            column_config={"Fecha": st.column_config.DateColumn(format="DD/MM/YYYY")})

        st.subheader("Datos reales de una sesión")
        sid = st.selectbox("Sesión", [x["id_sesion"] for x in hist],
                           format_func=lambda i: next(f"{ui.fecha_txt(x['fecha'], True)} · {x['foco_objetivo']}" for x in hist if x["id_sesion"] == i))
        _realizadas(u, dni, sid)
    else:
        ui.tarjeta_semaforo(None, "Este deportista todavía no ha enviado feedback.")

    if d["sexo"] == "mujer":
        st.subheader("Periodo menstrual")
        if f["periodos"]:
            for p in f["periodos"]:
                st.write(f"{ui.fecha_txt(p['fecha_inicio'])} → {ui.fecha_txt(p['fecha_fin']) if p['fecha_fin'] else 'en curso'}")
        else:
            st.caption("Sin registros.")

    with st.expander("Datos del deportista"):
        st.write(f"**DNI:** {d['dni']}  \n**Email:** {d['email']}  \n**Fecha de nacimiento:** {ui.fecha_txt(d['fecha_nacimiento'])}  \n"
                 f"**Objetivo:** {d['objetivo'] or '—'}")
        cats = f["categorias"]
        ids = [c["id_categoria"] for c in cats]
        nueva = st.selectbox("Categoría", ids, index=ids.index(d["id_categoria"]),
                             format_func=lambda i: next(c["nombre"] for c in cats if c["id_categoria"] == i))
        if nueva != d["id_categoria"] and st.button("Cambiar de categoría"):
            if ui.ejecutar(servicios.cambiar_categoria, u, dni, nueva, exito="Categoría actualizada"):
                st.rerun()


def _realizadas(u, dni: str, id_sesion: int):
    r = ui.ejecutar(servicios.realizadas_de, u, dni, id_sesion)
    if not r:
        return
    if not r["actividades"]:
        st.caption("La sesión no tiene actividades.")
    for a in r["actividades"]:
        real = r["realizadas"].get(a["id_actividad"])
        nombre = NOMBRE_TIPO[a["tipo"]] + (f" · {a['ejercicio']}" if a["tipo"] == "gimnasio" else "")
        if not real:
            st.write(f"**{nombre}:** sin datos reales")
            continue
        if a["tipo"] == "agua":
            txt = (f"{ui.num(real['distancia_km'], ' km')} · {reglas.intervalo_a_texto(real['tiempo'])} · vel. media "
                   f"{ui.num(real['velocidad_media'])} km/h · punta {ui.num(real['velocidad_punta'])} · cadencia "
                   f"{ui.num(real['cadencia_palada_media'])}/{ui.num(real['cadencia_palada_punta'])}")
        elif a["tipo"] == "gimnasio":
            txt = f"{real['series'] or '?'}×{real['repeticiones'] or '?'} · {ui.num(real['peso_kg'], ' kg')} · desc. {real['descanso'] or '—'}"
        else:
            txt = f"{ui.num(real['distancia_km'], ' km')} · {ui.num(real['tiempo_min'], ' min')} · ritmo {real['ritmo'] or '—'}"
        st.write(f"**{nombre}** ({'Garmin' if real['origen'] == 'garmin' else 'manual'}): {txt}")
        if real.get("archivo_gps") and st.button("Preparar descarga del GPS", key=f"gps_{dni}_{a['id_actividad']}"):
            res = ui.ejecutar(servicios.descargar_gps, u, dni, a["id_actividad"])
            if res:
                st.download_button("Descargar archivo GPS", res[1], file_name=res[0], key=f"dl_{dni}_{a['id_actividad']}")
