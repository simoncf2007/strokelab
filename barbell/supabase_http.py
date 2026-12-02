"""Llamadas a Supabase Auth (inicio de sesión) y Storage (archivos privados).

Se usan peticiones HTTP sencillas en lugar de la librería supabase-py para
admitir tanto las claves nuevas (sb_publishable_ / sb_secret_, que van en la
cabecera `apikey`) como las heredadas (anon / service_role, JWT "eyJ...").
Las claves nunca se incluyen en los mensajes de error.
"""
from __future__ import annotations

from urllib.parse import quote

import requests

from barbell import config

BUCKET = "archivos"
TIEMPO_MAX = 20


class ErrorSupabase(Exception):
    """Mensaje apto para mostrar al usuario."""


def _cabeceras(clave: str, token: str | None = None) -> dict:
    h = {"apikey": clave}
    if token:
        h["Authorization"] = f"Bearer {token}"
    elif clave.startswith("eyJ"):            # clave heredada (JWT)
        h["Authorization"] = f"Bearer {clave}"
    return h


def _peticion(metodo: str, ruta: str, clave: str, **kw) -> requests.Response:
    try:
        return requests.request(metodo, config.supabase_url() + ruta, headers={**_cabeceras(clave, kw.pop("token", None)), **kw.pop("headers", {})},
                                timeout=TIEMPO_MAX, **kw)
    except requests.RequestException:
        raise ErrorSupabase("No se ha podido conectar con Supabase. Comprueba tu conexión e inténtalo de nuevo.") from None


def _codigo_error(r: requests.Response) -> str:
    try:
        j = r.json()
        return str(j.get("error_code") or j.get("code") or j.get("error") or "")
    except ValueError:
        return ""


# ---------------------------------------------------------------------
# AUTENTICACIÓN (Supabase Auth)
# ---------------------------------------------------------------------
def iniciar_sesion(email: str, password: str) -> dict:
    r = _peticion("POST", "/auth/v1/token?grant_type=password", config.clave_publica(),
                  json={"email": email.strip(), "password": password})
    if r.status_code == 200:
        j = r.json()
        return {"id": j["user"]["id"], "email": j["user"]["email"], "token": j.get("access_token")}
    codigo = _codigo_error(r)
    if codigo == "email_not_confirmed":
        raise ErrorSupabase("Tu email aún no está confirmado. Revisa tu correo y pulsa el enlace de confirmación.")
    if r.status_code in (400, 401):
        raise ErrorSupabase("Email o contraseña incorrectos.")
    if r.status_code == 429:
        raise ErrorSupabase("Demasiados intentos. Espera unos minutos.")
    raise ErrorSupabase(f"El servicio de acceso ha respondido con un error ({r.status_code}). Inténtalo más tarde.")


def registrar(email: str, password: str) -> tuple[dict, bool]:
    """Crea la cuenta. Devuelve (usuario, sesion_iniciada)."""
    r = _peticion("POST", "/auth/v1/signup", config.clave_publica(), json={"email": email.strip(), "password": password})
    if r.status_code == 200:
        j = r.json()
        user = j.get("user") or j
        return {"id": user["id"], "email": user.get("email", email), "token": j.get("access_token")}, bool(j.get("access_token"))
    codigo = _codigo_error(r)
    if codigo in ("user_already_exists", "email_exists") or r.status_code == 422 and "already" in r.text:
        raise ErrorSupabase("Ya existe una cuenta con ese email. Inicia sesión.")
    if codigo == "weak_password":
        raise ErrorSupabase("La contraseña es demasiado débil. Usa al menos 8 caracteres con letras y números.")
    if r.status_code == 429:
        raise ErrorSupabase("Se han creado demasiadas cuentas seguidas. Espera unos minutos.")
    raise ErrorSupabase(f"No se ha podido crear la cuenta ({r.status_code}).")


def cerrar_sesion(token: str | None) -> None:
    if token:
        try:
            _peticion("POST", "/auth/v1/logout", config.clave_publica(), token=token)
        except ErrorSupabase:
            pass


# ---------------------------------------------------------------------
# ARCHIVOS (bucket privado; solo el servidor usa la clave secreta)
# ---------------------------------------------------------------------
def _ruta(ruta: str) -> str:
    return "/storage/v1/object/" + BUCKET + "/" + quote(ruta, safe="/")


def subir(ruta: str, contenido: bytes, tipo_mime: str) -> None:
    r = _peticion("POST", _ruta(ruta), config.clave_secreta(), data=contenido,
                  headers={"Content-Type": tipo_mime or "application/octet-stream", "x-upsert": "true"})
    if r.status_code not in (200, 201):
        raise ErrorSupabase(f"No se ha podido guardar el archivo ({r.status_code}).")


def descargar(ruta: str) -> bytes:
    r = _peticion("GET", _ruta(ruta), config.clave_secreta())
    if r.status_code != 200:
        raise ErrorSupabase("No se ha podido recuperar el archivo. Puede que se haya borrado.")
    return r.content


def borrar(ruta: str) -> None:
    try:
        _peticion("DELETE", _ruta(ruta), config.clave_secreta())
    except ErrorSupabase:
        pass
