"""Pantallas del deportista."""
from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from barbell import auth, reglas, servicios
from barbell.esquema import CAMPOS_REALIZADA, NOMBRE_TIPO
from paginas import ui

TEXTOS_RPE = ["Reposo", "Muy, muy suave", "Suave", "Moderado", "Algo duro", "Duro", "Duro +",
              "Muy duro", "Muy duro +", "Casi máximo", "Máximo"]
ESCALAS = [
    ("valoracion_fatiga", "Valoración de la fatiga", ["Nada", "Poca", "Normal", "Alta", "Muy alta"]),
    ("calidad_sueno", "Calidad del sueño", ["Muy mala", "Mala", "Normal", "Buena", "Muy buena"]),
    ("estres", "Estrés", ["Nada", "Poco", "Normal", "Alto", "Muy alto"]),
    ("estado", "Estado general", ["Muy malo", "Malo", "Normal", "Bueno", "Muy bueno"]),
]


def _ir_a_sesion(id_sesion: int) -> None:
    st.session_state["sesion_elegida"] = id_sesion
    st.switch_page(ui.PAGINAS["sesiones"])


# ---------------------------------------------------------------------
def inicio():
    u = auth.usuario_actual()
    st.title(f"Hola, {u.deportista['nombre']}")
    st.caption(f"{ui.fecha_txt(date.today(), True)} · Categoría {u.deportista['categoria']}")
    datos = ui.ejecutar(servicios.inicio_deportista, u)
    if not datos:
        return

    ult = datos["ultimo"]
    if ult and ult["fecha"] >= date.today() - timedelta(days=7):
        ui.tarjeta_semaforo(ult["color_estado"], f"Según tu feedback del {ui.fecha_txt(ult['fecha'])}.", ult["indicadores_sobrecarga"])
    else:
        ui.tarjeta_semaforo(None, "Envía el feedback de tu próxima sesión para ver tu semáforo.")

    pend = datos["pendientes"]
    if pend:
        st.warning(f"Tienes {len(pend)} sesión(es) de los últimos 7 días sin feedback.")
        if st.button("Enviar el feedback pendiente", type="primary", use_container_width=True):
            _ir_a_sesion(pend[0]["id_sesion"])

    p = datos["proxima"]
    with st.container(border=True):
        if not p:
            st.info("Tu entrenador aún no ha planificado más sesiones para tu categoría.")
        else:
            es_hoy = p["fecha"] == date.today()
            st.subheader("Sesión de hoy" if es_hoy else f"Próxima sesión · {ui.fecha_txt(p['fecha'], True)}")
            st.markdown(f"**{p['foco_objetivo']}**")
            if p["comentarios"]:
                st.caption(p["comentarios"])
            c1, c2, c3 = st.columns(3)
            c1.metric("RPE planificado", p["rpe_planificado"] if p["rpe_planificado"] is not None else "—")
            c2.metric("Duración", f"{p['duracion']} min" if p["duracion"] else "—")
            c3.metric("Actividades", len(datos["actividades"]))
            if datos["actividades"]:
                st.caption(" · ".join(_resumen_actividad(a) for a in datos["actividades"]))
            if es_hoy:
                etiqueta = "Ver o cambiar mi feedback" if datos["feedback_proxima"] else "Registrar la sesión y el feedback"
                if st.button(etiqueta, use_container_width=True, type="secondary" if datos["feedback_proxima"] else "primary"):
                    _ir_a_sesion(p["id_sesion"])
            st.caption(f"{p['macrociclo']} · {p['mesociclo']} · Semana {p['num_semana']}")
    st.metric("Tu carga de los últimos 7 días (RPE × min)", f"{datos['carga_7d']:,} UA".replace(",", "."))


def _resumen_actividad(a: dict) -> str:
    if a["tipo"] == "agua":
        return f"Agua {ui.num(a['agua_distancia_km'], ' km')}"
    if a["tipo"] == "carrera":
        return f"Carrera {ui.num(a['carrera_distancia_km'], ' km')}"
    return f"{a['ejercicio']} {a['series'] or '?'}×{a['repeticiones'] or '?'}"


