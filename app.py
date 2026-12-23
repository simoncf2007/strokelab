"""STROKELAB · punto de entrada de la app Streamlit.

Ejecutar en local:   streamlit run app.py
En Streamlit Community Cloud el "Main file path" es: app.py
"""
import logging

import streamlit as st

from barbell import auth, config
from paginas import acceso, deportista, entrenador, planificacion, temporada, ui

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

st.set_page_config(page_title="StrokeLab · Piragüismo", page_icon="assets/icono.png", layout="centered")
ui.estilos()

# 1) ¿Están configurados los secretos? (solo se muestran NOMBRES, nunca valores)
faltan = config.faltan()
if faltan:
    st.title("Falta configurar la app")
    st.write("Añade estos secretos (en local: `.streamlit/secrets.toml`; en Streamlit Cloud: **Settings → Secrets**):")
    for f in faltan:
        st.markdown(f"- `{f}`")
    st.caption("Tienes un ejemplo en `.streamlit/secrets.toml.example`.")
    st.stop()

# 2) Vuelta desde Garmin tras «Conectar con Garmin» (?code=…&state=… o ?error=…)
qp = st.query_params
if "state" in qp and ("code" in qp or "error" in qp):
    deportista.vuelta_garmin(qp.get("code"), qp.get("state"), qp.get("error"))
    st.stop()

# 3) Páginas según el rol del usuario
usuario = auth.usuario_actual()

def pagina(funcion, titulo, ruta, icono, por_defecto=False):
    p = st.Page(funcion, title=titulo, url_path=ruta, icon=icono, default=por_defecto)
    ui.PAGINAS[ruta] = p
    return p

if usuario is None:
    paginas = [pagina(acceso.login, "Entrar", "entrar", ":material/login:", True),
               pagina(acceso.registro, "Crear cuenta", "registro", ":material/person_add:")]
elif usuario.rol == "pendiente":
    paginas = [pagina(acceso.completar_perfil, "Completar perfil", "perfil-nuevo", ":material/badge:", True)]
elif usuario.rol == "deportista":
    paginas = [pagina(deportista.inicio, "Hoy", "inicio", ":material/today:", True),
               pagina(deportista.sesiones, "Mis sesiones", "sesiones", ":material/rowing:"),
               pagina(temporada.temporada, "Temporada", "temporada", ":material/calendar_month:")]
    if usuario.deportista["sexo"] == "mujer":
        paginas.append(pagina(deportista.periodo, "Periodo menstrual", "periodo", ":material/water_drop:"))
    paginas.append(pagina(deportista.perfil, "Mi perfil", "perfil", ":material/person:"))
else:  # entrenador
    paginas = {
        "Seguimiento": [pagina(entrenador.grupo, "Mi grupo", "grupo", ":material/groups:", True),
                        pagina(entrenador.ficha, "Ficha del deportista", "ficha", ":material/monitoring:")],
        "Planificación": [pagina(temporada.temporada, "Temporada", "temporada", ":material/calendar_month:"),
                          pagina(planificacion.planificar, "Planificar", "planificar", ":material/edit_calendar:"),
                          pagina(planificacion.actividades, "Actividades", "actividades", ":material/fitness_center:"),
                          pagina(planificacion.importar, "Importar CSV", "importar", ":material/upload_file:")],
    }

navegacion = st.navigation(paginas)

if usuario:
    with st.sidebar:
        st.caption(f"Sesión iniciada: **{usuario.email}**  \nRol: {usuario.rol}")
        if st.button("Cerrar sesión", use_container_width=True):
            auth.salir()
            st.rerun()

navegacion.run()
