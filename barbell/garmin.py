"""Conexión con Garmin Connect (Garmin Connect Developer Program, OAuth 2.0 con PKCE).

Flujo del botón «Conectar con Garmin»:
  1. `enlace()` crea la dirección de consentimiento de Garmin. El parámetro
     `state` va firmado con el secreto de la app y lleva el id de usuario
     (nunca el DNI) y la hora; el `code_verifier` de PKCE se deriva de ese
     `state` con el secreto, así no hace falta guardarlo en ningún sitio.
  2. Garmin vuelve a la app con `?code=…&state=…`; `leer_estado()` comprueba
     la firma y la caducidad (15 min) y `intercambiar()` pide los tokens.
  3. Las actividades nuevas las envía Garmin (push) a la Edge Function de
     Supabase `garmin-webhook`, que las guarda en realiza_agua/gimnasio/carrera.

Secretos (Streamlit → Settings → Secrets, sección [garmin]):
  client_id, client_secret, redirect_uri (la dirección de la app).
Nunca se muestran ni se escriben en los registros.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets as _azar
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import requests
import streamlit as st

from barbell.reglas import ErrorValidacion

AUTORIZAR = "https://connect.garmin.com/oauth2Confirm"
TOKEN_POR_DEFECTO = "https://connectapi.garmin.com/di-oauth2-service/oauth/token"
API = "https://apis.garmin.com/wellness-api/rest"
VALIDEZ_ESTADO = 15 * 60   # segundos


class ErrorGarmin(ErrorValidacion):
    """Fallo al hablar con Garmin. El mensaje es apto para el usuario (sin datos internos)."""


def _conf(clave: str, defecto: str | None = None) -> str | None:
    try:
        v = st.secrets["garmin"][clave]
    except (KeyError, FileNotFoundError, AttributeError):
        return defecto
    v = str(v).strip()
    return v or defecto


def configurado() -> bool:
    return all(_conf(k) for k in ("client_id", "client_secret", "redirect_uri"))


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _firma(texto: str) -> str:
    return _b64(hmac.new(_conf("client_secret").encode(), texto.encode(), hashlib.sha256).digest())


def _verificador(carga: str) -> str:
    """code_verifier de PKCE (43 caracteres) derivado del state con el secreto de la app."""
    return _firma("pkce:" + carga)


def enlace(id_usuario: str, ahora: float | None = None) -> str:
    """Dirección de consentimiento de Garmin para este usuario."""
    if not configurado():
        raise ErrorGarmin("La conexión con Garmin aún no está configurada.")
    carga = f"{id_usuario}.{int(ahora or time.time())}.{_azar.token_urlsafe(9)}"
    estado = f"{_b64(carga.encode())}.{_firma(carga)}"
    reto = _b64(hashlib.sha256(_verificador(carga).encode()).digest())
    return AUTORIZAR + "?" + urlencode({
        "client_id": _conf("client_id"), "response_type": "code", "redirect_uri": _conf("redirect_uri"),
        "code_challenge": reto, "code_challenge_method": "S256", "state": estado,
    })


def leer_estado(estado: str, ahora: float | None = None) -> tuple[str, str]:
    """Comprueba el state que devuelve Garmin → (id de usuario, code_verifier)."""
    try:
        parte, firma = estado.split(".", 1)
        carga = base64.urlsafe_b64decode(parte + "=" * (-len(parte) % 4)).decode()
        id_usuario, cuando, _ = carga.split(".", 2)
        cuando = int(cuando)
    except (ValueError, UnicodeDecodeError):
        raise ErrorGarmin("El enlace de Garmin no es válido. Vuelve a pulsar «Conectar con Garmin».") from None
    if not hmac.compare_digest(firma, _firma(carga)):
        raise ErrorGarmin("El enlace de Garmin no es válido. Vuelve a pulsar «Conectar con Garmin».")
    if (ahora or time.time()) - cuando > VALIDEZ_ESTADO:
        raise ErrorGarmin("El enlace de Garmin ha caducado. Vuelve a pulsar «Conectar con Garmin».")
    return id_usuario, _verificador(carga)


def _tokens(respuesta: dict) -> dict:
    ahora = datetime.now(timezone.utc)
    return {
        "token_acceso": respuesta["access_token"],
        "token_refresco": respuesta["refresh_token"],
        # margen de 10 min para no usar un token a punto de caducar
        "caduca_acceso": ahora + timedelta(seconds=int(respuesta.get("expires_in", 86400)) - 600),
        "caduca_refresco": (ahora + timedelta(seconds=int(respuesta["refresh_token_expires_in"])))
        if respuesta.get("refresh_token_expires_in") else None,
    }


def _pedir_token(datos: dict) -> dict:
    datos = {**datos, "client_id": _conf("client_id"), "client_secret": _conf("client_secret")}
    try:
        r = requests.post(_conf("token_url", TOKEN_POR_DEFECTO), data=datos, timeout=15)
    except requests.RequestException:
        raise ErrorGarmin("No se ha podido contactar con Garmin. Inténtalo de nuevo en un momento.") from None
    if r.status_code != 200:
        raise ErrorGarmin("Garmin no ha aceptado la conexión. Vuelve a pulsar «Conectar con Garmin».")
    return _tokens(r.json())


def intercambiar(codigo: str, verificador: str) -> dict:
    return _pedir_token({"grant_type": "authorization_code", "code": codigo, "code_verifier": verificador,
                         "redirect_uri": _conf("redirect_uri")})


def refrescar(token_refresco: str) -> dict:
    return _pedir_token({"grant_type": "refresh_token", "refresh_token": token_refresco})


def _api(metodo: str, ruta: str, token: str):
    try:
        r = requests.request(metodo, API + ruta, headers={"Authorization": f"Bearer {token}"}, timeout=15)
    except requests.RequestException:
        raise ErrorGarmin("No se ha podido contactar con Garmin. Inténtalo de nuevo en un momento.") from None
    if r.status_code >= 400:
        raise ErrorGarmin("Garmin ha rechazado la petición.")
    return r.json() if r.content else None


def id_usuario_garmin(token: str) -> str:
    return str(_api("GET", "/user/id", token)["userId"])


def permisos(token: str) -> list[str]:
    try:
        return list(_api("GET", "/user/permissions", token) or [])
    except ErrorGarmin:
        return []


def borrar_registro(token: str) -> None:
    """Desconecta la app en Garmin (deja de enviar datos de este usuario)."""
    _api("DELETE", "/user/registration", token)
