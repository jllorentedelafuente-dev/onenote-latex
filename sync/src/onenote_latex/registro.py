"""Lo único que puede escribirse en el registro público: mensajes de una lista cerrada y códigos de error.

Ni siquiera cuántas páginas hay o se convierten: eso queda en la carpeta de la app, en OneDrive.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from enum import StrEnum

import requests

from .autorizacion import AutorizacionCaducada, ErrorAutorizacion
from .claude import ErrorClaude, LimiteAlcanzado, UsoExtraActivo
from .goodnotes import ErrorGoodNotes
from .graph import ErrorGraph
from .tinta import ErrorTinta


class Mensaje(StrEnum):
    INICIO = "Comprobación iniciada"
    SECCIONES_OMITIDAS = "Alguna sección no se puede abrir"
    FALLIDAS = "Alguna página ha dado error: el detalle está en OneDrive"
    RENOVADA = "Autorización de Microsoft renovada"
    SIN_RENOVAR = "No se ha podido guardar la autorización renovada: sigue valiendo la anterior"
    ESPERA = "En espera: límite de la suscripción"
    USO_EXTRA = "Detenido: el uso extra de pago no consta como desactivado"
    FIN = "Comprobación terminada"
    ERROR = "Detenido por un error, código"


_CODIGOS: tuple[tuple[type[BaseException], int], ...] = (
    (LimiteAlcanzado, 10),
    (UsoExtraActivo, 11),
    (ErrorClaude, 12),
    (ErrorTinta, 20),
    (ErrorGoodNotes, 21),
    (ErrorGraph, 30),
    (requests.RequestException, 31),
    (AutorizacionCaducada, 32),
    (ErrorAutorizacion, 33),
    (OSError, 40),
    (MemoryError, 41),
)
INESPERADO = 99


def codigo(error: BaseException) -> int:
    """Reduce una excepción a un número: su texto podría llevar un título o parte de una nota."""
    return next((n for tipo, n in _CODIGOS if isinstance(error, tipo)), INESPERADO)


def anotar(mensaje: Mensaje, numero: int | None = None) -> None:
    con_codigo = mensaje is Mensaje.ERROR and type(numero) is int
    if not isinstance(mensaje, Mensaje) or not (numero is None or con_codigo):
        raise TypeError("El registro solo admite mensajes de la lista y códigos de error")
    print(mensaje.value if numero is None else f"{mensaje.value}: {numero}", flush=True)


def protegido(tarea: Callable[[], None]) -> int:
    """Ejecuta la tarea sin que ninguna excepción llegue a la pantalla."""
    try:
        tarea()
    except KeyboardInterrupt:
        return 130
    except BaseException as error:
        anotar(Mensaje.ERROR, codigo(error))
        sys.last_value = sys.last_exc = None
        return 1
    return 0
