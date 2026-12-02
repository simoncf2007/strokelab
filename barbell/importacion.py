"""Importación de sesiones planificadas desde un archivo CSV (Python puro).

Flujo: leer → validar fila a fila → vista previa → guardar solo las filas
"nueva" (las que ya existen se omiten, así reintentar no crea duplicados).

Columnas obligatorias: fecha, categoria, foco_objetivo
Opcionales:            rpe_planificado, duracion, comentarios
Separador: ';' o ','.  Fechas: AAAA-MM-DD o DD/MM/AAAA.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Callable

OBLIGATORIAS = ("fecha", "categoria", "foco_objetivo")
OPCIONALES = ("rpe_planificado", "duracion", "comentarios")


@dataclass
class FilaImportada:
    numero: int                      # número de fila en el archivo (la cabecera es la 1)
    datos: dict = field(default_factory=dict)
    estado: str = "nueva"            # 'nueva' | 'existe' | 'error'
    mensaje: str = ""
    id_microciclo: int | None = None


def _fecha(texto: str) -> date:
    t = texto.strip()
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(t, formato).date()
        except ValueError:
            pass
    raise ValueError(f"fecha «{t}» no válida (usa AAAA-MM-DD o DD/MM/AAAA)")


def _entero(texto: str, nombre: str, minimo: int, maximo: int | None = None) -> int | None:
    t = (texto or "").strip()
    if t == "":
        return None
    try:
        v = int(float(t.replace(",", ".")))
    except ValueError:
        raise ValueError(f"{nombre} «{t}» no es un número") from None
    if v < minimo or (maximo is not None and v > maximo):
        rango = f"entre {minimo} y {maximo}" if maximo is not None else f"mayor o igual que {minimo}"
        raise ValueError(f"{nombre} debe estar {rango}")
    return v


def leer_csv(contenido: bytes | str) -> list[dict]:
    texto = contenido.decode("utf-8-sig") if isinstance(contenido, bytes) else contenido
    if not texto.strip():
        raise ValueError("El archivo está vacío.")
    try:
        dialecto = csv.Sniffer().sniff(texto.splitlines()[0], delimiters=";,")
    except csv.Error:
        dialecto = csv.excel
    lector = csv.DictReader(io.StringIO(texto), dialect=dialecto)
    cabecera = [c.strip().lower() for c in (lector.fieldnames or [])]
    faltan = [c for c in OBLIGATORIAS if c not in cabecera]
    if faltan:
        raise ValueError(f"Faltan columnas obligatorias: {', '.join(faltan)}. La primera fila debe ser: "
                         f"{';'.join(OBLIGATORIAS + OPCIONALES)}")
    filas = []
    for fila in lector:
        filas.append({(k or "").strip().lower(): (v or "").strip() for k, v in fila.items()})
    return filas


def validar_sesiones(
    filas: list[dict],
    categorias: dict[str, int],
    buscar_microciclo: Callable[[int, date], int | None],
    existe_sesion: Callable[[int, date, str], bool],
) -> list[FilaImportada]:
    """Valida cada fila. No escribe nada.

    categorias: nombre en minúsculas → id_categoria
    buscar_microciclo(id_categoria, fecha) → id_microciclo o None
    existe_sesion(id_microciclo, fecha, foco) → True si ya está guardada
    """
    resultado: list[FilaImportada] = []
    vistas: set[tuple] = set()
    for i, f in enumerate(filas, start=2):
        r = FilaImportada(numero=i)
        try:
            if not any(f.values()):
                continue
            fecha = _fecha(f.get("fecha", ""))
            nombre_cat = f.get("categoria", "").strip()
            id_cat = categorias.get(nombre_cat.lower())
            if id_cat is None:
                raise ValueError(f"la categoría «{nombre_cat}» no existe (créala antes en Planificación)")
            foco = f.get("foco_objetivo", "").strip()
            if not foco:
                raise ValueError("falta el foco/objetivo de la sesión")
            rpe = _entero(f.get("rpe_planificado", ""), "RPE planificado", 0, 10)
            dur = _entero(f.get("duracion", ""), "Duración", 1)
            micro = buscar_microciclo(id_cat, fecha)
            if micro is None:
                raise ValueError(f"no hay ningún microciclo de {nombre_cat} que incluya el {fecha:%d/%m/%Y} "
                                 "(créalo o genera las semanas del mesociclo)")
            r.id_microciclo = micro
            r.datos = {"fecha": fecha, "foco_objetivo": foco, "rpe_planificado": rpe, "duracion": dur,
                       "comentarios": f.get("comentarios") or None, "categoria": nombre_cat}
            clave = (micro, fecha, foco.lower())
            if clave in vistas:
                r.estado, r.mensaje = "existe", "repetida dentro del mismo archivo; se guardará una sola vez"
            elif existe_sesion(micro, fecha, foco):
                r.estado, r.mensaje = "existe", "ya estaba guardada; no se duplicará"
            vistas.add(clave)
        except ValueError as e:
            r.estado, r.mensaje = "error", f"Fila {i}: {e}"
            r.datos = dict(f)
        resultado.append(r)
    return resultado
