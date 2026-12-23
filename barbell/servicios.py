"""Operaciones de la app: comprueban PERMISOS en el servidor, aplican las
REGLAS de negocio y abren las TRANSACCIONES. La interfaz solo llama a esto.

Un deportista solo puede leer la planificación de su categoría y modificar
sus propios datos (el DNI siempre sale de su sesión, nunca del formulario).
El entrenador puede leer todo y modificar la planificación.
"""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timedelta, timezone

from barbell import db, garmin, importacion, reglas, repositorio as repo, supabase_http as sh
from barbell.auth import ErrorPermiso, Usuario, exigir
from barbell.esquema import CAMPOS_ACTIVIDAD, CAMPOS_REALIZADA, TABLAS, Campo
from barbell.reglas import ErrorValidacion

EXTENSIONES_GPS = {".gpx": "application/gpx+xml", ".fit": "application/octet-stream", ".tcx": "application/xml", ".csv": "text/csv"}
TAM_MAX_GPS = 10 * 1024 * 1024


# ---------------------------------------------------------------------
# Utilidades de validación de formularios
# ---------------------------------------------------------------------
def limpiar_campos(campos: tuple[Campo, ...], datos: dict) -> dict:
    """Comprueba obligatorios y rangos, y convierte tipos. Lanza ErrorValidacion."""
    limpio = {}
    for c in campos:
        v = datos.get(c.nombre)
        if isinstance(v, str):
            v = v.strip() or None
        if v is None:
            if c.obligatorio:
                raise ErrorValidacion(f"Falta «{c.etiqueta}».")
            limpio[c.nombre] = None
            continue
        if c.tipo == "intervalo":
            v = reglas.tiempo_a_texto_intervalo(v)
        elif c.tipo in ("entero", "decimal", "ref"):
            try:
                v = int(v) if c.tipo in ("entero", "ref") else float(str(v).replace(",", "."))
            except ValueError:
                raise ErrorValidacion(f"«{c.etiqueta}» debe ser un número.") from None
            if c.minimo is not None and v < c.minimo or c.maximo is not None and v > c.maximo:
                raise ErrorValidacion(f"«{c.etiqueta}» debe estar entre {c.minimo} y {c.maximo if c.maximo is not None else '∞'}.")
        elif c.tipo == "opciones" and v not in c.opciones:
            raise ErrorValidacion(f"«{c.etiqueta}» no es válido.")
        limpio[c.nombre] = v
    if limpio.get("fecha_inicio") and limpio.get("fecha_fin"):
        reglas.validar_fechas(limpio["fecha_inicio"], limpio["fecha_fin"], "Las fechas")
    if limpio.get("edad_minima") is not None and limpio.get("edad_maxima") is not None and limpio["edad_minima"] > limpio["edad_maxima"]:
        raise ErrorValidacion("La edad mínima no puede ser mayor que la máxima.")
    return limpio


def _sesion_visible(conn, u: Usuario, id_sesion: int) -> dict:
    s = repo.sesion(conn, id_sesion)
    if s is None:
        raise ErrorValidacion("Esa sesión no existe (puede que el entrenador la haya borrado).")
    if u.rol == "deportista" and s["id_categoria"] != u.deportista["id_categoria"]:
        raise ErrorPermiso("Esa sesión no es de tu categoría.")
    return s


# ---------------------------------------------------------------------
# PERFIL DEL DEPORTISTA
# ---------------------------------------------------------------------
def categorias() -> list[dict]:
    with db.lectura() as conn:
        return repo.categorias(conn)


