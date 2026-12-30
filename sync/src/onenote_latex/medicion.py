"""Medición de la calidad de lectura frente a una transcripción validada."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

_TOKEN = re.compile(r"\\[A-Za-z]+|\\.|[^\s]")
_PRIMAS = re.compile(r"'+")
_IGNORADOS = {
    r"\big",
    r"\bigl",
    r"\bigr",
    r"\Big",
    r"\Bigl",
    r"\Bigr",
    r"\bigg",
    r"\biggl",
    r"\biggr",
    r"\Bigg",
    r"\Biggl",
    r"\Biggr",
    r"\left",
    r"\right",
    r"\,",
    r"\;",
    r"\:",
    r"\!",
    r"\ ",
    r"\quad",
    r"\qquad",
    r"\displaystyle",
    "~",
}
_ENVOLTORIOS = {r"\mathrm", r"\text", r"\mathbf", r"\mathit", r"\operatorname", r"\rm", r"\textstyle"}
_SINONIMOS = {
    r"\varphi": r"\phi",
    r"\ell": "l",
    r"\lt": "<",
    r"\gt": ">",
    r"\cdotp": r"\cdot",
    r"\dfrac": r"\frac",
    r"\tfrac": r"\frac",
    r"\implies": r"\Rightarrow",
    r"\to": r"\rightarrow",
    r"\longrightarrow": r"\rightarrow",
    r"\Longrightarrow": r"\Rightarrow",
    r"\iff": r"\Leftrightarrow",
    r"\ne": r"\neq",
    r"\le": r"\leq",
    r"\ge": r"\geq",
    r"\mid": "|",
    r"\vert": "|",
    r"\lvert": "|",
    r"\rvert": "|",
    r"\stackrel": r"\overset",
    r"\lbrack": "[",
    r"\rbrack": "]",
}

_ESTIRADA = r"\\x(right|Right)arrow\s*(\{(?:[^{}]|\{[^{}]*\})*\})"
# formas distintas de escribir algo que se imprime igual
_IGUALES = [
    (re.compile(r"\\not\s*" + _ESTIRADA), r"\\overset\2{\\n\1arrow}"),
    (re.compile(_ESTIRADA), r"\\overset\2{\\\1arrow}"),
    (re.compile(r"\\not\s*(?:\\to|\\(?:long)?rightarrow)(?![A-Za-z])"), r"\\nrightarrow "),
    (re.compile(r"\\not\s*="), r"\\neq "),
    (re.compile(r"\\[cl]?dots(?![A-Za-z])"), "..."),
    (re.compile(r"\\begin\s*\{\s*cases\s*\}"), r"\\{\\begin{matrix}"),
    (re.compile(r"\\end\s*\{\s*cases\s*\}"), r"\\end{matrix}"),
    (re.compile(r"\\begin\s*\{\s*pmatrix\s*\}"), r"(\\begin{matrix}"),
    (re.compile(r"\\end\s*\{\s*pmatrix\s*\}"), r"\\end{matrix})"),
    (re.compile(r"\\begin\s*\{\s*array\s*\}\s*\{[^{}]*\}"), r"\\begin{matrix}"),
    (re.compile(r"\\end\s*\{\s*array\s*\}"), r"\\end{matrix}"),
]


def tokens(latex: str) -> list[str]:
    """Tokens comparables: elimina solo diferencias que no se ven en el papel."""
    latex = _PRIMAS.sub(lambda m: "^{" + r"\prime " * len(m[0]) + "}", latex.strip().strip("$"))
    for patron, igual in _IGUALES:
        latex = patron.sub(igual, latex)
    brutos = [_SINONIMOS.get(t, t) for t in _TOKEN.findall(latex)]
    if brutos[:1] == [r"\["] and brutos[-1:] == [r"\]"]:  # delimitadores de fórmula, no contenido
        brutos = brutos[1:-1]
    limpios = [t for t in brutos if t not in _IGNORADOS and t not in _ENVOLTORIOS]
    resultado, posicion = _secuencia(limpios, 0)
    if posicion < len(limpios):  # llaves descompensadas: se compara tal cual
        return limpios
    return resultado


def _secuencia(t: list[str], i: int) -> tuple[list[str], int]:
    salida: list[str] = []
    while i < len(t) and t[i] != "}":
        if t[i] in ("^", "_"):
            # x_a^b y x^b_a son lo mismo: se ordenan los índices seguidos.
            indices = []
            while i < len(t) and t[i] in ("^", "_"):
                signo = t[i]
                grupo, i = _grupo(t, i + 1)
                indices.append([signo, "{", *grupo, "}"])
            for indice in sorted(indices, reverse=True):
                salida += indice
        elif t[i] == r"\frac":
            arriba, i = _grupo(t, i + 1)
            abajo, i = _grupo(t, i)
            salida += [r"\frac", "{", *arriba, "}", "{", *abajo, "}"]
        elif t[i] == r"\sqrt" and i + 1 < len(t) and t[i + 1] != "[":
            dentro, i = _grupo(t, i + 1)
            salida += [r"\sqrt", "{", *dentro, "}"]
        elif t[i] == "{":
            grupo, i = _grupo(t, i)
            salida += grupo
        else:
            salida.append(t[i])
            i += 1
    return salida, i


def _grupo(t: list[str], i: int) -> tuple[list[str], int]:
    if i >= len(t):
        return [], i
    if t[i] == "{":
        dentro, i = _secuencia(t, i + 1)
        return dentro, i + 1
    return [t[i]], i + 1


def distancia(a: list[str], b: list[str]) -> int:
    fila = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        anterior, fila[0] = fila[0], i
        for j, y in enumerate(b, 1):
            anterior, fila[j] = fila[j], min(fila[j] + 1, fila[j - 1] + 1, anterior + (x != y))
    return fila[-1]


@dataclass(frozen=True)
class Resultado:
    total: int
    aciertos: int
    error_simbolos: float
    segundos: float


def evaluar(casos: Iterable[tuple[str, str, float]]) -> Resultado:
    """Cada caso es (referencia, lectura, segundos)."""
    total = aciertos = errores = longitud = 0
    segundos = 0.0
    for referencia, lectura, tiempo in casos:
        r, h = tokens(referencia), tokens(lectura)
        total += 1
        aciertos += r == h
        errores += distancia(r, h)
        longitud += len(r)
        segundos += tiempo
    return Resultado(total, aciertos, errores / max(longitud, 1), segundos)


@dataclass(frozen=True)
class ResultadoPareja:
    coinciden: int
    coinciden_y_aciertan: int
    errores_no_senalados: int
    dudas: int
    dudas_con_alguna_correcta: int


def evaluar_pareja(casos: Iterable[tuple[str, str, str]]) -> ResultadoPareja:
    """Cada caso es (referencia, lectura A, lectura B)."""
    coinciden = bien = dudas = rescatables = 0
    for referencia, a, b in casos:
        r, ta, tb = tokens(referencia), tokens(a), tokens(b)
        if ta == tb:
            coinciden += 1
            bien += ta == r
        else:
            dudas += 1
            rescatables += r in (ta, tb)
    return ResultadoPareja(coinciden, bien, coinciden - bien, dudas, rescatables)


@dataclass(frozen=True)
class Simbolos:
    total: int  # símbolos escritos en el papel
    mal: int
    mal_sin_aviso: int  # los que están en lecturas sin marca de duda

    @property
    def acierto(self) -> float:
        return 1 - self.mal / max(self.total, 1)


def fallos(referencia: list[str], lectura: list[str]) -> int:
    """Símbolos cambiados, perdidos o añadidos. Las llaves no se ven: cuentan uno si son lo único mal."""
    if referencia == lectura:
        return 0
    a, b = ([t for t in x if t not in ("{", "}")] for x in (referencia, lectura))
    return max(distancia(a, b), 1)


def evaluar_simbolos(casos: Iterable[tuple[list[str], list[str], bool]]) -> Simbolos:
    """Cada caso es (tokens de la referencia, tokens de la lectura, si lleva marca de duda)."""
    total = mal = callados = 0
    for referencia, lectura, duda in casos:
        f = fallos(referencia, lectura)
        total += sum(t not in ("{", "}", "^", "_") for t in referencia)
        mal += f
        callados += 0 if duda else f
    return Simbolos(total, mal, callados)


def palabras_mal(referencia: str, lectura: str) -> int:
    """Palabras cambiadas, perdidas o añadidas, con sus tildes y mayúsculas."""
    return distancia(referencia.split(), lectura.split())
