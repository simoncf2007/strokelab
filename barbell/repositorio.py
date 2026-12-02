"""Consultas y escrituras en PostgreSQL (todas parametrizadas).

Cada función recibe una conexión (`conn`) abierta por barbell.db; así quien
llama decide si varias operaciones van juntas en una misma transacción.
Aquí NO se comprueban permisos: eso lo hace barbell.servicios.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import text

from barbell.esquema import CAMPOS_ACTIVIDAD, CAMPOS_REALIZADA, TABLA_SUBTIPO, TABLAS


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
        insert into deportista (dni, user_id, nombre, apellidos, email, sexo, fecha_nacimiento, peso, altura, objetivo, id_categoria)
        values (:dni, cast(:user_id as uuid), :nombre, :apellidos, :email, :sexo, :fecha_nacimiento, :peso, :altura, :objetivo, :id_categoria)
    """), d)


def actualizar_perfil(conn, dni: str, peso, altura, objetivo) -> None:
    conn.execute(text("update deportista set peso = :p, altura = :a, objetivo = :o where dni = :dni"),
                 {"p": peso, "a": altura, "o": objetivo, "dni": dni})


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
               ag.distancia_km as agua_distancia_km, ag.tiempo, ag.velocidad_media, ag.velocidad_punta,
               ag.cadencia_palada_media, ag.cadencia_palada_punta,
               gi.ejercicio, gi.series, gi.repeticiones, gi.descanso, gi.peso_kg,
               ca.tiempo_min, ca.distancia_km as carrera_distancia_km, ca.ritmo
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
    return f"cast(:{columna} as interval)" if columna == "tiempo" else f":{columna}"


# ---------------------------------------------------------------------
# FEEDBACK (realiza) Y DATOS REALES (actividad_realizada)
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
        select r.*, s.fecha, s.rpe_planificado, s.duracion, s.foco_objetivo
        from realiza r join sesion s using (id_sesion) where r.dni = :dni
        order by s.fecha desc, r.actualizado_en desc limit 1
    """, dni=dni)


def historial_feedback(conn, dni: str, limite: int = 20) -> list[dict]:
    return _todas(conn, """
        select r.*, s.fecha, s.rpe_planificado, s.duracion, s.foco_objetivo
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


def realizadas(conn, dni: str, id_sesion: int) -> dict[int, dict]:
    filas = _todas(conn, """
        select ar.* from actividad_realizada ar join actividad a using (id_actividad)
        where ar.dni = :dni and a.id_sesion = :s
    """, dni=dni, s=id_sesion)
    return {f["id_actividad"]: f for f in filas}


def realizada(conn, dni: str, id_actividad: int) -> dict | None:
    return _una(conn, "select * from actividad_realizada where dni = :dni and id_actividad = :a", dni=dni, a=id_actividad)


def guardar_realizada(conn, dni: str, id_actividad: int, tipo: str, datos: dict, archivo_gps: str | None, origen: str) -> None:
    cols = [c.nombre for c in CAMPOS_REALIZADA[tipo]]
    valores = {c: datos.get(c) for c in cols}
    asignar = ", ".join(f"{c} = excluded.{c}" for c in cols)
    conn.execute(text(f"""
        insert into actividad_realizada (dni, id_actividad, origen, archivo_gps, {', '.join(cols)})
        values (:dni, :a, :origen, :gps, {', '.join(_param(c) for c in cols)})
        on conflict (dni, id_actividad) do update set {asignar}, origen = excluded.origen,
            archivo_gps = coalesce(excluded.archivo_gps, actividad_realizada.archivo_gps), registrado_en = now()
    """), {"dni": dni, "a": id_actividad, "origen": origen, "gps": archivo_gps, **valores})


