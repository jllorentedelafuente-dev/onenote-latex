"""Una comprobación completa, tal como la lanza GitHub: `python -m onenote_latex`."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable
from datetime import datetime

from .almacen import OneDrive
from .autorizacion import APLICACION, ENTORNO, RENOVAR, SECRETO, Credencial, GitHub, renovar
from .claude import Claude
from .cola import Sincronizacion
from .graph import ClienteGraph
from .mejora import Mejora
from .registro import Mensaje, anotar, protegido


def sincronizar(reloj: Callable[[], float] = time.time) -> None:
    # se sacan del entorno para que ningún programa que se lance después las herede
    guardada = Credencial.de(os.environ.pop(SECRETO, ""))
    de_claude = os.environ.pop("CLAUDE_CREDENCIAL", "")
    de_github = os.environ.pop("GITHUB_CREDENCIAL", "")
    permiso, nueva = renovar(os.environ[APLICACION], guardada, reloj())

    if reloj() - guardada.desde >= RENOVAR:
        repositorio = os.environ.get("GITHUB_REPOSITORY", "")
        # si no se puede guardar se sigue con la anterior, que aún vale; la app avisa cuando le quede poco
        if de_github and GitHub(repositorio, ENTORNO, de_github).guardar(SECRETO, nueva.texto()):
            guardada = nueva
            anotar(Mensaje.RENOVADA)
        else:
            anotar(Mensaje.SIN_RENOVAR)

    cliente = ClienteGraph(permiso)
    # la ruta que da scripts/instalar_claude.py, con la huella ya comprobada
    claude = Claude([os.environ["CLAUDE_PROGRAMA"]], de_claude)
    limite = int(os.environ.get("LIMITE_PAGINAS") or 0)  # 0: sin límite
    almacen = OneDrive(cliente)
    mejora = Mejora(almacen, claude)
    s = Sincronizacion(
        cliente,
        almacen,
        mejora.leer,
        reloj,
        limite or None,
        mejora,
        lambda: claude.uso.gastado if claude.uso else {},
    )
    s.estado.caducan = {"microsoft": guardada.caduca}
    if fecha := os.environ.get("CLAUDE_CADUCA"):  # la apunta el usuario al crearla: no es secreta
        s.estado.caducan["claude"] = datetime.fromisoformat(fecha).timestamp()
    s.ejecutar()


if __name__ == "__main__":
    sys.exit(protegido(sincronizar))
