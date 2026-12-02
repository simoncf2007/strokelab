"""Conexión con PostgreSQL (Supabase) mediante SQLAlchemy.

Se usa el "Session pooler" de Supabase (puerto 5432, compatible con IPv4),
porque Streamlit Community Cloud es un servidor de larga duración.
"""
from __future__ import annotations

from contextlib import contextmanager

import streamlit as st
from sqlalchemy import create_engine

from barbell import config


@st.cache_resource(show_spinner=False)
def motor():
    return create_engine(
        config.database_url(),
        pool_size=2,
        max_overflow=3,
        pool_pre_ping=True,       # comprueba la conexión antes de usarla (tras dormir la app)
        pool_recycle=300,
        hide_parameters=True,     # los valores nunca aparecen en errores ni registros
        connect_args={"connect_timeout": 10, "application_name": "barbell-streamlit"},
    )


@contextmanager
def transaccion():
    """Bloque de escritura: o se guarda todo o no se guarda nada."""
    with motor().begin() as conn:
        yield conn


@contextmanager
def lectura():
    with motor().connect() as conn:
        yield conn
