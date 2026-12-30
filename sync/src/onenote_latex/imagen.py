"""Dibuja una expresión para el lector: negro sobre blanco y con el tamaño exacto que espera el modelo."""

from __future__ import annotations

import io
import math
from collections.abc import Mapping, Sequence
from statistics import median

from PIL import Image, ImageDraw

from .tinta import Trazo, caja_de

LETRA = 38  # píxeles que mide una letra corriente
ANCHO_MAX = 1400
MARGEN = 14
PLUMA = 5  # píxeles
CELDA = 32  # el modelo trocea la imagen en celdas de este lado
PIXELES_MIN = 65536
FINURA = 4  # se dibuja más grande y se reduce para suavizar el borde


def medida(ancho: int, alto: int) -> tuple[int, int]:
    """Tamaño múltiplo de la celda y con píxeles suficientes, como en el entrenamiento."""
    w, h = (max(CELDA, round(v / CELDA) * CELDA) for v in (ancho, alto))
    if w * h < PIXELES_MIN:
        aumento = math.sqrt(PIXELES_MIN / (ancho * alto))
        w, h = (math.ceil(v * aumento / CELDA) * CELDA for v in (ancho, alto))
    return w, h


def boceto(
    trazos: Sequence[Trazo],
    letra: int = LETRA,
    ancho_max: int = ANCHO_MAX,
    tonos: Mapping[int, str] | None = None,
) -> Image.Image:
    """La tinta sobre blanco, con letras de ese tamaño y en negro, salvo los trazos que tengan un tono."""
    tonos = tonos or {}
    x0, y0, x1, y1 = caja_de(trazos)
    lados = [max(t.caja[2] - t.caja[0], t.caja[3] - t.caja[1]) for t in trazos]
    escala = letra / median([v for v in lados if v > 60] or [200.0])
    escala *= min(1.0, (ancho_max - 2 * MARGEN) / max((x1 - x0) * escala, 1.0))
    ancho, alto = (int(v * escala + 2 * MARGEN) for v in (x1 - x0, y1 - y0))
    grande = Image.new("RGB", (ancho * FINURA, alto * FINURA), "white")
    lienzo = ImageDraw.Draw(grande)
    grosor = PLUMA * FINURA
    for i, t in enumerate(trazos):
        tono = tonos.get(i, "#000000")
        p = [
            (((x - x0) * escala + MARGEN) * FINURA, ((y - y0) * escala + MARGEN) * FINURA)
            for x, y in t.puntos
        ]
        if len(p) > 1:
            lienzo.line(p, fill=tono, width=grosor, joint="curve")
        for x, y in (p[0], p[-1]):
            lienzo.ellipse([x - grosor / 2, y - grosor / 2, x + grosor / 2, y + grosor / 2], fill=tono)
    return grande.resize((ancho, alto), Image.Resampling.LANCZOS)


def dibujar(trazos: Sequence[Trazo]) -> Image.Image:
    """Con el tamaño exacto que espera el lector propio."""
    normal = boceto(trazos, ancho_max=ANCHO_MAX + 2 * MARGEN).convert("L")
    return normal.resize(medida(*normal.size), Image.Resampling.BICUBIC).convert("RGB")


def png(imagen: Image.Image) -> bytes:
    salida = io.BytesIO()
    imagen.save(salida, "PNG")
    return salida.getvalue()