def completar_perfil(u: Usuario, datos: dict) -> None:
    exigir(u, "pendiente")
    dni = reglas.normalizar_dni(datos.get("dni", ""))
    for campo, nombre in (("nombre", "el nombre"), ("apellidos", "los apellidos")):
        if not (datos.get(campo) or "").strip():
            raise ErrorValidacion(f"Falta {nombre}.")
    if datos.get("sexo") not in ("mujer", "hombre"):
        raise ErrorValidacion("Indica el sexo.")
    fn = datos.get("fecha_nacimiento")
    if not fn or fn >= date.today():
        raise ErrorValidacion("La fecha de nacimiento no es válida.")
    if not datos.get("id_categoria"):
        raise ErrorValidacion("Elige tu categoría.")
    with db.transaccion() as conn:
        if repo.dni_existe(conn, dni):
            raise ErrorValidacion("Ese DNI ya está registrado con otra cuenta. Si es el tuyo, habla con tu entrenador.")
        repo.crear_deportista(conn, {
            "dni": dni, "user_id": u.id, "email": u.email,
            "nombre": datos["nombre"].strip(), "apellidos": datos["apellidos"].strip(),
            "sexo": datos["sexo"], "fecha_nacimiento": fn,
            "objetivo": (datos.get("objetivo") or "").strip() or None,
            "id_categoria": int(datos["id_categoria"]),
        })


def actualizar_mi_perfil(u: Usuario, objetivo) -> None:
    exigir(u, "deportista")
    with db.transaccion() as conn:
        repo.actualizar_perfil(conn, u.dni, (objetivo or "").strip() or None)


# ---------------------------------------------------------------------
# SESIONES, FEEDBACK Y DATOS REALES (deportista)
# ---------------------------------------------------------------------
def inicio_deportista(u: Usuario) -> dict:
    exigir(u, "deportista")
    hoy = date.today()
    with db.lectura() as conn:
        prox = repo.proxima_sesion(conn, u.deportista["id_categoria"], hoy)
        return {
            "ultimo": repo.ultimo_feedback(conn, u.dni),
            "proxima": prox,
            "actividades": repo.actividades(conn, prox["id_sesion"]) if prox else [],
            "feedback_proxima": repo.feedback(conn, u.dni, prox["id_sesion"]) if prox else None,
            "realizadas_proxima": repo.realizadas(conn, u.dni, prox["id_sesion"]) if prox else {},
            "pendientes": repo.sesiones_sin_feedback(conn, u.dni, u.deportista["id_categoria"], hoy - timedelta(days=7), hoy),
            "carga_7d": repo.carga(conn, u.dni, hoy - timedelta(days=6), hoy),
        }


def mis_sesiones(u: Usuario, desde: date, hasta: date) -> tuple[list[dict], dict]:
    exigir(u, "deportista")
    with db.lectura() as conn:
        return (repo.sesiones_categoria(conn, u.deportista["id_categoria"], desde, hasta),
                repo.feedback_por_sesion(conn, u.dni, desde, hasta))


def detalle_sesion(u: Usuario, id_sesion: int) -> dict:
    exigir(u, "deportista", "entrenador")
    with db.lectura() as conn:
        s = _sesion_visible(conn, u, id_sesion)
        return {
            "sesion": s,
            "actividades": repo.actividades(conn, id_sesion),
            "feedback": repo.feedback(conn, u.dni, id_sesion) if u.dni else None,
            "realizadas": repo.realizadas(conn, u.dni, id_sesion) if u.dni else {},
        }


def guardar_feedback(u: Usuario, id_sesion: int, valores: dict) -> reglas.Semaforo:
    exigir(u, "deportista")
    with db.transaccion() as conn:
        s = _sesion_visible(conn, u, id_sesion)
        if s["fecha"] > date.today():
            raise ErrorValidacion("Aún no puedes enviar el feedback de una sesión futura.")
        sem = reglas.calcular_semaforo(valores["rpe_real"], s["rpe_planificado"], valores["valoracion_fatiga"],
                                       valores["calidad_sueno"], valores["estres"], valores["estado"])
        valores = {**valores, "notas_recuperacion": (valores.get("notas_recuperacion") or "").strip() or None}
        repo.guardar_feedback(conn, u.dni, id_sesion, valores, sem.color, sem.indicadores)
    return sem


