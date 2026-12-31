"""Lo que el usuario ha corregido a mano. Manda sobre cualquier lectura mientras no cambie la tinta."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace

from .documento import Bloque, Elemento
from .recuadros import forma
from .tinta import Trazo
from .transcripcion import bloque

FORMATO = 1
PARECIDO = 0.5  # parte de los trazos que deben coincidir para ser el mismo recuadro, ya cambiado


def recuperar(datos: bytes | None) -> dict[str, Bloque]:
    """Los recuadros corregidos por su huella, el más reciente al final.

    Si el archivo no se entiende, falla: publicar la página sin las correcciones sería perderlas.
    """
    if datos is None:
        return {}
    guardado = json.loads(datos)
    if guardado["formato"] != FORMATO:
        raise ValueError("Correcciones de otro formato")
    recuadros = sorted(guardado["recuadros"].items(), key=lambda r: r[1]["fecha"])
    return {huella: _dar_por_buenas(bloque(b)) for huella, b in recuadros}


def _dar_por_buenas(b: Bloque) -> Bloque:
    def buena(e: Elemento) -> Elemento:
        return replace(e, confianza=1.0, otra="") if e.revisado else e

    return replace(_cambiar(b, buena), anterior="")


def _cambiar(b: Bloque, cambio) -> Bloque:
    filas = (replace(r, elementos=tuple(map(cambio, r.elementos))) for r in b.renglones)
    return replace(b, renglones=tuple(filas))


def por_leer(corregidas: Mapping[str, Bloque]) -> dict[str, Elemento]:
    """El texto que el usuario separó de un dibujo sin escribirlo él."""
    return {
        e.leer: e
        for b in corregidas.values()
        for r in b.renglones
        for e in r.elementos
        if e.leer and e.trazos
    }


def completar(corregidas: Mapping[str, Bloque], partes: Mapping[str, Bloque]) -> dict[str, Bloque]:
    """Pone lo leído donde estaba la tinta sin leer."""

    def leidos(e: Elemento) -> tuple[Elemento, ...]:
        return tuple(x for r in partes[e.leer].renglones for x in r.elementos) if e.leer in partes else (e,)

    return {
        h: replace(
            b,
            renglones=tuple(
                replace(r, elementos=tuple(x for e in r.elementos for x in leidos(e))) for r in b.renglones
            ),
        )
        for h, b in corregidas.items()
    }


def relacionar(secciones: Mapping[str, Bloque], corregidas: Mapping[str, Bloque]) -> dict[str, Bloque]:
    """Señala los recuadros que se corrigieron y después han cambiado, para que se revisen otra vez.

    De la corrección antigua se conserva lo que sigue escrito con los mismos trazos.
    """
    salida = {h: replace(b, anterior="") for h, b in secciones.items()}
    for antigua, corregida in corregidas.items():
        if antigua in secciones:
            continue
        actual = _sucesora(corregida, salida)
        if actual and actual not in corregidas:
            salida[actual] = replace(_reponer(salida[actual], corregida), anterior=antigua)
    return salida


def _trazos(b: Bloque) -> list[Trazo]:
    return [t for r in b.renglones for e in r.elementos for t in e.trazos]


def _sucesora(antigua: Bloque, secciones: Mapping[str, Bloque]) -> str | None:
    """La sección que más trazos comparte con ella; si se reescribió entera, la del mismo nombre."""
    formas = Counter(forma([t]) for t in _trazos(antigua))
    mejor, comunes = None, 0
    for huella, b in secciones.items():
        otras = Counter(forma([t]) for t in _trazos(b))
        n = (formas & otras).total()
        if n > comunes and n >= PARECIDO * min(formas.total(), otras.total()):
            mejor, comunes = huella, n
    if mejor is None and antigua.nombre:
        mejor = next((h for h, b in secciones.items() if b.nombre == antigua.nombre), None)
    return mejor


def _reponer(b: Bloque, corregida: Bloque) -> Bloque:
    revisados = {
        forma(e.trazos): e for r in corregida.renglones for e in r.elementos if e.revisado and e.trazos
    }

    def repuesto(e: Elemento) -> Elemento:
        bueno = revisados.get(forma(e.trazos)) if e.trazos else None
        return replace(bueno, trazos=e.trazos) if bueno else e

    return _cambiar(b, repuesto)
