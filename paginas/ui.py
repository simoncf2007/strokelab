"""Piezas de interfaz comunes: estilos, semáforo, campos de formulario y manejo de errores."""
from __future__ import annotations

import logging
from datetime import date, timedelta
from html import escape

import streamlit as st

from barbell.auth import ErrorPermiso
from barbell.config import ErrorConfiguracion
from barbell.esquema import Campo
from barbell.reglas import TEXTO_COLOR, ErrorValidacion
from barbell.supabase_http import ErrorSupabase

log = logging.getLogger("barbell")

# Registro de páginas (lo rellena app.py) para poder saltar de una a otra
PAGINAS: dict = {}

COLORES = {
    "verde": ("#E4F2EA", "#1F6B3E", "#2FB36A"),
    "ambar": ("#FBEFD6", "#7A4A00", "#E39A0E"),
    "rojo": ("#F8E1DF", "#8E241E", "#D7443B"),
    "sin": ("#EEF1F2", "#34434B", "#9FB0B8"),
}
NOMBRE_COLOR = {"verde": "Verde", "ambar": "Ámbar", "rojo": "Rojo", "sin": "Sin datos"}


def estilos() -> None:
    st.markdown("""
    <style>
      .chip {display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:999px;font-size:0.85rem;font-weight:600;white-space:nowrap}
      .alertas {display:flex;flex-wrap:wrap;gap:6px;margin-top:4px} .alertas .chip {white-space:normal}
      .punto {width:9px;height:9px;border-radius:50%;display:inline-block}
      .semaforo {border-radius:16px;padding:14px 16px;margin:4px 0 10px}
      .semaforo h3 {margin:0 0 4px;font-size:1.35rem}
      .semaforo p {margin:0;font-size:0.92rem}
      .pequeno {font-size:0.85rem;color:#4F5D66}
      .portada {background:#0F1E26;color:#fff;border-radius:16px;padding:22px 20px;margin-bottom:12px}
      .portada h1 {color:#fff;margin:0;font-size:2.2rem;letter-spacing:.5px}
      .portada p {color:#CFDCE2;margin:4px 0 0}
      @media (max-width: 640px) { .block-container {padding-left:0.8rem;padding-right:0.8rem;padding-top:2.5rem} }
    </style>""", unsafe_allow_html=True)


def chip(color: str | None, texto: str | None = None) -> str:
    c = color if color in COLORES else "sin"
    fondo, letra, punto = COLORES[c]
    return (f'<span class="chip" style="background:{fondo};color:{letra}">'
            f'<span class="punto" style="background:{punto}"></span>{texto or NOMBRE_COLOR[c]}</span>')


def tarjeta_semaforo(color: str | None, detalle: str = "", indicadores: list[str] | None = None) -> None:
    c = color if color in COLORES else "sin"
    fondo, letra, _ = COLORES[c]
    ind = "".join(f"<li>{escape(i)}</li>" for i in (indicadores or []))
    lista = f'<ul style="margin:6px 0 0">{ind}</ul>' if ind else ""
    st.markdown(f'<div class="semaforo" style="background:{fondo};color:{letra}"><h3>{TEXTO_COLOR[c]}</h3>'
                f'<p>{escape(detalle)}</p>{lista}</div>', unsafe_allow_html=True)


def fecha_txt(d: date | None, con_dia: bool = False) -> str:
    if d is None:
        return "Desconocida"
    dias = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
    return (f"{dias[d.weekday()]} " if con_dia else "") + d.strftime("%d/%m/%Y")


def num(v, sufijo: str = "") -> str:
    if v is None:
        return "—"
    f = float(v)
    txt = f"{f:.0f}" if f.is_integer() else f"{f:.2f}".rstrip("0").replace(".", ",")
    return f"{txt}{sufijo}"


