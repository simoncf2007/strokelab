"""Lectura de la configuración y los secretos.

Todos los secretos se leen de st.secrets:
  · En tu ordenador: archivo .streamlit/secrets.toml (excluido de Git).
  · En Streamlit Community Cloud: App settings → Secrets.
Nunca se muestran en pantalla ni en los mensajes de error.
"""
from __future__ import annotations

import streamlit as st


class ErrorConfiguracion(RuntimeError):
    pass


_NECESARIOS = {
    "database": ["url"],
    "supabase": ["url", "clave_publica", "clave_secreta"],
    "app": ["entrenadores"],
}


def faltan() -> list[str]:
    """Nombres de los secretos que faltan (nunca sus valores)."""
    falta = []
    for seccion, claves in _NECESARIOS.items():
        for clave in claves:
            try:
                valor = st.secrets[seccion][clave]
            except (KeyError, FileNotFoundError, AttributeError):
                valor = None
            if not valor or any(m in str(valor) for m in ("CAMBIA", "TU-", "PEGA-AQUI")):
                falta.append(f"[{seccion}] {clave}")
    return falta


def _leer(seccion: str, clave: str):
    try:
        return st.secrets[seccion][clave]
    except (KeyError, FileNotFoundError, AttributeError):
        raise ErrorConfiguracion(f"Falta el secreto [{seccion}] {clave}. Revisa la configuración de secretos.") from None


def database_url() -> str:
    url = str(_leer("database", "url")).strip()
    # SQLAlchemy necesita indicar el controlador (psycopg2)
    for prefijo in ("postgresql://", "postgres://"):
        if url.startswith(prefijo):
            url = "postgresql+psycopg2://" + url[len(prefijo):]
    return url


def supabase_url() -> str:
    return str(_leer("supabase", "url")).rstrip("/")


def clave_publica() -> str:
    """Clave publicable (sb_publishable_…) o anon heredada. Solo se usa en el servidor para el inicio de sesión."""
    return str(_leer("supabase", "clave_publica")).strip()


def clave_secreta() -> str:
    """Clave secreta (sb_secret_…) o service_role heredada. SOLO servidor: acceso a archivos privados."""
    return str(_leer("supabase", "clave_secreta")).strip()


def entrenadores() -> set[str]:
    valor = _leer("app", "entrenadores")
    if isinstance(valor, str):
        valor = [valor]
    return {str(e).strip().lower() for e in valor if str(e).strip()}
