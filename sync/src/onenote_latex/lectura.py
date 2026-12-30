"""Lee las expresiones de una página con los dos lectores y elige entre ambos."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from .arbitraje import PROPUESTAS, Opcion, coinciden, elegir, partida, simbolos
from .contenido import frases
from .imagen import dibujar, png
from .lector import Lectura
from .lector_trazos import Propuesta
from .renglones import altura_letra, es_flecha
from .tinta import Trazo, caja_de

ANCHO_UNIDA = 20.0  # en alturas de letra; más larga, el lector de imagen la vería demasiado pequeña

FLECHA = r"\Rightarrow"

Tinta = tuple[Trazo, ...]


class DeImagen(Protocol):
    def leer(self, imagen: bytes) -> Lectura: ...
    def puntuar(self, imagen: bytes, texto: str) -> float: ...


class DeTrazos(Protocol):
    def leer(self, trazos: Sequence[Trazo], ajenas: Sequence[str] = ()) -> list[Propuesta]: ...


@dataclass(frozen=True)
class Leida:
    trazos: Tinta
    texto: str
    segura: bool  # ambos lectores coinciden


def leer(
    renglones: Sequence[Sequence[Tinta]],
    de_imagen: DeImagen,
    de_trazos: DeTrazos,
) -> list[list[Leida]]:
    """Cada renglón, de izquierda a derecha. Las frases se devuelven como las lee el de imagen."""
    primeras = [_unir([(t, _imagen(de_imagen, t)) for t in r], de_imagen) for r in renglones]
    son_frase = [frases([x.texto for _, x in r]) for r in primeras]
    propuestas = {
        (i, j): de_trazos.leer(t, [x.texto])
        for i, r in enumerate(primeras)
        for j, (t, x) in enumerate(r)
        if x.texto and not son_frase[i][j] and not es_flecha(t)[0]
    }
    acuerdo = {k for k, p in propuestas.items() if p and coinciden(p[0].texto, primeras[k[0]][k[1]][1].texto)}
    pagina = simbolos(primeras[i][j][1].texto for i, j in acuerdo)
    salida = []
    for i, r in enumerate(primeras):
        fila = []
        for j, (t, x) in enumerate(r):
            p = propuestas.get((i, j))
            if not p or (i, j) in acuerdo:
                fila.append(Leida(t, x.texto, (i, j) in acuerdo or es_flecha(t)[1]))
            else:
                fila.append(Leida(t, _votar(t, x, p, de_imagen, pagina), False))
        salida.append(fila)
    return salida


def _imagen(lector: DeImagen, trazos: Tinta) -> Lectura:
    if es_flecha(trazos)[0]:
        return Lectura(FLECHA, 1.0, 1.0, 0.0)
    return lector.leer(png(dibujar(trazos)))


def _votar(
    trazos: Tinta, suya: Lectura, propuestas: list[Propuesta], lector: DeImagen, pagina: Counter[str]
) -> str:
    imagen = png(dibujar(trazos))
    # el lector de trazos ya ha puntuado la lectura ajena, que está entre sus propuestas
    candidatas = propuestas[:PROPUESTAS]
    candidatas += [p for p in propuestas[PROPUESTAS:] if coinciden(p.texto, suya.texto)]
    opciones = [Opcion(p.texto, lector.puntuar(imagen, p.texto), p.total) for p in candidatas]
    return elegir(opciones, pagina).texto


def _unir(fila: list[tuple[Tinta, Lectura]], lector: DeImagen) -> list[tuple[Tinta, Lectura]]:
    """Vuelve a leer juntos los trozos vecinos cortados junto a un signo: con contexto se leen mejor."""
    grupos: list[list[tuple[Tinta, Lectura]]] = []
    texto = frases([x.texto for _, x in fila])
    for k, (t, x) in enumerate(fila):
        flecha = FLECHA in (x.texto.strip(), fila[k - 1][1].texto.strip())
        if grupos and not flecha and not texto[k] and not texto[k - 1]:
            juntos = sum((g[0] for g in grupos[-1]), ()) + t
            x0, _, x1, _ = caja_de(juntos)
            if partida(grupos[-1][-1][1].texto, x.texto) and x1 - x0 <= ANCHO_UNIDA * altura_letra(juntos):
                grupos[-1].append((t, x))
                continue
        grupos.append([(t, x)])
    salida = []
    for g in grupos:
        juntos = sum((t for t, _ in g), ())
        salida.append(g[0] if len(g) == 1 else (juntos, _imagen(lector, juntos)))
    return salida
