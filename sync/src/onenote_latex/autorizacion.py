"""El permiso de Microsoft: se cambia por uno de una hora y se renueva antes de que caduque.

La credencial dura 90 días desde que se entrega. Con cada uso Microsoft da otra, sin anular la anterior.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

import requests

# solo cuentas personales; el usuario no puede dar aquí más permisos que estos
DIRECCION = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"
_GRAPH = "https://graph.microsoft.com"
PERMISOS = f"{_GRAPH}/Notes.Read {_GRAPH}/Files.ReadWrite.AppFolder offline_access"
DIA = 86400
VALIDEZ = 90 * DIA
RENOVAR = 7 * DIA  # no en cada ejecución: cuantas menos veces se escriba el secreto, mejor
REINTENTOS = 4
_VOLVER_A_ENTRAR = {"invalid_grant", "interaction_required", "consent_required", "login_required"}
_ENTORNO = ("PATH", "PATHEXT", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR")
_SESION = ("APPDATA", "LOCALAPPDATA", "USERPROFILE", "HOME", "XDG_CONFIG_HOME")  # donde `gh` la guarda
SECRETO, APLICACION = "MICROSOFT_CREDENCIAL", "MICROSOFT_APLICACION"
ENTORNO = "sincronizacion"  # el de GitHub, con acceso solo desde la rama principal


class ErrorAutorizacion(Exception):
    """Microsoft no ha dado el permiso. Nunca incluye su respuesta."""


class AutorizacionCaducada(ErrorAutorizacion):
    """El usuario tiene que volver a autorizar: ha caducado o la ha retirado."""


@dataclass(frozen=True)
class Credencial:
    """Lleva su fecha para saber cuánto le queda sin preguntar a nadie."""

    valor: str = field(repr=False)
    desde: float

    @classmethod
    def de(cls, texto: str) -> Credencial:
        try:
            d = json.loads(texto)
            if isinstance(d["credencial"], str) and d["credencial"]:
                return cls(d["credencial"], float(d["desde"]))
        except (ValueError, KeyError, TypeError):
            pass
        raise ErrorAutorizacion("La credencial guardada no tiene la forma esperada")

    def texto(self) -> str:
        return json.dumps({"credencial": self.valor, "desde": self.desde})

    @property
    def caduca(self) -> float:
        return self.desde + VALIDEZ


def pedir(
    datos: Mapping[str, str],
    sesion: requests.Session | None = None,
    dormir: Callable[[float], None] = time.sleep,
) -> dict:
    """Lo que entrega Microsoft: el permiso de una hora y, casi siempre, una credencial nueva."""
    sesion = sesion or requests.Session()
    for intento in range(REINTENTOS):
        if intento:
            dormir(2**intento)
        try:
            r = sesion.post(DIRECCION, data=dict(datos), timeout=60, allow_redirects=False)
        except requests.RequestException:
            continue
        if r.status_code == 429 or r.status_code >= 500:
            continue
        try:
            respuesta = json.loads(r.content)
            if r.status_code == 200 and respuesta["access_token"]:
                return respuesta
            caducada = respuesta.get("error") in _VOLVER_A_ENTRAR
        except (ValueError, KeyError, TypeError, AttributeError):
            caducada = False
        if caducada:
            raise AutorizacionCaducada("Hay que volver a autorizar") from None
        raise ErrorAutorizacion("Microsoft no ha aceptado la petición") from None
    raise ErrorAutorizacion("Microsoft no responde") from None


def renovar(
    aplicacion: str,
    credencial: Credencial,
    ahora: float,
    sesion: requests.Session | None = None,
    dormir: Callable[[float], None] = time.sleep,
) -> tuple[str, Credencial]:
    """El permiso de una hora y la credencial nueva, que aún hay que guardar."""
    datos = {
        "client_id": aplicacion,
        "grant_type": "refresh_token",
        "refresh_token": credencial.valor,
        "scope": PERMISOS,
    }
    respuesta = pedir(datos, sesion, dormir)
    nueva = respuesta.get("refresh_token")
    return respuesta["access_token"], Credencial(nueva, ahora) if nueva else credencial


class GitHub:
    """Guarda secretos y variables del entorno de sincronización. `gh` cifra los secretos al enviarlos."""

    def __init__(
        self, repositorio: str, entorno: str, permiso: str | None = None, programa: Sequence[str] = ("gh",)
    ):
        """Sin `permiso`, con la sesión que el usuario tenga abierta en su PC."""
        self._repositorio, self._entorno = repositorio, entorno
        self._permiso = permiso
        self._programa = list(programa)

    def preparado(self) -> bool:
        """Si hay sesión y existe el entorno donde se va a guardar."""
        return self._ejecutar(["api", f"repos/{self._repositorio}/environments/{self._entorno}"])

    def guardar(self, nombre: str, valor: str, que: str = "secret") -> bool:
        # el valor va por la entrada: en la orden lo vería cualquier otro programa
        donde = ["--env", self._entorno] if que == "secret" else []  # la app también lee las variables
        return self._ejecutar([que, "set", nombre, "--repo", self._repositorio, *donde], valor)

    def publicar_app(self) -> bool:
        """La vuelve a construir, para que lleve el identificador recién guardado."""
        return self._ejecutar(["workflow", "run", "app.yml", "--repo", self._repositorio])

    def _ejecutar(self, orden: Sequence[str], entrada: str = "") -> bool:
        nombres = _ENTORNO if self._permiso else (*_ENTORNO, *_SESION)
        entorno = {k: os.environ[k] for k in nombres if k in os.environ}
        entorno |= {"GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"}
        if self._permiso:
            entorno["GH_TOKEN"] = self._permiso
        try:
            # `gh` deja un archivo suyo donde se le llama si no encuentra la carpeta del usuario
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as vacia:
                r = subprocess.run(
                    [*self._programa, *orden],
                    input=entrada,
                    capture_output=True,
                    encoding="utf-8",
                    env=entorno,
                    cwd=vacia,
                    timeout=60,
                    check=False,
                )
        except (OSError, subprocess.SubprocessError):
            return False
        return r.returncode == 0