# ---------------------------------------------------------------------
# Ejecutar una acción mostrando errores comprensibles (sin datos internos)
# ---------------------------------------------------------------------
def ejecutar(funcion, *args, exito: str | None = None, **kwargs):
    """Llama a una operación de barbell.servicios.

    Devuelve su resultado (True si la operación no devuelve nada) o None si ha fallado.
    """
    try:
        resultado = funcion(*args, **kwargs)
    except (ErrorValidacion, ErrorPermiso, ErrorSupabase, ErrorConfiguracion) as e:
        st.error(str(e))
        return None
    except Exception as e:  # noqa: BLE001
        st.error(_mensaje_bd(e))
        log.error("Error en %s: %s", getattr(funcion, "__name__", "?"), type(e).__name__)
        return None
    if exito:
        st.toast(exito)
    return True if resultado is None else resultado


def _mensaje_bd(e: Exception) -> str:
    codigo = getattr(getattr(e, "orig", None), "pgcode", None)
    return {
        "23505": "Ya existe un registro con esos mismos datos (no se ha duplicado).",
        "23503": "No se puede hacer porque hay otros registros que dependen de este, o falta el registro relacionado.",
        "23514": "Algún valor está fuera de lo permitido (por ejemplo, fechas al revés o un número fuera de rango).",
        "23502": "Falta un dato obligatorio.",
        "22P02": "Algún valor tiene un formato incorrecto.",
        "22007": "Alguna fecha u hora tiene un formato incorrecto.",
    }.get(codigo, "No se ha podido completar la operación por un problema con la base de datos. "
                    "Inténtalo de nuevo; si se repite, avisa al responsable de la app.")


# ---------------------------------------------------------------------
# Campo de formulario a partir de la descripción del esquema
# ---------------------------------------------------------------------
def campo(c: Campo, valor=None, clave: str = "", opciones_ref: list[tuple] | None = None):
    etiqueta = c.etiqueta + (" *" if c.obligatorio else "")
    k = f"{clave}_{c.nombre}"
    if c.tipo == "texto_largo":
        return st.text_area(etiqueta, value=valor or "", key=k, help=c.ayuda, height=80)
    if c.tipo == "fecha":
        return st.date_input(etiqueta, value=valor, key=k, help=c.ayuda, format="DD/MM/YYYY",
                             min_value=date(2000, 1, 1), max_value=date(2100, 12, 31))
    if c.tipo == "entero":
        return st.number_input(etiqueta, value=None if valor is None else int(valor), step=1, key=k, help=c.ayuda,
                               min_value=None if c.minimo is None else int(c.minimo),
                               max_value=None if c.maximo is None else int(c.maximo), placeholder="Vacío = desconocido")
    if c.tipo == "decimal":
        return st.number_input(etiqueta, value=None if valor is None else float(valor), step=0.1, format="%.2f", key=k,
                               help=c.ayuda, min_value=None if c.minimo is None else float(c.minimo), placeholder="Vacío = desconocido")
    if c.tipo == "intervalo":
        texto = ""
        if isinstance(valor, timedelta):
            s = int(valor.total_seconds())
            texto = f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"
        return st.text_input(etiqueta, value=texto, key=k, placeholder="h:mm:ss (ej. 1:05:00) o minutos", help=c.ayuda)
    if c.tipo == "opciones":
        idx = c.opciones.index(valor) if valor in c.opciones else 0
        return st.selectbox(etiqueta, c.opciones, index=idx, key=k, help=c.ayuda)
    if c.tipo == "ref":
        ops = opciones_ref or []
        ids = [o[0] for o in ops]
        idx = ids.index(valor) if valor in ids else (None if not ops else 0)
        elegido = st.selectbox(etiqueta, ops, index=idx, key=k, format_func=lambda o: o[1], help=c.ayuda,
                               placeholder="Crea antes un registro en la tabla relacionada" if not ops else "Elige…")
        return elegido[0] if elegido else None
    return st.text_input(etiqueta, value=valor or "", key=k, help=c.ayuda)
