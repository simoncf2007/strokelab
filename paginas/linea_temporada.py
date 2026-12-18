"""Línea de tiempo de la temporada (estilo planificador).

De arriba abajo y con el mismo eje de fechas:
  1. Cronograma: banderas de competiciones, macrociclos, mesociclos y microciclos.
  2. Semanas: actividades planificadas cada semana (agua, gimnasio, carrera).
  3. RPE de cada sesión: planificado y, para el deportista, el suyo real.
La semana actual aparece sombreada en gris en las tres gráficas.
"""
from __future__ import annotations

from datetime import date, timedelta

import altair as alt
import pandas as pd

MESES = "['ENE','FEB','MAR','ABR','MAY','JUN','JUL','AGO','SEP','OCT','NOV','DIC']"
FILAS = ["Competiciones", "Temporada", "Macrociclo", "Mesociclo", "Microciclo"]
# Dos tonos por nivel, alternos, para distinguir ciclos seguidos (como en la foto)
TONOS = {"temp0": "#9DB7CC", "macro0": "#7FA7C9", "macro1": "#5B8DB8", "meso0": "#C0504D", "meso1": "#4F81BD",
         "micro0": "#D9E2EC", "micro1": "#BCCCDC"}
COLOR_TIPO = {"Agua": "#4F81BD", "Gimnasio": "#C0504D", "Carrera": "#E39A0E", "Sin actividades": "#BCCCDC"}
COLOR_COMPETICION = {"confirmada": "#0F1E26", "provisional": "#8A97A0"}
ANCHO_EJE = 120   # mismo hueco a la izquierda en las tres gráficas → fechas alineadas


