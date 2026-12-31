"""Localiza los recuadros con los que el usuario separa cada ejercicio."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from dataclasses import dataclass

from .tinta import Caja, Trazo, caja_de

ALTO_MIN = 700  # centésimas de milímetro: cabe una línea escrita
LARGO_MIN = 2500
LARGO_MAX = 200_000  # dos metros: un trazo así está dañado
TRAZOS_MAX = 4  # un recuadro a mano puede hacerse en cuatro rayas
PEGADO = 0.92  # parte del recorrido que debe ir junto a un borde
CUBIERTO = 0.75  # parte de cada lado que debe estar dibujada
PUNTOS_REGLA = 5
ENTERO = 0.95  # lo mismo cuando falta un lado
BORRON = 200
REDONDEO = 10


@dataclass(frozen=True)
class Seccion:
    """`borde` y `trazos` son índices de la página; sin borde, es lo escrito fuera de los recuadros."""

    trazos: tuple[int, ...]
    caja: Caja
    borde: tuple[int, ...] = ()
    huella: str = ""


def es_marco(trazos: Sequence[Trazo]) -> bool:
    x0, y0, x1, y1 = caja_de(trazos)
    ancho, alto = x1 - x0, y1 - y0
    if min(ancho, alto) < ALTO_MIN or not LARGO_MIN <= max(ancho, alto) <= LARGO_MAX:
        return False
    margen = max(60.0, 0.06 * min(ancho, alto))
    celdas: list[set[int]] = [set(), set(), set(), set()]
    total = pegado = 0.0
    n = 40
    for t in trazos:
        for a, b in zip(t.puntos, t.puntos[1:], strict=False):
            largo = math.dist(a, b)
            pasos = max(1, math.ceil(largo / (min(ancho, alto) / (2 * n))))
            for i in range(pasos):
                f = (i + 0.5) / pasos
                x, y = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
                total += largo / pasos
                lados = (y - y0, y1 - y, x - x0, x1 - x)
                if min(lados) <= margen:
                    pegado += largo / pasos
                for k, d in enumerate(lados):
                    if d <= margen:
                        u = (x - x0) / ancho if k < 2 else (y - y0) / alto
                        celdas[k].add(min(n - 1, int(u * n)))
    if not total or pegado / total < PEGADO:
        return False
    if all(len(c) >= CUBIERTO * n for c in celdas):
        return True
    # con la herramienta de líneas a veces se aprovecha un lado del recuadro vecino
    con_regla = all(len(t.puntos) <= PUNTOS_REGLA for t in trazos)
    return con_regla and sum(len(c) >= ENTERO * n for c in celdas) == 3


def forma(trazos: Sequence[Trazo]) -> str:
    """No cambia al mover o redimensionar el recuadro, solo si cambia lo escrito."""
    x0, y0, _, _ = caja_de(trazos)
    partes = sorted(
        t.color
        + ";"
        + " ".join(f"{round((x - x0) / REDONDEO)},{round((y - y0) / REDONDEO)}" for x, y in t.puntos)
        for t in trazos
    )
    return hashlib.sha256("|".join(partes).encode()).hexdigest()


def _por_columnas(cajas: dict[int, Caja]) -> list[int]:
    """De arriba abajo dentro de cada columna, y las columnas de izquierda a derecha."""
    columnas: list[list[int]] = []
    for i in sorted(cajas, key=lambda i: cajas[i][0]):
        a = cajas[i]
        for columna in columnas:
            comunes = [min(a[2], cajas[j][2]) - max(a[0], cajas[j][0]) for j in columna]
            anchos = [min(a[2] - a[0], cajas[j][2] - cajas[j][0]) for j in columna]
            if any(c >= 0.5 * w for c, w in zip(comunes, anchos, strict=True)):
                columna.append(i)
                break
        else:
            columnas.append([i])
    return [i for columna in columnas for i in sorted(columna, key=lambda i: cajas[i][1])]


def dentro(punto: tuple[float, float], c: Caja) -> bool:
    return c[0] <= punto[0] <= c[2] and c[1] <= punto[1] <= c[3]


def separar(trazos: Sequence[Trazo], otros: Sequence[tuple[float, float]] = ()) -> list[Seccion]:
    """Secciones en orden de lectura. Lo escrito fuera de los recuadros va al final.

    `otros` son los sitios donde hay algo que no es tinta: un recuadro con eso dentro no está vacío.
    """
    marcos: list[tuple[int, ...]] = []
    usados: set[int] = set()
    # primero los de menos trazos: si no, el marco se lleva lo último escrito antes de dibujarlo
    for n in range(1, TRAZOS_MAX + 1):
        for i in range(len(trazos) - n + 1):
            grupo = tuple(range(i, i + n))
            if not usados.intersection(grupo) and es_marco([trazos[k] for k in grupo]):
                marcos.append(grupo)
                usados.update(grupo)
    marcos.sort()
    cajas = {k: caja_de([trazos[i] for i in g]) for k, g in enumerate(marcos)}
    area = {k: (c[2] - c[0]) * (c[3] - c[1]) for k, c in cajas.items()}
    centros = {k: ((c[0] + c[2]) / 2, (c[1] + c[3]) / 2) for k, c in cajas.items()}
    # un rectángulo dentro de otro es parte de un dibujo
    fuera = {
        k: c
        for k, c in cajas.items()
        if not any(area[j] > area[k] and dentro(centros[k], cajas[j]) for j in cajas if j != k)
    }
    bordes = {i for k in fuera for i in marcos[k]}
    contenido: dict[int, list[int]] = {k: [] for k in fuera}
    sueltos: list[int] = []
    for i, t in enumerate(trazos):
        if i in bordes or not t.visible:
            continue
        donde = [k for k, c in fuera.items() if dentro(t.centro, c)]
        # si dos recuadros se solapan, gana aquel cuyo borde queda más lejos del trazo
        (contenido[max(donde, key=lambda k: _hondura(t.centro, fuera[k]))] if donde else sueltos).append(i)
    lindes = {k: _lindes(trazos, v) for k, v in contenido.items()}
    contenido = {k: [i for i in v if i not in lindes[k]] for k, v in contenido.items()}
    llenos = {k: c for k, c in fuera.items() if contenido[k] or any(dentro(p, c) for p in otros)}
    # un rectángulo vacío no separa nada: es un dibujo
    sueltos = sorted([*sueltos, *(i for k in fuera if k not in llenos for i in marcos[k])])
    secciones = [
        Seccion(
            tuple(contenido[k]),
            fuera[k],
            (*marcos[k], *lindes[k]),
            forma([trazos[i] for i in contenido[k]]) if contenido[k] else "",
        )
        for k in _por_columnas(llenos)
    ]
    sueltos = [i for i in sueltos if not any(_borron(trazos[i].caja, c) for c in fuera.values())]
    sin_lindes = set(sueltos) - set(_lindes(trazos, sueltos))
    sueltos = [i for i in sueltos if i in sin_lindes]
    if sueltos:
        resto = [trazos[i] for i in sueltos]
        secciones.append(Seccion(tuple(sueltos), caja_de(resto), (), forma(resto)))
    return secciones


def _lindes(trazos: Sequence[Trazo], suyos: Sequence[int]) -> tuple[int, ...]:
    """Lados de un recuadro dibujados como líneas sueltas: rectas que bordean toda la tinta por fuera."""
    lindes: list[int] = []
    rectas = [i for i in suyos if _es_recta(trazos[i])]
    for i in rectas:
        resto = [trazos[j] for j in suyos if j != i and j not in rectas]
        if not resto:
            break
        c, r = trazos[i].caja, caja_de(resto)
        eje = 0 if c[2] - c[0] > c[3] - c[1] else 1  # 0: tumbada
        cubre = min(c[eje + 2], r[eje + 2]) - max(c[eje], r[eje]) >= CUBIERTO * (r[eje + 2] - r[eje])
        fuera = c[3 - eje] <= r[1 - eje] or c[1 - eje] >= r[3 - eje]
        if cubre and fuera:
            lindes.append(i)
    return tuple(lindes)


def _borron(c: Caja, marco: Caja) -> bool:
    """Una marca diminuta sobre el borde, al empezar o rematar el recuadro."""
    if max(c[2] - c[0], c[3] - c[1]) > BORRON:
        return False
    en_x = marco[0] - BORRON <= c[0] and c[2] <= marco[2] + BORRON
    en_y = marco[1] - BORRON <= c[1] and c[3] <= marco[3] + BORRON
    pegado = any(abs(c[i] - marco[j]) <= BORRON for i, j in ((0, 0), (2, 0), (0, 2), (2, 2)))
    pegado |= any(abs(c[i] - marco[j]) <= BORRON for i, j in ((1, 1), (3, 1), (1, 3), (3, 3)))
    return en_x and en_y and pegado


def _es_recta(t: Trazo) -> bool:
    x0, y0, x1, y1 = t.caja
    largo, grueso = max(x1 - x0, y1 - y0), min(x1 - x0, y1 - y0)
    return largo >= LARGO_MIN and grueso <= 0.03 * largo


def _hondura(p: tuple[float, float], c: Caja) -> float:
    return min(p[0] - c[0], c[2] - p[0], p[1] - c[1], c[3] - p[1])