# ---------------------------------------------------------------------
def sesiones():
    u = auth.usuario_actual()
    st.title("Mis sesiones")
    hoy = date.today()
    res = ui.ejecutar(servicios.mis_sesiones, u, hoy - timedelta(days=28), hoy + timedelta(days=7))
    if not res:
        return
    lista, fb = res
    if not lista:
        st.info("No hay sesiones planificadas en las últimas 4 semanas ni en los próximos 7 días.")
        return

    def etiqueta(s):
        f = fb.get(s["id_sesion"])
        estado = ui.NOMBRE_COLOR[f["color_estado"]] if f else ("próxima" if s["fecha"] > hoy else "PENDIENTE")
        return f"{ui.fecha_txt(s['fecha'], True)} · {s['foco_objetivo']} · {estado}"

    ids = [s["id_sesion"] for s in lista]
    elegida = st.session_state.get("sesion_elegida")
    if elegida not in ids:
        pasadas = [s for s in lista if s["fecha"] <= hoy]
        elegida = pasadas[0]["id_sesion"] if pasadas else lista[-1]["id_sesion"]
    s_id = st.selectbox("Sesión", ids, index=ids.index(elegida), format_func=lambda i: etiqueta(next(s for s in lista if s["id_sesion"] == i)))
    st.session_state["sesion_elegida"] = s_id
    _detalle(u, s_id)


def _detalle(u, id_sesion: int):
    d = ui.ejecutar(servicios.detalle_sesion, u, id_sesion)
    if not d:
        return
    s = d["sesion"]
    with st.container(border=True):
        st.markdown(f"### {s['foco_objetivo']}")
        st.caption(f"{ui.fecha_txt(s['fecha'], True)} · {s['macrociclo']} · {s['mesociclo']} · Semana {s['num_semana']}")
        c1, c2 = st.columns(2)
        c1.metric("RPE planificado", s["rpe_planificado"] if s["rpe_planificado"] is not None else "—")
        c2.metric("Duración", f"{s['duracion']} min" if s["duracion"] else "—")
        if s["comentarios"]:
            st.write(s["comentarios"])

    futura = s["fecha"] > date.today()
    st.subheader("Actividades")
    if not d["actividades"]:
        st.caption("Esta sesión no tiene actividades planificadas.")
    for a in d["actividades"]:
        _actividad(u, a, d["realizadas"].get(a["id_actividad"]), futura)

    st.subheader("¿Cómo te has sentido?")
    if futura:
        st.info("Podrás enviar el feedback el día de la sesión.")
        return
    _feedback(u, s, d["feedback"])


def _plan_texto(a: dict) -> str:
    if a["tipo"] == "agua":
        return (f"Plan: {ui.num(a['agua_distancia_km'], ' km')} · {reglas.intervalo_a_texto(a['tiempo'])} · "
                f"vel. media {ui.num(a['velocidad_media'])} km/h · cadencia {ui.num(a['cadencia_palada_media'])}")
    if a["tipo"] == "gimnasio":
        return f"Plan: {a['ejercicio']} · {a['series'] or '?'}×{a['repeticiones'] or '?'} · {ui.num(a['peso_kg'], ' kg')} · desc. {a['descanso'] or '—'}"
    return f"Plan: {ui.num(a['carrera_distancia_km'], ' km')} · {ui.num(a['tiempo_min'], ' min')} · ritmo {a['ritmo'] or '—'}"


def _valores_plan(a: dict) -> dict:
    """Valores planificados con los nombres de la actividad realizada (para «Hecho tal cual»)."""
    if a["tipo"] == "agua":
        return {"distancia_km": a["agua_distancia_km"], "tiempo": reglas.intervalo_a_texto(a["tiempo"]) if a["tiempo"] else None,
                "velocidad_media": a["velocidad_media"], "velocidad_punta": a["velocidad_punta"],
                "cadencia_palada_media": a["cadencia_palada_media"], "cadencia_palada_punta": a["cadencia_palada_punta"]}
    if a["tipo"] == "gimnasio":
        return {"series": a["series"], "repeticiones": a["repeticiones"], "descanso": a["descanso"], "peso_kg": a["peso_kg"]}
    return {"tiempo_min": a["tiempo_min"], "distancia_km": a["carrera_distancia_km"], "ritmo": a["ritmo"]}