def _lunes(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _iso(x) -> str:
    """Fecha como texto ISO local. Así Streamlit y el eje usan el mismo formato (si no, la gráfica se colapsa)."""
    return pd.Timestamp(x).strftime("%Y-%m-%dT%H:%M:%S")


def _dt(x) -> alt.DateTime:
    """Fecha para el dominio y las marcas del eje. En Streamlit tienen que ir así: como texto la escala se rompe."""
    t = pd.Timestamp(x)
    return alt.DateTime(year=t.year, month=t.month, date=t.day)


def _fechas_texto(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in ("inicio", "fin", "medio"):
        if col in df.columns:
            df[col] = df[col].map(lambda v: None if pd.isna(v) else _iso(v))
    return df


def _eje_x(inicio: date, fin: date, arriba: bool = False, etiquetas: bool = True) -> alt.X:
    """Eje de fechas común. Arriba: nombre del mes; abajo: día/mes de cada lunes."""
    dominio = [_dt(inicio), _dt(fin + timedelta(days=1))]
    if arriba:
        meses = pd.date_range(pd.Timestamp(inicio).replace(day=1), pd.Timestamp(fin), freq="MS")
        meses = [m for m in meses if m.date() >= inicio] or [pd.Timestamp(inicio)]
        eje = alt.Axis(orient="top", values=[_dt(m) for m in meses], grid=False, labelFontWeight="bold",
                       labelExpr=f"{MESES}[month(datum.value)] + ' ' + year(datum.value)", title=None, labelAlign="left",
                       labelPadding=6, domain=False, ticks=False)
    else:
        eje = alt.Axis(format="%d/%m", tickCount={"interval": "week", "step": 2}, labelAngle=0, title=None,
                       labels=etiquetas, grid=False)
    return alt.X("inicio:T", scale=alt.Scale(domain=dominio), axis=eje)


def _semana_actual(inicio: date, fin: date) -> alt.Chart | None:
    hoy = date.today()
    if not inicio <= hoy <= fin:
        return None
    lunes = _lunes(hoy)
    df = pd.DataFrame({"inicio": [_iso(lunes)], "fin": [_iso(lunes + timedelta(days=7))]})
    return alt.Chart(df).mark_rect(color="#8A97A0", opacity=0.18).encode(x=alt.X("inicio:T"), x2="fin:T")


def _rejilla_semanal(inicio: date, fin: date) -> alt.Chart:
    lunes = pd.date_range(pd.Timestamp(_lunes(inicio)), pd.Timestamp(fin), freq="W-MON")
    return alt.Chart(pd.DataFrame({"inicio": [_iso(x) for x in lunes]})).mark_rule(color="#E3E8EC", strokeWidth=1).encode(x="inicio:T")


def _recortar(texto: str, semanas: int, letras_por_semana: float) -> str:
    """Acorta la etiqueta para que quepa en la barra (el nombre completo sale al pasar el ratón)."""
    cabe = int(semanas * letras_por_semana)
    if cabe < 3:
        return ""
    return texto if len(texto) <= cabe else texto[:cabe - 1].rstrip() + "…"


def _barras(filas: list[dict], nivel: str, fila: str, etiqueta) -> list[dict]:
    datos = []
    for i, f in enumerate(filas):
        semanas = max(1, round(((f["fecha_fin"] - f["fecha_inicio"]).days + 1) / 7))
        datos.append({"fila": fila, "inicio": pd.Timestamp(f["fecha_inicio"]),
                      "fin": pd.Timestamp(f["fecha_fin"] + timedelta(days=1)),
                      "medio": pd.Timestamp(f["fecha_inicio"]) + (pd.Timestamp(f["fecha_fin"]) - pd.Timestamp(f["fecha_inicio"])) / 2,
                      "tono": f"{nivel}{i % 2}", "texto": etiqueta(f, semanas),
                      "nombre": f.get("nombre") or f"Semana {f.get('num_semana')}",
                      "objetivo": f.get("objetivo") or "—",
                      "fechas": f"{f['fecha_inicio']:%d/%m/%Y} – {f['fecha_fin']:%d/%m/%Y} ({semanas} sem.)"})
    return datos


def cronograma(niveles: dict, competiciones: list[dict], inicio: date, fin: date,
               nombre_temporada: str | None = None) -> alt.LayerChart:
    """Banderas de competiciones + barras de macro, meso y microciclos."""
    total_semanas = max(1, ((fin - inicio).days + 1) / 7)
    letras = 110 / total_semanas          # letras que caben por semana en una pantalla normal
    cada = 1 if total_semanas <= 26 else 4
    temporada = [{"nombre": nombre_temporada or "Temporada", "fecha_inicio": inicio, "fecha_fin": fin, "objetivo": None}]
    filas = (_barras(temporada, "temp", "Temporada", lambda f, n: f"{f['nombre']} ({n} semanas)")
             + _barras(niveles["macro"], "macro", "Macrociclo",
                     lambda f, n: _recortar(f"{f['nombre']} ({n} sem.)", n, letras))
             + _barras(niveles["meso"], "meso", "Mesociclo",
                       lambda f, n: _recortar(f"{f['nombre']} ({n} sem.)", n, letras))
             + _barras(niveles["micro"], "micro", "Microciclo",
                       lambda f, n: f"S{f['num_semana']}" if f["num_semana"] % cada == 1 or cada == 1 else ""))
    y = alt.Y("fila:N", scale=alt.Scale(domain=FILAS), title=None,
              axis=alt.Axis(minExtent=ANCHO_EJE, maxExtent=ANCHO_EJE, labelLimit=ANCHO_EJE - 8, labelFontWeight="bold",
                            ticks=False, domain=False))
    capas = [_rejilla_semanal(inicio, fin)]
    actual = _semana_actual(inicio, fin)
    if actual is not None:
        capas.append(actual)
    if filas:
        df = pd.DataFrame(filas)
        df = _fechas_texto(df[(df["fin"] > pd.Timestamp(inicio)) & (df["inicio"] <= pd.Timestamp(fin))])
        base = alt.Chart(df)
        tooltip = [alt.Tooltip("fila:N", title="Nivel"), alt.Tooltip("nombre:N", title="Ciclo"),
                   alt.Tooltip("fechas:N", title="Fechas"), alt.Tooltip("objetivo:N", title="Objetivo")]
        capas.append(base.mark_bar(cornerRadius=6, height={"band": 0.72}).encode(
            x=_eje_x(inicio, fin, arriba=True), x2="fin:T", y=y,
            color=alt.Color("tono:N", scale=alt.Scale(domain=list(TONOS), range=list(TONOS.values())), legend=None),
            tooltip=tooltip))
        capas.append(base.mark_text(fontSize=10, fontWeight="bold", color="white").encode(
            x="medio:T", y=y, text="texto:N", tooltip=tooltip).transform_filter("datum.fila != 'Microciclo'"))
        capas.append(base.mark_text(fontSize=9, color="#34434B").encode(
            x="medio:T", y=y, text="texto:N", tooltip=tooltip).transform_filter("datum.fila == 'Microciclo'"))
    comps = [c for c in competiciones if c.get("fecha") and inicio <= c["fecha"] <= fin]
    if comps:
        dc = pd.DataFrame([{"inicio": pd.Timestamp(c["fecha"]), "fila": "Competiciones", "nombre": c["nombre"],
                            "lugar": c.get("lugar") or "Lugar por confirmar", "distancia": c.get("distancia") or "—",
                            "estado": c.get("estado") or "provisional",
                            "fecha_txt": f"{c['fecha']:%d/%m/%Y}"} for c in comps])
        dc = _fechas_texto(dc)
        tip = [alt.Tooltip("nombre:N", title="Competición"), alt.Tooltip("fecha_txt:N", title="Fecha"),
               alt.Tooltip("lugar:N", title="Lugar"), alt.Tooltip("distancia:N", title="Distancia"),
               alt.Tooltip("estado:N", title="Datos")]
        color = alt.Color("estado:N", scale=alt.Scale(domain=list(COLOR_COMPETICION), range=list(COLOR_COMPETICION.values())),
                          legend=alt.Legend(title="Competiciones", orient="bottom", direction="horizontal",
                                            labelExpr="datum.label == 'confirmada' ? 'Confirmada' : 'Provisional'"))
        capas.append(alt.Chart(dc).mark_rule(strokeWidth=1.5, strokeDash=[3, 3], opacity=0.55).encode(
            x="inicio:T", color=color, tooltip=tip))
        capas.append(alt.Chart(dc).mark_point(shape="M0,-1.2L0,1.2M0,-1.2L1.3,-0.65L0,-0.1Z", size=260, filled=True,
                                               strokeWidth=2).encode(x="inicio:T", y=y, color=color, tooltip=tip))
    return alt.layer(*capas).properties(height=250)


def semanas(sesiones: list[dict], inicio: date, fin: date) -> alt.LayerChart:
    """Bloques apilados: actividades planificadas cada semana, por tipo. Encima, nº de sesiones."""
    df = pd.DataFrame(sesiones) if sesiones else pd.DataFrame(columns=["id_sesion", "fecha", "tipo"])
    capas = [_rejilla_semanal(inicio, fin)]
    actual = _semana_actual(inicio, fin)
    if actual is not None:
        capas.append(actual)
    y_axis = alt.Axis(minExtent=ANCHO_EJE, maxExtent=ANCHO_EJE, title=None, tickMinStep=1)
    if not df.empty:
        df["lunes"] = df["fecha"].map(_lunes)
        df["Tipo"] = df["tipo"].map({"agua": "Agua", "gimnasio": "Gimnasio", "carrera": "Carrera"}).fillna("Sin actividades")
        por_tipo = df.groupby(["lunes", "Tipo"]).size().reset_index(name="n")
        por_tipo["inicio"] = por_tipo["lunes"].map(lambda d: pd.Timestamp(d + timedelta(days=1)))
        por_tipo["fin"] = por_tipo["lunes"].map(lambda d: pd.Timestamp(d + timedelta(days=6)))
        ses = df.groupby("lunes")["id_sesion"].nunique().reset_index(name="sesiones")
        tot = df.groupby("lunes").size().reset_index(name="total")
        ses = ses.merge(tot, on="lunes")
        ses["inicio"] = ses["lunes"].map(lambda d: pd.Timestamp(d + timedelta(days=3, hours=12)))
        ses["semana"] = ses["lunes"].map(lambda d: f"{d:%d/%m} – {d + timedelta(days=6):%d/%m}")
        por_tipo["semana"] = por_tipo["lunes"].map(lambda d: f"{d:%d/%m} – {d + timedelta(days=6):%d/%m}")
        por_tipo = _fechas_texto(por_tipo.drop(columns=["lunes"]))
        ses = _fechas_texto(ses.drop(columns=["lunes"]))
        capas.append(alt.Chart(por_tipo).mark_bar().encode(
            x=_eje_x(inicio, fin), x2="fin:T",
            y=alt.Y("sum(n):Q", stack="zero", axis=y_axis, title=None),
            color=alt.Color("Tipo:N", scale=alt.Scale(domain=list(COLOR_TIPO), range=list(COLOR_TIPO.values())),
                            legend=alt.Legend(title="Actividades", orient="bottom", direction="horizontal")),
            order=alt.Order("Tipo:N"),
            tooltip=[alt.Tooltip("semana:N", title="Semana"), alt.Tooltip("Tipo:N"), alt.Tooltip("n:Q", title="Actividades")]))
        capas.append(alt.Chart(ses).mark_text(dy=-8, fontSize=10, fontWeight="bold", color="#34434B").encode(
            x="inicio:T", y="total:Q", text=alt.Text("sesiones:Q"),
            tooltip=[alt.Tooltip("semana:N", title="Semana"), alt.Tooltip("sesiones:Q", title="Sesiones")]))
    else:
        capas.append(alt.Chart(pd.DataFrame({"inicio": [_iso(inicio)], "n": [0]})).mark_point(opacity=0).encode(
            x=_eje_x(inicio, fin), y=alt.Y("n:Q", axis=y_axis)))
    return alt.layer(*capas).properties(height=240)


def rpe(sesiones: list[dict], feedback: dict, inicio: date, fin: date) -> alt.LayerChart:
    """RPE planificado de cada sesión y, si lo hay, el RPE real del deportista."""
    vistas, filas = set(), []
    for s in sesiones:
        if s["id_sesion"] in vistas:
            continue
        vistas.add(s["id_sesion"])
        base = {"inicio": pd.Timestamp(s["fecha"]), "sesion": s["objetivo"], "fecha_txt": f"{s['fecha']:%d/%m/%Y}"}
        if s["rpe_planificado"] is not None:
            filas.append({**base, "Serie": "RPE planificado", "RPE": s["rpe_planificado"]})
        fb = feedback.get(s["id_sesion"])
        if fb:
            filas.append({**base, "Serie": "Mi RPE real", "RPE": fb["rpe_real"]})
    capas = [_rejilla_semanal(inicio, fin)]
    actual = _semana_actual(inicio, fin)
    if actual is not None:
        capas.append(actual)
    y_axis = alt.Axis(minExtent=ANCHO_EJE, maxExtent=ANCHO_EJE, title=None, values=[0, 2, 4, 6, 8, 10])
    df = pd.DataFrame(filas) if filas else pd.DataFrame({"inicio": [pd.Timestamp(inicio)], "RPE": [None], "Serie": ["RPE planificado"],
                                                         "sesion": [""], "fecha_txt": [""]})
    df = _fechas_texto(df)
    series = ["RPE planificado", "Mi RPE real"]
    color = alt.Color("Serie:N", scale=alt.Scale(domain=series, range=["#8A97A0", "#0A6C86"]),
                      legend=alt.Legend(title=None, orient="bottom", direction="horizontal"))
    tip = [alt.Tooltip("fecha_txt:N", title="Fecha"), alt.Tooltip("sesion:N", title="Sesión"),
           alt.Tooltip("Serie:N"), alt.Tooltip("RPE:Q")]
    y = alt.Y("RPE:Q", scale=alt.Scale(domain=[0, 10]), axis=y_axis)
    capas.append(alt.Chart(df).mark_point(filled=True, size=30, opacity=0.8).encode(
        x=_eje_x(inicio, fin), y=y, color=color, tooltip=tip).transform_filter("datum.Serie == 'RPE planificado'"))
    capas.append(alt.Chart(df).mark_line(point=alt.OverlayMarkDef(size=40), strokeWidth=2).encode(
        x="inicio:T", y=y, color=color, tooltip=tip).transform_filter("datum.Serie == 'Mi RPE real'"))
    return alt.layer(*capas).properties(height=230)
