"""Separa la tinta de una sección en renglones y cada renglón en expresiones."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from itertools import accumulate
from statistics import median

from .tinta import Caja, Trazo

ALCANCE = 2.0  # hueco máximo entre vecinos de un renglón
COMUN = 0.3  # parte de la altura que comparten dos vecinos
SEGUIDOS = 12  # trazos entre dos vecinos escritos a la vez
CORTA = 2.0  # raya que puede no ser de fracción
PIEZA = 5  # trazos de una pieza que no puede ser un renglón por sí sola
ANCHO_PIEZA = 2.0
SUELTO = 0.8  # a qué distancia se une a su vecino
SUELTO_MENUDO = 1.6  # lo mismo para una tilde, un punto o un guion
HUECO = 1.35  # espacio que separa dos expresiones, en alturas de letra
ALCANCE_ALTO = 1.5
PEGADO = 1.6  # distancia máxima de una raya de fracción a lo que lleva encima o debajo


class _Grupos:
    def __init__(self, n: int):
        self._p = list(range(n))

    def raiz(self, i: int) -> int:
        while self._p[i] != i:
            self._p[i] = self._p[self._p[i]]
            i = self._p[i]
        return i

    def unir(self, i: int, j: int) -> None:
        self._p[self.raiz(i)] = self.raiz(j)

    def listas(self) -> list[list[int]]:
        r: dict[int, list[int]] = {}
        for i in range(len(self._p)):
            r.setdefault(self.raiz(i), []).append(i)
        return list(r.values())


def altura_letra(trazos: Sequence[Trazo]) -> float:
    lados = [max(t.caja[2] - t.caja[0], t.caja[3] - t.caja[1]) for t in trazos]
    return max(80.0, median([v for v in lados if v > 60] or [200.0]))


def _hueco_x(a: Caja, b: Caja) -> float:
    return max(a[0], b[0]) - min(a[2], b[2])


def _comun_y(a: Caja, b: Caja) -> float:
    return min(a[3], b[3]) - max(a[1], b[1])


def separar(trazos: Sequence[Trazo]) -> list[list[list[int]]]:
    """Renglones de arriba abajo; en cada uno, expresiones de izquierda a derecha (índices)."""
    if not trazos:
        return []
    h = altura_letra(trazos)
    c = [t.caja for t in trazos]
    n = len(c)
    g = _Grupos(n)
    _fracciones(g, c, h)
    enteras = {i: tuple(b) for b in g.listas() for i in b}
    _altos(g, c, h)
    bloques = g.listas()
    # 2. vecinos a la misma altura; los signos bajos («-», «·») cuentan como si midieran media letra
    alta = [_estirar(b, 0.7 * h) for b in c]
    for i in range(n):
        for j in range(i):
            hueco = _hueco_x(c[i], c[j])
            if hueco > ALCANCE * h:
                continue
            comun = _comun_y(alta[i], alta[j])
            menor = min(alta[i][3] - alta[i][1], alta[j][3] - alta[j][1])
            if comun >= COMUN * menor:
                g.unir(i, j)
    _absorber(g, c, h)
    _alinear(g, c)
    r = _expresiones(g.listas(), bloques, c, h)
    return [[p for e in fila for p in _por_flechas(e, trazos, enteras, h)] for fila in r]


def _fracciones(g: _Grupos, c: list[Caja], h: float) -> None:
    """1. una raya con algo encima y algo debajo es una fracción y se queda con ambas cosas."""
    plana = [b[2] - b[0] > 0.5 * h and b[3] - b[1] < 0.35 * (b[2] - b[0]) for b in c]
    for i, raya in enumerate(c):
        if not plana[i]:
            continue
        ancho, y = raya[2] - raya[0], (raya[1] + raya[3]) / 2
        corta = CORTA * h
        lejos = PEGADO * h if ancho > 1.2 * h else 0.8 * h
        arriba, abajo, igual = [], [], False
        for j, b in enumerate(c):
            medio = (b[0] + b[2]) / 2
            if j == i or not raya[0] - 0.2 * h <= medio <= raya[2] + 0.2 * h:
                continue
            encima = (b[1] + b[3]) / 2 < y
            d = raya[1] - b[3] if encima else b[1] - raya[3]
            if plana[j] and 0.5 < (b[2] - b[0]) / ancho < 2 and d < 0.5 * h:
                igual = True  # las dos rayas de un «=»
            elif -0.6 * h <= d <= lejos and (b[2] - b[0]) <= 1.3 * max(ancho, h):
                (arriba if encima else abajo).append((max(d, 0.0), j))
        if igual and ancho < 1.2 * h or not arriba or not abajo:
            continue
        lejanos = any(min(abs(i - j) for _, j in lado) > SEGUIDOS for lado in (arriba, abajo))
        if lejanos and ancho < corta:  # el remate de una «I» bajo la línea anterior
            continue
        for lado in (arriba, abajo):
            for d, j in lado:
                if d <= min(lado)[0] + 0.7 * h:
                    g.unir(i, j)


def _altos(g: _Grupos, c: list[Caja], h: float) -> None:
    """Una llave, barra o integral alta se queda con lo que tiene a su derecha dentro de su altura."""
    altos = [i for i, b in enumerate(c) if b[3] - b[1] >= 2.5 * h and b[2] - b[0] <= 0.4 * (b[3] - b[1])]
    for i in altos:
        b = c[i]
        alto = b[3] - b[1]
        # la barra que cierra un determinante o una matriz
        cierres = [
            c[j][0]
            for j in altos
            if b[2] < c[j][0] < b[2] + 4 * alto and _comun_y(b, c[j]) >= 0.7 * max(alto, c[j][3] - c[j][1])
        ]
        fin = min(cierres, default=b[2])
        for j in sorted((j for j in range(len(c)) if j != i), key=lambda j: c[j][0]):
            medio = (c[j][1] + c[j][3]) / 2
            if c[j][0] < b[0] or not b[1] <= medio <= b[3]:
                continue
            if c[j][0] - fin > ALCANCE_ALTO * h:
                break
            g.unir(i, j)
            fin = max(fin, c[j][2])


def _distancia(a: Caja, b: Caja) -> float:
    return math.hypot(max(0.0, _hueco_x(a, b)), max(0.0, -_comun_y(a, b)))


def _absorber(g: _Grupos, c: list[Caja], h: float) -> None:
    """3. índices, límites y numeradores sueltos: cada pieza pequeña va con el vecino más próximo."""
    while True:
        grupos = sorted(g.listas(), key=lambda t: (len(t), t))
        for pieza in grupos:
            ancho = max(c[i][2] for i in pieza) - min(c[i][0] for i in pieza)
            if len(pieza) > PIEZA and ancho > ANCHO_PIEZA * h:
                continue
            otros = [(_distancia(c[i], c[j]), j) for t in grupos if t is not pieza for j in t for i in pieza]
            x0, y0, x1, y1 = _union(c[i] for i in pieza)
            menudo = len(pieza) == 1 and max(x1 - x0, y1 - y0) < 0.6 * h
            if otros and min(otros)[0] <= (SUELTO_MENUDO if menudo else SUELTO) * h:
                g.unir(pieza[0], min(otros)[1])
                break
        else:
            return


def _alinear(g: _Grupos, c: list[Caja]) -> None:
    """4. trozos lejanos de un mismo renglón: uno al lado del otro y centrados a la misma altura."""
    filas = {k: [_union(c[i] for i in t)] for k, t in enumerate(g.listas())}
    jefe = {k: t[0] for k, t in enumerate(g.listas())}
    fila = {k: k for k in filas}
    largo = [len(t) for t in g.listas()]
    pares = sorted(
        (_hueco_x(filas[a][0], filas[b][0]), a, b)
        for a in filas
        for b in range(a)
        if _hueco_x(filas[a][0], filas[b][0]) > 0
        and _centrados(filas[a][0], filas[b][0], min(largo[a], largo[b]))
    )
    for _, a, b in pares:
        x, y = fila[a], fila[b]
        # dos trozos uno encima de otro no pueden acabar en el mismo renglón
        if x == y or any(_hueco_x(p, q) <= 0 for p in filas[x] for q in filas[y]):
            continue
        filas[x] += filas.pop(y)
        fila = {k: x if v == y else v for k, v in fila.items()}
        g.unir(jefe[a], jefe[b])


def _centrados(p: Caja, q: Caja, trazos: int) -> bool:
    """A la misma altura, con margen para la letra que sube o baja a lo largo del renglón."""
    p_en_q = q[1] < (p[1] + p[3]) / 2 < q[3]
    q_en_p = p[1] < (q[1] + q[3]) / 2 < p[3]
    if p_en_q and q_en_p:
        return True
    bajo, alto = sorted((p[3] - p[1], q[3] - q[1]))
    # una pieza muy pequeña podría hacer de puente entre dos renglones
    return (p_en_q or q_en_p) and (bajo >= 0.35 * alto or trazos >= 4) and _comun_y(p, q) >= 0.5 * bajo


def _union(cajas: Iterable[Caja]) -> Caja:
    x0, y0, x1, y1 = zip(*cajas, strict=True)
    return min(x0), min(y0), max(x1), max(y1)


def _estirar(b: Caja, alto: float) -> Caja:
    falta = max(0.0, alto - (b[3] - b[1])) / 2
    return b[0], b[1] - falta, b[2], b[3] + falta


def _expresiones(
    renglones: list[list[int]], bloques: list[list[int]], c: list[Caja], h: float
) -> list[list[list[int]]]:
    """Corta cada renglón por los espacios anchos, sin partir fracciones ni determinantes."""
    suyo = {i: tuple(b) for b in bloques for i in b}
    salida = []
    for renglon in renglones:
        piezas = sorted({suyo[i] for i in renglon}, key=lambda b: min(c[i][0] for i in b))
        partes: list[list[int]] = []
        fin = -math.inf
        for pieza in piezas:
            x0, _, x1, _ = _union(c[i] for i in pieza)
            if x0 - fin > HUECO * h:
                partes.append([])
            partes[-1] += pieza
            fin = max(fin, x1)
        salida.append(_sueltas(partes, c, h))
    _anidadas(salida, c)
    salida = [[sorted(e) for e in r] for r in salida if r]
    return sorted(salida, key=lambda r: min(c[i][1] for e in r for i in e))


def _sueltas(partes: list[list[int]], c: list[Caja], h: float) -> list[list[int]]:
    """Un «+» o un «=» aislado no se lee bien solo: va con la expresión más cercana."""
    k = 0
    while k < len(partes):
        x0, _, x1, _ = _union(c[i] for i in partes[k])
        antes = x0 - _union(c[i] for i in partes[k - 1])[2] if k else math.inf
        despues = _union(c[i] for i in partes[k + 1])[0] - x1 if k + 1 < len(partes) else math.inf
        if x1 - x0 < 1.5 * h and min(antes, despues) <= 2.5 * h:
            j = k - 1 if antes <= despues else k
            partes[j : j + 2] = [partes[j] + partes[j + 1]]
            k = j
        else:
            k += 1
    return partes


def _anidadas(renglones: list[list[list[int]]], c: list[Caja]) -> None:
    """Lo que queda dentro de la caja de otra expresión es parte de ella."""
    todas = sorted(((r, e) for r in renglones for e in r), key=lambda x: len(x[1]))
    for k, (r, e) in enumerate(todas):
        p = _union(c[i] for i in e)
        area = max(p[2] - p[0], 1) * max(p[3] - p[1], 1)
        for _, otra in reversed(todas[k + 1 :]):
            q = _union(c[i] for i in otra)
            if max(0.0, -_hueco_x(p, q)) * max(0.0, _comun_y(p, q)) >= 0.8 * area:
                otra += e
                r[:] = [x for x in r if x is not e]
                break


def flechas(trazos: Sequence[Trazo], h: float) -> list[tuple[int, int, int]]:
    """Las «⇒» por su forma: dos rayas casi iguales, una sobre otra, y una punta «>» pegada a su derecha."""
    c = [t.caja for t in trazos]
    rayas = [i for i, b in enumerate(c) if b[2] - b[0] > 0.4 * h and b[3] - b[1] < 0.35 * (b[2] - b[0])]
    puntas = {i: g for i, t in enumerate(trazos) if (g := _punta(t, h)) is not None}
    salida = []
    for a, i in enumerate(rayas):
        for j in rayas[a + 1 :]:
            menor, mayor = sorted((c[i][2] - c[i][0], c[j][2] - c[j][0]))
            separadas = abs((c[i][1] + c[i][3]) - (c[j][1] + c[j][3])) / 2
            if menor < 0.45 * mayor or -_hueco_x(c[i], c[j]) < 0.6 * menor or not 0 < separadas < 0.8 * h:
                continue
            fin, medio = max(c[i][2], c[j][2]), (c[i][1] + c[i][3] + c[j][1] + c[j][3]) / 4
            for k, gancho in puntas.items():
                altura = (medio - c[k][1]) / (c[k][3] - c[k][1])
                lejos = (0.4 if gancho else 0.62) * h
                if k not in (i, j) and -0.3 * h < c[k][0] - fin < lejos and 0.15 < altura < 0.8:
                    salida.append((i, j, k))
    return salida


def es_flecha(trazos: Sequence[Trazo]) -> tuple[bool, bool]:
    """Si la expresión es solo una «⇒» y si es clara. No lo es cuando la punta acaba en gancho, como un 2."""
    if len(trazos) != 3:
        return False, False
    h = min(max(t.caja[2] - t.caja[0] for t in trazos), 200.0)
    ganchos = [_punta(trazos[k], h) for *_, k in flechas(trazos, h)]
    return bool(ganchos), False in ganchos


def _punta(t: Trazo, h: float) -> bool | None:
    """None si no es una punta; si lo es, si termina en un gancho hacia la derecha, como un 2."""
    x0, y0, x1, y1 = t.caja
    ancho, alto = x1 - x0, y1 - y0
    if not 0.4 * h < alto < 1.3 * h or not 0.45 * alto < ancho < 1.3 * alto:
        return None
    p, q = t.puntos[0], t.puntos[-1]
    m = max(t.puntos, key=lambda v: v[0])
    if p[0] - x0 > 0.15 * ancho or p[1] - y0 > 0.15 * alto or q[1] - y0 < 0.75 * alto:
        return None
    if m[1] - y0 < 0.25 * alto:  # un 7
        return None
    if _muesca(t.puntos, y0 + 0.58 * alto) > 0.15 * ancho:  # un 3
        return None
    camino = sum(math.dist(a, b) for a, b in zip(t.puntos, t.puntos[1:], strict=False))
    if camino > 1.65 * (math.dist(p, m) + math.dist(m, q)):  # demasiadas vueltas
        return None
    return q[0] - x0 > 0.9 * ancho


def _muesca(p: Sequence[tuple[float, float]], hasta: float) -> float:
    """Cuánto retrocede hacia la izquierda y vuelve, por encima de la altura dada."""
    antes = list(accumulate((x for x, _ in p), max))
    despues = list(accumulate((x for x, _ in reversed(p)), max))[::-1]
    pasos = zip(p, antes, despues, strict=True)
    return max((min(a, d) - x for (x, y), a, d in pasos if y < hasta), default=0.0)


def _por_flechas(
    e: list[int], trazos: Sequence[Trazo], enteras: dict[int, tuple[int, ...]], h: float
) -> list[list[int]]:
    """Cada «⇒» separa dos expresiones y va sola. `enteras` dice qué fracción no se puede partir."""
    partes = [e]
    for f in flechas([trazos[i] for i in e], h):
        ids = {e[k] for k in f}
        parte = next((p for p in partes if ids <= set(p)), None)
        if parte is None:
            continue
        medio = sum(trazos[i].centro[0] for i in ids) / 3
        cajas = {i: _union(trazos[k].caja for k in enteras[i] if k not in ids) for i in parte if i not in ids}
        if any(b[0] < medio < b[2] for b in cajas.values()):  # algo la cruza: es parte de una fórmula mayor
            continue
        antes = [i for i, b in cajas.items() if b[2] <= medio]
        nuevas = [antes, sorted(ids), [i for i in cajas if i not in antes]]
        k = partes.index(parte)
        partes[k : k + 1] = [p for p in nuevas if p]
    return partes
