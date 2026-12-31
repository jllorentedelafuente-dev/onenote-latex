"""Guarda y recupera las secciones ya leídas, para no volver a leer las que no cambian."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping

from .documento import Bloque, Elemento, Renglon
from .tinta import Trazo

FORMATO = 1
TIPOS = ("formula", "frase", "dibujo")
_COLOR = re.compile("#[0-9A-F]{6}")


def guardar(secciones: Mapping[str, Bloque]) -> bytes:
    datos = {
        huella: {
            "nombre": b.nombre,
            "anterior": b.anterior,
            "renglones": [
                {
                    "apartado": r.apartado,
                    "elementos": [
                        {
                            "tipo": e.tipo,
                            "texto": e.texto,
                            "confianza": e.confianza,
                            "otra": e.otra,
                            "color": e.color,
                            "revisado": e.revisado,
                            "recorte": e.recorte,
                            "trazos": [
                                {"puntos": t.puntos, "color": t.color, "grosor": t.grosor} for t in e.trazos
                            ],
                        }
                        for e in r.elementos
                    ],
                }
                for r in b.renglones
            ],
        }
        for huella, b in secciones.items()
    }
    return json.dumps(
        {"formato": FORMATO, "secciones": datos}, ensure_ascii=False, separators=(",", ":")
    ).encode()


def recuperar(datos: bytes | None) -> dict[str, Bloque]:
    """Vacío si no hay nada o es de otro formato: entonces se vuelve a leer."""
    try:
        guardado = json.loads(datos or b"{}")
        if guardado.get("formato") != FORMATO:
            return {}
        return {huella: bloque(b) for huella, b in guardado["secciones"].items()}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {}


def bloque(b: dict) -> Bloque:
    return Bloque(
        b["nombre"],
        tuple(Renglon(tuple(elemento(e) for e in r["elementos"]), r["apartado"]) for r in b["renglones"]),
        b.get("anterior", ""),
    )


def _color(valor: str) -> str:
    """Acaba dentro del LaTeX, y la app también escribe estos datos: solo se admite la forma #RRGGBB."""
    if not _COLOR.fullmatch(valor):
        raise ValueError("Color no admitido")
    return valor


def _recorte(valor: list | None) -> tuple[float, float, float, float] | None:
    if valor is None:
        return None
    x0, y0, x1, y1 = map(float, valor)
    if not all(map(math.isfinite, (x0, y0, x1, y1))) or x1 - x0 < 1 or y1 - y0 < 1:
        raise ValueError("Recorte no admitido")
    return x0, y0, x1, y1


def elemento(e: dict) -> Elemento:
    if e["tipo"] not in TIPOS:
        raise ValueError("Tipo no admitido")
    trazos = tuple(
        Trazo(tuple((float(x), float(y)) for x, y in t["puntos"]), _color(t["color"]), float(t["grosor"]))
        for t in e["trazos"]
    )
    color = _color(e["color"]) if e["color"] else ""
    revisado = e.get("revisado") is True
    recorte = _recorte(e.get("recorte"))
    return Elemento(e["tipo"], e["texto"], float(e["confianza"]), trazos, e["otra"], color, revisado, recorte)