def _actividad(u, a: dict, real: dict | None, futura: bool):
    titulo = f"{NOMBRE_TIPO[a['tipo']]}" + (f" · {a['ejercicio']}" if a["tipo"] == "gimnasio" else "")
    titulo += " ✓ registrada" if real else ""
    with st.expander(titulo, expanded=False):
        st.caption(_plan_texto(a))
        if futura:
            return
        clave = f"real_{a['id_actividad']}"
        if not real and st.button("Hecho tal cual lo planificado", key=f"{clave}_igual"):
            if ui.ejecutar(servicios.guardar_actividad_realizada, u, a["id_actividad"], _valores_plan(a), exito="Datos guardados"):
                st.rerun()
        with st.form(clave):
            st.caption("Datos reales (deja vacío lo que no sepas):")
            valores = {c.nombre: ui.campo(c, (real or {}).get(c.nombre), clave) for c in CAMPOS_REALIZADA[a["tipo"]]}
            origen = st.radio("Origen de los datos", ["manual", "garmin"], horizontal=True,
                              index=1 if real and real["origen"] == "garmin" else 0,
                              format_func=lambda o: "Introducidos a mano" if o == "manual" else "Garmin", key=f"{clave}_origen")
            archivo = None
            if a["tipo"] == "agua":
                if real and real.get("archivo_gps"):
                    st.caption("Ya hay un archivo GPS guardado (si subes otro, lo sustituye).")
                archivo = st.file_uploader("Archivo GPS (.gpx, .fit, .tcx o .csv, máx. 10 MB)", type=["gpx", "fit", "tcx", "csv"], key=f"{clave}_gps")
            if st.form_submit_button("Guardar datos reales", use_container_width=True):
                arch = (archivo.name, archivo.getvalue()) if archivo else None
                if ui.ejecutar(servicios.guardar_actividad_realizada, u, a["id_actividad"], valores, origen, arch, exito="Datos guardados"):
                    st.rerun()
        if real and real.get("archivo_gps"):
            if st.button("Preparar descarga del GPS", key=f"{clave}_prep"):
                r = ui.ejecutar(servicios.descargar_gps, u, u.dni, a["id_actividad"])
                if r:
                    st.download_button("Descargar archivo GPS", r[1], file_name=r[0], key=f"{clave}_desc")


def _feedback(u, s: dict, previo: dict | None):
    k = f"fb_{s['id_sesion']}"
    rpe_ini = previo["rpe_real"] if previo else (s["rpe_planificado"] if s["rpe_planificado"] is not None else 5)
    rpe = st.slider(f"RPE real (planificado: {s['rpe_planificado'] if s['rpe_planificado'] is not None else '—'})",
                    0, 10, rpe_ini, key=f"{k}_rpe")
    st.caption(f"{rpe} · {TEXTOS_RPE[rpe]}")
    valores = {"rpe_real": rpe}
    for nombre, titulo, textos in ESCALAS:
        ini = previo[nombre] if previo else 3
        valores[nombre] = st.radio(titulo, [1, 2, 3, 4, 5], index=ini - 1, horizontal=True, key=f"{k}_{nombre}",
                                   format_func=lambda n, t=textos: f"{n} · {t[n - 1]}")
    valores["notas_recuperacion"] = st.text_area("Notas de recuperación", value=(previo or {}).get("notas_recuperacion") or "",
                                                 placeholder="Estiramientos, siesta, molestias, sensaciones con la pala…", key=f"{k}_notas")
    sem = reglas.calcular_semaforo(rpe, s["rpe_planificado"], valores["valoracion_fatiga"], valores["calidad_sueno"],
                                   valores["estres"], valores["estado"])
    carga = reglas.carga_sesion(rpe, s["duracion"])
    ui.tarjeta_semaforo(sem.color, f"Así quedará tu semáforo. Carga de la sesión: {carga if carga is not None else '—'} UA.",
                        sem.indicadores or ["Sin indicadores de sobrecarga"])
    if st.button("Actualizar feedback" if previo else "Guardar feedback", type="primary", use_container_width=True, key=f"{k}_ok"):
        if ui.ejecutar(servicios.guardar_feedback, u, s["id_sesion"], valores, exito="Feedback guardado. Tu entrenador ya lo ve."):
            st.rerun()


