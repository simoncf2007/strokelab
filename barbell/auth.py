"""Usuario que ha iniciado sesión y su rol.

Roles:
  · entrenador  → su email está en [app] entrenadores de los secretos.
  · deportista  → tiene una fila en la tabla deportista enlazada a su cuenta.
  · pendiente   → ha creado la cuenta pero aún no ha completado su perfil.
El usuario se guarda en st.session_state (solo vive en el servidor).
"""
from __future__ import annotations

from dataclasses import dataclass

import streamlit as st

from barbell import config, db, repositorio as repo, supabase_http as sh


@dataclass
class Usuario:
    id: str
    email: str
    rol: str                      # 'entrenador' | 'deportista' | 'pendiente'
    deportista: dict | None = None
    token: str | None = None

    @property
    def dni(self) -> str | None:
        return self.deportista["dni"] if self.deportista else None

    @property
    def nombre(self) -> str:
        return self.deportista["nombre"] if self.deportista else self.email


class ErrorPermiso(Exception):
    """Acción no permitida para este usuario."""


def _resolver(datos: dict) -> Usuario:
    email = datos["email"].lower()
    if email in config.entrenadores():
        return Usuario(datos["id"], email, "entrenador", None, datos.get("token"))
    with db.lectura() as conn:
        dep = repo.deportista_por_usuario(conn, datos["id"])
    return Usuario(datos["id"], email, "deportista" if dep else "pendiente", dep, datos.get("token"))


def usuario_actual() -> Usuario | None:
    return st.session_state.get("usuario")


def entrar(email: str, password: str) -> Usuario:
    u = _resolver(sh.iniciar_sesion(email, password))
    st.session_state["usuario"] = u
    return u


def registrar(email: str, password: str) -> bool:
    """Crea la cuenta de deportista. Devuelve True si ya ha quedado dentro."""
    if email.strip().lower() in config.entrenadores():
        raise ErrorPermiso("Ese email está reservado para el entrenador. Su cuenta se crea desde Supabase.")
    datos, dentro = sh.registrar(email, password)
    if dentro:
        st.session_state["usuario"] = _resolver(datos)
    return dentro


def recargar() -> None:
    u = usuario_actual()
    if u:
        st.session_state["usuario"] = _resolver({"id": u.id, "email": u.email, "token": u.token})


def salir() -> None:
    u = usuario_actual()
    sh.cerrar_sesion(u.token if u else None)
    st.session_state.clear()


def exigir(usuario: Usuario | None, *roles: str) -> Usuario:
    if usuario is None:
        raise ErrorPermiso("Tienes que iniciar sesión.")
    if roles and usuario.rol not in roles:
        raise ErrorPermiso("No tienes permiso para hacer esto.")
    return usuario
