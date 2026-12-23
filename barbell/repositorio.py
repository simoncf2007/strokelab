"""Consultas y escrituras en PostgreSQL (todas parametrizadas).

Cada función recibe una conexión (`conn`) abierta por barbell.db; así quien
llama decide si varias operaciones van juntas en una misma transacción.
Aquí NO se comprueban permisos: eso lo hace barbell.servicios.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import text

from barbell.esquema import CAMPOS_ACTIVIDAD, CAMPOS_REALIZADA, ID_SUBTIPO, TABLA_REALIZA, TABLA_SUBTIPO, TABLAS


def _todas(conn, sql: str, **p) -> list[dict]:
    return [dict(r) for r in conn.execute(text(sql), p).mappings().all()]


def _una(conn, sql: str, **p) -> dict | None:
    r = conn.execute(text(sql), p).mappings().first()
    return dict(r) if r else None


def _valor(conn, sql: str, **p):
    return conn.execute(text(sql), p).scalar()


# ---------------------------------------------------------------------
# DEPORTISTAS
# ---------------------------------------------------------------------
_SEL_DEPORTISTA = """
    select d.*, c.nombre as categoria, c.edad_minima, c.edad_maxima
    from deportista d join categoria c using (id_categoria)
"""


def deportista_por_usuario(conn, user_id: str) -> dict | None:
    return _una(conn, _SEL_DEPORTISTA + " where d.user_id = cast(:u as uuid)", u=user_id)


def deportista(conn, dni: str) -> dict | None:
    return _una(conn, _SEL_DEPORTISTA + " where d.dni = :dni", dni=dni)


def dni_existe(conn, dni: str) -> bool:
    return bool(_valor(conn, "select exists(select 1 from deportista where dni = :dni)", dni=dni))


def crear_deportista(conn, d: dict) -> None:
    conn.execute(text("""
        insert into deportista (dni, user_id, nombre, apellidos, email, sexo, fecha_nacimiento, objetivo, id_categoria)
        values (:dni, cast(:user_id as uuid), :nombre, :apellidos, :email, :sexo, :fecha_nacimiento, :objetivo, :id_categoria)
    """), d)


def actualizar_perfil(conn, dni: str, objetivo) -> None:
    conn.execute(text("update deportista set objetivo = :o where dni = :dni"), {"o": objetivo, "dni": dni})


def cambiar_categoria(conn, dni: str, id_categoria: int) -> None:
    conn.execute(text("update deportista set id_categoria = :c where dni = :dni"), {"c": id_categoria, "dni": dni})


def categorias(conn) -> list[dict]:
    return _todas(conn, "select * from categoria order by edad_minima nulls last, nombre")


# ---------------------------------------------------------------------
# SESIONES Y ACTIVIDADES
# ---------------------------------------------------------------------
def sesiones_categoria(conn, id_categoria: int, desde: date, hasta: date) -> list[dict]:
    return _todas(conn, """
        select * from v_sesion where id_categoria = :c and fecha between :d and :h order by fecha desc, id_sesion
    """, c=id_categoria, d=desde, h=hasta)


def sesion(conn, id_sesion: int) -> dict | None:
    return _una(conn, "select * from v_sesion where id_sesion = :i", i=id_sesion)


def proxima_sesion(conn, id_categoria: int, desde: date) -> dict | None:
    return _una(conn, "select * from v_sesion where id_categoria = :c and fecha >= :d order by fecha, id_sesion limit 1",
                c=id_categoria, d=desde)


def actividades(conn, id_sesion: int) -> list[dict]:
    return _todas(conn, """
        select a.id_actividad, a.tipo,
               ag.id_actividadagua, ag.distancia_estimada_km, ag.ritmo,
               gi.id_actividadgimnasio, gi.ejercicio, gi.repeticiones, gi.porcentaje,
               coalesce(ag.series, gi.series) as series, coalesce(ag.descanso, gi.descanso) as descanso,
               ca.id_actividadcarrera, ca.tiempo_min
        from actividad a
        left join actividad_agua     ag on ag.id_actividad = a.id_actividad
        left join actividad_gimnasio gi on gi.id_actividad = a.id_actividad
        left join actividad_carrera  ca on ca.id_actividad = a.id_actividad
        where a.id_sesion = :s
        order by case a.tipo when 'agua' then 1 when 'carrera' then 2 else 3 end, a.id_actividad
    """, s=id_sesion)


def actividad(conn, id_actividad: int) -> dict | None:
    return _una(conn, "select a.*, s.fecha, v.id_categoria from actividad a join sesion s using (id_sesion) "
                      "join v_sesion v using (id_sesion) where a.id_actividad = :a", a=id_actividad)


def crear_actividad(conn, id_sesion: int, tipo: str, datos: dict) -> int:
    id_act = _valor(conn, "insert into actividad (id_sesion, tipo) values (:s, :t) returning id_actividad", s=id_sesion, t=tipo)
    cols = [c.nombre for c in CAMPOS_ACTIVIDAD[tipo]]
    conn.execute(text(f"insert into {TABLA_SUBTIPO[tipo]} (id_actividad, {', '.join(cols)}) "
                      f"values (:id_actividad, {', '.join(_param(c) for c in cols)})"),
                 {"id_actividad": id_act, **{c: datos.get(c) for c in cols}})
    return id_act


def actualizar_actividad(conn, id_actividad: int, tipo: str, datos: dict) -> None:
    cols = [c.nombre for c in CAMPOS_ACTIVIDAD[tipo]]
    conn.execute(text(f"update {TABLA_SUBTIPO[tipo]} set {', '.join(f'{c} = {_param(c)}' for c in cols)} "
                      "where id_actividad = :id_actividad"),
                 {"id_actividad": id_actividad, **{c: datos.get(c) for c in cols}})


def borrar_actividad(conn, id_actividad: int) -> None:
    conn.execute(text("delete from actividad where id_actividad = :a"), {"a": id_actividad})


def _param(columna: str) -> str:
    return f":{columna}"


# ---------------------------------------------------------------------
# FEEDBACK (realiza) Y DATOS REALES (realiza_agua / realiza_gimnasio / realiza_carrera)
# ---------------------------------------------------------------------
def feedback(conn, dni: str, id_sesion: int) -> dict | None:
    return _una(conn, "select * from realiza where dni = :dni and id_sesion = :s", dni=dni, s=id_sesion)


def guardar_feedback(conn, dni: str, id_sesion: int, v: dict, color: str, indicadores: list[str]) -> None:
    conn.execute(text("""
        insert into realiza (dni, id_sesion, rpe_real, valoracion_fatiga, calidad_sueno, estres, estado,
                             color_estado, indicadores_sobrecarga, notas_recuperacion)
        values (:dni, :s, :rpe_real, :valoracion_fatiga, :calidad_sueno, :estres, :estado, :color, :ind, :notas)
        on conflict (dni, id_sesion) do update set
            rpe_real = excluded.rpe_real, valoracion_fatiga = excluded.valoracion_fatiga,
            calidad_sueno = excluded.calidad_sueno, estres = excluded.estres, estado = excluded.estado,
            color_estado = excluded.color_estado, indicadores_sobrecarga = excluded.indicadores_sobrecarga,
            notas_recuperacion = excluded.notas_recuperacion, actualizado_en = now()
    """), {"dni": dni, "s": id_sesion, "rpe_real": v["rpe_real"], "valoracion_fatiga": v["valoracion_fatiga"],
           "calidad_sueno": v["calidad_sueno"], "estres": v["estres"], "estado": v["estado"],
           "color": color, "ind": list(indicadores), "notas": v.get("notas_recuperacion")})


def feedback_por_sesion(conn, dni: str, desde: date, hasta: date) -> dict[int, dict]:
    filas = _todas(conn, """
        select r.id_sesion, r.color_estado, r.rpe_real from realiza r join sesion s using (id_sesion)
        where r.dni = :dni and s.fecha between :d and :h
    """, dni=dni, d=desde, h=hasta)
    return {f["id_sesion"]: f for f in filas}


def ultimo_feedback(conn, dni: str) -> dict | None:
    return _una(conn, """
        select r.*, s.fecha, s.rpe_planificado, s.duracion, s.objetivo
        from realiza r join sesion s using (id_sesion) where r.dni = :dni
        order by s.fecha desc, r.actualizado_en desc limit 1
    """, dni=dni)


def historial_feedback(conn, dni: str, limite: int = 20) -> list[dict]:
    return _todas(conn, """
        select r.*, s.fecha, s.rpe_planificado, s.duracion, s.objetivo
        from realiza r join sesion s using (id_sesion) where r.dni = :dni
        order by s.fecha desc limit :l
    """, dni=dni, l=limite)


def carga(conn, dni: str, desde: date, hasta: date) -> int:
    return int(_valor(conn, """
        select coalesce(sum(r.rpe_real * s.duracion), 0) from realiza r join sesion s using (id_sesion)
        where r.dni = :dni and s.fecha between :d and :h
    """, dni=dni, d=desde, h=hasta) or 0)


def sesiones_sin_feedback(conn, dni: str, id_categoria: int, desde: date, hasta: date) -> list[dict]:
    return _todas(conn, """
        select v.* from v_sesion v
        where v.id_categoria = :c and v.fecha between :d and :h
          and not exists (select 1 from realiza r where r.id_sesion = v.id_sesion and r.dni = :dni)
        order by v.fecha
    """, c=id_categoria, d=desde, h=hasta, dni=dni)


_SEL_REALIZADAS = """
    select a.id_actividad, a.id_sesion, 'agua' as tipo, r.dni, r.distancia_km, r.velocidad_media, r.velocidad_punta,
           r.cadencia_palada_media, r.cadencia_palada_punta, r.datos_gps,
           null::numeric as peso_kg, null::text as ritmo
    from realiza_agua r join actividad_agua x using (id_actividadagua) join actividad a using (id_actividad)
    union all
    select a.id_actividad, a.id_sesion, 'gimnasio', r.dni, null, null, null, null, null, null, r.peso_kg, null
    from realiza_gimnasio r join actividad_gimnasio x using (id_actividadgimnasio) join actividad a using (id_actividad)
    union all
    select a.id_actividad, a.id_sesion, 'carrera', r.dni, r.distancia_km, null, null, null, null, null, null, r.ritmo
    from realiza_carrera r join actividad_carrera x using (id_actividadcarrera) join actividad a using (id_actividad)
