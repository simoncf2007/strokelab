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
    """Pantalla «Hoy»: la sesión del día con su feedback rápido, sin tener que buscarla."""
    u = auth.usuario_actual()
    hoy = date.today()
    st.title(f"Hola, {u.deportista['nombre']}")
    st.caption(f"{ui.fecha_txt(hoy, True)} · Categoría {u.deportista['categoria']}")
    datos = ui.ejecutar(servicios.inicio_deportista, u)
    if not datos:
        return

    p = datos["proxima"]
    es_hoy = bool(p) and p["fecha"] == hoy
    fb = datos["feedback_proxima"] if es_hoy else None
    if es_hoy:
        _sesion_de_hoy(u, p, datos["actividades"], datos["realizadas_proxima"], fb)
    else:
        st.info("Hoy no tienes sesión planificada. Día de descanso.")

    # Sesiones de días anteriores sin feedback (la de hoy ya está arriba)
    pend = [x for x in datos["pendientes"] if not (es_hoy and x["id_sesion"] == p["id_sesion"])]
    if pend:
        st.warning(f"Te falta el feedback de {len(pend)} sesión(es) de los últimos 7 días.")
        for x in pend[-3:][::-1]:
            if st.button(f"Rellenar · {ui.fecha_txt(x['fecha'], True)} · {x['objetivo']}", key=f"pend_{x['id_sesion']}",
                         use_container_width=True):
                _ir_a_sesion(x["id_sesion"])

    if p and not es_hoy:
        with st.container(border=True):
            st.markdown(f"**Próxima sesión · {ui.fecha_txt(p['fecha'], True)}**")
            st.markdown(p["objetivo"])
            st.caption(" · ".join(_resumen_actividad(a) for a in datos["actividades"]) or _ciclos_txt(p))

    st.divider()
    c1, c2 = st.columns(2)
    c1.metric("Tu carga de los últimos 7 días", f"{datos['carga_7d']:,} UA".replace(",", "."))
    ult = datos["ultimo"]
    if not fb:   # si ya ha enviado el de hoy, su semáforo está arriba
        with c2:
            if ult and ult["fecha"] >= hoy - timedelta(days=7):
                ui.tarjeta_semaforo(ult["color_estado"], f"Último feedback: {ui.fecha_txt(ult['fecha'])}.")
            else:
                ui.tarjeta_semaforo(None, "Envía tu feedback para ver tu semáforo.")


def _sesion_de_hoy(u, p: dict, actividades: list[dict], realizadas: dict, fb: dict | None):
    with st.container(border=True):
        st.caption("TU SESIÓN DE HOY")
        st.markdown(f"### {p['objetivo']}")
        partes = [f"RPE previsto {p['rpe_planificado']}" if p["rpe_planificado"] is not None else None,
                  f"{p['duracion']} min" if p["duracion"] else None, _ciclos_txt(p)]
        st.caption(" · ".join(x for x in partes if x))
        for a in actividades:
            hecho = " ✓" if a["id_actividad"] in realizadas else ""
            st.markdown(f"**{NOMBRE_TIPO[a['tipo']]}**{hecho} · {_plan_texto(a).removeprefix('Plan: ')}")
        if not actividades:
            st.caption("Sin actividades planificadas.")
        if actividades and st.button("Añadir datos reales (distancia, ritmo, GPS…)", key="hoy_reales"):
            _ir_a_sesion(p["id_sesion"])

    if fb:
        ui.tarjeta_semaforo(fb["color_estado"], "Ya has enviado el feedback de hoy. Tu entrenador ya lo ve.",
                            fb["indicadores_sobrecarga"] or ["Sin indicadores de sobrecarga"])
        with st.expander("Cambiar mi feedback de hoy"):
            _feedback(u, p, fb, actividades, realizadas)
    else:
        st.subheader("¿Qué tal te ha ido?")
        _feedback(u, p, None, actividades, realizadas)


def _ciclos_txt(s: dict) -> str:
    """Macrociclo · mesociclo · semana de la sesión (se deducen por la fecha; puede faltar alguno)."""
    partes = [s.get("macrociclo"), s.get("mesociclo"), f"Semana {s['num_semana']}" if s.get("num_semana") else None]
    return " · ".join(p for p in partes if p) or s.get("categoria", "")


def _resumen_actividad(a: dict) -> str:
    if a["tipo"] == "agua":
        return f"Agua {ui.num(a['distancia_estimada_km'], ' km')}"
    if a["tipo"] == "carrera":
        return f"Carrera {ui.num(a['tiempo_min'], ' min')}"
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
        return f"{ui.fecha_txt(s['fecha'], True)} · {s['objetivo']} · {estado}"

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
        st.markdown(f"### {s['objetivo']}")
        st.caption(f"{ui.fecha_txt(s['fecha'], True)} · {_ciclos_txt(s)}")
        c1, c2 = st.columns(2)
        c1.metric("RPE planificado", s["rpe_planificado"] if s["rpe_planificado"] is not None else "—")
        c2.metric("Duración", f"{s['duracion']} min" if s["duracion"] else "—")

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
    _feedback(u, s, d["feedback"], d["actividades"], d["realizadas"])


