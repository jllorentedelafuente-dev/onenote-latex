"""Separa de la tinta los tachados de simplificación y las letras tapadas por una corrección.

Se apoya en el orden de escritura: una raya que tacha se dibuja después de lo tachado, mientras que las
dos rayas de una `x` van seguidas. No decide qué símbolo es cada trazo ni corrige nada.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

Punto = tuple[float, float]
Trazo = Sequence[Punto]

SALTO_RAYA = 3  # trazos escritos entre lo tachado y la raya
SALTO_LETRA = 5  # trazos escritos entre la letra tapada y la corrección
RECTA = 0.95  # distancia entre extremos / longitud, sin contar los ganchos de los extremos
CUERPO = 0.6  # parte del trazo que queda al quitar esos ganchos
LARGO_RAYA = 200  # centésimas de milímetro
TACHA_CORTA = 150  # largo mínimo de la raya que tacha lo que se acaba de escribir
SOBRESALE = 1.5  # esa raya es así de larga respecto a lo tachado; en una `x` miden parecido
LETRA_MAX = 900  # más largo no es una letra: al rayar un dibujo se taparían sus líneas
CRUZADAS = 5  # letras que cruza como poco lo que tacha un renglón entero o una parte larga
CRUZADAS_COLOR = 3  # lo mismo, si la raya es de otro color que lo que cruza
SIGUE = 45  # distancia media a la que un trazo repasa a otro
PEGADO = 30  # distancia a la que dos trazos seguidos se tocan sin cruzarse
SIEMPRE_LETRA = 450  # por debajo de esto un trazo puede estar tachado aunque la raya sea corta


@dataclass(frozen=True)
class Limpieza:
    """Índices de trazos. `rayas`: raya -> trazos tachados. `tapados`: trazo viejo -> trazos nuevos."""

    rayas: dict[int, tuple[int, ...]] = field(default_factory=dict)
    tapados: dict[int, tuple[int, ...]] = field(default_factory=dict)

    @property
    def quitar(self) -> frozenset[int]:
        """Trazos que no deben llegar al lector."""
        return frozenset(self.rayas) | frozenset(self.tapados)


@dataclass(frozen=True)
class _Forma:
    puntos: tuple[Punto, ...]
    x0: float
    y0: float
    x1: float
    y1: float
    largo: float
    recta: float
    angulo: float  # 0-180 grados, 45 = "/"

    @property
    def lado(self) -> float:
        return max(self.x1 - self.x0, self.y1 - self.y0)

    @property
    def oblicua(self) -> bool:
        return self.recta >= RECTA and (20 < self.angulo < 75 or 105 < self.angulo < 160)

    @property
    def tumbada(self) -> bool:
        return self.recta >= RECTA and (self.angulo < 20 or self.angulo > 160)

    @property
    def raya(self) -> bool:
        return self.recta >= RECTA and 20 < self.angulo < 75 and self.largo >= LARGO_RAYA


def _forma(trazo: Trazo) -> _Forma:
    p = tuple((float(x), float(y)) for x, y in trazo)
    xs, ys = [x for x, _ in p], [y for _, y in p]
    acum = [0.0]
    for a, b in zip(p, p[1:], strict=False):
        acum.append(acum[-1] + math.dist(a, b))
    largo = acum[-1]
    recta, dx, dy = 0.0, 0.0, 0.0
    for i in range(len(p)):
        for j in range(len(p) - 1, i, -1):
            tramo = acum[j] - acum[i]
            if not tramo or tramo < CUERPO * largo:
                break
            if math.dist(p[i], p[j]) / tramo > recta + 0.02:  # a igual rectitud, el tramo más largo
                recta, dx, dy = math.dist(p[i], p[j]) / tramo, p[j][0] - p[i][0], p[j][1] - p[i][1]
    angulo = math.degrees(math.atan2(-dy, dx)) % 180
    return _Forma(p, min(xs), min(ys), max(xs), max(ys), largo, recta, angulo)


def _se_tocan(a: _Forma, b: _Forma, margen: float = 0) -> bool:
    return a.x0 <= b.x1 + margen and b.x0 <= a.x1 + margen and a.y0 <= b.y1 + margen and b.y0 <= a.y1 + margen


def _lado(o: Punto, p: Punto, q: Punto) -> float:
    return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])


def _cruza(a: _Forma, b: _Forma) -> bool:
    if not _se_tocan(a, b):
        return False
    tramos = [
        (c, d)
        for c, d in zip(b.puntos, b.puntos[1:], strict=False)
        if min(c[0], d[0]) <= a.x1 and max(c[0], d[0]) >= a.x0
        if min(c[1], d[1]) <= a.y1 and max(c[1], d[1]) >= a.y0
    ]
    for p, q in zip(a.puntos, a.puntos[1:], strict=False):
        for c, d in tramos:
            if (_lado(p, q, c) > 0) != (_lado(p, q, d) > 0) and (_lado(c, d, p) > 0) != (_lado(c, d, q) > 0):
                return True
    return False


def _unidos(a: _Forma, b: _Forma) -> bool:
    """Se cruzan, o uno empieza o acaba pegado al otro, como la panza de una `b` y su palo."""
    if _cruza(a, b):
        return True
    if not _se_tocan(a, b, PEGADO):
        return False
    return any(
        math.dist(extremo, p) <= PEGADO
        for x, y in ((a, b), (b, a))
        for extremo in (x.puntos[0], x.puntos[-1])
        for p in y.puntos
    )


def _caja(formas: list[_Forma]) -> tuple[float, float, float, float]:
    return (
        min(f.x0 for f in formas),
        min(f.y0 for f in formas),
        max(f.x1 for f in formas),
        max(f.y1 for f in formas),
    )


def _area(c: tuple[float, float, float, float]) -> float:
    return max(c[2] - c[0], 40) * max(c[3] - c[1], 40)


def _recien_tachado(formas: list[_Forma], i: int) -> tuple[int, ...]:
    """Lo escrito justo antes que la raya `i` tacha, como un exponente corregido al momento.

    El orden no lo distingue del segundo trazo de una letra. La forma sí: la raya es mucho más larga que lo
    que cruza, y cruza algo curvo. Las letras que acaban en un trazo largo (`k`, `r`, `λ`) empiezan por uno
    recto, y un círculo cruzado puede ser una `φ` o un conjunto vacío.
    """
    f = formas[i]
    if f.recta < RECTA or not 20 < f.angulo < 75 or f.largo < TACHA_CORTA:
        return ()
    bajo = tuple(j for j in range(i) if formas[j].lado <= SIEMPRE_LETRA and _cruza(f, formas[j]))
    if not bajo or bajo[0] <= i - SALTO_RAYA:
        return ()
    x0, y0, x1, y1 = _caja([formas[j] for j in bajo])
    if f.largo < SOBRESALE * max(x1 - x0, y1 - y0):
        return ()
    curvo = any(
        formas[j].recta < 0.9
        and math.dist(formas[j].puntos[0], formas[j].puntos[-1])
        > max(formas[j].lado / 3, formas[j].largo / 5)
        for j in bajo
    )
    return bajo if curvo else ()


def _rayas(formas: list[_Forma]) -> dict[int, tuple[int, ...]]:
    rayas: dict[int, tuple[int, ...]] = {}
    for i, f in enumerate(formas):
        if not f.raya:
            continue
        # lo que es bastante mayor que la raya (barra de fracción, dibujo) no está tachado
        tope = max(1.5 * f.lado, SIEMPRE_LETRA)
        bajo = [j for j in range(i) if formas[j].lado <= tope and _cruza(f, formas[j])]
        # cruzar solo líneas tumbadas es negar una flecha o un signo, no tachar
        if all(formas[j].tumbada for j in bajo):
            continue
        # si el trazo anterior tampoco es una raya y cae sobre lo mismo, los dos forman una letra nueva
        previo = formas[i - 1] if i else f
        letra_nueva = not previo.raya and previo.largo >= LARGO_RAYA
        if letra_nueva and any(i - 1 - j >= SALTO_RAYA and _cruza(previo, formas[j]) for j in bajo):
            continue
        if any(i - j >= SALTO_RAYA for j in bajo):
            rayas[i] = tuple(bajo)
    for i in range(len(formas)):
        if i not in rayas and (bajo := _recien_tachado(formas, i)):
            rayas[i] = bajo
    # primera o última raya de una tanda: lo tachado puede ser justo lo último escrito
    for paso in (1, -1):
        for i in sorted(range(len(formas)), reverse=paso < 0):
            if i in rayas or i - paso not in rayas or not formas[i].raya:
                continue
            bajo = [j for j in range(max(0, i - SALTO_RAYA), i) if _cruza(formas[i], formas[j])]
            if any(not formas[j].tumbada for j in bajo) and not any(
                formas[j].oblicua or j in rayas for j in bajo
            ):
                rayas[i] = tuple(bajo)
    return rayas


def _largos(formas: list[_Forma], colores: Sequence[str] = ()) -> dict[int, tuple[int, ...]]:
    """Lo que tacha un renglón o una parte larga: una raya, un aspa o un garabato, en cualquier dirección.

    Cruza casi toda la tinta que encuentra a su paso. Un subrayado, una barra de fracción o un círculo que
    rodea una expresión solo rozan alguna letra.
    """
    salida: dict[int, tuple[int, ...]] = {}
    for i, f in enumerate(formas):
        if f.lado <= LETRA_MAX:
            continue
        letras = [
            j
            for j in range(i)
            if j not in salida and len(formas[j].puntos) > 1 and formas[j].lado <= LETRA_MAX
        ]
        bajo = [j for j in letras if _cruza(f, formas[j])]
        if len(bajo) < (CRUZADAS_COLOR if _otro_color(i, bajo, colores) else CRUZADAS):
            continue
        # las letras por las que pasa, se crucen o no; los signos tumbados casi nunca se cruzan
        alto = sorted(formas[j].y1 - formas[j].y0 for j in bajo)[len(bajo) // 2]
        paso = [
            j
            for j in letras
            if not formas[j].tumbada and f.x0 <= (formas[j].x0 + formas[j].x1) / 2 <= f.x1
            if (
                _hueco(f, formas[j]) <= alto / 2
                if f.recta >= RECTA
                else f.y0 <= (formas[j].y0 + formas[j].y1) / 2 <= f.y1
            )
        ]
        # una diagonal muy tendida solo cruza unas cuantas; un subrayado, las que bajan de la línea
        inclinada = 4 < f.angulo < 176
        if f.recta >= RECTA:
            parte = 0.2 if inclinada else 0.45
        else:  # un círculo que rodea una expresión se cierra; un garabato va y viene
            parte = 0.6 if math.dist(f.puntos[0], f.puntos[-1]) < f.lado / 5 and f.largo < 4 * f.lado else 0.3
        if f.recta >= RECTA and not inclinada and not _por_el_medio(f, [formas[j] for j in bajo]):
            continue
        if len(set(bajo) & set(paso)) >= len(paso) * parte:
            salida[i] = tuple(bajo)
    return salida | _aspas(formas, salida)


def _otro_color(i: int, bajo: list[int], colores: Sequence[str]) -> bool:
    return bool(colores) and all(colores[j] != colores[i] for j in bajo)


def _aspas(formas: list[_Forma], largos: dict[int, tuple[int, ...]]) -> dict[int, tuple[int, ...]]:
    """Las dos rayas de un aspa tachan lo mismo, aunque una de ellas cruce pocas letras."""
    salida: dict[int, tuple[int, ...]] = {}
    largas = [
        i
        for i, f in enumerate(formas)
        if f.lado > LETRA_MAX and f.recta >= RECTA and (4 < f.angulo < 80 or 100 < f.angulo < 176)
    ]
    for i, k in zip(largas, largas[1:], strict=False):
        f, g = formas[i], formas[k]
        comun = min(f.x1, g.x1) - max(f.x0, g.x0)
        if k - i > 2 or (f.angulo < 90) == (g.angulo < 90) or not _cruza(f, g):
            continue
        if comun < 0.6 * max(f.x1 - f.x0, g.x1 - g.x0):
            continue
        letras = [j for j in range(i) if len(formas[j].puntos) > 1 and formas[j].lado <= LETRA_MAX]
        bajo = tuple(j for j in letras if _cruza(f, formas[j]) or _cruza(g, formas[j]))
        if len(bajo) >= CRUZADAS or (bajo and (i in largos or k in largos)):
            salida |= {i: bajo, k: bajo}
    return salida


def _hueco(raya: _Forma, letra: _Forma) -> float:
    """Distancia en vertical de la raya a la letra, donde la raya pasa por ella."""
    x = (letra.x0 + letra.x1) / 2
    huecos = [float("inf")]
    for (a, b), (c, d) in zip(raya.puntos, raya.puntos[1:], strict=False):
        if min(a, c) <= x <= max(a, c):
            y = b if a == c else b + (d - b) * (x - a) / (c - a)
            huecos.append(max(letra.y0 - y, y - letra.y1, 0))
    return min(huecos)


def _por_el_medio(raya: _Forma, letras: list[_Forma]) -> bool:
    """Una raya tumbada que pasa por los pies o por el borde de las letras las subraya; no las tacha."""
    y = (raya.y0 + raya.y1) / 2
    alturas = sorted((y - f.y0) / max(f.y1 - f.y0, 1) for f in letras)
    return 0.15 < alturas[len(alturas) // 2] < 0.85


def tacha_mucho(trazos: Sequence[Trazo], colores: Sequence[str] = ()) -> bool:
    """Si en esta tinta hay un renglón, o una parte larga, tachado."""
    return bool(_largos([_forma(t) for t in trazos], colores))


def _alarga_cruz(nuevo: _Forma, viejos: list[_Forma]) -> bool:
    """La curva de abajo añadida más tarde a una `t` repasa su palo; no la sustituye."""
    if len(viejos) != 2:
        return False
    barra, palo = sorted(viejos, key=lambda f: f.y1 - f.y0)
    if not barra.tumbada or palo.recta < 0.9 or not 65 < palo.angulo < 115:
        return False
    lejos = [min(math.dist(p, q) for q in nuevo.puntos) for p in palo.puntos if p[1] >= barra.y0]
    return bool(lejos) and sum(lejos) / len(lejos) <= SIGUE


def _tapados(formas: list[_Forma], rayas: dict[int, tuple[int, ...]]) -> dict[int, tuple[int, ...]]:
    tapados: dict[int, tuple[int, ...]] = {}
    vistos: set[int] = set(rayas)
    letra = [f.lado <= LETRA_MAX and len(f.puntos) > 1 for f in formas]
    for i, f in enumerate(formas):
        if i in vistos or not letra[i]:
            continue
        viejos = {
            j for j in range(i - SALTO_LETRA + 1) if letra[j] and j not in rayas and _cruza(f, formas[j])
        }
        if not viejos:
            continue
        for j in tuple(viejos):
            viejos |= {
                k
                for k in (j - 2, j - 1, j + 1, j + 2)
                if 0 <= k < i and letra[k] and k not in rayas and _unidos(formas[j], formas[k])
            }
        base = _caja([formas[j] for j in viejos])
        nuevos = [i]
        for k in (i + 1, i + 2):
            if k >= len(formas) or k in vistos or not letra[k]:
                break
            g = formas[k]
            dentro = base[0] <= (g.x0 + g.x1) / 2 <= base[2] and base[1] <= (g.y0 + g.y1) / 2 <= base[3]
            if not dentro or not any(_se_tocan(g, formas[n], 60) for n in nuevos):
                break
            nuevos.append(k)
        vistos.update(nuevos)
        # una sola raya recta completa la letra (de "-" a "+"), no la sustituye
        if len(nuevos) == 1 and f.recta > 0.9:
            continue
        if len(nuevos) == 1 and _alarga_cruz(f, [formas[j] for j in viejos]):
            continue
        nueva = _caja([formas[n] for n in nuevos])
        ancho = min(nueva[2], base[2]) - max(nueva[0], base[0])
        alto = min(nueva[3], base[3]) - max(nueva[1], base[1])
        comun = max(ancho, 0) * max(alto, 0)
        if comun / _area(base) >= 0.5 and comun / (_area(nueva) + _area(base) - comun) >= 0.3:
            tapados.update(dict.fromkeys(viejos, tuple(nuevos)))
    return tapados


def limpiar(trazos: Sequence[Trazo], colores: Sequence[str] = ()) -> Limpieza:
    """Analiza los trazos de una página, en el orden en que se escribieron. `colores`, el de cada uno."""
    formas = [_forma(t) for t in trazos]
    rayas = _rayas(formas) | _largos(formas, colores)
    return Limpieza(rayas, _tapados(formas, rayas))
