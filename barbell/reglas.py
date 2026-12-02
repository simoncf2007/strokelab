"""Reglas de negocio de Barbell (Python puro, sin base de datos ni Streamlit).

Aquí está todo lo que "decide" la app: el semáforo, la carga, la validación
del DNI, la división en semanas, etc. Así se puede probar fácilmente.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta


class ErrorValidacion(ValueError):
    """Dato incorrecto introducido por el usuario. El mensaje se le muestra tal cual."""


# ---------------------------------------------------------------------
# SEMÁFORO DEL FEEDBACK
# ---------------------------------------------------------------------
@dataclass(frozen=True)
class Semaforo:
    color: str                 # 'verde' | 'ambar' | 'rojo'
    indicadores: list[str]     # motivos que explican el color
    malestar: int              # 4 (muy bien) … 20 (muy mal)
    diferencia_rpe: int | None # RPE real - planificado


TEXTO_COLOR = {"verde": "Verde · Todo bien", "ambar": "Ámbar · Vigilar", "rojo": "Rojo · Sobrecarga", "sin": "Sin datos"}


def calcular_semaforo(rpe_real: int, rpe_planificado: int | None, fatiga: int, sueno: int, estres: int, estado: int) -> Semaforo:
    """Calcula el color del deportista tras una sesión.

    - Diferencia de RPE: real - planificado (si el entrenador lo planificó).
    - Malestar = fatiga + (6 - sueño) + estrés + (6 - estado general): de 4 a 20.
    Rojo si el RPE supera en 3+ puntos lo planificado o malestar >= 15.
    Ámbar si lo supera en 2 o malestar >= 11. Si no, verde.
    """
    validar_rango(rpe_real, 0, 10, "RPE real")
    for valor, nombre in ((fatiga, "Fatiga"), (sueno, "Calidad del sueño"), (estres, "Estrés"), (estado, "Estado general")):
        validar_rango(valor, 1, 5, nombre)

    diff = None if rpe_planificado is None else rpe_real - rpe_planificado
    malestar = fatiga + (6 - sueno) + estres + (6 - estado)

    color = "verde"
    if (diff is not None and diff >= 3) or malestar >= 15:
        color = "rojo"
    elif (diff is not None and diff >= 2) or malestar >= 11:
        color = "ambar"

    ind = []
    if diff is not None and diff >= 2:
        ind.append(f"RPE real +{diff} sobre lo planificado")
    if fatiga >= 4:
        ind.append("Fatiga alta")
    if sueno <= 2:
        ind.append("Sueño de mala calidad")
    if estres >= 4:
        ind.append("Estrés alto")
    if estado <= 2:
        ind.append("Estado general bajo")
    return Semaforo(color, ind, malestar, diff)


def carga_sesion(rpe: int | None, minutos: int | None) -> int | None:
    """Carga interna (método sRPE de Foster): RPE × minutos, en UA."""
    if rpe is None or minutos is None:
        return None
    return int(rpe) * int(minutos)


# ---------------------------------------------------------------------
# VALIDACIONES
# ---------------------------------------------------------------------
def validar_rango(valor, minimo, maximo, nombre: str) -> None:
    if valor is None or not (minimo <= valor <= maximo):
        raise ErrorValidacion(f"{nombre} debe estar entre {minimo} y {maximo}.")


def validar_fechas(inicio: date, fin: date | None, nombre: str = "El periodo") -> None:
    if inicio is None:
        raise ErrorValidacion(f"{nombre}: falta la fecha de inicio.")
    if fin is not None and fin < inicio:
        raise ErrorValidacion(f"{nombre}: la fecha de fin no puede ser anterior a la de inicio.")


_LETRAS_DNI = "TRWAGMYFPDXBNJZSQVHLCKE"


def normalizar_dni(texto: str) -> str:
    """Devuelve el DNI/NIE en mayúsculas sin espacios ni guiones, o lanza ErrorValidacion.

    Comprueba la letra de control para evitar errores de tecleo (y que una
    misma persona quede registrada dos veces con DNI distintos).
    """
    dni = re.sub(r"[\s\-.]", "", (texto or "")).upper()
    if not re.fullmatch(r"[0-9XYZ][0-9]{7}[A-Z]", dni):
        raise ErrorValidacion("El DNI/NIE debe tener 8 números y una letra (NIE: X, Y o Z + 7 números + letra).")
    numero = int("XYZ".index(dni[0]).__str__() + dni[1:8]) if dni[0] in "XYZ" else int(dni[:8])
    if _LETRAS_DNI[numero % 23] != dni[8]:
        raise ErrorValidacion("La letra del DNI/NIE no es correcta. Revisa que esté bien escrito.")
    return dni


def edad(fecha_nacimiento: date | None, hoy: date | None = None) -> int | None:
    if fecha_nacimiento is None:
        return None
    hoy = hoy or date.today()
    return hoy.year - fecha_nacimiento.year - ((hoy.month, hoy.day) < (fecha_nacimiento.month, fecha_nacimiento.day))


# ---------------------------------------------------------------------
# TIEMPOS
# ---------------------------------------------------------------------
def tiempo_a_texto_intervalo(texto: str | None) -> str | None:
    """Convierte '1:05:00', '65:00' o '65' (minutos) en 'HH:MM:SS' para PostgreSQL."""
    if texto is None or str(texto).strip() == "":
        return None
    t = str(texto).strip()
    partes = t.split(":")
    try:
        if len(partes) == 1:
            seg = round(float(t.replace(",", ".")) * 60)
        elif len(partes) == 2:
            seg = int(partes[0]) * 60 + int(partes[1])
        elif len(partes) == 3:
            seg = int(partes[0]) * 3600 + int(partes[1]) * 60 + int(partes[2])
        else:
            raise ValueError
    except ValueError:
        raise ErrorValidacion(f"Tiempo «{t}» no válido. Escribe h:mm:ss (1:05:00) o minutos (65).") from None
    if seg <= 0:
        raise ErrorValidacion("El tiempo debe ser mayor que cero.")
    return f"{seg // 3600:02d}:{seg % 3600 // 60:02d}:{seg % 60:02d}"


def intervalo_a_texto(valor) -> str:
    """timedelta (de PostgreSQL) → 'h:mm:ss'."""
    if valor is None:
        return "—"
    if isinstance(valor, timedelta):
        seg = int(valor.total_seconds())
        return f"{seg // 3600}:{seg % 3600 // 60:02d}:{seg % 60:02d}"
    return str(valor)


# ---------------------------------------------------------------------
# MICROCICLOS: semanas de lunes a domingo dentro de un mesociclo
# ---------------------------------------------------------------------
def semanas(inicio: date, fin: date, inicio_temporada: date) -> list[tuple[int, date, date]]:
    """Devuelve (num_semana, fecha_inicio, fecha_fin) de cada semana entre inicio y fin.

    El número de semana se cuenta desde la semana en que empieza la temporada
    (semana 1). Las semanas de los extremos se recortan a las fechas dadas.
    """
    validar_fechas(inicio, fin, "El mesociclo")
    lunes_temporada = inicio_temporada - timedelta(days=inicio_temporada.weekday())
    lunes = inicio - timedelta(days=inicio.weekday())
    resultado = []
    while lunes <= fin:
        num = (lunes - lunes_temporada).days // 7 + 1
        if num < 1:
            raise ErrorValidacion("El mesociclo empieza antes que la temporada.")
        resultado.append((num, max(lunes, inicio), min(lunes + timedelta(days=6), fin)))
        lunes += timedelta(days=7)
    return resultado