def sesion_como_planificada(u: Usuario, id_sesion: int) -> int:
    """«La hice tal cual estaba planificada»: registra como realizadas, con los datos del plan,
    las actividades de la sesión que aún no tienen datos reales. Devuelve cuántas registra."""
    exigir(u, "deportista")
    n = 0
    with db.transaccion() as conn:
        s = _sesion_visible(conn, u, id_sesion)
        if s["fecha"] > date.today():
            raise ErrorValidacion("Aún no puedes registrar una sesión futura.")
        hechas = repo.realizadas(conn, u.dni, id_sesion)
        for a in repo.actividades(conn, id_sesion):
            if a["id_actividad"] in hechas:
                continue
            copia = {"distancia_km": a["distancia_estimada_km"]} if a["tipo"] == "agua" else {}
            repo.guardar_realizada(conn, u.dni, a["id_actividad"], a["tipo"],
                                   limpiar_campos(CAMPOS_REALIZADA[a["tipo"]], copia), None)
            n += 1
    return n


def _nombre_seguro(nombre: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]", "_", nombre)[-60:]
    return base or "archivo"


def guardar_actividad_realizada(u: Usuario, id_actividad: int, datos: dict,
                                archivo: tuple[str, bytes] | None = None) -> None:
    """Deportista «realiza» una actividad (agua, gimnasio o carrera): guarda sus datos reales.
    `archivo` = (nombre, contenido) del GPS, opcional y solo en agua (atributo «datos gps»)."""
    exigir(u, "deportista")
    ruta = None
    with db.lectura() as conn:
        act = repo.actividad(conn, id_actividad)
    if act is None:
        raise ErrorValidacion("Esa actividad ya no existe.")
    if act["id_categoria"] != u.deportista["id_categoria"]:
        raise ErrorPermiso("Esa actividad no es de tu categoría.")
    if act["fecha"] > date.today():
        raise ErrorValidacion("Aún no puedes registrar datos de una sesión futura.")
    limpio = limpiar_campos(CAMPOS_REALIZADA[act["tipo"]], datos)
    if archivo:
        nombre, contenido = archivo
        ext = ("." + nombre.rsplit(".", 1)[-1].lower()) if "." in nombre else ""
        if ext not in EXTENSIONES_GPS:
            raise ErrorValidacion("El archivo GPS debe ser .gpx, .fit, .tcx o .csv.")
        if len(contenido) > TAM_MAX_GPS:
            raise ErrorValidacion("El archivo GPS supera los 10 MB.")
        if act["tipo"] != "agua":
            raise ErrorValidacion("El archivo GPS solo se guarda en actividades de agua.")
        ruta = f"gps/{u.dni}/{id_actividad}/{uuid.uuid4().hex[:8]}_{_nombre_seguro(nombre)}"
        sh.subir(ruta, contenido, EXTENSIONES_GPS[ext])
    try:
        with db.transaccion() as conn:
            anterior = repo.realizada(conn, u.dni, id_actividad)
            repo.guardar_realizada(conn, u.dni, id_actividad, act["tipo"], limpio, ruta)
    except Exception:
        if ruta:
            sh.borrar(ruta)          # no dejar archivos huérfanos si falla el guardado
        raise
    if ruta and anterior and anterior.get("datos_gps"):
        sh.borrar(anterior["datos_gps"])   # se ha sustituido el archivo anterior


def descargar_gps(u: Usuario, dni: str, id_actividad: int) -> tuple[str, bytes]:
    exigir(u, "deportista", "entrenador")
    if u.rol == "deportista" and dni != u.dni:
        raise ErrorPermiso("Solo puedes descargar tus propios archivos.")
    with db.lectura() as conn:
        r = repo.realizada(conn, dni, id_actividad)
    if not r or not r.get("datos_gps"):
        raise ErrorValidacion("No hay archivo GPS guardado.")
    return r["datos_gps"].rsplit("/", 1)[-1].split("_", 1)[-1], sh.descargar(r["datos_gps"])


# ---------------------------------------------------------------------
# PERIODO MENSTRUAL
# ---------------------------------------------------------------------
def mis_periodos(u: Usuario) -> list[dict]:
    exigir(u, "deportista")
    with db.lectura() as conn:
        return repo.periodos(conn, u.dni)


