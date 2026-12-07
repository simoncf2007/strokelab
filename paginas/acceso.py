"""Pantallas de acceso: iniciar sesión, crear cuenta y completar el perfil."""
from __future__ import annotations

from datetime import date

import streamlit as st

from barbell import auth, servicios
from paginas import ui

PORTADA = ('<div class="portada"><h1>STROKELAB</h1>'
           '<p>Entrenamiento individualizado para grupos de piragüismo. Cada palista, su propio semáforo.</p>'
           '<p style="font-size:0.85rem;opacity:0.8">Proyecto CCAFYD · Fase 2</p></div>')


def login():
    st.markdown(PORTADA, unsafe_allow_html=True)
    with st.form("login"):
        email = st.text_input("Email", autocomplete="email")
        password = st.text_input("Contraseña", type="password", autocomplete="current-password")
        enviar = st.form_submit_button("Entrar", type="primary", use_container_width=True)
    if enviar:
        if not email or not password:
            st.error("Escribe tu email y tu contraseña.")
        elif ui.ejecutar(auth.entrar, email, password):
            st.rerun()
    st.caption("¿Eres deportista y aún no tienes cuenta? Ve a **Crear cuenta** en el menú.")


def registro():
    st.markdown(PORTADA, unsafe_allow_html=True)
    st.subheader("Crear cuenta de deportista")
    with st.form("registro"):
        email = st.text_input("Email", autocomplete="email")
        p1 = st.text_input("Contraseña (mínimo 8 caracteres)", type="password", autocomplete="new-password")
        p2 = st.text_input("Repite la contraseña", type="password", autocomplete="new-password")
        enviar = st.form_submit_button("Crear cuenta", type="primary", use_container_width=True)
    if enviar:
        if not email or "@" not in email:
            st.error("Escribe un email válido.")
        elif len(p1) < 8:
            st.error("La contraseña debe tener al menos 8 caracteres.")
        elif p1 != p2:
            st.error("Las contraseñas no coinciden.")
        else:
            dentro = ui.ejecutar(auth.registrar, email, p1)
            if dentro is True:
                st.rerun()
            elif dentro is False:
                st.success("Cuenta creada. Revisa tu correo, confirma el email y después inicia sesión.")


def completar_perfil():
    u = auth.usuario_actual()
    st.title("Cuéntanos sobre ti")
    st.caption(f"Cuenta: {u.email}. Estos datos ayudan a tu entrenador a individualizar las cargas.")
    cats = ui.ejecutar(servicios.categorias) or []
    if not cats:
        st.warning("El entrenador aún no ha creado ninguna categoría. Vuelve a intentarlo más tarde.")
        return
    with st.form("perfil"):
        dni = st.text_input("DNI / NIE *", placeholder="12345678Z")
        c1, c2 = st.columns(2)
        nombre = c1.text_input("Nombre *")
        apellidos = c2.text_input("Apellidos *")
        sexo = st.radio("Sexo *", ["mujer", "hombre"], format_func=str.capitalize, horizontal=True, index=None)
        fn = st.date_input("Fecha de nacimiento *", value=None, min_value=date(1940, 1, 1), max_value=date.today(), format="DD/MM/YYYY")
        c3, c4 = st.columns(2)
        peso = c3.number_input("Peso (kg)", min_value=20.0, max_value=200.0, value=None, step=0.5, placeholder="Opcional")
        altura = c4.number_input("Altura (cm)", min_value=100.0, max_value=230.0, value=None, step=1.0, placeholder="Opcional")
        cat = st.selectbox("Categoría *", cats, index=None, placeholder="Elige tu categoría",
                           format_func=lambda c: f"{c['nombre']} ({c['edad_minima'] or '?'}–{c['edad_maxima'] or '?'} años)")
        objetivo = st.text_area("Objetivo de la temporada", placeholder="Ej.: entrar en la final A del Campeonato de España de Fondo")
        enviar = st.form_submit_button("Guardar perfil", type="primary", use_container_width=True)
    if enviar:
        datos = {"dni": dni, "nombre": nombre, "apellidos": apellidos, "sexo": sexo, "fecha_nacimiento": fn,
                 "peso": peso, "altura": altura, "objetivo": objetivo, "id_categoria": cat["id_categoria"] if cat else None}
        if ui.ejecutar(servicios.completar_perfil, u, datos, exito="Perfil guardado"):
            auth.recargar()
            st.rerun()
    if st.button("Cerrar sesión"):
        auth.salir()
        st.rerun()
