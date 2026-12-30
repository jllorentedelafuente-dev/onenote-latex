"""Pregunta a Claude con la suscripción del usuario y deja de hacerlo antes de agotar sus límites.

Usa Claude Code sin herramientas: solo puede devolver texto. Ningún error incluye lo que se leía.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import tempfile
import threading
from collections.abc import Sequence
from dataclasses import dataclass

TOPE = 0.8  # parte de cada límite a partir de la cual no se lee más (decisión del usuario)
ESPERA = 300  # segundos
_VENTANAS = {"five_hour": "5 horas", "seven_day": "semanal"}
# lo justo para arrancar; con la credencial de Microsoft u otros secretos no tiene nada que hacer
_ENTORNO = (
    "PATH",
    "PATHEXT",
    "SYSTEMROOT",
    "COMSPEC",
    "TEMP",
    "TMP",
    "TMPDIR",
    "LANG",
    "HOME",
    "USERPROFILE",
)
_AJUSTES = {"DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}


class ErrorClaude(Exception):
    """Claude no ha respondido o no se puede saber cuánto se ha gastado."""


class LimiteAlcanzado(Exception):
    """Hay que esperar: `renueva` es la hora (segundos desde 1970) en la que se renueva el límite."""

    def __init__(self, limite: str, renueva: int):
        super().__init__(f"Límite {limite} alcanzado")
        self.limite = limite
        self.renueva = renueva


class UsoExtraActivo(Exception):
    """La cuenta permite gastar por encima del plan. No se lee hasta que el usuario lo desactive."""


@dataclass(frozen=True)
class Uso:
    """Parte gastada de cada límite, de 0 a 1, y cuándo se renueva."""

    gastado: dict[str, float]
    renueva: dict[str, int]

    def comprobar(self, tope: float) -> None:
        llenos = [v for v in _VENTANAS if self.gastado[v] >= tope]
        if llenos:
            v = max(llenos, key=lambda x: self.renueva[x])
            raise LimiteAlcanzado(_VENTANAS[v], self.renueva[v])


def _uso(info: dict) -> Uso:
    """Exige que todo esté claro: si falta un dato, es como no saberlo."""
    if info.get("isUsingOverage") is not False or info.get("overageStatus") != "rejected":
        raise UsoExtraActivo("El uso extra de pago no consta como desactivado")
    ventanas = info["unifiedWindows"]
    return Uso(
        {v: float(ventanas[v]["utilization"]) for v in _VENTANAS},
        {v: int(ventanas[v]["resetsAt"]) for v in _VENTANAS},
    )


class Claude:
    def __init__(
        self, programa: Sequence[str] = ("claude",), credencial: str | None = None, tope: float = TOPE
    ):
        self._programa = list(programa)
        self._credencial = credencial
        self._tope = tope
        self._cerrojo = threading.Lock()
        self.uso: Uso | None = None

    def preguntar(self, instrucciones: str, imagenes: Sequence[bytes], texto: str, modelo: str) -> str:
        with self._cerrojo:  # antes de la primera pregunta de verdad hay que saber cuánto queda
            if self.uso is None:
                self._pedir("Responde: ok", [], "ok", "haiku")
        self.uso.comprobar(self._tope)
        return self._pedir(instrucciones, imagenes, texto, modelo)

    def _pedir(self, instrucciones: str, imagenes: Sequence[bytes], texto: str, modelo: str) -> str:
        contenido: list[dict] = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": base64.b64encode(i).decode(),
                },
            }
            for i in imagenes
        ]
        mensaje = {"role": "user", "content": [*contenido, {"type": "text", "text": texto}]}
        orden = [*self._programa, "-p", "--input-format", "stream-json", "--output-format", "stream-json"]
        orden += ["--verbose", "--model", modelo, "--system-prompt", instrucciones, "--tools", ""]
        orden += ["--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands"]
        orden += ["--no-session-persistence"]
        entorno = {k: os.environ[k] for k in _ENTORNO if k in os.environ} | _AJUSTES
        if self._credencial:
            entorno["CLAUDE_CODE_OAUTH_TOKEN"] = self._credencial
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as vacia:
                r = subprocess.run(
                    orden,
                    input=json.dumps({"type": "user", "message": mensaje}) + "\n",
                    capture_output=True,  # la salida contiene lo leído: nunca va al registro
                    encoding="utf-8",
                    env=entorno,
                    cwd=vacia,
                    timeout=ESPERA,
                    check=False,
                )
            sucesos = [json.loads(linea) for linea in r.stdout.splitlines() if linea.startswith("{")]
            limites = [s["rate_limit_info"] for s in sucesos if s.get("type") == "rate_limit_event"]
            if not limites:
                raise ErrorClaude("Claude no informa del uso de los límites")
            self.uso = _uso(limites[-1])
            final = next(s for s in reversed(sucesos) if s.get("type") == "result")
            if limites[-1].get("status") == "rejected":
                self.uso.comprobar(0.0)
            if final.get("is_error") or final.get("subtype") != "success":
                raise ErrorClaude("Claude ha devuelto un error")
            return str(final["result"])
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, StopIteration):
            raise ErrorClaude("Claude no ha respondido como se esperaba") from None
