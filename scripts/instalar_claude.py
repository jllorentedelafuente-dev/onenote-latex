"""Descarga Claude Code en una versión exacta y solo lo deja listo si es el archivo previsto.

    python scripts/instalar_claude.py <carpeta>

Escribe en pantalla la ruta del programa. Si ya estaba (por ejemplo, en la caché de GitHub), vuelve a
comprobar su huella. Solo usa la biblioteca estándar.

Para cambiar de versión: descargar `manifest.json` y `manifest.json.sig` de la nueva, comprobar la firma
con `gpg --verify` y la clave 31DD DE24 DDFA B679 F42D 7BD2 BAA9 29FF 1A7E CACE de Anthropic, copiar aquí
las huellas y repetir la medición de aciertos antes de usarla: `sonnet` puede pasar a ser otro modelo.
"""

from __future__ import annotations

import hashlib
import platform
import secrets
import sys
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

VERSION = "2.1.358"  # firma comprobada el 2026-12-30
ORIGEN = "https://downloads.claude.ai/claude-code-releases"
ARCHIVOS = {  # plataforma: nombre, tamaño y huella SHA-256
    "linux-x64": ("claude", 326460080, "b4867406bbf4053e627d466a46dde08b509962e4f0cd240deefc08ed440617d5"),
    "win32-x64": (
        "claude.exe",
        328540832,
        "3aa9da6362ba934b2fd096415918aab8281aa8c9d0fd03341477de9fbfaf5454",
    ),
}
TROZO = 1 << 20


class Rechazado(Exception):
    """Lo descargado no es el archivo previsto."""


def _abrir(url: str) -> BinaryIO:
    return urllib.request.urlopen(url, timeout=60)  # noqa: S310 - siempre https, desde ORIGEN


def _huella(archivo: Path) -> str:
    with archivo.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def instalar(carpeta: Path, plataforma: str, abrir: Callable[[str], BinaryIO] = _abrir) -> Path:
    nombre, tamano, huella = ARCHIVOS[plataforma]
    programa = carpeta / VERSION / nombre
    if programa.is_file():
        if _huella(programa) == huella:
            return programa
        programa.unlink()
    programa.parent.mkdir(parents=True, exist_ok=True)
    # hasta estar comprobado no tiene ni su nombre ni permiso para ejecutarse
    provisional = programa.with_name(f"sin-comprobar-{secrets.token_hex(8)}.parte")
    try:
        with abrir(f"{ORIGEN}/{VERSION}/{plataforma}/{nombre}") as origen, provisional.open("wb") as destino:
            leido, suma = 0, hashlib.sha256()
            while trozo := origen.read(TROZO):
                leido += len(trozo)
                if leido > tamano:
                    break
                suma.update(trozo)
                destino.write(trozo)
        if leido != tamano or suma.hexdigest() != huella:
            raise Rechazado
        provisional.chmod(0o755)
        provisional.replace(programa)
    finally:
        provisional.unlink(missing_ok=True)
    return programa


def main(argumentos: list[str]) -> int:
    if len(argumentos) != 1:
        print("Uso: python scripts/instalar_claude.py <carpeta>", file=sys.stderr)
        return 2
    plataforma = {"Linux": "linux-x64", "Windows": "win32-x64"}.get(platform.system(), "")
    if platform.machine().lower() not in ("x86_64", "amd64") or plataforma not in ARCHIVOS:
        print("No hay una huella prevista para este sistema", file=sys.stderr)
        return 1
    try:
        print(instalar(Path(argumentos[0]).resolve(), plataforma))
    except Rechazado:
        print("RECHAZADO: el archivo no es el previsto. No se ha instalado nada.", file=sys.stderr)
        return 1
    except OSError:
        print("No se ha podido descargar Claude Code", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