"""


def realizadas(conn, dni: str, id_sesion: int) -> dict[int, dict]:
    filas = _todas(conn, f"select * from ({_SEL_REALIZADAS}) t where t.dni = :dni and t.id_sesion = :s", dni=dni, s=id_sesion)
    return {f["id_actividad"]: f for f in filas}


def realizada(conn, dni: str, id_actividad: int) -> dict | None:
    return _una(conn, f"select * from ({_SEL_REALIZADAS}) t where t.dni = :dni and t.id_actividad = :a", dni=dni, a=id_actividad)


def guardar_realizada(conn, dni: str, id_actividad: int, tipo: str, datos: dict, datos_gps: str | None) -> None:
    """Deportista «realiza» la actividad de ese tipo: inserta o corrige sus datos reales."""
    tabla, id_sub = TABLA_REALIZA[tipo], ID_SUBTIPO[tipo]
    cols = [c.nombre for c in CAMPOS_REALIZADA[tipo]]
    extra_col, extra_val, extra_set = "", "", ""
    if tipo == "agua":
        extra_col, extra_val = ", datos_gps", ", :gps"
        extra_set = f", datos_gps = coalesce(excluded.datos_gps, {tabla}.datos_gps)"
    conn.execute(text(f"""
        insert into {tabla} (dni, {id_sub}, {', '.join(cols)}{extra_col})
        select :dni, x.{id_sub}, {', '.join(_param(c) for c in cols)}{extra_val}
        from {TABLA_SUBTIPO[tipo]} x where x.id_actividad = :a
        on conflict (dni, {id_sub}) do update set {', '.join(f'{c} = excluded.{c}' for c in cols)}{extra_set}
    """), {"dni": dni, "a": id_actividad, "gps": datos_gps, **{c: datos.get(c) for c in cols}})


# ---------------------------------------------------------------------
# GRUPO (panel del entrenador)
# ---------------------------------------------------------------------
def grupo(conn, desde: date) -> list[dict]:
    """Cada deportista con su último feedback desde `desde` (o nada)."""
    return _todas(conn, """
        select d.dni, d.nombre, d.apellidos, d.sexo, d.id_categoria, c.nombre as categoria,
               u.fecha, u.rpe_real, u.rpe_planificado, u.color_estado, u.indicadores_sobrecarga, u.objetivo
        from deportista d join categoria c using (id_categoria)
        left join lateral (
            select s.fecha, r.rpe_real, s.rpe_planificado, r.color_estado, r.indicadores_sobrecarga, s.objetivo
            from realiza r join sesion s using (id_sesion)
            where r.dni = d.dni and s.fecha >= :desde
            order by s.fecha desc, r.actualizado_en desc limit 1
        ) u on true
        order by d.apellidos, d.nombre
    """, desde=desde)


def feedbacks_desde(conn, desde: date) -> list[dict]:
    """Feedbacks de todos los deportistas desde una fecha (más nuevo primero)."""
    return _todas(conn, """
        select r.dni, s.fecha, r.color_estado, r.rpe_real, s.rpe_planificado, r.valoracion_fatiga, r.calidad_sueno
        from realiza r join sesion s using (id_sesion) where s.fecha >= :d
        order by r.dni, s.fecha desc, r.actualizado_en desc
    """, d=desde)


def cargas_diarias(conn, desde: date, hasta: date, dni: str | None = None) -> list[dict]:
    """Carga (RPE real × minutos) de cada deportista y día."""
    return _todas(conn, """
        select r.dni, s.fecha, sum(r.rpe_real * coalesce(s.duracion, 0))::int as carga
        from realiza r join sesion s using (id_sesion)
        where s.fecha between :d and :h and (cast(:dni as text) is null or r.dni = :dni)
        group by r.dni, s.fecha
    """, d=desde, h=hasta, dni=dni)


def pendientes_por_deportista(conn, desde: date, hasta: date) -> dict[str, int]:
    """Nº de sesiones de su categoría sin feedback entre dos fechas, por deportista."""
    filas = _todas(conn, """
        select d.dni, count(*)::int as n
        from deportista d join sesion s on s.id_categoria = d.id_categoria
        where s.fecha between :d and :h
          and not exists (select 1 from realiza r where r.id_sesion = s.id_sesion and r.dni = d.dni)
        group by d.dni
    """, d=desde, h=hasta)
    return {f["dni"]: f["n"] for f in filas}


def sesiones_del_dia(conn, dia: date) -> list[dict]:
    return _todas(conn, "select * from v_sesion where fecha = :d order by categoria", d=dia)


# ---------------------------------------------------------------------
# PERIODO MENSTRUAL (siempre filtrado por el DNI del propio usuario)
# ---------------------------------------------------------------------
def periodos(conn, dni: str, limite: int = 24) -> list[dict]:
    return _todas(conn, "select * from periodo_menstrual where dni = :dni order by fecha_inicio desc limit :l", dni=dni, l=limite)


def crear_periodo(conn, dni: str, inicio: date, fin: date | None) -> None:
    conn.execute(text("""
        insert into periodo_menstrual (dni, fecha_inicio, fecha_fin) values (:dni, :i, :f)
        on conflict (dni, fecha_inicio) do update set fecha_fin = excluded.fecha_fin
    """), {"dni": dni, "i": inicio, "f": fin})


def cerrar_periodo(conn, dni: str, id_periodo: int, fin: date) -> int:
    return conn.execute(text("update periodo_menstrual set fecha_fin = :f where id_periodo = :p and dni = :dni and fecha_inicio <= :f"),
                        {"f": fin, "p": id_periodo, "dni": dni}).rowcount


def borrar_periodo(conn, dni: str, id_periodo: int) -> int:
    return conn.execute(text("delete from periodo_menstrual where id_periodo = :p and dni = :dni"),
                        {"p": id_periodo, "dni": dni}).rowcount


# ---------------------------------------------------------------------
# TEMPORADA
# ---------------------------------------------------------------------
def temporadas_categoria(conn, id_categoria: int) -> list[dict]:
    return _todas(conn, """
        select t.* from temporada t join categoria_temporada ct using (id_temporada)
        where ct.id_categoria = :c order by t.fecha_inicio desc
    """, c=id_categoria)


def ciclos_categoria(conn, id_categoria: int) -> list[dict]:
    """Filas macro → meso → micro de la categoría (con huecos si un nivel aún no tiene ciclos).

    Macro, meso y microciclos dependen de la categoría; se ordenan unos dentro
    de otros por sus fechas (el mesociclo que empieza dentro del macrociclo, etc.).
    """
    return _todas(conn, """
        select ma.id_macrociclo, ma.nombre as macro, ma.objetivo as macro_objetivo,
               ma.fecha_inicio as macro_inicio, ma.fecha_fin as macro_fin,
               me.id_mesociclo, me.nombre as meso, me.objetivo as meso_objetivo,
               me.fecha_inicio as meso_inicio, me.fecha_fin as meso_fin,
               mi.id_microciclo, mi.num_semana, mi.fecha_inicio as micro_inicio, mi.fecha_fin as micro_fin
        from macrociclo ma
        left join mesociclo me on me.id_categoria = ma.id_categoria
             and me.fecha_inicio between ma.fecha_inicio and ma.fecha_fin
        left join microciclo mi on mi.id_categoria = me.id_categoria
             and mi.fecha_inicio between me.fecha_inicio and me.fecha_fin
        where ma.id_categoria = :c
        order by ma.fecha_inicio, me.fecha_inicio, mi.fecha_inicio
    """, c=id_categoria)


def ciclos_por_nivel(conn, id_categoria: int) -> dict[str, list[dict]]:
    """Macro, meso y microciclos de la categoría, cada nivel por separado (para la línea de tiempo)."""
    return {
        "macro": _todas(conn, "select * from macrociclo where id_categoria = :c order by fecha_inicio", c=id_categoria),
        "meso": _todas(conn, "select * from mesociclo where id_categoria = :c order by fecha_inicio", c=id_categoria),
        "micro": _todas(conn, "select * from microciclo where id_categoria = :c order by fecha_inicio", c=id_categoria),
    }


def sesiones_con_actividades(conn, id_categoria: int, desde: date, hasta: date) -> list[dict]:
    """Una fila por actividad planificada (o por sesión si no tiene actividades), para resumir por semanas."""
    return _todas(conn, """
        select s.id_sesion, s.fecha, s.objetivo, s.rpe_planificado, s.duracion, a.tipo
        from sesion s left join actividad a using (id_sesion)
        where s.id_categoria = :c and s.fecha between :d and :h
        order by s.fecha, s.id_sesion
    """, c=id_categoria, d=desde, h=hasta)


def competiciones(conn, ids_temporada: list[int]) -> list[dict]:
    if not ids_temporada:
        return []
    return _todas(conn, "select * from competicion where id_temporada = any(:ids) order by fecha nulls last, nombre",
                  ids=list(ids_temporada))


# ---------------------------------------------------------------------
# PLANIFICACIÓN GENÉRICA (tablas de barbell.esquema)
# ---------------------------------------------------------------------
def listar(conn, tabla: str, filtro: int | None = None) -> list[dict]:
    consulta = TABLAS[tabla].consulta
    return _todas(conn, consulta, filtro=filtro) if ":filtro" in consulta else _todas(conn, consulta)


def insertar(conn, tabla: str, datos: dict) -> None:
    t = TABLAS[tabla]
    cols = [c.nombre for c in t.campos]
    conn.execute(text(f"insert into {t.nombre} ({', '.join(cols)}) values ({', '.join(':' + c for c in cols)})"),
                 {c: datos.get(c) for c in cols})


def actualizar(conn, tabla: str, claves: dict, datos: dict) -> int:
    t = TABLAS[tabla]
    cols = [c.nombre for c in t.campos]
    donde = " and ".join(f"{k} = :pk_{k}" for k in t.pk)
    return conn.execute(text(f"update {t.nombre} set {', '.join(f'{c} = :{c}' for c in cols)} where {donde}"),
                        {**{c: datos.get(c) for c in cols}, **{f"pk_{k}": claves[k] for k in t.pk}}).rowcount


def borrar(conn, tabla: str, claves: dict) -> int:
    t = TABLAS[tabla]
    donde = " and ".join(f"{k} = :pk_{k}" for k in t.pk)
    return conn.execute(text(f"delete from {t.nombre} where {donde}"), {f"pk_{k}": claves[k] for k in t.pk}).rowcount


def dependientes(conn, tabla: str, claves: dict) -> dict[str, int]:
    """Cuántos registros se borrarían en cascada (para avisar antes de borrar)."""
    consultas = {
        "categoria": [("deportistas", "select count(*) from deportista where id_categoria = :k"),
                      ("macrociclos", "select count(*) from macrociclo where id_categoria = :k"),
                      ("mesociclos", "select count(*) from mesociclo where id_categoria = :k"),
                      ("microciclos", "select count(*) from microciclo where id_categoria = :k"),
                      ("sesiones", "select count(*) from sesion where id_categoria = :k")],
        "temporada": [("competiciones", "select count(*) from competicion where id_temporada = :k")],
        "sesion": [("actividades", "select count(*) from actividad where id_sesion = :k"),
                   ("feedbacks de deportistas", "select count(*) from realiza where id_sesion = :k")],
    }.get(tabla, [])
    clave = claves[TABLAS[tabla].pk[0]]
    return {nombre: int(_valor(conn, sql, k=clave)) for nombre, sql in consultas}


def mesociclo_con_temporada(conn, id_mesociclo: int) -> dict | None:
    """Mesociclo + fecha de inicio de la temporada de su categoría que lo contiene (o del propio mesociclo)."""
    return _una(conn, """
        select me.*, coalesce(
            (select t.fecha_inicio from temporada t join categoria_temporada ct using (id_temporada)
             where ct.id_categoria = me.id_categoria and me.fecha_inicio between t.fecha_inicio and t.fecha_fin
             order by t.fecha_inicio desc limit 1),
            me.fecha_inicio) as inicio_temporada
        from mesociclo me where me.id_mesociclo = :m
    """, m=id_mesociclo)


def crear_microciclo_si_no_existe(conn, id_categoria: int, num: int, inicio: date, fin: date) -> int:
    return conn.execute(text("""
        insert into microciclo (num_semana, fecha_inicio, fecha_fin, id_categoria) values (:n, :i, :f, :c)
        on conflict (id_categoria, fecha_inicio) do nothing
    """), {"n": num, "i": inicio, "f": fin, "c": id_categoria}).rowcount


# ---------------------------------------------------------------------
# IMPORTACIÓN
# ---------------------------------------------------------------------
def existe_sesion(conn, id_categoria: int, dia: date, objetivo: str) -> bool:
    return bool(_valor(conn, "select exists(select 1 from sesion where id_categoria = :c and fecha = :d and objetivo = :o)",
                       c=id_categoria, d=dia, o=objetivo))


def insertar_sesion_si_no_existe(conn, id_categoria: int, d: dict) -> int:
    return conn.execute(text("""
        insert into sesion (fecha, objetivo, rpe_planificado, duracion, id_categoria)
        values (:fecha, :objetivo, :rpe_planificado, :duracion, :c)
        on conflict (id_categoria, fecha, objetivo) do nothing
    """), {**{k: d.get(k) for k in ("fecha", "objetivo", "rpe_planificado", "duracion")}, "c": id_categoria}).rowcount


# ---------------------------------------------------------------------
# CONEXIÓN CON GARMIN (los tokens solo los lee el servidor)
# ---------------------------------------------------------------------
def deportista_por_usuario(conn, user_id: str) -> dict | None:
    return _una(conn, "select dni, nombre from deportista where user_id = cast(:u as uuid)", u=user_id)


def conexion_garmin(conn, dni: str) -> dict | None:
    return _una(conn, "select * from conexion_garmin where dni = :dni", dni=dni)


def dni_de_usuario_garmin(conn, id_usuario_garmin: str) -> str | None:
    return _valor(conn, "select dni from conexion_garmin where id_usuario_garmin = :g", g=id_usuario_garmin)


def guardar_conexion_garmin(conn, dni: str, id_usuario_garmin: str, t: dict, permisos: list[str]) -> None:
    conn.execute(text("""
        insert into conexion_garmin (dni, id_usuario_garmin, token_acceso, token_refresco, caduca_acceso, caduca_refresco, permisos)
        values (:dni, :g, :ta, :tr, :ca, :cr, cast(:p as text[]))
        on conflict (dni) do update set id_usuario_garmin = excluded.id_usuario_garmin, token_acceso = excluded.token_acceso,
            token_refresco = excluded.token_refresco, caduca_acceso = excluded.caduca_acceso,
            caduca_refresco = excluded.caduca_refresco, permisos = excluded.permisos, fecha_conexion = now()
    """), {"dni": dni, "g": id_usuario_garmin, "ta": t["token_acceso"], "tr": t["token_refresco"],
           "ca": t["caduca_acceso"], "cr": t["caduca_refresco"], "p": "{" + ",".join(permisos) + "}"})


def actualizar_tokens_garmin(conn, dni: str, t: dict) -> None:
    conn.execute(text("""
        update conexion_garmin set token_acceso = :ta, token_refresco = :tr, caduca_acceso = :ca, caduca_refresco = :cr
        where dni = :dni
    """), {"dni": dni, "ta": t["token_acceso"], "tr": t["token_refresco"], "ca": t["caduca_acceso"], "cr": t["caduca_refresco"]})


def borrar_conexion_garmin(conn, dni: str) -> None:
    conn.execute(text("delete from conexion_garmin where dni = :dni"), {"dni": dni})


def importadas_garmin(conn, dni: str, limite: int = 10) -> list[dict]:
    """Últimas actividades que han llegado desde Garmin."""
    return _todas(conn, """
        select s.fecha, a.tipo, s.objetivo from (
            select id_actividadagua as idx, 'agua' as t from realiza_agua where dni = :dni and id_actividad_garmin is not null
            union all select id_actividadgimnasio, 'gimnasio' from realiza_gimnasio where dni = :dni and id_actividad_garmin is not null
            union all select id_actividadcarrera, 'carrera' from realiza_carrera where dni = :dni and id_actividad_garmin is not null
        ) r
        join actividad a on a.id_actividad = case r.t
            when 'agua' then (select id_actividad from actividad_agua where id_actividadagua = r.idx)
            when 'gimnasio' then (select id_actividad from actividad_gimnasio where id_actividadgimnasio = r.idx)
            else (select id_actividad from actividad_carrera where id_actividadcarrera = r.idx) end
        join sesion s using (id_sesion)
        order by s.fecha desc limit :l
    """, dni=dni, l=limite)
