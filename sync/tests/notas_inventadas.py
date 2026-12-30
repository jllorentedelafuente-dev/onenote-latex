"""Notas inventadas en InkML. Las formas son geométricas: ninguna procede de apuntes reales."""

from __future__ import annotations

import io

from PIL import Image

ESPACIO_INKML = 'xmlns:inkml="http://www.w3.org/2003/InkML"'


def linea(*puntos, x=0, y=0):
    """Une los puntos con tramos cortos, como los guarda OneNote."""
    r = []
    for (a, b), (c, d) in zip(puntos, puntos[1:], strict=False):
        r += [(x + a + (c - a) * k / 8, y + b + (d - b) * k / 8) for k in range(8)]
    return [*r, (x + puntos[-1][0], y + puntos[-1][1])]


def recuadro(x, y, ancho, alto):
    """Como la herramienta de formas: un rectángulo exacto de cinco puntos."""
    return [[(x, y), (x + ancho, y), (x + ancho, y + alto), (x, y + alto), (x, y)]]


def recuadro_a_mano(x, y, ancho, alto):
    """Cuatro rayas algo torcidas y sin cerrar."""
    return [
        linea((0, 20), (ancho - 60, -20), x=x, y=y),
        linea((ancho, 40), (ancho - 30, alto), x=x, y=y),
        linea((ancho - 80, alto + 10), (60, alto - 30), x=x, y=y),
        linea((10, alto - 90), (-20, 60), x=x, y=y),
    ]


def letra(x, y, alto=300):
    return [linea((0, 0), (0, alto), (180, alto), (180, 0), x=x, y=y)]


def igual(x, y):
    return [linea((0, 100), (200, 100), x=x, y=y), linea((0, 180), (200, 180), x=x, y=y)]


def flecha(x, y):
    return [*igual(x, y), linea((230, 50), (330, 150), (240, 240), x=x, y=y)]


def formula(x, y):
    """letra = letra letra, unos 1.300 de ancho y 300 de alto."""
    return [*letra(x, y), *igual(x + 330, y), *letra(x + 680, y), *letra(x + 980, y)]


def fraccion(x, y):
    """Letra sobre raya sobre letra, centrada en la misma línea que `formula(…, y)`."""
    return [*letra(x + 150, y - 260), linea((0, 140), (480, 140), x=x, y=y), *letra(x + 150, y + 240)]


def inkml(trazos, color="#000000"):
    """Admite trazos sueltos o parejas (trazo, color)."""
    pares = [t if isinstance(t, tuple) else (t, color) for t in trazos]
    colores = sorted({c for _, c in pares})
    plumas = "".join(
        f'<inkml:brush xml:id="p{i}"><inkml:brushProperty name="width" value="37.5"/>'
        f'<inkml:brushProperty name="color" value="{c}"/></inkml:brush>'
        for i, c in enumerate(colores)
    )
    cuerpo = "".join(
        f'<inkml:trace brushRef="#p{colores.index(c)}">'
        + ", ".join(f"{round(x)} {round(y)}{' 9000' if i % 2 else ''}" for x, y in t)
        + "</inkml:trace>"
        for i, (t, c) in enumerate(pares)
    )
    return (
        f'<?xml version="1.0" encoding="utf-8"?><inkml:ink {ESPACIO_INKML}>'
        f"<inkml:definitions>{plumas}</inkml:definitions>{cuerpo}</inkml:ink>"
    ).encode()


def png(ancho=50, alto=20, formato="PNG", modo="RGB", **opciones):
    salida = io.BytesIO()
    Image.new(modo, (ancho, alto), "steelblue").save(salida, formato, **opciones)
    return salida.getvalue()
