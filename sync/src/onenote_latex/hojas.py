"""Dibuja un ejercicio con sus trozos numerados para que Claude lo lea."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont

from .imagen import png
from .renglones import altura_letra
from .tinta import Trazo, caja_de

ANCHO = 1900
ALTO = 1700
MARGEN = 40
PLUMA = 5
FINURA = 2  # se dibuja más grande y se reduce para suavizar el borde
PARECIDOS = 64  # dos grises así de cercanos son el mismo color a la vista
RAYA = "#e00000"
OTRO_COLOR = "#00a030"


def _parecidos(a: str, b: str) -> bool:
    return all(abs(int(a[i : i + 2], 16) - int(b[i : i + 2], 16)) < PARECIDOS for i in (1, 3, 5))


@dataclass(frozen=True)
class Pieza:
    """Una expresión. `rayas` son los trazos, por su posición, que tachan lo que cruzan al simplificar."""

    trazos: tuple[Trazo, ...]
    rayas: frozenset[int] = frozenset()


def principal(piezas: Iterable[Pieza]) -> str:
    """El color con más trazos. Lo que tacha no cuenta."""
    usados = Counter(t.color for p in piezas for i, t in enumerate(p.trazos) if i not in p.rayas)
    return usados.most_common(1)[0][0]


def otro_color(piezas: Iterable[Pieza], base: str) -> str | None:
    """El color más usado que se distingue a la vista del principal."""
    usados = Counter(t.color for p in piezas for i, t in enumerate(p.trazos) if i not in p.rayas)
    return next((c for c, _ in usados.most_common() if not _parecidos(c, base)), None)


@dataclass(frozen=True)
class Presentacion:
    """Dos lecturas con distinto tamaño y orden no comparten los mismos tropiezos."""

    letra: int = 38
    al_reves: bool = False


Filas = Sequence[Sequence[tuple[int, Pieza]]]


def hojas(ejercicios: Sequence[Filas], como: Presentacion) -> list[bytes]:
    """Una hoja por ejercicio, o varias si es largo. Cada trozo lleva su número en azul."""
    salida = [h for filas in ejercicios for h in _ejercicio(filas, como.letra)]
    return [png(h) for h in (reversed(salida) if como.al_reves else salida)]


def _ejercicio(filas: Filas, letra: int) -> list[Image.Image]:
    trazos = [t for f in filas for _, p in f for t in p.trazos]
    x0, _, x1, _ = caja_de(trazos)
    escala = min(letra / altura_letra(trazos), (ANCHO - 2 * MARGEN) / max(x1 - x0, 1.0))
    tandas: list[list[tuple[int, Pieza]]] = []
    for fila in filas:
        junto = [*(tandas[-1] if tandas else []), *fila]
        _, y0, _, y1 = caja_de(t for _, p in junto for t in p.trazos)
        if tandas and (y1 - y0) * escala <= ALTO - 2 * MARGEN:
            tandas[-1] = junto
        else:
            tandas.append(list(fila))
    base = principal(p for f in filas for _, p in f)
    return [_dibujar(t, x0, escala, base) for t in tandas]


def _dibujar(piezas: Sequence[tuple[int, Pieza]], x0: float, escala: float, base: str) -> Image.Image:
    _, y0, x1, y1 = caja_de(t for _, p in piezas for t in p.trazos)
    ancho, alto = (round(v * escala) + 2 * MARGEN for v in (x1 - x0, y1 - y0))
    grande = Image.new("RGB", (ancho * FINURA, alto * FINURA), "white")
    lienzo = ImageDraw.Draw(grande)

    def punto(x: float, y: float) -> tuple[float, float]:
        return ((x - x0) * escala + MARGEN) * FINURA, ((y - y0) * escala + MARGEN) * FINURA

    fuente = ImageFont.load_default(19 * FINURA)
    for n, p in piezas:
        a, b, c, d = caja_de(p.trazos)
        (a, b), (c, d) = punto(a, b), punto(c, d)
        m = 5 * FINURA
        lienzo.rectangle((a - m, b - m, c + m, d + m), outline="#b9c8ff", width=FINURA)
        lienzo.text((a - m, b - m), str(n), fill="#0000ff", font=fuente, anchor="lb")
    radio = PLUMA * FINURA / 2
    for _, p in piezas:
        for i, t in enumerate(p.trazos):
            tono = "#000000" if _parecidos(t.color, base) else OTRO_COLOR
            tono = RAYA if i in p.rayas else tono
            q = [punto(*v) for v in t.puntos]
            if len(q) > 1:
                lienzo.line(q, fill=tono, width=PLUMA * FINURA, joint="curve")
            for x, y in (q[0], q[-1]):
                lienzo.ellipse((x - radio, y - radio, x + radio, y + radio), fill=tono)
    return grande.resize((ancho, alto), Image.Resampling.LANCZOS)
