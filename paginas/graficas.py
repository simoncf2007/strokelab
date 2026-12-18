"""Gráficas del historial de feedback de un deportista (ficha del entrenador).

Cada gráfica muestra un parámetro a lo largo de los días, con su leyenda y
una ayuda para leerla. Pasando el ratón por un punto se ven los datos del día.
"""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

COLOR_SEMAFORO = {"Verde": "#2e9e5b", "Ámbar": "#e0a100", "Rojo": "#d64545"}
NOMBRE_SEMAFORO = {"verde": "Verde", "ambar": "Ámbar", "rojo": "Rojo"}

# columna, nombre en la leyenda, color de la línea, cómo se lee
PARAMETROS = [
    ("valoracion_fatiga", "Fatiga", "#d64545", "Más alto = más cansancio"),
    ("calidad_sueno", "Calidad del sueño", "#3b7dd8", "Más alto = mejor descanso"),
    ("estres", "Estrés", "#e07b00", "Más alto = más estrés"),
    ("estado", "Estado general", "#2e9e5b", "Más alto = mejor estado"),
]
_EJE_FECHA = alt.X("Fecha:T", title=None, axis=alt.Axis(format="%d/%m", labelAngle=0, tickCount="day"))
_TOOLTIP_BASE = [alt.Tooltip("Fecha:T", format="%d/%m/%Y"), alt.Tooltip("Sesión:N"), alt.Tooltip("Semáforo:N")]


def tabla(hist: list[dict]) -> pd.DataFrame:
    """Historial (más reciente primero) → tabla ordenada por fecha con nombres legibles."""
    filas = []
    for x in hist:
        rpe_plan = x["rpe_planificado"]
        filas.append({
            "Fecha": pd.Timestamp(x["fecha"]),
            "Sesión": x["objetivo"],
            "Semáforo": NOMBRE_SEMAFORO.get(x["color_estado"], x["color_estado"]),
            "RPE real": x["rpe_real"],
            "RPE planificado": rpe_plan,
            "Carga (UA)": (x["rpe_real"] * x["duracion"]) if x.get("duracion") else None,
            "Indicadores": ", ".join(x["indicadores_sobrecarga"] or []) or "—",
            "Notas": x["notas_recuperacion"] or "—",
            **{nombre: x[col] for col, nombre, _, _ in PARAMETROS},
        })
    return pd.DataFrame(filas).sort_values("Fecha")


def _leyenda(titulo: str | None = None) -> alt.Legend:
    return alt.Legend(title=titulo, orient="bottom", direction="horizontal", labelFontSize=12, symbolSize=120,
                      titleLimit=400, labelLimit=250)


def semaforo(df: pd.DataFrame) -> alt.Chart:
    """Un punto por sesión con el color del semáforo."""
    return alt.Chart(df.assign(fila="")).mark_circle(size=260, opacity=0.95).encode(
        x=_EJE_FECHA,
        y=alt.Y("fila:N", axis=None, title=None),
        color=alt.Color("Semáforo:N", scale=alt.Scale(domain=list(COLOR_SEMAFORO), range=list(COLOR_SEMAFORO.values())),
                        legend=_leyenda("Semáforo")),
        tooltip=_TOOLTIP_BASE + [alt.Tooltip("Indicadores:N"), alt.Tooltip("Notas:N")],
    ).properties(height=130)


def rpe(df: pd.DataFrame) -> alt.Chart:
    """RPE planificado frente al real."""
    largo = df.melt(id_vars=["Fecha", "Sesión", "Semáforo"], value_vars=["RPE planificado", "RPE real"],
                    var_name="Serie", value_name="RPE").dropna(subset=["RPE"])
    return alt.Chart(largo).mark_line(point=alt.OverlayMarkDef(size=70), strokeWidth=2.5).encode(
        x=_EJE_FECHA,
        y=alt.Y("RPE:Q", scale=alt.Scale(domain=[0, 10]), title="RPE (0-10)"),
        color=alt.Color("Serie:N", scale=alt.Scale(domain=["RPE planificado", "RPE real"], range=["#9aa5b1", "#1f6f8b"]),
                        legend=_leyenda()),
        strokeDash=alt.StrokeDash("Serie:N", scale=alt.Scale(domain=["RPE planificado", "RPE real"], range=[[5, 4], [1, 0]]),
                                  legend=None),
        tooltip=_TOOLTIP_BASE + [alt.Tooltip("Serie:N"), alt.Tooltip("RPE:Q")],
    ).properties(height=260)


