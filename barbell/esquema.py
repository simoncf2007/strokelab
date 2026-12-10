"""Descripción de las tablas de planificación para el formulario genérico del entrenador.

Un único formulario sirve para todas las tablas (no se duplican formularios).
Los nombres de tablas y columnas salen SOLO de aquí (lista cerrada); los
valores siempre van como parámetros de la consulta.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Campo:
    nombre: str
    etiqueta: str
    tipo: str = "texto"          # texto | texto_largo | entero | decimal | fecha | ref | opciones | intervalo
    obligatorio: bool = False
    ref: str | None = None       # tabla referenciada (para tipo ref)
    opciones: tuple = ()
    minimo: float | None = None
    maximo: float | None = None
    ayuda: str | None = None


@dataclass(frozen=True)
class Tabla:
    nombre: str
    titulo: str
    pk: tuple[str, ...]
    campos: tuple[Campo, ...]
    consulta: str                 # SELECT para listar (con :filtro opcional)
    etiqueta: str                 # columna (de la consulta) para mostrar en desplegables
    filtro: str | None = None     # columna por la que se filtra la lista (tabla padre)
    editable: bool = True
    columnas_lista: tuple[str, ...] = field(default_factory=tuple)


TABLAS: dict[str, Tabla] = {}


def _t(t: Tabla):
    TABLAS[t.nombre] = t


_t(Tabla(
    "categoria", "Categorías", ("id_categoria",),
    (Campo("nombre", "Nombre", obligatorio=True),
     Campo("edad_minima", "Edad mínima", "entero", minimo=0, maximo=120),
     Campo("edad_maxima", "Edad máxima", "entero", minimo=0, maximo=120)),
    "select id_categoria, nombre, edad_minima, edad_maxima, nombre as etiqueta from categoria order by edad_minima nulls last, nombre",
    "etiqueta", columnas_lista=("nombre", "edad_minima", "edad_maxima")))

_t(Tabla(
    "temporada", "Temporadas", ("id_temporada",),
    (Campo("nombre", "Nombre", obligatorio=True),
     Campo("fecha_inicio", "Fecha de inicio", "fecha", obligatorio=True),
     Campo("fecha_fin", "Fecha de fin", "fecha", obligatorio=True)),
    "select id_temporada, nombre, fecha_inicio, fecha_fin, nombre as etiqueta from temporada order by fecha_inicio desc",
    "etiqueta", columnas_lista=("nombre", "fecha_inicio", "fecha_fin")))

_t(Tabla(
    "categoria_temporada", "Categorías en cada temporada", ("id_categoria", "id_temporada"),
    (Campo("id_categoria", "Categoría", "ref", obligatorio=True, ref="categoria"),
     Campo("id_temporada", "Temporada", "ref", obligatorio=True, ref="temporada")),
    "select ct.id_categoria, ct.id_temporada, c.nombre as categoria, t.nombre as temporada, "
    "c.nombre || ' · ' || t.nombre as etiqueta from categoria_temporada ct "
    "join categoria c using (id_categoria) join temporada t using (id_temporada) order by t.fecha_inicio desc, c.nombre",
    "etiqueta", editable=False, columnas_lista=("categoria", "temporada")))

_t(Tabla(
    "competicion", "Competiciones", ("id_competicion",),
    (Campo("nombre", "Nombre", obligatorio=True),
     Campo("fecha", "Fecha", "fecha", ayuda="Déjala vacía si aún no se conoce."),
     Campo("lugar", "Lugar", ayuda="Déjalo vacío si aún no se conoce."),
     Campo("distancia", "Distancia", ayuda="Ej.: 5000 m"),
     Campo("estado", "Estado de los datos", "opciones", obligatorio=True, opciones=("provisional", "confirmada")),
     Campo("id_temporada", "Temporada", "ref", obligatorio=True, ref="temporada")),
    "select co.id_competicion, co.nombre, co.fecha, co.lugar, co.distancia, co.estado, co.id_temporada, "
    "t.nombre as temporada, co.nombre as etiqueta from competicion co join temporada t using (id_temporada) "
    "order by co.fecha nulls last",
    "etiqueta", columnas_lista=("nombre", "fecha", "lugar", "distancia", "estado", "temporada")))

_t(Tabla(
    "macrociclo", "Macrociclos", ("id_macrociclo",),
    (Campo("nombre", "Nombre", obligatorio=True),
     Campo("objetivo", "Objetivo", "texto_largo"),
     Campo("fecha_inicio", "Fecha de inicio", "fecha", obligatorio=True),
     Campo("fecha_fin", "Fecha de fin", "fecha", obligatorio=True),
     Campo("id_categoria", "Categoría", "ref", obligatorio=True, ref="categoria")),
    "select m.id_macrociclo, m.nombre, m.objetivo, m.fecha_inicio, m.fecha_fin, m.id_categoria, c.nombre as categoria, "
    "m.nombre || ' · ' || c.nombre as etiqueta from macrociclo m join categoria c using (id_categoria) "
    "order by c.nombre, m.fecha_inicio",
    "etiqueta", columnas_lista=("nombre", "categoria", "fecha_inicio", "fecha_fin", "objetivo")))

_t(Tabla(
    "mesociclo", "Mesociclos", ("id_mesociclo",),
    (Campo("nombre", "Nombre", obligatorio=True),
     Campo("objetivo", "Objetivo", "texto_largo"),
     Campo("fecha_inicio", "Fecha de inicio", "fecha", obligatorio=True),
     Campo("fecha_fin", "Fecha de fin", "fecha", obligatorio=True),
     Campo("id_categoria", "Categoría", "ref", obligatorio=True, ref="categoria")),
    "select me.id_mesociclo, me.nombre, me.objetivo, me.fecha_inicio, me.fecha_fin, me.id_categoria, "
    "c.nombre as categoria, me.nombre || ' · ' || c.nombre as etiqueta "
    "from mesociclo me join categoria c using (id_categoria) "
    "where (cast(:filtro as bigint) is null or me.id_categoria = :filtro) order by c.nombre, me.fecha_inicio",
    "etiqueta", filtro="id_categoria", columnas_lista=("nombre", "categoria", "fecha_inicio", "fecha_fin", "objetivo")))

_t(Tabla(
    "microciclo", "Microciclos", ("id_microciclo",),
    (Campo("num_semana", "Nº de semana", "entero", obligatorio=True, minimo=1),
     Campo("fecha_inicio", "Fecha de inicio", "fecha", obligatorio=True),
     Campo("fecha_fin", "Fecha de fin", "fecha", obligatorio=True),
     Campo("id_categoria", "Categoría", "ref", obligatorio=True, ref="categoria")),
    "select mi.id_microciclo, mi.num_semana, mi.fecha_inicio, mi.fecha_fin, mi.id_categoria, c.nombre as categoria, "
    "'Semana ' || mi.num_semana || ' (' || to_char(mi.fecha_inicio, 'DD/MM') || '–' || to_char(mi.fecha_fin, 'DD/MM') || ') · ' || c.nombre as etiqueta "
    "from microciclo mi join categoria c using (id_categoria) "
    "where (cast(:filtro as bigint) is null or mi.id_categoria = :filtro) order by c.nombre, mi.fecha_inicio",
    "etiqueta", filtro="id_categoria", columnas_lista=("num_semana", "fecha_inicio", "fecha_fin", "categoria")))

_t(Tabla(
    "sesion", "Sesiones", ("id_sesion",),
    (Campo("fecha", "Fecha", "fecha", obligatorio=True),
     Campo("objetivo", "Objetivo", obligatorio=True),
     Campo("rpe_planificado", "RPE planificado (0-10)", "entero", minimo=0, maximo=10),
     Campo("duracion", "Duración (min)", "entero", minimo=1),
     Campo("id_categoria", "Categoría", "ref", obligatorio=True, ref="categoria")),
    "select v.id_sesion, v.fecha, v.objetivo, v.rpe_planificado, v.duracion, v.id_categoria, "
    "v.categoria, 'Semana ' || v.num_semana as semana, "
    "to_char(v.fecha, 'DD/MM/YYYY') || ' · ' || v.objetivo || ' · ' || v.categoria as etiqueta "
    "from v_sesion v where (cast(:filtro as bigint) is null or v.id_categoria = :filtro) order by v.fecha, v.categoria",
    "etiqueta", filtro="id_categoria", columnas_lista=("fecha", "categoria", "semana", "objetivo", "rpe_planificado", "duracion")))


# Campos PLANIFICADOS de cada tipo de actividad (tablas actividad_agua/gimnasio/carrera)
CAMPOS_ACTIVIDAD: dict[str, tuple[Campo, ...]] = {
    "agua": (
        Campo("series", "Series", "entero", minimo=1),
        Campo("descanso", "Descanso", ayuda="Ej.: 2 min"),
        Campo("ritmo", "Ritmo", ayuda="Ej.: 4:30 min/km o paladas/min"),
        Campo("distancia_estimada_km", "Distancia estimada (km)", "decimal", minimo=0),
    ),
    "gimnasio": (
        Campo("ejercicio", "Ejercicio", obligatorio=True),
        Campo("series", "Series", "entero", minimo=1),
        Campo("repeticiones", "Repeticiones", "entero", minimo=1),
        Campo("descanso", "Descanso", ayuda="Ej.: 2 min"),
        Campo("porcentaje", "Porcentaje (% 1RM)", "decimal", minimo=0, maximo=100),
    ),
    "carrera": (
        Campo("tiempo_min", "Tiempo (min)", "decimal", minimo=0.1),
    ),
}
TABLA_SUBTIPO = {"agua": "actividad_agua", "gimnasio": "actividad_gimnasio", "carrera": "actividad_carrera"}
ID_SUBTIPO = {"agua": "id_actividadagua", "gimnasio": "id_actividadgimnasio", "carrera": "id_actividadcarrera"}
NOMBRE_TIPO = {"agua": "Agua", "gimnasio": "Gimnasio", "carrera": "Carrera"}

# Datos REALES de cada deportista: Deportista "realiza" cada tipo (tablas realiza_agua/gimnasio/carrera)
CAMPOS_REALIZADA: dict[str, tuple[Campo, ...]] = {
    "agua": (
        Campo("distancia_km", "Distancia (km)", "decimal", minimo=0),
        Campo("velocidad_media", "Velocidad media (km/h)", "decimal", minimo=0),
        Campo("velocidad_punta", "Velocidad punta (km/h)", "decimal", minimo=0),
        Campo("cadencia_palada_media", "Cadencia palada media (pal/min)", "decimal", minimo=0),
        Campo("cadencia_palada_punta", "Cadencia palada punta (pal/min)", "decimal", minimo=0),
    ),
    "gimnasio": (
        Campo("peso_kg", "Peso (kg)", "decimal", minimo=0),
    ),
    "carrera": (
        Campo("distancia_km", "Distancia (km)", "decimal", minimo=0),
        Campo("ritmo", "Ritmo (min/km)", ayuda="Ej.: 5:00"),
    ),
}
TABLA_REALIZA = {"agua": "realiza_agua", "gimnasio": "realiza_gimnasio", "carrera": "realiza_carrera"}
