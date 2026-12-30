"""Dónde empieza párrafo nuevo un texto escrito a mano. Las fórmulas no deciden: esas llenan la hoja."""

from __future__ import annotations

import re
from collections.abc import Sequence
from itertools import takewhile
from statistics import median
from typing import TYPE_CHECKING

from .renglones import altura_letra
from .tinta import Trazo, caja_de

if TYPE_CHECKING:
    from .documento import Elemento

PALABRAS = 3  # con menos, lo escrito es una nota junto a las fórmulas y no un texto
HUECO = 4.5  # en letras, de una línea a la siguiente; las seguidas están a 3 o 4
_PALABRA = re.compile(r"[^\W\d_]{2,}")


def borde_derecho(lineas: Sequence[Sequence[Elemento]]) -> float:
    return max((t.caja[2] for linea in lineas for t in _trazos(linea)), default=0.0)


def empieza_parrafo(
    parrafo: Sequence[Elemento], linea: Sequence[Elemento], sigue: Sequence[Elemento], derecha: float
) -> bool:
    """`linea` es la última del papel que ya está en `parrafo`; `sigue`, la que viene debajo."""
    arriba, abajo = _trazos(linea), _trazos(sigue)
    final = list(takewhile(lambda e: e.tipo == "frase", reversed(parrafo)))
    palabras = sum(len(_PALABRA.findall(re.sub(r"\$[^$]*\$", " ", e.texto))) for e in final)
    if not arriba or not abajo or palabras < PALABRAS:
        return False
    letra = altura_letra([*arriba, *abajo])
    salto = _salto(arriba, abajo, letra)
    if salto <= 0:  # está al lado, no debajo
        return False
    if sigue[0].tipo == "frase" and salto >= HUECO * letra:
        return True
    texto = sigue[0].texto.strip()
    if linea[-1].texto.rstrip().endswith((":", ",")) or (sigue[0].tipo == "frase" and texto[:1].islower()):
        return False
    # cabía detrás y aun así se bajó
    return caja_de(arriba)[2] + letra + _ancho_inicio(sigue[0]) <= derecha


def _trazos(elementos: Sequence[Elemento]) -> list[Trazo]:
    return [t for e in elementos for t in e.trazos]


def _salto(arriba: Sequence[Trazo], abajo: Sequence[Trazo], letra: float) -> float:
    """Se mide donde una línea queda encima de la otra, porque a mano se tuercen."""
    a, b = caja_de(arriba), caja_de(abajo)
    x0, x1 = max(a[0], b[0]) - letra, min(a[2], b[2]) + letra

    def altura(trazos: Sequence[Trazo]) -> float:
        comunes = [t.centro[1] for t in trazos if x0 <= t.centro[0] <= x1]
        return median(comunes or [t.centro[1] for t in trazos])

    return altura(abajo) - altura(arriba)


def _ancho_inicio(e: Elemento) -> float:
    """Lo que ocupa la primera palabra de una frase, o la fórmula entera."""
    if not e.trazos:
        return 0.0
    x0, _, x1, _ = caja_de(e.trazos)
    texto = e.texto.strip()
    if e.tipo != "frase" or not texto:
        return x1 - x0
    return (x1 - x0) * len(texto.split()[0]) / len(texto)