def parametro(df: pd.DataFrame, nombre: str, color: str, lectura: str) -> alt.Chart:
    """Un parámetro de bienestar: línea con la media de esos días como referencia."""
    datos = df.assign(Serie=nombre)
    media = float(df[nombre].mean())
    linea = alt.Chart(datos).mark_line(point=alt.OverlayMarkDef(size=70, filled=True), strokeWidth=2.5, color=color).encode(
        x=_EJE_FECHA,
        y=alt.Y(f"{nombre}:Q", scale=alt.Scale(domain=[1, 5]), axis=alt.Axis(values=[1, 2, 3, 4, 5]), title=None),
        color=alt.Color("Serie:N", scale=alt.Scale(domain=[nombre, "Media"], range=[color, "#9aa5b1"]), legend=_leyenda()),
        tooltip=_TOOLTIP_BASE + [alt.Tooltip(f"{nombre}:Q")],
    )
    ref = alt.Chart(pd.DataFrame({"Serie": ["Media"], "valor": [media]})).mark_rule(strokeDash=[4, 4], strokeWidth=1.5).encode(
        y="valor:Q", color=alt.Color("Serie:N", legend=_leyenda()))
    return (linea + ref).properties(height=320, title=alt.TitleParams(f"{nombre} (1-5)", subtitle=f"{lectura} · media {media:.1f}",
                                                                      anchor="start", fontSize=14, subtitleColor="#6b7785"))


def carga(df: pd.DataFrame) -> alt.Chart:
    """Carga de cada sesión (RPE real × minutos), coloreada con el semáforo."""
    datos = df.dropna(subset=["Carga (UA)"])
    return alt.Chart(datos).mark_bar(size=14, cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        x=_EJE_FECHA,
        y=alt.Y("Carga (UA):Q", title="Carga (UA)"),
        color=alt.Color("Semáforo:N", scale=alt.Scale(domain=list(COLOR_SEMAFORO), range=list(COLOR_SEMAFORO.values())),
                        legend=_leyenda("Semáforo del día")),
        tooltip=_TOOLTIP_BASE + [alt.Tooltip("Carga (UA):Q"), alt.Tooltip("RPE real:Q")],
    ).properties(height=220)


def acwr(serie: list[dict]) -> alt.LayerChart:
    """ACWR día a día sobre las zonas de referencia."""
    df = pd.DataFrame(serie)
    df["Fecha"] = pd.to_datetime(df["fecha"])
    datos = df.dropna(subset=["acwr"]).assign(ACWR=lambda x: x["acwr"].clip(upper=2.2))
    zonas = pd.DataFrame([
        {"desde": 0.0, "hasta": 0.8, "Zona": "Carga baja (<0,8)"},
        {"desde": 0.8, "hasta": 1.3, "Zona": "Óptima (0,8-1,3)"},
        {"desde": 1.3, "hasta": 1.5, "Zona": "Precaución (1,3-1,5)"},
        {"desde": 1.5, "hasta": 2.2, "Zona": "Riesgo alto (>1,5)"},
    ])
    nombres = list(zonas["Zona"])
    fondo = alt.Chart(zonas).mark_rect(opacity=0.18).encode(
        y=alt.Y("desde:Q", scale=alt.Scale(domain=[0, 2.2]), title="ACWR"), y2="hasta:Q",
        color=alt.Color("Zona:N", scale=alt.Scale(domain=nombres, range=["#9aa5b1", "#2e9e5b", "#e0a100", "#d64545"]),
                        legend=_leyenda("Zonas")))
    if datos.empty:
        return fondo.properties(height=260)
    linea = alt.Chart(datos).mark_line(strokeWidth=2.5, color="#1f6f8b", point=alt.OverlayMarkDef(size=18, color="#1f6f8b")).encode(
        x=alt.X("Fecha:T", title=None, axis=alt.Axis(format="%d/%m", labelAngle=0)),
        y=alt.Y("ACWR:Q", scale=alt.Scale(domain=[0, 2.2])),
        tooltip=[alt.Tooltip("Fecha:T", format="%d/%m/%Y"), alt.Tooltip("acwr:Q", title="ACWR", format=".2f"),
                 alt.Tooltip("carga:Q", title="Carga del día (UA)")])
    return (fondo + linea).properties(height=260)


def historial(hist: list[dict]) -> None:
    """Sección completa «Evolución del feedback» de la ficha del entrenador."""
    st.subheader("Evolución del feedback")
    periodo = st.radio("Periodo", ["Últimos 14 días", "Últimos 30 días", "Todo"], index=1, horizontal=True,
                       key="graf_periodo", label_visibility="collapsed")
    df = tabla(hist)
    if periodo != "Todo":
        dias = 14 if periodo.startswith("Últimos 14") else 30
        df = df[df["Fecha"] >= df["Fecha"].max() - pd.Timedelta(days=dias - 1)]
    st.caption(f"{len(df)} registro(s). Pasa el ratón por un punto para ver los datos de ese día.")

    st.markdown("**Semáforo de cada sesión**")
    st.altair_chart(semaforo(df), use_container_width=True)

    st.markdown("**RPE planificado vs real**")
    st.altair_chart(rpe(df), use_container_width=True)

    st.markdown("**Bienestar**")
    nombres = [n for _, n, _, _ in PARAMETROS]
    elegido = st.selectbox("Parámetro de bienestar", nombres, index=0, key="graf_bienestar")
    _, nombre, color, lectura = next(p for p in PARAMETROS if p[1] == elegido)
    st.altair_chart(parametro(df, nombre, color, lectura), use_container_width=True)

    st.markdown("**Carga de cada sesión (RPE × minutos)**")
    st.altair_chart(carga(df), use_container_width=True)
