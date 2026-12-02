"""Planificación del entrenador: tablas, actividades de cada sesión e importación CSV."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from barbell import auth, reglas, servicios
from barbell.esquema import CAMPOS_ACTIVIDAD, NOMBRE_TIPO, TABLAS
from paginas import ui

ORDEN = ["categoria", "temporada", "categoria_temporada", "competicion", "macrociclo", "mesociclo", "microciclo", "sesion"]
TABLA_PADRE = {"mesociclo": "macrociclo", "microciclo": "mesociclo", "sesion": "microciclo"}


def _opciones(u, tabla: str) -> list[tuple]:
    t = TABLAS[tabla]
    filas = ui.ejecutar(servicios.listar, u, tabla) or []
    return [(f[t.pk[0]], f[t.etiqueta]) for f in filas]


# ---------------------------------------------------------------------
def planificar():
    u = auth.usuario_actual()
    st.title("Planificación")
    st.caption("Orden recomendado: categorías → temporada → categorías en la temporada → competiciones → "
               "macrociclos → mesociclos → microciclos (botón «Generar semanas») → sesiones → actividades.")
    tabla = st.selectbox("¿Qué quieres gestionar?", ORDEN, format_func=lambda t: f"{ORDEN.index(t) + 1}. {TABLAS[t].titulo}",
                         key="plan_tabla")
    t = TABLAS[tabla]

    filtro = None
    if t.filtro:
        padres = _opciones(u, TABLA_PADRE[tabla])
        if padres:
            hoy_ids = _padre_actual(u, TABLA_PADRE[tabla])
            ids = [p[0] for p in padres]
            ini = ids.index(hoy_ids) if hoy_ids in ids else 0
            filtro = st.selectbox(f"Ver por {TABLAS[TABLA_PADRE[tabla]].titulo.lower()[:-1]}", ids, index=ini,
                                  format_func=lambda i: dict(padres)[i], key=f"filtro_{tabla}")
    filas = ui.ejecutar(servicios.listar, u, tabla, filtro)
    if filas is None:
        return

    if filas:
        df = pd.DataFrame(filas)[list(t.columnas_lista)]
        df.columns = [_titulo_columna(tabla, c) for c in t.columnas_lista]
        st.dataframe(df, hide_index=True, use_container_width=True)
    else:
        st.info("No hay registros todavía.")

    if tabla == "mesociclo" and filas:
        with st.container(border=True):
            st.markdown("**Generar semanas (microciclos)** · crea una semana de lunes a domingo para cada semana del mesociclo que falte.")
            mid = st.selectbox("Mesociclo", [f["id_mesociclo"] for f in filas],
                               format_func=lambda i: next(f["etiqueta"] for f in filas if f["id_mesociclo"] == i), key="gen_meso")
            if st.button("Generar semanas"):
                n = ui.ejecutar(servicios.generar_microciclos, u, mid)
                if n is not None:
                    st.success(f"Se han creado {n} microciclo(s)." if n else "Ya estaban todas las semanas creadas.")

    opciones_ref = {c.ref: _opciones(u, c.ref) for c in t.campos if c.ref}
    acciones = ["Añadir nuevo"] + (["Editar", "Borrar"] if filas else [])
    accion = st.radio("Acción", acciones, horizontal=True, key=f"accion_{tabla}")
    if accion == "Añadir nuevo":
        _formulario(u, tabla, None, filtro, opciones_ref)
    else:
        if accion == "Editar" and not t.editable:
            st.info("Estos registros no se editan: borra el que sobre y añade el correcto.")
            return
        idx = st.selectbox("Registro", range(len(filas)), format_func=lambda i: filas[i]["etiqueta"], key=f"reg_{tabla}_{accion}")
        fila = filas[idx]
        claves = {k: fila[k] for k in t.pk}
        if accion == "Editar":
            _formulario(u, tabla, fila, filtro, opciones_ref, claves)
        else:
            dep = ui.ejecutar(servicios.dependientes, u, tabla, claves) or {}
            afectados = ", ".join(f"{n} {k}" for k, n in dep.items() if n)
            st.warning(f"Vas a borrar «{fila['etiqueta']}»." + (f" También se borrarán: {afectados}." if afectados else "")
                       + " No se puede deshacer.")
            if tabla == "categoria" and dep.get("deportistas"):
                st.error("No se puede borrar una categoría con deportistas. Cámbialos antes de categoría.")
            elif st.button("Borrar definitivamente", type="primary", key=f"borrar_{tabla}"):
                if ui.ejecutar(servicios.borrar, u, tabla, claves, exito="Borrado"):
                    st.rerun()


def _titulo_columna(tabla: str, col: str) -> str:
    for c in TABLAS[tabla].campos:
        if c.nombre == col:
            return c.etiqueta
    return col.replace("_", " ").capitalize()


def _padre_actual(u, tabla: str):
    """Para filtrar por defecto: el registro padre que incluye la fecha de hoy."""
    hoy = date.today()
    for f in ui.ejecutar(servicios.listar, u, tabla) or []:
        if f.get("fecha_inicio") and f["fecha_inicio"] <= hoy <= f["fecha_fin"]:
            return f[TABLAS[tabla].pk[0]]
    return None


def _formulario(u, tabla: str, fila: dict | None, filtro, opciones_ref: dict, claves: dict | None = None):
    t = TABLAS[tabla]
    clave = f"f_{tabla}_{'nuevo' if fila is None else '_'.join(str(v) for v in claves.values())}"
    with st.form(clave, clear_on_submit=fila is None):
        datos = {}
        for c in t.campos:
            valor = fila.get(c.nombre) if fila else (filtro if c.nombre == t.filtro else None)
            if c.tipo == "opciones" and valor is None:
                valor = c.opciones[0]
            datos[c.nombre] = ui.campo(c, valor, clave, opciones_ref.get(c.ref))
        if st.form_submit_button("Guardar cambios" if fila else "Añadir", type="primary"):
            if ui.ejecutar(servicios.guardar, u, tabla, datos, claves, exito="Guardado"):
                st.rerun()


# ---------------------------------------------------------------------
def actividades():
    u = auth.usuario_actual()
    st.title("Actividades de las sesiones")
    cats = ui.ejecutar(servicios.categorias) or []
    if not cats:
        st.info("Crea primero una categoría en Planificación.")
        return
    c1, c2 = st.columns(2)
    cat = c1.selectbox("Categoría", cats, format_func=lambda c: c["nombre"], key="act_cat")
    dia = c2.date_input("Día", value=date.today(), format="DD/MM/YYYY", key="act_dia")
    sesiones = [s for s in (ui.ejecutar(servicios.listar, u, "sesion") or [])
                if s["fecha"] == dia and s["categoria"] == cat["nombre"]]
    if not sesiones:
        st.info("No hay sesiones de esa categoría ese día. Créalas en Planificación → Sesiones o impórtalas.")
        return
    s = st.selectbox("Sesión", sesiones, format_func=lambda s: s["etiqueta"], key="act_ses")
    acts = ui.ejecutar(servicios.actividades_planificadas, u, s["id_sesion"]) or []

    st.subheader("Actividades planificadas")
    if not acts:
        st.caption("Aún no hay actividades en esta sesión.")
    for a in acts:
        with st.expander(f"{NOMBRE_TIPO[a['tipo']]}" + (f" · {a['ejercicio']}" if a["tipo"] == "gimnasio" else "")):
            _form_actividad(u, s["id_sesion"], a["tipo"], a)
            if st.button("Borrar esta actividad", key=f"borrar_act_{a['id_actividad']}"):
                if ui.ejecutar(servicios.borrar_actividad, u, a["id_actividad"], exito="Actividad borrada"):
                    st.rerun()

    st.subheader("Añadir actividad")
    tipo = st.radio("Tipo", list(CAMPOS_ACTIVIDAD), format_func=NOMBRE_TIPO.get, horizontal=True, key="nuevo_tipo")
    _form_actividad(u, s["id_sesion"], tipo, None)


def _valor_plan(a: dict, nombre: str):
    if nombre == "distancia_km":
        return a["agua_distancia_km"] if a["tipo"] == "agua" else a["carrera_distancia_km"]
    return a.get(nombre)


def _form_actividad(u, id_sesion: int, tipo: str, a: dict | None):
    clave = f"act_{id_sesion}_{a['id_actividad'] if a else 'nueva_' + tipo}"
    with st.form(clave, clear_on_submit=a is None):
        datos = {c.nombre: ui.campo(c, _valor_plan(a, c.nombre) if a else None, clave) for c in CAMPOS_ACTIVIDAD[tipo]}
        if st.form_submit_button("Guardar" if a else "Añadir actividad", type="primary"):
            if ui.ejecutar(servicios.guardar_actividad, u, id_sesion, tipo, datos, a["id_actividad"] if a else None, exito="Guardado"):
                st.rerun()


# ---------------------------------------------------------------------
def importar():
    u = auth.usuario_actual()
    st.title("Importar sesiones (CSV)")
    st.markdown("Sube un archivo **CSV** con una sesión por fila. Columnas: `fecha;categoria;foco_objetivo;rpe_planificado;duracion;comentarios` "
                "(las tres primeras son obligatorias). Cada sesión se coloca sola en el microciclo de su categoría que incluye esa fecha.")
    ejemplo = Path(__file__).resolve().parent.parent / "ejemplos" / "sesiones_ejemplo.csv"
    if ejemplo.exists():
        st.download_button("Descargar plantilla de ejemplo", ejemplo.read_bytes(), file_name="sesiones_ejemplo.csv", mime="text/csv")
    archivo = st.file_uploader("Archivo CSV", type=["csv"], key="csv_sesiones")
    if not archivo:
        return
    filas = ui.ejecutar(servicios.previsualizar_importacion, u, archivo.getvalue())
    if not filas:
        if filas is not None:
            st.info("El archivo no tiene filas.")
        return
    nuevas = [f for f in filas if f.estado == "nueva"]
    existentes = [f for f in filas if f.estado == "existe"]
    errores = [f for f in filas if f.estado == "error"]
    c1, c2, c3 = st.columns(3)
    c1.metric("Nuevas", len(nuevas))
    c2.metric("Ya existían", len(existentes))
    c3.metric("Con errores", len(errores))

    st.subheader("Vista previa")
    st.dataframe(pd.DataFrame([{
        "Fila": f.numero, "Estado": {"nueva": "Nueva", "existe": "Ya existe", "error": "Error"}[f.estado],
        "Fecha": f.datos.get("fecha"), "Categoría": f.datos.get("categoria"), "Foco": f.datos.get("foco_objetivo"),
        "RPE": f.datos.get("rpe_planificado"), "Duración": f.datos.get("duracion"), "Detalle": f.mensaje,
    } for f in filas]), hide_index=True, use_container_width=True)
    if errores:
        st.warning("Las filas con error no se guardarán. Corrígelas en el archivo y vuelve a subirlo: "
                   "las que ya se hayan guardado no se duplicarán.")
    if nuevas and st.button(f"Guardar {len(nuevas)} sesión(es) nueva(s)", type="primary"):
        with st.spinner("Guardando…"):
            r = ui.ejecutar(servicios.guardar_importacion, u, filas)
        if r:
            st.success(f"Guardadas: {r['guardadas']} · Omitidas por estar repetidas: {r['omitidas']} · Con error: {r['con_error']}.")