def _plan_texto(a: dict) -> str:
    if a["tipo"] == "agua":
        return (f"Plan: {a['series'] or '?'} series · {ui.num(a['distancia_estimada_km'], ' km')} estimados · "
                f"ritmo {a['ritmo'] or '—'} · desc. {a['descanso'] or '—'}")
    if a["tipo"] == "gimnasio":
        return (f"Plan: {a['ejercicio']} · {a['series'] or '?'}×{a['repeticiones'] or '?'} · "
                f"{ui.num(a['porcentaje'], ' %')} · desc. {a['descanso'] or '—'}")
    return f"Plan: {ui.num(a['tiempo_min'], ' min')} de carrera"


def _valores_plan(a: dict) -> dict:
    """Lo que se puede copiar del plan a los datos reales (para «Hecho tal cual»)."""
    if a["tipo"] == "agua" and a.get("distancia_estimada_km") is not None:
        return {"distancia_km": a["distancia_estimada_km"]}
    return {}


def _actividad(u, a: dict, real: dict | None, futura: bool):
    titulo = f"{NOMBRE_TIPO[a['tipo']]}" + (f" · {a['ejercicio']}" if a["tipo"] == "gimnasio" else "")
    titulo += " ✓ registrada" if real else ""
    with st.expander(titulo, expanded=False):
        st.caption(_plan_texto(a))
        if futura:
            return
        clave = f"real_{a['id_actividad']}"
        copia = _valores_plan(a)
        if not real and copia and st.button("Hecho tal cual lo planificado", key=f"{clave}_igual"):
            if ui.ejecutar(servicios.guardar_actividad_realizada, u, a["id_actividad"], copia, exito="Datos guardados"):
                st.rerun()
        with st.form(clave):
            st.caption("Datos reales (deja vacío lo que no sepas):")
            valores = {c.nombre: ui.campo(c, (real or {}).get(c.nombre), clave) for c in CAMPOS_REALIZADA[a["tipo"]]}
            archivo = None
            if a["tipo"] == "agua":
                if real and real.get("datos_gps"):
                    st.caption("Ya hay un archivo GPS guardado (si subes otro, lo sustituye).")
                archivo = st.file_uploader("Datos GPS (.gpx, .fit, .tcx o .csv, máx. 10 MB)", type=["gpx", "fit", "tcx", "csv"], key=f"{clave}_gps")
            if st.form_submit_button("Guardar datos reales", use_container_width=True):
                arch = (archivo.name, archivo.getvalue()) if archivo else None
                if ui.ejecutar(servicios.guardar_actividad_realizada, u, a["id_actividad"], valores, arch, exito="Datos guardados"):
                    st.rerun()
        if real and real.get("datos_gps"):
            if st.button("Preparar descarga del GPS", key=f"{clave}_prep"):
                r = ui.ejecutar(servicios.descargar_gps, u, u.dni, a["id_actividad"])
                if r:
                    st.download_button("Descargar archivo GPS", r[1], file_name=r[0], key=f"{clave}_desc")


ETIQUETAS_NOTAS = ["Molestias hombro", "Molestias espalda", "Molestias muñeca", "Estiramientos", "Siesta",
                   "Poca comida", "Buenas sensaciones", "Malas sensaciones"]


def _separar_notas(notas: str | None) -> tuple[list[str], str]:
    """Notas guardadas → (etiquetas rápidas marcadas, texto libre). Formato: «Etiqueta, Etiqueta · texto»."""
    if not notas:
        return [], ""
    cabeza, _, resto = notas.partition(" · ")
    partes = [x.strip() for x in cabeza.split(",")]
    if partes and all(x in ETIQUETAS_NOTAS for x in partes):
        return partes, resto
    return [], notas


