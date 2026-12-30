"""Decide qué es cada expresión: fórmula, frase, dibujo, apartado o nombre de la sección."""

from __future__ import annotations

import re
from collections.abc import Sequence

from .medicion import tokens
from .renglones import altura_letra
from .tinta import Trazo

LETRAS_SEGUIDAS = 5  # a partir de aquí, lo leído como fórmula es una frase
FUNCIONES = ("arcsin", "arccos", "arctan", "senh", "cosh", "tanh", "sen", "sin", "cos", "tan", "log", "exp")
_APARTADO = re.compile(
    r"^\s*(?:(?:\\cdot|\\bullet|[.·•])\s*)?"  # la viñeta o el punto de delante no se copia
    r"(?:\\left\s*)?\(?\s*([a-hA-H])\s*(?:\\right\s*)?\)(?:\s|\\[ ,;:])*(.*)$",
    re.S,
)
_DE_FORMULA = re.compile(
    r"[=<>+(]|\\(?:frac|int|oint|sum|sqrt|partial|nabla|Rightarrow|begin|geq|leq|neq|forall|cdot)"
)
_NOMBRE = re.compile(r"^\s*([A-Z]{1,2}\s*\d+(?:\s*\.\s*\d+)?)[\s._-]*$")


def es_dibujo(trazos: Sequence[Trazo], altura: float) -> bool:
    """Un dibujo tiene algún trazo grande a lo ancho y a lo alto, cosa que ninguna letra tiene."""
    return any(min(t.caja[2] - t.caja[0], t.caja[3] - t.caja[1]) >= 3.5 * altura for t in trazos)


def es_frase(latex: str) -> bool:
    """El lector de fórmulas deletrea las frases: «p o r s e r»."""
    seguidas = 0
    latex = re.sub(r"\\(begin|end)\s*\{[^{}]*\}(\s*\{[^{}]*\})?", " & ", latex)
    texto = " ".join(tokens(latex))
    for f in FUNCIONES:
        texto = texto.replace(" ".join(f), "F")
    # un subíndice como «enc» no es una frase
    texto = re.sub(r"[_^] \{[^{}]*\}", "_", texto)
    for t in texto.split():
        if len(t) == 1 and (t.isalpha() or t in "01.|") or t == r"\cup":
            seguidas += 1
            if seguidas >= LETRAS_SEGUIDAS:
                return True
        else:
            seguidas = 0
    return False


def frases(piezas: Sequence[str]) -> list[bool]:
    """Qué piezas de un renglón son texto, también cuando una frase quedó cortada en trozos cortos."""
    son = [es_frase(p) for p in piezas]
    sin_letras = [bool(_DE_FORMULA.search(p)) and not s for p, s in zip(piezas, son, strict=True)]
    i = 0
    while i < len(piezas):
        j = i
        while j < len(piezas) and not sin_letras[j]:
            j += 1
        letras = sum(len(t) == 1 and t.isalpha() for p in piezas[i:j] for t in tokens(p))
        if j - i > 1 and letras >= LETRAS_SEGUIDAS:
            son[i:j] = [True] * (j - i)
        i = max(j, i + 1)
    return son


def separar_apartado(latex: str) -> tuple[str, str]:
    """«a ) x = 1» -> («a», «x = 1»). Sin apartado, («», lo mismo)."""
    m = _APARTADO.match(latex)
    if not m or m[2].lstrip().startswith(("=", "_", "^", "(")):
        return "", latex
    return m[1].lower(), m[2].strip()


def nombre_seccion(latex: str, confianza: float = 1.0) -> str:
    """«P 2 .» -> «P2»; vacío si no es un identificador. Un subíndice inseguro es el punto final mal leído."""
    texto = " ".join(tokens(latex)).removesuffix("_ { }").strip()
    texto = re.sub(r"(?<=\d) (?=\d)", "", texto)
    if confianza < 0.5:
        texto = re.sub(r"_ \{ \S \}$", "", texto)
    m = _NOMBRE.match(texto)
    return re.sub(r"\s+", "", m[1]) if m else ""


def separar_nombre(texto: str) -> tuple[str, str]:
    """«R5.1. P(X)=1» -> («R5.1», «P(X)=1»). Si algo sigue al nombre, tiene que haber un punto en medio."""
    nombre = nombre_seccion(texto)
    if nombre:
        return nombre, ""
    m = re.match(r"\s*([A-Z]{1,2}\s*\d+(?:\s*\.\s*\d+)?)\s*\.\s*(?=[^\d\s])(.+)$", texto, re.S)
    return (re.sub(r"\s+", "", m[1]), m[2]) if m else ("", texto)


__all__ = [
    "altura_letra",
    "es_dibujo",
    "es_frase",
    "frases",
    "nombre_seccion",
    "separar_apartado",
    "separar_nombre",
]
