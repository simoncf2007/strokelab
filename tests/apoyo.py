"""Apoyo para las pruebas.

· Si streamlit / sqlalchemy no están instalados, crea sustitutos mínimos para
  poder importar el código (las reglas y servicios no dependen de la interfaz).
· ConexionPsql ejecuta el SQL REAL de barbell.repositorio contra una base
  PostgreSQL de PRUEBAS mediante la orden `psql` (variable BARBELL_TEST_PSQL,
  p. ej. "psql -h /var/tmp -p 5499 -U postgres -d bb_test").
  NUNCA la apuntes a la base de producción.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import types
from datetime import date, datetime, timedelta

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

try:  # pragma: no cover
    import streamlit  # noqa: F401
except ImportError:
    st = types.ModuleType("streamlit")
    st.secrets = {}
    st.session_state = {}
    st.cache_resource = lambda *a, **k: (a[0] if a and callable(a[0]) else (lambda f: f))
    sys.modules["streamlit"] = st

try:  # pragma: no cover
    import sqlalchemy  # noqa: F401
except ImportError:
    sa = types.ModuleType("sqlalchemy")
    sa.text = lambda s: s
    sa.create_engine = lambda *a, **k: None
    sys.modules["sqlalchemy"] = sa

try:  # pragma: no cover
    import requests  # noqa: F401
except ImportError:
    rq = types.ModuleType("requests")
    rq.RequestException = Exception
    rq.Response = object
    rq.request = lambda *a, **k: (_ for _ in ()).throw(Exception("sin red en pruebas"))
    sys.modules["requests"] = rq


def _literal(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (date, datetime)):
        return f"'{v.isoformat()}'"
    if isinstance(v, (list, tuple)):
        if not v:
            return "'{}'"
        return "ARRAY[" + ", ".join(_literal(x) for x in v) + "]"
    return "'" + str(v).replace("'", "''") + "'"


_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIEMPO = re.compile(r"^(\d{2}):(\d{2}):(\d{2})$")


def _convertir(v):
    if isinstance(v, str) and _FECHA.match(v):
        return date.fromisoformat(v)
    if isinstance(v, str) and _TIEMPO.match(v):
        h, m, s = map(int, _TIEMPO.match(v).groups())
        return timedelta(hours=h, minutes=m, seconds=s)
    return v


class _Resultado:
    def __init__(self, filas, rowcount):
        self._filas, self.rowcount = filas, rowcount

    def mappings(self):
        return self

    def all(self):
        return self._filas

    def first(self):
        return self._filas[0] if self._filas else None

    def scalar(self):
        return next(iter(self._filas[0].values())) if self._filas else None


class ErrorBD(Exception):
    def __init__(self, mensaje):
        super().__init__(mensaje)
        m = re.search(r"ERROR:\s+(.*)", mensaje)
        self.orig = types.SimpleNamespace(pgcode=None)
        self.texto = m.group(1) if m else mensaje


class ConexionPsql:
    def __init__(self, orden: str):
        self.orden = shlex.split(orden)

    def _psql(self, sql: str) -> str:
        r = subprocess.run(self.orden + ["-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1", "-c", sql],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise ErrorBD(r.stderr)
        return r.stdout

    def execute(self, sql: str, params: dict | None = None):
        params = params or {}
        sql = re.sub(r"(?<![:\w]):([A-Za-z_]\w*)", lambda m: _literal(params[m.group(1)]) if m.group(1) in params else m.group(0), sql)
        cabeza = sql.strip().lower()
        if cabeza.startswith(("select", "with")):
            salida = self._psql(f"select coalesce(json_agg(t), '[]') from ({sql}) t").strip()
            filas = [{k: _convertir(v) for k, v in f.items()} for f in json.loads(salida)]
            return _Resultado(filas, len(filas))
        if " returning " in cabeza:
            salida = self._psql(f"with q as ({sql}) select coalesce(json_agg(q), '[]') from q").strip()
            filas = json.loads(salida)
            return _Resultado(filas, len(filas))
        r = subprocess.run(self.orden + ["-X", "-v", "ON_ERROR_STOP=1", "-c", sql], capture_output=True, text=True)
        if r.returncode != 0:
            raise ErrorBD(r.stderr)
        m = re.search(r"(INSERT \d+|UPDATE|DELETE) (\d+)\s*$", r.stdout.strip())
        return _Resultado([], int(m.group(2)) if m else 0)
