"""Páginas inventadas completas, con lo que hay escrito en cada expresión.

Las letras son de un alfabeto de trazos rectos dibujado para esto: ninguna procede de apuntes reales.
`python tests/paginas_inventadas.py <carpeta>` las guarda como InkML.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from notas_inventadas import inkml, linea, recuadro

from onenote_latex.lector_claude import DIBUJO, FORMULA, FRASE, Ejercicio, Leida, leer
from onenote_latex.tinta import Trazo
from onenote_latex.tinta import leer as leer_tinta

NEGRO, ROJO = "#000000", "#E71225"
_REDONDA = [(170, 60), (90, 0), (0, 110), (20, 260), (100, 300), (175, 200)]
# (ancho, trazos); la línea de apoyo está en y = 300 y la altura de una letra es 300
LETRAS = {
    "a": (220, [[*_REDONDA, (175, 0), (180, 250), (220, 300)]]),
    "b": (190, [[(0, -200), (0, 300)], [(0, 130), (110, 50), (190, 150), (170, 270), (80, 310), (0, 270)]]),
    "c": (190, [[(180, 50), (90, 0), (0, 120), (30, 270), (110, 300), (190, 250)]]),
    "d": (200, [[*_REDONDA, (175, -200), (180, 250), (200, 300)]]),
    "o": (190, [[(100, 0), (20, 60), (0, 170), (50, 290), (140, 290), (190, 160), (160, 40), (100, 0)]]),
    "p": (190, [[(0, 0), (0, 480)], [(0, 60), (100, 0), (190, 110), (150, 270), (60, 300), (0, 250)]]),
    "r": (150, [[(0, 0), (0, 300)], [(0, 130), (70, 30), (150, 20)]]),
    "t": (190, [[(90, -150), (90, 230), (130, 300), (190, 270)], [(0, 20), (180, 10)]]),
    "x": (210, [[(0, 0), (210, 300)], [(210, 0), (0, 300)]]),
    "y": (200, [[(0, 0), (100, 230)], [(200, 0), (60, 480)]]),
    "z": (210, [[(0, 0), (200, 0), (0, 300), (210, 300)]]),
    "π": (300, [[(0, 0), (300, 0)], [(80, 0), (80, 300)], [(210, 0), (230, 300)]]),
    "P": (180, [[(0, -200), (0, 300)], [(0, -200), (150, -180), (180, -70), (110, 30), (0, 30)]]),
    "1": (90, [[(0, -100), (90, -200), (90, 300)]]),
    "2": (210, [[(0, -120), (80, -200), (180, -130), (150, 20), (0, 300), (210, 300)]]),
    "3": (180, [[(0, -170), (100, -200), (170, -100), (60, 20), (180, 130), (130, 290), (0, 270)]]),
    "4": (220, [[(120, -200), (0, 120), (220, 120)], [(160, -20), (160, 300)]]),
    "5": (200, [[(180, -200), (20, -200), (10, 20), (120, 0), (200, 130), (150, 280), (0, 290)]]),
    "9": (180, [[(180, -120), (90, -200), (0, -90), (60, 20), (180, -60), (180, -130), (160, 300)]]),
    "=": (200, [[(0, 100), (200, 100)], [(0, 180), (200, 180)]]),
    "+": (200, [[(0, 140), (200, 140)], [(100, 40), (100, 240)]]),
    ")": (80, [[(0, -220), (80, 40), (0, 330)]]),
}
ENTRE_LETRAS, ESPACIO = 90, 260


@dataclass
class Expresion:
    """Lo escrito de una vez. `texto` es la respuesta que daría Claude si leyera sin fallos."""

    tipo: str
    texto: str
    trazos: set[int]
    tapados: set[int] = field(default_factory=set)  # los que debe quitar la corrección escrita encima
    tachada: bool = False


class Pagina:
    def __init__(self) -> None:
        self._trazos: list[tuple[Sequence[tuple[float, float]], str]] = []
        self.expresiones: list[Expresion] = []

    def trazar(self, trazos: Sequence[Sequence[tuple[float, float]]], color: str = NEGRO) -> set[int]:
        desde = len(self._trazos)
        self._trazos += [(t, color) for t in trazos]
        return set(range(desde, len(self._trazos)))

    def escribir(self, letras: str, x: float, y: float, color: str = NEGRO) -> tuple[set[int], float]:
        """Devuelve sus trazos y dónde acaba."""
        puestos: set[int] = set()
        for c in letras:
            if c == " ":
                x += ESPACIO
                continue
            ancho, trazos = LETRAS[c]
            puestos |= self.trazar([linea(*t, x=x, y=y) for t in trazos], color)
            x += ancho + ENTRE_LETRAS
        return puestos, x

    def anotar(self, tipo: str, texto: str, trazos: set[int]) -> Expresion:
        self.expresiones.append(Expresion(tipo, texto, trazos))
        return self.expresiones[-1]

    def expresion(self, letras: str, x: float, y: float, texto: str = "", tipo: str = FORMULA) -> Expresion:
        return self.anotar(tipo, texto or letras, self.escribir(letras, x, y)[0])

    def tachar(self, e: Expresion, x: float, y: float) -> None:
        e.trazos |= self.trazar([linea((-40, 330), (330, -60), x=x, y=y)])
        e.tachada = True

    @property
    def inkml(self) -> bytes:
        return inkml(self._trazos)

    def respuesta(self, ejercicios: Sequence[Ejercicio]) -> str:
        """Lo que contestaría Claude, con lo que se sabe escrito.

        Una expresión a la que le falta o le sobra tinta se da por ilegible: así se ve si el corte falla.
        """
        de: dict[Trazo, int] = {t: i for i, t in enumerate(leer_tinta(self.inkml))}
        lineas, n, renglon = [], 0, 0
        for ejercicio in ejercicios:
            for fila in ejercicio:
                renglon += 1
                numeros: dict[int, list[int]] = {}
                vistos: set[int] = set()
                tachados: set[int] = set()
                for pieza in fila:
                    n += 1
                    suyos = {de[t] for t in pieza.trazos}
                    vistos |= suyos
                    tachados |= {de[pieza.trazos[i]] for i in pieza.rayas}
                    for k, e in enumerate(self.expresiones):
                        if suyos & e.trazos:
                            numeros.setdefault(k, []).append(n)
                for k, suyos_ in numeros.items():
                    e = self.expresiones[k]
                    entera = vistos & e.trazos == e.trazos - e.tapados
                    entera = entera and bool(tachados & e.trazos) == e.tachada
                    tipo = {FORMULA: "f", FRASE: "t", DIBUJO: "d"}[e.tipo] if entera else "x"
                    lineas.append(f"{renglon}|{','.join(map(str, suyos_))}|{tipo}|{e.texto}")
        return "\n".join(lineas)

    def lector(self, ejercicios: Sequence[Ejercicio]) -> list[list[list[Leida]]]:
        """El lector de verdad monta el resultado."""
        respuesta = self.respuesta(ejercicios)

        class Claude:
            def preguntar(self, *_) -> str:
                return respuesta

        return leer(ejercicios, Claude())


def circulo(x: float, y: float, radio: float) -> list[tuple[float, float]]:
    lados = [(0, -1), (0.7, -0.7), (1, 0), (0.7, 0.7), (0, 1), (-0.7, 0.7), (-1, 0), (-0.7, -0.7), (0, -1)]
    return linea(*((radio * a, radio * b) for a, b in lados), x=x, y=y)


def dos_columnas() -> Pagina:
    """Tres recuadros que se tocan, dos a su derecha y una ecuación fuera de todos."""
    p = Pagina()
    for x, y, alto in ((0, 0, 3000), (0, 3000, 4200), (0, 7200, 5400), (9600, 0, 3000), (9600, 3200, 5200)):
        p.trazar(recuadro(x, y, 9000, alto))

    p.expresion("P5", 400, 700)
    e = p.expresion("πa=πc", 500, 1800, r"\cancel{\pi}a=\cancel{\pi}c")
    p.tachar(e, 500, 1800)
    p.tachar(e, 500 + 390 + 310 + 290, 1800)

    p.expresion("P9", 400, 3700)
    escrito, x = p.escribir("a) y=", 500, 4800)
    be, _ = p.escribir("b", x, 4800)
    p.expresion("b) x=4", 500, 6200)
    # vuelve atrás: una r roja sobre la b, y sigue en rojo
    grande = (((0, -200), (0, 300)), ((0, 0), (60, -150), (230, -170)))
    erre = p.trazar([linea(*t, x=x + 10, y=4800) for t in grande], ROJO)
    resto, _ = p.escribir("+2", x + 290, 4800, ROJO)
    corregida = p.anotar(FORMULA, r"a) y=\textcolor{green}{r+2}", escrito | be | erre | resto)
    corregida.tapados = be

    arriba, _ = p.escribir("a", 640, 7750)
    barra = p.trazar([linea((0, 0), (520, 0), x=500, y=8230)])
    abajo, _ = p.escribir("b", 650, 8600)
    igual, _ = p.escribir("=2", 1150, 8100)
    p.anotar(FORMULA, r"\frac{a}{b}=2", arriba | barra | abajo | igual)
    centro = (3500, 10900)
    esquema = p.trazar([circulo(*centro, 1300), circulo(*centro, 600)])
    esquema |= p.trazar([linea((0, 0), (550, 200), x=centro[0], y=centro[1])])
    esquema |= p.trazar([linea((0, 0), (-900, -900), x=centro[0], y=centro[1])])
    esquema |= p.escribir("a", 3560, 11150)[0] | p.escribir("b", 2700, 10700)[0]
    p.anotar(DIBUJO, "", esquema)

    p.expresion("P1", 10000, 700)
    p.expresion("para todo x", 10100, 1800, "para todo $x$", FRASE)

    p.expresion("P2", 10000, 3900)
    p.expresion("z=3", 10100, 5000)
    bloque = p.trazar(recuadro(11500, 6000, 3000, 1700)) | p.escribir("a", 12800, 6700)[0]
    p.anotar(DIBUJO, "", bloque)

    p.expresion("x=1", 500, 13400)
    return p


def sin_recuadros() -> Pagina:
    p = Pagina()
    p.expresion("para x=2", 0, 0, "para $x=2$", FRASE)
    p.expresion("y=x+1", 0, 1200)
    p.expresion("z=y+3", 3200, 1230)

    # un exponente tachado nada más escribirlo, con el bueno al lado
    base, _ = p.escribir("x", 0, 2700)
    tres = p.trazar([[(240 + 0.4 * a, 2620 + 0.4 * b) for a, b in t] for t in LETRAS["3"][1]])
    raya = p.trazar([linea((0, 0), (260, -230), x=170, y=2760)])
    dos = p.trazar([[(480 + 0.4 * a, 2560 + 0.4 * b) for a, b in t] for t in LETRAS["2"][1]])
    resto, _ = p.escribir("=4", 750, 2700)
    p.anotar(FORMULA, r"x^{\cancel{3}2}=4", base | tres | raya | dos | resto).tachada = True
    return p


PAGINAS = {"dos-columnas": dos_columnas, "sin-recuadros": sin_recuadros}


if __name__ == "__main__":
    carpeta = Path(sys.argv[1])
    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre, hacer in PAGINAS.items():
        (carpeta / f"{nombre}.inkml").write_bytes(hacer().inkml)
