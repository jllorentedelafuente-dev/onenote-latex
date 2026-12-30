"""Elige entre lo que proponen el lector de imagen y el de trazos. No corrige: solo escoge entre lecturas."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .medicion import tokens

PROPUESTAS = 2  # lecturas del lector de trazos que puntúa también el de imagen
SEGURA = 99.0  # ventaja que se da a una lectura en la que ambos coinciden
_FRACCION = re.compile(r"\\frac \{ (\S+) \} \{ (\S+) \}")
_LETRA = re.compile(
    r"[A-Za-z0-9]|\\(?:alpha|beta|gamma|delta|varepsilon|epsilon|eta|theta|kappa|lambda|mu|nu|xi|pi|rho"
    r"|sigma|tau|phi|chi|psi|omega|Gamma|Delta|Theta|Lambda|Phi|Psi|Sigma|Omega)"
)
_UNE = (
    r"(?:=|\+|-|<|>|/"
    r"|\\(?:cdot|times|leq|geq|neq|Rightarrow|Leftrightarrow|rightarrow|approx|equiv|in|cup|cap)(?![A-Za-z]))"
)
_EMPIEZA = re.compile(rf"\s*{_UNE}")
_ACABA = re.compile(rf"(?<!\\){_UNE}\s*$")


@dataclass(frozen=True)
class Opcion:
    texto: str
    imagen: float  # logaritmo de la probabilidad que le da el lector de imagen
    trazos: float  # lo mismo, el lector de trazos


@dataclass(frozen=True)
class Eleccion:
    texto: str
    ventaja: float  # sobre la segunda lectura; cuanto menor, más dudosa


def comparable(latex: str) -> tuple[str, ...]:
    """Igual para dos lecturas que se imprimen igual; 1/3 y su fracción en vertical cuentan como iguales."""
    return tuple(_FRACCION.sub(r"\1 / \2", " ".join(tokens(latex))).split())


def coinciden(a: str, b: str) -> bool:
    return comparable(a) == comparable(b)


def simbolos(seguras: Iterable[str]) -> Counter[str]:
    """Cuántas veces sale cada letra en lo que ambos lectores leen igual en la página."""
    return Counter(t for x in seguras for t in comparable(x) if _LETRA.fullmatch(t))


def elegir(opciones: Sequence[Opcion], pagina: Counter[str]) -> Eleccion:
    """Mismo peso a cada lector. Las letras de la página solo desempatan entre formas parecidas."""
    mejor: dict[tuple[str, ...], tuple[float, str]] = {}
    for o in opciones:
        clave, nota = comparable(o.texto), o.imagen + o.trazos
        if clave not in mejor or nota > mejor[clave][0]:
            mejor[clave] = (nota, o.texto)
    if not mejor:
        raise ValueError("No hay lecturas entre las que elegir")
    base = max(mejor, key=lambda c: mejor[c][0])
    notas = {c: nota + _pagina(c, base, pagina) for c, (nota, _) in mejor.items()}
    orden = sorted(notas, key=lambda c: -notas[c])
    ventaja = notas[orden[0]] - notas[orden[1]] if len(orden) > 1 else SEGURA
    return Eleccion(mejor[orden[0]][1], ventaja)


def _pagina(a: tuple[str, ...], b: tuple[str, ...], pagina: Counter[str]) -> float:
    if len(a) != len(b):
        return 0.0
    return sum(
        math.log((pagina[x] + 0.5) / (pagina[y] + 0.5))
        for x, y in zip(a, b, strict=True)
        if x != y and _LETRA.fullmatch(x) and _LETRA.fullmatch(y)
    )


def partida(antes: str, despues: str) -> bool:
    """Verdadero si el corte entre dos trozos vecinos cae junto a un signo que los une."""
    return bool(_ACABA.search(antes) or _EMPIEZA.match(despues))
