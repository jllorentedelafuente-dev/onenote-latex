"""El fluorescente: qué se ha escrito con él, y qué expresiones resalta lo demás."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace

from .documento import Bloque, Elemento
from .recuadros import es_marco
from .tinta import Caja, Trazo

PASO = 100.0  # entre los puntos que se miran, en centésimas de milímetro
PUNTOS_MAX = 3000
CERCA = 250.0  # una raya puesta debajo de una línea, sin llegar a tocarla
CUBIERTO = 0.3  # parte de una expresión que basta para darla por resaltada
SUYA = 0.5  # o parte de la raya que cae en ella: se ha resaltado una sola palabra
RECTA = 1.3  # lo que mide el recorrido respecto a su diagonal: al subrayar, casi lo mismo


def _puntos(t: Trazo) -> list[tuple[float, float]]:
    # un trazo dañado puede medir kilómetros: nunca más de unos miles de puntos
    paso = max(PASO, sum(math.dist(a, b) for a, b in zip(t.puntos, t.puntos[1:], strict=False)) / PUNTOS_MAX)
    salida = [t.puntos[0]]
    for a, b in zip(t.puntos, t.puntos[1:], strict=False):
        n = max(1, math.ceil(math.dist(a, b) / paso))
        salida += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
    return salida


class _Zona:
    """Lo que queda a menos de cierta distancia de una raya."""

    def __init__(self, raya: Trazo, margen: float = 0.0):
        self._radio = max(raya.grosor / 2, PASO / 2) + margen
        x0, y0, x1, y1 = raya.caja
        self._caja = x0 - self._radio, y0 - self._radio, x1 + self._radio, y1 + self._radio
        self._celdas: dict[tuple[int, int], list[tuple[float, float]]] = {}
        for p in _puntos(raya):
            self._celdas.setdefault(self._celda(p), []).append(p)

    def _celda(self, p: tuple[float, float]) -> tuple[int, int]:
        return int(p[0] // self._radio), int(p[1] // self._radio)

    def cuantos(self, t: Trazo) -> int:
        a, b = t.caja, self._caja
        if a[0] > b[2] or a[2] < b[0] or a[1] > b[3] or a[3] < b[1]:
            return 0
        return sum(map(self._cubre, _puntos(t)))

    def _cubre(self, p: tuple[float, float]) -> bool:
        i, j = self._celda(p)
        return any(
            math.dist(p, q) <= self._radio
            for di in (-1, 0, 1)
            for dj in (-1, 0, 1)
            for q in self._celdas.get((i + di, j + dj), ())
        )


def escritos(marcador: Sequence[Trazo], tinta: Sequence[Trazo], ocupado: Sequence[Caja] = ()) -> set[int]:
    """Los trazos de fluorescente que son escritura o el recuadro de un ejercicio, y no un resaltado.

    Escribir se hace en un hueco y con curvas; resaltar, encima de algo. `ocupado` son las imágenes.
    """
    marcos = {
        k for k, t in enumerate(marcador) if es_marco([t]) and any(_en(x.centro, t.caja) for x in tinta)
    }
    grupos: list[set[int]] = []
    for k in range(len(marcador)):
        if k in marcos:
            continue
        juntos = [g for g in grupos if any(_vecinos(marcador[k], marcador[j]) for j in g)]
        grupos = [g for g in grupos if g not in juntos] + [{k}.union(*juntos)]
    salida = set(marcos)
    for g in grupos:
        rayas = [marcador[k] for k in g]
        if not any(map(_con_curvas, rayas)) or any(_en(t.centro, c) for t in rayas for c in ocupado):
            continue
        zonas = [_Zona(t, CERCA) for t in rayas]
        if not any(z.cuantos(t) for z in zonas for t in tinta):
            salida |= g
    return salida


def _en(p: tuple[float, float], c: Caja) -> bool:
    return c[0] <= p[0] <= c[2] and c[1] <= p[1] <= c[3]


def _vecinos(a: Trazo, b: Trazo) -> bool:
    m = max(a.grosor, b.grosor) + CERCA
    p, q = a.caja, b.caja
    return p[0] - m <= q[2] and q[0] - m <= p[2] and p[1] - m <= q[3] and q[1] - m <= p[3]


def _con_curvas(t: Trazo) -> bool:
    x0, y0, x1, y1 = t.caja
    largo = sum(math.dist(a, b) for a, b in zip(t.puntos, t.puntos[1:], strict=False))
    return largo > RECTA * max(math.hypot(x1 - x0, y1 - y0), t.grosor)


def resaltar(
    bloques: Sequence[Bloque], marcador: Sequence[Trazo], tinta: Sequence[Sequence[Trazo]]
) -> list[Bloque]:
    """Pone a cada expresión las rayas que la resaltan. `tinta` es toda la de cada bloque.

    Así una raya sobre algo que ya no está entre las expresiones, como el nombre del ejercicio, no se pierde.
    """
    if not marcador:
        return list(bloques)
    todos = [(i, e) for i, b in enumerate(bloques) for r in b.renglones for e in r.elementos if e.trazos]
    largos = [sum(len(_puntos(t)) for t in e.trazos) for _, e in todos]
    marcas: dict[int, list[Trazo]] = {}
    cubierto = [0] * len(todos)
    parte: dict[int, list[Trazo]] = {}  # rayas que tocan algo de una expresión, por si entre varias la cubren
    nombres: dict[int, str] = {}
    for raya in marcador:
        for margen in (0.0, CERCA):
            zona = _Zona(raya, margen)
            tocados = [sum(map(zona.cuantos, e.trazos)) for _, e in todos]
            total = sum(tocados)
            if total:
                break
            i = next((i for i, suya in enumerate(tinta) if any(map(zona.cuantos, suya))), None)
            if i is not None:
                if bloques[i].nombre:
                    nombres.setdefault(i, raya.color)
                break
        for k, n in enumerate(tocados):
            if not n:
                continue
            if margen:  # está debajo: es de lo que más tiene encima
                if n >= CUBIERTO * total:
                    marcas.setdefault(k, []).append(raya)
                continue
            cubierto[k] += n
            parte.setdefault(k, []).append(raya)
            if n >= SUYA * total:
                marcas.setdefault(k, []).append(raya)
    for k, rayas in parte.items():
        if cubierto[k] >= CUBIERTO * largos[k]:
            marcas[k] = rayas
    por_elemento = {id(todos[k][1]): tuple(rayas) for k, rayas in marcas.items()}

    def con_marcas(e: Elemento) -> Elemento:
        return replace(e, marcas=por_elemento[id(e)]) if id(e) in por_elemento else e

    return [
        replace(
            b,
            marca=nombres.get(i, ""),
            renglones=tuple(replace(r, elementos=tuple(map(con_marcas, r.elementos))) for r in b.renglones),
        )
        for i, b in enumerate(bloques)
    ]


def sobre_imagenes(marcador: Sequence[Trazo], caja: Caja) -> tuple[Trazo, ...]:
    return tuple(t for t in marcador if _en(t.centro, caja))