def _feedback(u, s: dict, previo: dict | None, actividades: list[dict], realizadas: dict):
    """Feedback rápido: un toque por pregunta, pensado para el móvil."""
    k = f"fb_{s['id_sesion']}"
    plan = s["rpe_planificado"]
    pendientes = [a for a in actividades if a["id_actividad"] not in realizadas]
    if pendientes and st.button("✓ La hice tal cual estaba planificada", use_container_width=True, key=f"{k}_plan",
                                help="Registra las actividades con los datos del plan y pone el RPE previsto."):
        n = ui.ejecutar(servicios.sesion_como_planificada, u, s["id_sesion"])
        if n is not None:
            if plan is not None:
                st.session_state[f"{k}_rpe"] = plan
            st.toast(f"{n} actividad(es) registradas como planificadas. Revisa el RPE y guarda el feedback.")
            st.rerun()

    st.markdown(f"**¿Cuánto te ha costado?** (RPE{f' · previsto {plan}' if plan is not None else ''})")
    rpe_ini = previo["rpe_real"] if previo else (plan if plan is not None else 5)
    rpe = st.segmented_control("RPE real", list(range(0, 11)), key=f"{k}_rpe", label_visibility="collapsed",
                               **({} if f"{k}_rpe" in st.session_state else {"default": rpe_ini}))
    if rpe is not None:
        st.caption(f"{rpe} · {TEXTOS_RPE[rpe]}")
    valores = {"rpe_real": rpe}
    for nombre, titulo, textos in ESCALAS:
        st.markdown(f"**{titulo}**")
        v = st.segmented_control(titulo, [1, 2, 3, 4, 5], default=previo[nombre] if previo else 3,
                                 key=f"{k}_{nombre}", label_visibility="collapsed")
        st.caption(f"1 = {textos[0]} · 5 = {textos[4]}" if v is None else f"{v} · {textos[v - 1]}")
        valores[nombre] = v

    marcadas, libre = _separar_notas((previo or {}).get("notas_recuperacion"))
    st.markdown("**¿Algo más?** (opcional)")
    chips = st.pills("Notas rápidas", ETIQUETAS_NOTAS, selection_mode="multi", default=marcadas,
                     key=f"{k}_chips", label_visibility="collapsed") or []
    texto = st.text_input("Otra nota", value=libre, placeholder="Escribe algo más si quieres…", key=f"{k}_notas",
                          label_visibility="collapsed")
    valores["notas_recuperacion"] = " · ".join(x for x in [", ".join(chips), (texto or "").strip()] if x)

    if any(v is None for v in valores.values() if not isinstance(v, str)):
        st.info("Marca un valor en cada pregunta para ver tu semáforo y guardar.")
        return
    sem = reglas.calcular_semaforo(rpe, plan, valores["valoracion_fatiga"], valores["calidad_sueno"],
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
    _garmin(u)
    with st.form("perfil_editar"):
        objetivo = st.text_area("Objetivo", value=d["objetivo"] or "")
        if st.form_submit_button("Guardar cambios", type="primary"):
            if ui.ejecutar(servicios.actualizar_mi_perfil, u, objetivo, exito="Datos actualizados"):
                auth.recargar()
                st.rerun()


# ---------------------------------------------------------------------
def _garmin(u):
    """Conectar o desconectar el reloj Garmin: los entrenamientos llegan solos."""
    g = ui.ejecutar(servicios.garmin_estado, u)
    if not g:
        return
    with st.container(border=True):
        st.markdown("**Garmin Connect**")
        if not g["configurado"]:
            st.caption("La conexión con Garmin estará disponible pronto.")
            return
        if not g["conectado"]:
            st.caption("Conecta tu Garmin y tus entrenamientos de agua, carrera y gimnasio se guardarán solos "
                       "en la sesión planificada de ese día. Solo se leen tus actividades; puedes desconectarlo cuando quieras.")
            enlace = ui.ejecutar(servicios.garmin_enlace, u)
            if enlace:
                st.link_button("Conectar con Garmin", enlace, type="primary", use_container_width=True)
            return
        st.markdown(ui.chip("verde", f"Conectado desde el {ui.fecha_txt(g['desde'].date())}"), unsafe_allow_html=True)
        if "ACTIVITY_EXPORT" not in g["permisos"]:
            st.warning("En Garmin no has dado permiso para compartir actividades. Desconecta y vuelve a conectar "
                       "marcando «Actividades».")
        if g["importadas"]:
            st.caption("Últimas actividades recibidas de Garmin: " + " · ".join(
                f"{ui.fecha_txt(x['fecha'])} {NOMBRE_TIPO[x['tipo']].lower()}" for x in g["importadas"][:5]))
        else:
            st.caption("Aún no ha llegado ninguna actividad. Aparecerán al sincronizar el reloj después de entrenar.")
        if st.button("Desconectar Garmin", key="garmin_fuera"):
            if ui.ejecutar(servicios.garmin_desconectar, u, exito="Garmin desconectado"):
                st.rerun()


def vuelta_garmin(codigo: str | None, estado: str | None, error: str | None):
    """Pantalla a la que vuelve Garmin después de dar (o no) el permiso."""
    st.title("Garmin Connect")
    if error or not codigo:
        st.warning("No se ha conectado Garmin (has cancelado o no has dado permiso).")
    else:
        with st.spinner("Conectando con Garmin…"):
            nombre = ui.ejecutar(servicios.garmin_completar, codigo, estado)
        if nombre:
            st.success(f"Listo, {nombre}: tu Garmin está conectado. Tus próximos entrenamientos llegarán solos.")
    st.query_params.clear()
    if st.button("Volver a la app", type="primary"):
        st.rerun()