def registrar_periodo(u: Usuario, inicio: date, fin: date | None) -> None:
    exigir(u, "deportista")
    if u.deportista["sexo"] != "mujer":
        raise ErrorPermiso("Esta sección es solo para deportistas mujeres.")
    reglas.validar_fechas(inicio, fin, "El periodo")
    if inicio > date.today():
        raise ErrorValidacion("La fecha de inicio no puede ser futura.")
    with db.transaccion() as conn:
        repo.crear_periodo(conn, u.dni, inicio, fin)


def cerrar_periodo(u: Usuario, id_periodo: int, fin: date) -> None:
    exigir(u, "deportista")
    with db.transaccion() as conn:
        if repo.cerrar_periodo(conn, u.dni, id_periodo, fin) == 0:
            raise ErrorValidacion("No se ha podido cerrar: revisa que la fecha de fin no sea anterior al inicio.")


def borrar_periodo(u: Usuario, id_periodo: int) -> None:
    exigir(u, "deportista")
    with db.transaccion() as conn:
        repo.borrar_periodo(conn, u.dni, id_periodo)


# ---------------------------------------------------------------------
# TEMPORADA (deportista: su categoría; entrenador: cualquiera)
# ---------------------------------------------------------------------
def temporada(u: Usuario, id_categoria: int) -> dict:
    exigir(u, "deportista", "entrenador")
    if u.rol == "deportista" and id_categoria != u.deportista["id_categoria"]:
        raise ErrorPermiso("Solo puedes ver la temporada de tu categoría.")
    with db.lectura() as conn:
        temps = repo.temporadas_categoria(conn, id_categoria)
        datos = {"temporadas": temps, "ciclos": repo.ciclos_categoria(conn, id_categoria),
                 "competiciones": repo.competiciones(conn, [t["id_temporada"] for t in temps]),
                 "niveles": repo.ciclos_por_nivel(conn, id_categoria), "sesiones": [], "feedback": {}}
        if temps:
            desde = min(t["fecha_inicio"] for t in temps)
            hasta = max(t["fecha_fin"] for t in temps)
            datos["sesiones"] = repo.sesiones_con_actividades(conn, id_categoria, desde, hasta)
            if u.rol == "deportista":   # su propio RPE real, para compararlo con el planificado
                datos["feedback"] = repo.feedback_por_sesion(conn, u.dni, desde, hasta)
        return datos


# ---------------------------------------------------------------------
# ENTRENADOR: seguimiento
# ---------------------------------------------------------------------
def grupo(u: Usuario) -> dict:
    exigir(u, "entrenador")
    hoy = date.today()
    with db.lectura() as conn:
        deps = repo.grupo(conn, hoy - timedelta(days=7))
        fbs = repo.feedbacks_desde(conn, hoy - timedelta(days=14))
        cargas = repo.cargas_diarias(conn, hoy - timedelta(days=27), hoy)
        pend = repo.pendientes_por_deportista(conn, hoy - timedelta(days=3), hoy - timedelta(days=1))
        res = {"deportistas": deps, "sesiones_hoy": repo.sesiones_del_dia(conn, hoy), "categorias": repo.categorias(conn)}
    # ACWR y avisos de cada deportista (reglas en Python puro)
    for d in deps:
        mias = {c["fecha"]: c["carga"] for c in cargas if c["dni"] == d["dni"]}
        d["acwr"] = reglas.acwr(mias, hoy)
        d["zona_acwr"] = reglas.zona_acwr(d["acwr"])
        d["alertas"] = reglas.alertas([f for f in fbs if f["dni"] == d["dni"]], pend.get(d["dni"], 0), d["acwr"], hoy)
    return res


def ficha(u: Usuario, dni: str) -> dict:
    exigir(u, "entrenador")
    hoy = date.today()
    with db.lectura() as conn:
        d = repo.deportista(conn, dni)
        if d is None:
            raise ErrorValidacion("Ese deportista no existe.")
        return {
            "deportista": d,
            "historial": repo.historial_feedback(conn, dni, 90),
            "carga_7d": repo.carga(conn, dni, hoy - timedelta(days=6), hoy),
            "carga_4sem": round(repo.carga(conn, dni, hoy - timedelta(days=34), hoy - timedelta(days=7)) / 4),
            "periodos": repo.periodos(conn, dni, 6) if d["sexo"] == "mujer" else [],
            "acwr": _serie_acwr(repo.cargas_diarias(conn, hoy - timedelta(days=90 + 27), hoy, dni), hoy, 90),
            "categorias": repo.categorias(conn),
        }