# ---------------------------------------------------------------------
def periodo():
    u = auth.usuario_actual()
    st.title("Periodo menstrual")
    st.caption("Opcional. Solo lo veis tú y tu entrenador.")
    lista = ui.ejecutar(servicios.mis_periodos, u)
    if lista is None:
        return
    abierto = next((p for p in lista if p["fecha_fin"] is None), None)
    if abierto:
        with st.container(border=True):
            st.markdown(f"**Periodo en curso** desde el {ui.fecha_txt(abierto['fecha_inicio'])}")
            fin = st.date_input("Fecha de fin", value=date.today(), format="DD/MM/YYYY", key="fin_abierto")
            if st.button("Marcar como terminado", type="primary"):
                if ui.ejecutar(servicios.cerrar_periodo, u, abierto["id_periodo"], fin, exito="Guardado"):
                    st.rerun()
    with st.form("nuevo_periodo", clear_on_submit=True):
        st.markdown("**Registrar un periodo**")
        c1, c2 = st.columns(2)
        ini = c1.date_input("Fecha de inicio *", value=date.today(), format="DD/MM/YYYY", max_value=date.today())
        fin = c2.date_input("Fecha de fin", value=None, format="DD/MM/YYYY", help="Déjala vacía si aún no ha terminado.")
        if st.form_submit_button("Guardar"):
            if ui.ejecutar(servicios.registrar_periodo, u, ini, fin, exito="Guardado"):
                st.rerun()
    st.markdown("**Historial**")
    if not lista:
        st.caption("Aún no hay registros.")
    for p in lista:
        c1, c2 = st.columns([4, 1])
        c1.write(f"{ui.fecha_txt(p['fecha_inicio'])} → {ui.fecha_txt(p['fecha_fin']) if p['fecha_fin'] else 'en curso'}")
        if c2.button("Borrar", key=f"borrar_p_{p['id_periodo']}"):
            if ui.ejecutar(servicios.borrar_periodo, u, p["id_periodo"], exito="Borrado"):
                st.rerun()


# ---------------------------------------------------------------------
def perfil():
    u = auth.usuario_actual()
    d = u.deportista
    st.title(f"{d['nombre']} {d['apellidos']}")
    st.caption("Mi perfil")
    with st.container(border=True):
        for k, v in [("DNI", d["dni"]), ("Email", d["email"]), ("Sexo", d["sexo"].capitalize()),
                     ("Fecha de nacimiento", f"{ui.fecha_txt(d['fecha_nacimiento'])} ({reglas.edad(d['fecha_nacimiento'])} años)"),
                     ("Categoría", f"{d['categoria']} ({d['edad_minima'] or '?'}–{d['edad_maxima'] or '?'} años)")]:
            st.markdown(f"**{k}:** {v}")
        st.caption("Para cambiar estos datos, habla con tu entrenador.")
    with st.form("perfil_editar"):
        c1, c2 = st.columns(2)
        peso = c1.number_input("Peso (kg)", min_value=20.0, max_value=200.0, value=float(d["peso"]) if d["peso"] else None, step=0.5)
        altura = c2.number_input("Altura (cm)", min_value=100.0, max_value=230.0, value=float(d["altura"]) if d["altura"] else None, step=1.0)
        objetivo = st.text_area("Objetivo", value=d["objetivo"] or "")
        if st.form_submit_button("Guardar cambios", type="primary"):
            if ui.ejecutar(servicios.actualizar_mi_perfil, u, peso, altura, objetivo, exito="Datos actualizados"):
                auth.recargar()
                st.rerun()