# ---------------------------------------------------------------------
# GRUPO (panel del entrenador)
# ---------------------------------------------------------------------
def grupo(conn, desde: date) -> list[dict]:
    """Cada deportista con su último feedback desde `desde` (o nada)."""
    return _todas(conn, """
        select d.dni, d.nombre, d.apellidos, d.sexo, d.id_categoria, c.nombre as categoria,
               u.fecha, u.rpe_real, u.rpe_planificado, u.color_estado, u.indicadores_sobrecarga, u.foco_objetivo
        from deportista d join categoria c using (id_categoria)
        left join lateral (
            select s.fecha, r.rpe_real, s.rpe_planificado, r.color_estado, r.indicadores_sobrecarga, s.foco_objetivo
            from realiza r join sesion s using (id_sesion)
            where r.dni = d.dni and s.fecha >= :desde
            order by s.fecha desc, r.actualizado_en desc limit 1
        ) u on true
        order by d.apellidos, d.nombre
    """, desde=desde)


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
    """Filas macro → meso → micro (con huecos si un nivel aún no tiene hijos)."""
    return _todas(conn, """
        select ma.id_macrociclo, ma.nombre as macro, ma.objetivo as macro_objetivo,
               ma.fecha_inicio as macro_inicio, ma.fecha_fin as macro_fin,
               me.id_mesociclo, me.nombre as meso, me.objetivo as meso_objetivo,
               me.fecha_inicio as meso_inicio, me.fecha_fin as meso_fin,
               mi.id_microciclo, mi.num_semana, mi.fecha_inicio as micro_inicio, mi.fecha_fin as micro_fin
        from macrociclo ma
        left join mesociclo me on me.id_macrociclo = ma.id_macrociclo
        left join microciclo mi on mi.id_mesociclo = me.id_mesociclo
        where ma.id_categoria = :c
        order by ma.fecha_inicio, me.fecha_inicio, mi.fecha_inicio
    """, c=id_categoria)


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
                      ("macrociclos", "select count(*) from macrociclo where id_categoria = :k")],
        "temporada": [("competiciones", "select count(*) from competicion where id_temporada = :k")],
        "macrociclo": [("mesociclos", "select count(*) from mesociclo where id_macrociclo = :k")],
        "mesociclo": [("microciclos", "select count(*) from microciclo where id_mesociclo = :k")],
        "microciclo": [("sesiones", "select count(*) from sesion where id_microciclo = :k")],
        "sesion": [("actividades", "select count(*) from actividad where id_sesion = :k"),
                   ("feedbacks de deportistas", "select count(*) from realiza where id_sesion = :k")],
    }.get(tabla, [])
    clave = claves[TABLAS[tabla].pk[0]]
    return {nombre: int(_valor(conn, sql, k=clave)) for nombre, sql in consultas}


def mesociclo_con_temporada(conn, id_mesociclo: int) -> dict | None:
    """Mesociclo + fecha de inicio de la temporada de su categoría que lo contiene (o del macrociclo)."""
    return _una(conn, """
        select me.*, coalesce(
            (select t.fecha_inicio from temporada t join categoria_temporada ct using (id_temporada)
             where ct.id_categoria = ma.id_categoria and me.fecha_inicio between t.fecha_inicio and t.fecha_fin
             order by t.fecha_inicio desc limit 1),
            ma.fecha_inicio) as inicio_temporada
        from mesociclo me join macrociclo ma using (id_macrociclo) where me.id_mesociclo = :m
    """, m=id_mesociclo)


def crear_microciclo_si_no_existe(conn, id_mesociclo: int, num: int, inicio: date, fin: date) -> int:
    return conn.execute(text("""
        insert into microciclo (num_semana, fecha_inicio, fecha_fin, id_mesociclo) values (:n, :i, :f, :m)
        on conflict (id_mesociclo, num_semana) do nothing
    """), {"n": num, "i": inicio, "f": fin, "m": id_mesociclo}).rowcount


# ---------------------------------------------------------------------
# IMPORTACIÓN
# ---------------------------------------------------------------------
def buscar_microciclo(conn, id_categoria: int, dia: date) -> int | None:
    return _valor(conn, """
        select mi.id_microciclo from microciclo mi join mesociclo me using (id_mesociclo)
        join macrociclo ma using (id_macrociclo)
        where ma.id_categoria = :c and :d between mi.fecha_inicio and mi.fecha_fin
        order by mi.fecha_inicio limit 1
    """, c=id_categoria, d=dia)


def existe_sesion(conn, id_microciclo: int, dia: date, foco: str) -> bool:
    return bool(_valor(conn, "select exists(select 1 from sesion where id_microciclo = :m and fecha = :d and foco_objetivo = :f)",
                       m=id_microciclo, d=dia, f=foco))


def insertar_sesion_si_no_existe(conn, id_microciclo: int, d: dict) -> int:
    return conn.execute(text("""
        insert into sesion (fecha, foco_objetivo, rpe_planificado, duracion, comentarios, id_microciclo)
        values (:fecha, :foco_objetivo, :rpe_planificado, :duracion, :comentarios, :m)
        on conflict (id_microciclo, fecha, foco_objetivo) do nothing
    """), {**{k: d.get(k) for k in ("fecha", "foco_objetivo", "rpe_planificado", "duracion", "comentarios")}, "m": id_microciclo}).rowcount