def _serie_acwr(filas: list[dict], hoy: date, dias: int) -> list[dict]:
    """ACWR de cada uno de los últimos `dias` días (para la gráfica de la ficha)."""
    cargas = {f["fecha"]: f["carga"] for f in filas}
    serie = []
    for i in range(dias - 1, -1, -1):
        dia = hoy - timedelta(days=i)
        v = reglas.acwr(cargas, dia)
        serie.append({"fecha": dia, "acwr": v, "zona": reglas.zona_acwr(v), "carga": cargas.get(dia, 0)})
    return serie


def realizadas_de(u: Usuario, dni: str, id_sesion: int) -> dict:
    exigir(u, "entrenador")
    with db.lectura() as conn:
        return {"actividades": repo.actividades(conn, id_sesion), "realizadas": repo.realizadas(conn, dni, id_sesion)}


def cambiar_categoria(u: Usuario, dni: str, id_categoria: int) -> None:
    exigir(u, "entrenador")
    with db.transaccion() as conn:
        repo.cambiar_categoria(conn, dni, id_categoria)


# ---------------------------------------------------------------------
# ENTRENADOR: planificación (formulario genérico)
# ---------------------------------------------------------------------
def listar(u: Usuario, tabla: str, filtro: int | None = None) -> list[dict]:
    exigir(u, "entrenador")
    if tabla not in TABLAS:
        raise ErrorValidacion("Tabla desconocida.")
    with db.lectura() as conn:
        return repo.listar(conn, tabla, filtro)


def guardar(u: Usuario, tabla: str, datos: dict, claves: dict | None = None) -> None:
    exigir(u, "entrenador")
    limpio = limpiar_campos(TABLAS[tabla].campos, datos)
    with db.transaccion() as conn:
        if claves:
            if repo.actualizar(conn, tabla, claves, limpio) == 0:
                raise ErrorValidacion("Ese registro ya no existe.")
        else:
            repo.insertar(conn, tabla, limpio)


def dependientes(u: Usuario, tabla: str, claves: dict) -> dict:
    exigir(u, "entrenador")
    with db.lectura() as conn:
        return repo.dependientes(conn, tabla, claves)


def borrar(u: Usuario, tabla: str, claves: dict) -> None:
    exigir(u, "entrenador")
    with db.transaccion() as conn:
        repo.borrar(conn, tabla, claves)


def generar_microciclos(u: Usuario, id_mesociclo: int) -> int:
    """Crea los microciclos (semanas) que falten en un mesociclo. Devuelve cuántos ha creado."""
    exigir(u, "entrenador")
    with db.transaccion() as conn:
        me = repo.mesociclo_con_temporada(conn, id_mesociclo)
        if me is None:
            raise ErrorValidacion("Ese mesociclo no existe.")
        creados = 0
        for num, ini, fin in reglas.semanas(me["fecha_inicio"], me["fecha_fin"], me["inicio_temporada"]):
            creados += repo.crear_microciclo_si_no_existe(conn, me["id_categoria"], num, ini, fin)
        return creados


def actividades_planificadas(u: Usuario, id_sesion: int) -> list[dict]:
    exigir(u, "entrenador")
    with db.lectura() as conn:
        return repo.actividades(conn, id_sesion)


def guardar_actividad(u: Usuario, id_sesion: int, tipo: str, datos: dict, id_actividad: int | None = None) -> None:
    exigir(u, "entrenador")
    if tipo not in CAMPOS_ACTIVIDAD:
        raise ErrorValidacion("Tipo de actividad no válido.")
    limpio = limpiar_campos(CAMPOS_ACTIVIDAD[tipo], datos)
    with db.transaccion() as conn:
        if id_actividad:
            repo.actualizar_actividad(conn, id_actividad, tipo, limpio)
        else:
            repo.crear_actividad(conn, id_sesion, tipo, limpio)


