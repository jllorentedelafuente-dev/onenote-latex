"""Convierte el InkML de OneNote en trazos con posición, color, grosor y orden de escritura."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from xml.etree import ElementTree

_INK = "{http://www.w3.org/2003/InkML}"
_ID = "{http://www.w3.org/XML/1998/namespace}id"

Caja = tuple[float, float, float, float]


class ErrorTinta(ValueError):
    """Tinta ilegible. El mensaje nunca incluye su contenido."""


@dataclass(frozen=True)
class Trazo:
    puntos: tuple[tuple[float, float], ...]  # centésimas de milímetro
    color: str = "#000000"
    grosor: float = 37.5

    @cached_property
    def caja(self) -> Caja:
        xs, ys = [x for x, _ in self.puntos], [y for _, y in self.puntos]
        return min(xs), min(ys), max(xs), max(ys)

    @property
    def centro(self) -> tuple[float, float]:
        c = self.caja
        return (c[0] + c[2]) / 2, (c[1] + c[3]) / 2

    @property
    def visible(self) -> bool:
        return self.color != "#FFFFFF"


def caja_de(trazos: Iterable[Trazo]) -> Caja:
    cajas = [t.caja for t in trazos]
    return (
        min(c[0] for c in cajas),
        min(c[1] for c in cajas),
        max(c[2] for c in cajas),
        max(c[3] for c in cajas),
    )


def _color(valor: str) -> str:
    """El color acaba dentro del LaTeX y del original: solo se admite la forma #RRGGBB."""
    return valor.upper() if re.fullmatch(r"#[0-9A-Fa-f]{6}", valor) else "#000000"


def leer(inkml: bytes) -> list[Trazo]:
    """Trazos en el orden en que se escribieron."""
    try:
        texto = inkml.decode("utf-8-sig")
        # OneNote nunca declara entidades; admitirlas permitiría agotar la memoria.
        if "<!" in texto.replace("<!--", ""):
            raise ErrorTinta("La tinta contiene declaraciones no admitidas")
        raiz = ElementTree.fromstring(texto)  # noqa: S314
        plumas = {}
        for pluma in raiz.iter(_INK + "brush"):
            datos = {p.get("name"): p.get("value", "") for p in pluma.iter(_INK + "brushProperty")}
            plumas["#" + pluma.get(_ID, "")] = (
                _color(datos.get("color", "")),
                float(datos.get("width", 37.5)),
            )
        trazos = []
        for t in raiz.iter(_INK + "trace"):
            puntos = tuple(
                (float(v[0]), float(v[1])) for v in (p.split() for p in (t.text or "").split(",")) if v
            )
            if puntos:
                trazos.append(Trazo(puntos, *plumas.get(t.get("brushRef", ""), ("#000000", 37.5))))
        return trazos
    except (ElementTree.ParseError, UnicodeDecodeError, IndexError, ValueError) as error:
        if isinstance(error, ErrorTinta):
            raise
        raise ErrorTinta("La tinta no tiene el formato esperado") from None