def borrar_actividad(u: Usuario, id_actividad: int) -> None:
    exigir(u, "entrenador")
    with db.transaccion() as conn:
        repo.borrar_actividad(conn, id_actividad)


# ---------------------------------------------------------------------
# ENTRENADOR: importación de sesiones (vista previa → guardar)
# ---------------------------------------------------------------------
def previsualizar_importacion(u: Usuario, contenido: bytes) -> list[importacion.FilaImportada]:
    exigir(u, "entrenador")
    filas = importacion.leer_csv(contenido)
    with db.lectura() as conn:
        cats = {c["nombre"].lower(): c["id_categoria"] for c in repo.categorias(conn)}
        return importacion.validar_sesiones(
            filas, cats, lambda c, f, objetivo: repo.existe_sesion(conn, c, f, objetivo))


def guardar_importacion(u: Usuario, filas: list[importacion.FilaImportada]) -> dict:
    """Guarda en UNA transacción las filas válidas nuevas. Reintentar no duplica."""
    exigir(u, "entrenador")
    nuevas = [f for f in filas if f.estado == "nueva"]
    guardadas = 0
    with db.transaccion() as conn:
        for f in nuevas:
            guardadas += repo.insertar_sesion_si_no_existe(conn, f.id_categoria, f.datos)
    return {"guardadas": guardadas, "omitidas": len(nuevas) - guardadas + sum(f.estado == "existe" for f in filas),
            "con_error": sum(f.estado == "error" for f in filas)}


# ---------------------------------------------------------------------
# DEPORTISTA: conexión con Garmin Connect
# ---------------------------------------------------------------------
def garmin_estado(u: Usuario) -> dict:
    """¿Está conectado? (sin devolver nunca los tokens)."""
    exigir(u, "deportista")
    with db.lectura() as conn:
        c = repo.conexion_garmin(conn, u.dni)
        return {
            "configurado": garmin.configurado(),
            "conectado": c is not None,
            "desde": c["fecha_conexion"] if c else None,
            "permisos": list(c["permisos"]) if c else [],
            "importadas": repo.importadas_garmin(conn, u.dni) if c else [],
        }


def garmin_enlace(u: Usuario) -> str:
    exigir(u, "deportista")
    return garmin.enlace(u.id)


def garmin_completar(codigo: str, estado: str) -> str:
    """Vuelta desde Garmin: comprueba el state, pide los tokens y guarda la conexión. Devuelve el nombre."""
    user_id, verificador = garmin.leer_estado(estado)
    with db.lectura() as conn:
        dep = repo.deportista_por_usuario(conn, user_id)
    if dep is None:
        raise ErrorValidacion("Solo los deportistas pueden conectar su Garmin.")
    t = garmin.intercambiar(codigo, verificador)
    gid = garmin.id_usuario_garmin(t["token_acceso"])
    perms = garmin.permisos(t["token_acceso"])
    with db.transaccion() as conn:
        otro = repo.dni_de_usuario_garmin(conn, gid)
        if otro and otro != dep["dni"]:
            raise ErrorValidacion("Esa cuenta de Garmin ya está conectada a otro deportista.")
        repo.guardar_conexion_garmin(conn, dep["dni"], gid, t, perms)
    return dep["nombre"]


def garmin_desconectar(u: Usuario) -> None:
    """Avisa a Garmin (deja de enviar datos) y borra los tokens. Los entrenamientos ya importados se quedan."""
    exigir(u, "deportista")
    with db.lectura() as conn:
        c = repo.conexion_garmin(conn, u.dni)
    if c is None:
        return
    try:
        if not garmin.configurado():
            raise garmin.ErrorGarmin("sin configurar")
        token = c["token_acceso"]
        if c["caduca_acceso"] <= datetime.now(timezone.utc):
            token = garmin.refrescar(c["token_refresco"])["token_acceso"]
        garmin.borrar_registro(token)
    except garmin.ErrorGarmin:
        pass   # aunque Garmin no responda, aquí se borra igual
    with db.transaccion() as conn:
        repo.borrar_conexion_garmin(conn, u.dni)
