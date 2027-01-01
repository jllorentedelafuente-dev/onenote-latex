"""Genera el LaTeX y el PDF de una página ya leída."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from .arbitraje import partida
from .parrafos import borde_derecho, empieza_parrafo
from .renglones import altura_letra
from .tecleado import Imagen, Papel, Parte
from .texto import componer, definir_colores, escapar, hoja_impresa, lineas_tinta, resaltes
from .tinta import Trazo, caja_de

DUDA = 0.9  # por debajo de esta confianza se marca en el margen
FRASE_FIABLE = 0.66  # media por símbolo; provisional, medido con 7 frases. Por debajo ha inventado palabras
ANCHO_CM = 15.7  # un dibujo dentro de un apartado, con su sangrado
TIEMPO = 120
# TeX Live oficial, 27-12-2026. La huella impide que otra versión ocupe su lugar.
IMAGEN = "texlive/texlive@sha256:5de8ff3572cc92078b2161d221c0b97fbd555aec216538b43b8bc3bdd3dae031"
MEMORIA = "1g"
ARCHIVO_MAX = 50_000_000  # bytes
SEPARA = r" \hueco "
COLA = 25  # caracteres de LaTeX tras el último igual que no pasan solos a otra línea
DIBUJO_GRANDE = 1000  # 1 cm: por debajo es una mota o una marca, y no parte la línea

_ENTORNO = set(
    "PATH HOME LANG TEMP TMP TMPDIR SYSTEMROOT USERPROFILE APPDATA LOCALAPPDATA PROGRAMDATA".split()
)
_PERMITIDOS = set(
    """
    alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi varpi rho
    varrho sigma varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon
    Phi Psi Omega partial nabla infty hbar ell Re Im aleph emptyset varnothing forall exists nexists neg
    frac dfrac tfrac sqrt sum prod int iint iiint oint bigcup bigcap lim limsup liminf max min sup inf
    sin cos tan cot sec csc sinh cosh tanh arcsin arccos arctan ln log exp det dim ker arg gcd operatorname
    cdot cdots ldots dots vdots ddots times div pm mp ast star circ bullet cap cup setminus wedge vee oplus
    otimes perp parallel mid nmid angle triangle square prime dagger
    leq geq le ge neq ne lt gt ll gg approx sim simeq cong equiv propto in notin ni subset supset subseteq
    nrightarrow nRightarrow
    supseteq to rightarrow leftarrow leftrightarrow Rightarrow Leftarrow Leftrightarrow mapsto implies iff
    longrightarrow Longrightarrow uparrow downarrow nearrow searrow rightharpoonup xrightarrow therefore
    Uparrow Downarrow because left right big Big bigg Bigg bigl bigr Bigl Bigr not langle rangle lfloor rfloor
    lceil rceil lvert rvert vert
    Vert lVert rVert lbrace rbrace lbrack rbrack
    hat bar vec dot ddot tilde overline underline widehat widetilde overrightarrow overbrace underbrace
    overset underset stackrel substack binom boxed cancel
    mathbb mathcal mathbf mathrm mathit mathfrak mathscr boldsymbol text textbf textit rm bf displaystyle
    textstyle limits nolimits quad qquad begin end hline
    swarrow nwarrow leadsto hookrightarrow hookleftarrow longleftarrow longleftrightarrow Longleftarrow
    Longleftrightarrow longmapsto leftharpoonup leftharpoondown rightharpoondown rightleftharpoons
    leftrightharpoons rightrightarrows leftrightarrows upuparrows downdownarrows curvearrowright
    curvearrowleft circlearrowleft circlearrowright rightsquigarrow updownarrow Updownarrow nleftarrow
    nLeftarrow nleftrightarrow nLeftrightarrow multimap xleftarrow lightning
    top bot vdash dashv models vDash prec succ preceq succeq lesssim gtrsim lll ggg asymp doteq triangleq nsim
    ncong nless ngtr nleq ngeq leqslant geqslant subsetneq supsetneq nsubseteq nsupseteq sqcup sqcap uplus
    biguplus bigoplus bigotimes bigvee bigwedge coprod odot ominus oslash measuredangle sphericalangle
    varpropto hslash Box Diamond diamond lozenge blacksquare bigstar checkmark complement mho wp imath jmath
    flat sharp natural surd backslash colon smile frown bowtie dag ddag amalg wr rtimes ltimes coth deg hom Pr
    bigtriangleup bigtriangledown triangledown triangleleft triangleright blacktriangle nparallel varkappa
    beth mathring acute grave breve check overleftarrow overleftrightarrow dbinom tbinom cfrac bcancel xcancel
    mathsf mathtt pmod
    """.split()
)
FRASE_LARGA = 6  # palabras; con menos es una nota junto a las fórmulas y no se corta
_ESPANOL = re.compile("[áéíóúüñçÁÉÍÓÚÜÑ¿¡ºª]")
_COLOR = re.compile(r"\\textcolor\{(tinta[0-9A-F]{6})\}(?=\s*\{)")
_ADORNO = re.compile(r"\\textcolor\{\w+\}\{|\\uline\{")
_SUBRAYADO = re.compile(r"\\underline(?=\s*\{)")
_FILAS = re.compile(r"\\begin\{(matrix|aligned|array|cases)\}(?:(?!\\begin\{).)*?\\end\{\1\}", re.S)
_GRANDES = re.compile(r"\\[bB]igg?[lr]?(?![A-Za-z])")
_ENTORNOS = {
    "matrix",
    "pmatrix",
    "bmatrix",
    "vmatrix",
    "Vmatrix",
    "Bmatrix",
    "smallmatrix",
    "cases",
    "array",
    "aligned",
}
_ENTORNOS |= {"gathered"}
_TACHADO = r"\\cancel\s*\{\s*\d+\s*\}"
_CORREGIDO = re.compile(rf"([_^])\s*\{{\s*(?:({_TACHADO})\s*(\d+)|(\d+)\s*({_TACHADO}))\s*\}}")
_HUECO = re.compile(r"\s*(?<!\\)\\[; ]\s*|\s+")
_COLOREADA = re.compile(r"(\\textcolor\{\w+\}\s*\{)(.*)\}", re.S)
_ESPERA = re.compile(  # lo que queda a la espera de algo detrás: una orden, un signo o una integral
    r"(?:\\[A-Za-z]+|[=+\-<>/,]|\\(?:i*nt|oint|sum|prod|lim)(?:\s*[_^]\s*(?:\{[^{}]*\}|\w))+)\s*$"
)
_IGUALDAD = re.compile(
    r"(?!d[a-z])(?:[A-Za-z]|\\(?!q?quad|d?frac|int|sum|textcolor)[A-Za-z]+)[^=<>\s]{0,25}="
)
_PLANTILLA = r"""\documentclass[11pt]{article}
\usepackage[a4paper,margin=1.8cm,hmargin=2.2cm]{geometry}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{lmodern,amsmath,amssymb,mathrsfs,cancel,xcolor,tikz,longtable,array}
\usepackage[normalem]{ulem}
\setlength{\parindent}{0pt}\setlength{\parskip}{11pt}
% líneas normales, a 18pt de base a base; las altas (fracciones, integrales) llevan además 3pt por lado
\AtBeginDocument{\rightskip=0pt plus .5\textwidth\baselineskip=18pt\relax} \tolerance=10000 \hbadness=10000
\lineskiplimit=4pt \lineskip=7pt
\hyphenpenalty=10000 \relpenalty=300 \binoppenalty=700 \thickmuskip=7mu \medmuskip=5mu
\newcommand{\separador}{\par\vspace{16pt}{\color{black!45}\hrule height .5pt}\vspace{10pt}}
\newcommand{\masalto}[1]{\raise.8ex\hbox{$\scriptstyle#1$}}
\newcommand{\masbajo}[1]{\lower.8ex\hbox{$\scriptstyle#1$}}
\newcommand{\huecode}[1]{\penalty0\hskip #1em\relax}
\newcommand{\hueco}{\huecode{1.5}}
\newcommand{\apartado}[1]{\hangindent=2em\hangafter=1\leavevmode\hbox to 2em{\textbf{#1)}\hfil}}
\newcommand{\sangrado}{\hangindent=2em\hangafter=0\leavevmode}
% una fórmula que cabe en una línea no se parte: si no queda sitio, baja entera a la siguiente
\newcommand{\unidad}[1]{\leavevmode\setbox0\hbox{\let\duda\relax\let\unidad\relax#1}%
  \ifdim\wd0>\dimexpr\linewidth-\hangindent\relax#1\else\hbox{\let\unidad\relax\margen#1}\fi}
\newcommand{\margen}{\ifdim\dimexpr\ht0+\dp0\relax>16pt
  \vrule width 0pt height \dimexpr\ht0+3pt\relax depth \dimexpr\dp0+3pt\relax\fi}
% resaltado: la expresión entera, o cada palabra y el espacio que la sigue, que puede partirse
\newsavebox{\cajamarca}
\newcommand{\alturamarca}{height 10pt depth 3.5pt}
\newcommand{\topemarca}[1]{\textcolor{#1}{\vrule width 5pt \alturamarca}}
\newcommand{\resalta}[2]{\leavevmode
  \setbox\cajamarca\hbox{\let\unidad\relax\vrule width 0pt \alturamarca\relax#2}%
  \ifdim\wd\cajamarca>\dimexpr\linewidth-\hangindent\relax
    \topemarca{#1}\nobreak\ #2\nobreak\ \topemarca{#1}%
  \else\hbox{\rlap{\textcolor{#1}{%
    \vrule width \wd\cajamarca height \ht\cajamarca depth \dp\cajamarca}}\box\cajamarca}\fi}
\newcommand{\resaltahueco}[1]{\textcolor{#1}{\leaders\vrule \alturamarca
  \hskip\fontdimen2\font plus\fontdimen3\font minus\fontdimen4\font}}
% lo tachado que es largo lleva una raya de esquina a esquina, sin pisar los renglones vecinos ni salirse
\let\tachacorto\cancel
\newcommand{\tachar}[2]{\setbox0\hbox{$#1#2$}%
  \ifdim\wd0>4\dimexpr\ht0+\dp0\relax
    \edef\tachaA{\the\wd0}\edef\tachaB{\the\ht0}\edef\tachaC{\the\dp0}%
    \setbox0\hbox{\rlap{\tikz[overlay,baseline=0pt]
      \draw[line width=.5pt](0,-\tachaC)--(\tachaA,\tachaB);}\box0}%
    \ifdim\wd0>\dimexpr\linewidth-\hangindent\relax
      \resizebox{\dimexpr\linewidth-\hangindent\relax}{!}{\box0}\else\box0\fi
  \else\tachacorto{#2}\fi}
\renewcommand{\cancel}[1]{\mathpalette\tachar{#1}}
% el rayo con el que se señala una contradicción
\newcommand{\lightning}{\mathrel{\tikz[baseline=0pt]\draw[line width=.5pt,->]
  (.5ex,1.8ex)--(0,.8ex)--(.6ex,1ex)--(.1ex,-.2ex);}}
\makeatletter
\newcount\ndudas
\newcommand{\posduda}[2]{\global\@namedef{duda@#1}{#2}}
% la primera pasada anota dónde cae cada duda; la segunda pone la marca en el margen de su línea
\newcommand{\duda}{\leavevmode\global\advance\ndudas1 \pdfsavepos
  \begingroup\edef\x{\write\@auxout{\string\posduda{\the\ndudas}{\noexpand\the\pdflastxpos}}}\x\endgroup
  \@ifundefined{duda@\the\ndudas}{}{\rlap{\kern\dimexpr 1in+\oddsidemargin-\@nameuse{duda@\the\ndudas}sp\relax
    \llap{\textcolor{orange!90!black}{\bfseries ?}\hspace{9pt}}}}}
\makeatother
"""


@dataclass(frozen=True)
class Elemento:
    """Una expresión de la página. `trazos` permite dibujar el original si no se puede componer."""

    tipo: str  # "formula", "frase" o "dibujo"
    texto: str = ""
    confianza: float = 1.0
    trazos: tuple[Trazo, ...] = ()
    otra: str = ""  # la segunda lectura, cuando no coincide
    color: str = ""  # el de lo que el texto no colorea; vacío, el más usado en la tinta
    revisado: bool = False  # corregido o confirmado por el usuario
    # la parte de un dibujo que se copia, medida desde la esquina de su tinta; vacío, entero
    recorte: tuple[float, float, float, float] | None = None
    leer: str = ""  # el usuario ha apartado su dibujo: falta leer esta tinta, y se guarda con este nombre
    marcas: tuple[Trazo, ...] = ()  # el fluorescente que lo resalta


@dataclass(frozen=True)
class Renglon:
    elementos: tuple[Elemento, ...]
    apartado: str = ""
    tecleado: tuple[Parte, ...] = ()  # no viene de la tinta: va solo, sin elementos


@dataclass(frozen=True)
class Bloque:
    nombre: str
    renglones: tuple[Renglon, ...] = field(default_factory=tuple)
    anterior: str = ""  # huella de la corrección que tenía antes de cambiar la tinta
    marca: str = ""  # color con el que se ha resaltado su nombre


def formula_valida(latex: str) -> bool:
    """Solo admite órdenes matemáticas conocidas: nada que lea archivos o ejecute programas."""
    # dentro de un texto se admiten las letras del español; el color solo puede ser el de un trazo
    latex = re.sub(r"(\\text\s*\{)([^{}\\]*)(?=\})", lambda m: m[1] + _ESPANOL.sub("a", m[2]), latex)
    latex = _COLOR.sub("", latex)
    if not latex.strip() or re.search(r"[%#~$]|\^\^|[^\x20-\x7e\n]", latex):
        return False
    latex = latex.replace("\\\\", "  ")  # saltos de línea de una matriz
    if any(o not in _PERMITIDOS for o in re.findall(r"\\([A-Za-z]+)", latex)):
        return False
    if re.search(r"\\[^A-Za-z{}\\|,;:! ]", latex):
        return False
    pila: list[str] = []
    for m in re.finditer(r"\\(begin|end)\s*\{\s*([^{}]*?)\s*\}", latex):
        if m[2] not in _ENTORNOS or (m[1] == "end" and (not pila or pila.pop() != m[2])):
            return False
        if m[1] == "begin":
            pila.append(m[2])
    if pila or len(re.findall(r"\\(?:begin|end)\b", latex)) != len(
        re.findall(r"\\(?:begin|end)\s*\{", latex)
    ):
        return False
    if len(re.findall(r"\\left(?![a-z])", latex)) != len(re.findall(r"\\right(?![a-z])", latex)):
        return False
    hondo = 0
    for llave in re.findall(r"(?<!\\)[{}]", latex):
        hondo += 1 if llave == "{" else -1
        if hondo < 0:
            return False
    return hondo == 0


def sin_ordenes_desconocidas(latex: str) -> tuple[str, list[str]]:
    """Lo mismo sin los símbolos que no se admiten, y cuáles eran.

    Una orden con algo detrás no es un símbolo suelto: se deja, para que se rechace todo.
    """
    fuera = [o for o in re.findall(r"\\([A-Za-z]+)", latex) if o not in _PERMITIDOS]
    return re.sub(
        r"\\([A-Za-z]+)(?![A-Za-z]|\s*[{\[\d=])", lambda m: " " if m[1] in fuera else m[0], latex
    ), fuera


def limpiar_formula(latex: str) -> str:
    t = latex.strip().removeprefix(r"\[").removesuffix(r"\]").strip().strip("$").strip()
    t = re.sub(r"\\(?:left|right|[bB]igg?[lr]?)(?![A-Za-z])\s*\.?", "", t) if _GRANDES.search(t) else t
    # el lector de imagen saca a veces de la raíz el subíndice de su única letra
    t = re.sub(r"\\sqrt\s*\{\s*([A-Za-z])\s*\}\s*(_\s*\{[^{}]*\}|_\s*\w)", r"\\sqrt{\1\2}", t)
    return re.sub(
        r"\\begin\s*\{\s*(\w+)\s*\}", r"\\begin{\1}", re.sub(r"\\end\s*\{\s*(\w+)\s*\}", r"\\end{\1}", t)
    )


def agrandar(latex: str) -> str:
    """Paréntesis y corchetes del alto de lo que encierran. Los que no casan se dejan como están."""
    if r"\left" in latex:
        return latex
    pares = {")": "(", "]": "["}
    pila: list[tuple[str, int, int]] = []
    cambios: dict[int, str] = {}
    hondo = 0
    for m in re.finditer(r"\\.|[()\[\]{}&]", latex):
        s = m[0]
        if s in "([":
            pila.append((s, hondo, m.start()))
        elif s in pares and pila and pila[-1][:2] == (pares[s], hondo):
            inicio = pila.pop()[2]
            if re.search(r"\\(frac|int|sum|begin)", latex[inicio : m.start()]):
                cambios |= {inicio: r"\left", m.start(): r"\right"}
        elif s in "{}&":
            hondo += {"{": 1, "}": -1, "&": 0}[s]
            pila = [] if s == "&" else [p for p in pila if p[1] <= hondo]
    return "".join(cambios.get(i, "") + c for i, c in enumerate(latex))


def abrir_filas(latex: str) -> str:
    """Varias líneas una sobre otra: sin pisarse si llevan fracciones, y con su llave suelta de su alto."""

    def filas(m: re.Match[str]) -> str:
        return re.sub(r"\\\\(?!\s*\[)", r"\\\\[6pt]", m[0]) if r"\frac" in m[0] else m[0]

    latex = _FILAS.sub(filas, latex)
    if r"\left" in latex:
        return latex
    llave = re.compile(rf"(\\\{{\s*)?({_FILAS.pattern})(\s*\\\}})?".replace(r"\1", r"\3"), re.S)

    def crecer(m: re.Match[str]) -> str:
        if not m[1] and not m[4]:
            return m[0]
        return (r"\left\{" if m[1] else r"\left.") + m[2] + (r"\right\}" if m[4] else r"\right.")

    return llave.sub(crecer, latex)


def subir_corregido(latex: str) -> str:
    """Un número tachado en un exponente y el que lo sustituye, a distinta altura: el nuevo más arriba.

    En un subíndice, más abajo. Solo entre números: dos letras seguidas pueden ser un producto.
    """

    def separar(m: re.Match[str]) -> str:
        tachado, nuevo = (m[2], m[3]) if m[2] else (m[5], m[4])
        orden = "masalto" if m[1] == "^" else "masbajo"
        return rf"{m[1]}{{{tachado}\,\{orden}{{{nuevo}}}}}"

    return _CORREGIDO.sub(separar, latex)


def separar_expresiones(latex: str) -> str:
    """Dos expresiones que el lector ha juntado con un simple espacio («z=t n=u») se imprimen separadas."""
    m = _COLOREADA.fullmatch(latex)
    if m and _cierre(latex, m.end(1) - 1) == len(latex) - 1:
        return m[1] + separar_expresiones(m[2]) + "}"
    salida, desde = "", 0
    holgado = _escrito_con_espacios(latex)
    for m in _HUECO.finditer(latex):
        antes = latex[desde : m.start()]
        if not antes or not _suelto(latex[: m.start()]) or _ESPERA.search(antes):
            continue
        diferencial = r"\int" in antes and re.match(r"d[a-z]", latex[m.end() :])
        adrede = "\\" in m[0]
        otra = not holgado and "=" in antes and _IGUALDAD.match(latex, _tras_color(latex, m.end()))
        if not diferencial and (adrede or otra):
            salida += antes + SEPARA
            desde = m.end()
    return salida + latex[desde:]


def _tras_color(latex: str, i: int) -> int:
    m = re.compile(r"\\textcolor\{\w+\}\s*\{").match(latex, i)
    return m.end() if m else i


def _escrito_con_espacios(latex: str) -> bool:
    """Si el lector separa también los productos («\\mu_0 J A=»): entonces un espacio no indica nada."""
    for m in re.finditer(r"(?<!\\)\s+", latex):
        antes, despues = latex[: m.start()], latex[m.end() :]
        necesario = re.search(r"(?:\\[A-Za-z]+|\{\}|\\[;,:!\\]|&)$", antes) or re.match(
            r"d[a-z]|&|\\[\\;,: ]", despues
        )
        otra = "=" in antes and _IGUALDAD.match(latex, _tras_color(latex, m.end()))
        if _suelto(antes) and antes and despues and not necesario and not otra:
            return True
    return False


def _suelto(antes: str) -> bool:
    """Si lo que viene detrás queda fuera de llaves, paréntesis y matrices."""
    pares = ("{}", "()", "[]", (r"\begin", r"\end"))
    return all(antes.count(a) == antes.count(b) for a, b in pares)


def atar_iguales(latex: str) -> str:
    """Que una línea no acabe en «B =» ni la siguiente empiece por un «0» suelto."""
    cortes = [m for m in re.finditer(r"=(?!\s*=)", latex) if _suelto(latex[: m.start()])]
    atar = {m.end() for m in cortes[:1]} | {m.end() for m in cortes[-1:] if len(latex) - m.end() <= COLA}
    # el igual de un E[Y|X=x]
    dentro = re.finditer(r"=(?=[^()\[\]=]{0,15}[)\]])", latex)
    atar |= {m.end() for m in dentro if not _suelto(latex[: m.start()])}
    # si hay que partir, mejor tras una implicación que tras un igual
    implica = re.finditer(r"\\(?:Rightarrow|implies|iff|Leftrightarrow)(?![A-Za-z])(?=\s*\S)", latex)
    partir = {m.end() for m in implica if _suelto(latex[: m.start()])}
    return "".join(
        c + (r"\nobreak " if i + 1 in atar else r"\allowbreak " if i + 1 in partir else "")
        for i, c in enumerate(latex)
    )


def frase_valida(texto: str) -> bool:
    return bool(texto.strip()) and texto.count("$") % 2 == 0 and _frase(texto) is not None


_TEXTO_TACHADO = re.compile(r"\$\s*\\cancel\s*\{\s*\\text\s*\{([^{}$]*)\}\s*\}\s*\$")


def _frase(texto: str) -> str | None:
    """Compone texto con fórmulas entre $ y tramos de otro color. None si algo no está permitido."""
    # una frase tachada se tacha palabra a palabra, para que pueda ocupar varias líneas
    texto = _TEXTO_TACHADO.sub(lambda m: " ".join(rf"$\cancel{{\text{{{p}}}}}$" for p in m[1].split()), texto)
    m = _COLOR.search(texto)
    if m and texto.count("$", 0, m.start()) % 2 == 0:
        fin = _cierre(texto, m.end())
        if fin is None:
            return None
        inicio = texto.index("{", m.end()) + 1
        partes = [_frase(p) for p in (texto[: m.start()], texto[inicio:fin], texto[fin + 1 :])]
        if None in partes:
            return None
        return rf"{partes[0]}\textcolor{{{m[1]}}}{{{partes[1]}}}{partes[2]}"
    m = _SUBRAYADO.search(texto)
    if m and texto.count("$", 0, m.start()) % 2 == 0 and (fin := _cierre(texto, m.end())) is not None:
        inicio = texto.index("{", m.end()) + 1
        partes = [_frase(p) for p in (texto[: m.start()], texto[inicio:fin], texto[fin + 1 :])]
        return None if None in partes else rf"{partes[0]}\uline{{{partes[1]}}}{partes[2]}"
    trozos = texto.split("$")
    if len(trozos) % 2 == 0:
        return escapar(texto)
    salida = []
    for i, p in enumerate(trozos):
        if i % 2 == 0:
            salida.append(escapar(p))
        elif formula_valida(p):
            salida.append(rf"\unidad{{{_formula(limpiar_formula(p))}}}")
        else:
            return None
    return "".join(salida)


def _cierre(texto: str, desde: int) -> int | None:
    """La llave que cierra la primera que se abre a partir de ahí."""
    hondo = 0
    for m in re.compile(r"(?<!\\)[{}]").finditer(texto, desde):
        hondo += 1 if m[0] == "{" else -1
        if hondo == 0:
            return m.start()
    return None


def _caja(e: Elemento) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = caja_de(e.trazos)
    if e.tipo != "dibujo" or not e.recorte:
        return x0, y0, x1, y1
    izquierda, arriba, derecha, abajo = e.recorte
    return x0 + izquierda, y0 + arriba, x0 + derecha, y0 + abajo


def grafico(e: Elemento, ancho_max: float = ANCHO_CM) -> str:
    """La tinta original, como dibujo vectorial."""
    x0, y0, x1, y1 = _caja(e)
    # lo de fuera ni siquiera se escribe; lo que cruza el borde se corta
    trazos = [
        t for t in e.trazos if t.caja[0] <= x1 and t.caja[2] >= x0 and t.caja[1] <= y1 and t.caja[3] >= y0
    ]
    escala = min(0.8, ancho_max / max((x1 - x0) / 1000, 0.1), 12 / max((y1 - y0) / 1000, 0.1))
    corte = (
        rf"\clip (0,0) rectangle ({(x1 - x0) / 1000 * escala:.3f},{(y1 - y0) / 1000 * escala:.3f});" + "\n"
    )
    estilo = "baseline=(current bounding box.center),line width=.7pt,line cap=round,line join=round"
    return (
        rf"\begin{{tikzpicture}}[{estilo}]"
        + "\n"
        + (corte if e.recorte and e.tipo == "dibujo" else "")
        + resaltes(e.marcas, (x0, y0, x1, y1), escala)
        + lineas_tinta(trazos, (x0, y0, x1, y1), escala)
        + "\n"
        + r"\end{tikzpicture}"
    )


def _color(e: Elemento) -> str:
    if e.color:
        return e.color
    colores = [t.color for t in e.trazos]
    return max(set(colores), key=colores.count) if colores else "#000000"


def _presentar(latex: str) -> str:
    return rf"\displaystyle {agrandar(abrir_filas(atar_iguales(subir_corregido(latex))))}"


def _formula(latex: str) -> str:
    """La fórmula, con cada una de sus expresiones como unidad que no se parte."""
    separada, antes, despues = separar_expresiones(latex), "", ""
    m = _COLOREADA.fullmatch(separada)
    if m and _cierre(separada, m.end(1) - 1) == len(separada) - 1:
        antes, separada, despues = m[1], m[2], "}"
    partes = [f"${_presentar(antes + p + despues)}$" for p in separada.split(SEPARA)]
    return partes[0] if len(partes) == 1 else SEPARA.join(rf"\unidad{{{p}}}" for p in partes)


def _cuerpo(e: Elemento) -> str | None:
    if e.tipo == "formula":
        latex = limpiar_formula(e.texto)
        return _formula(latex) if formula_valida(latex) else None
    if e.tipo == "frase" and e.confianza >= FRASE_FIABLE:
        return _frase(e.texto) or None
    return None


def _componer(e: Elemento) -> str:
    cuerpo = _cuerpo(e)
    if cuerpo is None:
        return grafico(e)
    if e.marcas:
        cuerpo = _resaltar(cuerpo, e)
    color = _color(e)
    return cuerpo if color == "#000000" else rf"{{\color{{tinta{color[1:]}}}{cuerpo}}}"


def _color_marca(marcas: Sequence[Trazo]) -> str:
    colores = [t.color for t in marcas]
    return "marca" + max(colores, key=colores.count)[1:]


def _resaltar(cuerpo: str, e: Elemento) -> str:
    c = _color_marca(e.marcas)
    if e.tipo == "formula":
        return SEPARA.join(rf"\resalta{{{c}}}{{{p}}}" for p in cuerpo.split(SEPARA))
    return rf"\resaltahueco{{{c}}}".join(rf"\resalta{{{c}}}{{{p}}}" for p in _por_palabras(cuerpo))


def _por_palabras(latex: str) -> list[str]:
    """Un texto ya compuesto, palabra a palabra. Lo coloreado y lo subrayado se reparte entre las suyas."""
    salida, desde, hondo = [], 0, 0
    for m in re.finditer(r"\\.|[{} ]", latex):
        if m[0] in "{}":
            hondo += 1 if m[0] == "{" else -1
        elif m[0] == " " and not hondo:
            salida.append(latex[desde : m.start()])
            desde = m.end()
    palabras = []
    for p in filter(None, [*salida, latex[desde:]]):
        m = _ADORNO.search(p) if " " in p else None
        fin = _cierre(p, m.end() - 1) if m else None
        dentro = _por_palabras(p[m.end() : fin]) if m and fin is not None else []
        if not dentro:
            palabras.append(p)
            continue
        dentro = [m[0] + x + "}" for x in dentro]
        dentro[0], dentro[-1] = p[: m.start()] + dentro[0], dentro[-1] + p[fin + 1 :]
        palabras += dentro
    return palabras


def dudoso(e: Elemento) -> bool:
    return e.confianza < DUDA or (e.tipo != "dibujo" and _cuerpo(e) is None)


def _colores(bloques: Sequence[Bloque], sueltos: Sequence[Trazo] = (), marcas: Sequence[Trazo] = ()) -> str:
    usados = {t.color for b in bloques for r in b.renglones for e in r.elementos for t in e.trazos}
    usados |= {e.color for b in bloques for r in b.renglones for e in r.elementos if e.color}
    partes = [p for b in bloques for r in b.renglones for p in r.tecleado if isinstance(p, Imagen)]
    usados |= {t.color for p in partes for t in p.trazos}
    usados |= {"#000000", *(t.color for t in sueltos)}
    resaltado = {t.color for b in bloques for r in b.renglones for e in r.elementos for t in e.marcas}
    resaltado |= {t.color for p in partes for t in p.marcas} | {b.marca for b in bloques if b.marca}
    return definir_colores(usados, resaltado | {t.color for t in marcas})


SEGUIDA = 2.5  # alturas de letra hasta lo que continúa una expresión
CERCA = 3.5  # alturas de letra: más lejos, son dos expresiones
TRAZO_LARGO = 900  # una raya que tacha o un subrayado no dicen dónde acaba lo escrito


def _sin_color(latex: str) -> str:
    latex = latex.strip()
    m = _COLOREADA.fullmatch(latex)
    return m[2].strip() if m and _cierre(latex, m.end(1) - 1) == len(latex) - 1 else latex


def tachada_entera(latex: str) -> str | None:
    """Lo que hay dentro, si todo está bajo un mismo tachado."""
    m = re.match(r"\s*\\cancel\s*\{", latex)
    fin = _cierre(latex, m.end() - 1) if m else None
    return latex[m.end() : fin] if m and fin is not None and not latex[fin + 1 :].strip() else None


def hueco_en_la_hoja(a: Elemento, b: Elemento) -> float | None:
    """Lo que las separa al escribirlas, en alturas de letra. None si no están una al lado de la otra."""
    lados = []
    for e in (a, b):
        cortos = [t for t in e.trazos if t.caja[2] - t.caja[0] <= TRAZO_LARGO]
        if not cortos:
            return None
        lados.append(cortos)
    (_, y0, x1, y1), (x0, v0, _, v1) = (caja_de(t) for t in lados)
    altura = altura_letra([*lados[0], *lados[1]])
    hueco = (x0 - x1) / altura
    return hueco if min(y1, v1) > max(y0, v0) and hueco > -1 else None


def _continua(a: Elemento, b: Elemento) -> bool:
    if not partida(a.texto, b.texto):
        return False
    hueco = hueco_en_la_hoja(a, b)  # un signo lejos de lo anterior empieza otra expresión
    return hueco is None or hueco < SEGUIDA


def _espacio(a: Elemento, b: Elemento) -> str:
    """El hueco entre dos expresiones es proporcional al de la hoja; lo tachado de seguido va junto."""
    hueco = hueco_en_la_hoja(a, b)
    if hueco is None:
        return r"\huecode{3}"
    tachadas = all(tachada_entera(_sin_color(e.texto)) is not None for e in (a, b))
    ancho = 0.4 if tachadas and hueco < CERCA else min(max(0.75 * hueco, 1), 3)
    return rf"\huecode{{{ancho:.2g}}}"


def unir_seguidas(elementos: Sequence[Elemento]) -> tuple[Elemento, ...]:
    """Una expresión que se ha vuelto a leer sigue siendo una, aunque la lectura la haya repartido."""
    salida: list[Elemento] = []
    for e in elementos:
        a = salida[-1] if salida else None
        iguales = a and a.tipo == e.tipo == "formula" and a.texto and e.texto and a.color == e.color
        hueco = hueco_en_la_hoja(a, e) if a and iguales else None
        if a is None or hueco is None or hueco >= CERCA or a.revisado or e.revisado:
            salida.append(e)
            continue
        otra = _pegar(a.otra or a.texto, e.otra or e.texto) if a.otra or e.otra else ""
        confianza = min(a.confianza, e.confianza)
        trazos = a.trazos + e.trazos
        salida[-1] = replace(a, texto=_pegar(a.texto, e.texto), otra=otra, confianza=confianza, trazos=trazos)
    return tuple(salida)


def _pegar(a: str, b: str) -> str:
    dentro = tachada_entera(a), tachada_entera(b)
    if None not in dentro:
        return rf"\cancel{{{dentro[0]}\, {dentro[1]}}}"
    return rf"{a}\, {b}"


def _juntar(elementos: Sequence[Elemento]) -> str:
    """Cada fórmula es una unidad que no se parte, y las que el usuario cortó por un signo forman una sola.

    El texto sí pasa de una línea a otra, palabra a palabra, salvo las notas cortas.
    """
    grupos: list[list[Elemento]] = []
    for e in elementos:
        antes = grupos[-1][-1] if grupos else None
        sigue = antes and antes.tipo == e.tipo and (e.tipo == "frase" or _continua(antes, e))
        if sigue:
            grupos[-1].append(e)
        else:
            grupos.append([e])
    salida = ""
    for i, g in enumerate(grupos):
        if i:
            junto = "frase" in (grupos[i - 1][-1].tipo, g[0].tipo)
            salida += "\n" + (r"\quad " if junto else _espacio(grupos[i - 1][-1], g[0]))
        partes = [(r"\duda " if dudoso(e) else "") + _componer(e) for e in g]
        if g[0].tipo == "frase" and sum(len(e.texto.split()) for e in g) >= FRASE_LARGA:
            salida += "\n".join(partes)
            continue
        if len(g) > 1:  # si no cabe, se parte por donde la cortó el usuario
            partes = [rf"\unidad{{{p}}}" for p in partes]
        salida += r"\unidad{" + "\n".join(partes) + "}"
    return salida


def _dibujo_grande(e: Elemento) -> bool:
    x0, y0, x1, y1 = _caja(e) if e.tipo == "dibujo" else (0, 0, 0, 0)
    return max(x1 - x0, y1 - y0) >= DIBUJO_GRANDE


def _es_titulo(linea: Sequence[Elemento]) -> bool:
    """Una línea del papel con solo texto, todo en un color distinto del principal."""
    return bool(linea) and all(
        e.tipo == "frase"
        and (m := _COLOREADA.fullmatch(e.texto.strip()))
        and _cierre(e.texto.strip(), m.end(1) - 1) == len(e.texto.strip()) - 1
        for e in linea
    )


def _parrafos(renglones: Sequence[Renglon]) -> list[Renglon]:
    """Lo seguido llena el ancho de la hoja, sin los saltos de línea del papel.

    Solo empieza línea nueva en un apartado, en un dibujo, en algo tecleado o en otro párrafo del texto.
    """
    salida: list[Renglon] = []
    derecha = borde_derecho([r.elementos for r in renglones])
    linea: tuple[Elemento, ...] = ()
    titulo = False
    for r in renglones:
        aparte = r.apartado or r.tecleado or (salida and salida[-1].tecleado)
        aparte = aparte or any(map(_dibujo_grande, r.elementos))
        titulo, antes = _es_titulo(r.elementos), titulo
        aparte = aparte or titulo != antes  # un título de dos líneas sigue siendo uno
        if salida and not aparte and not empieza_parrafo(salida[-1].elementos, linea, r.elementos, derecha):
            salida[-1] = replace(salida[-1], elementos=salida[-1].elementos + r.elementos)
        else:
            salida.append(r)
        linea = r.elementos
    return salida


@dataclass(frozen=True)
class Impresa:
    """La hoja de un PDF sobre la que se ha escrito, y todo lo que lleva encima."""

    papel: Papel
    archivo: str
    trazos: Sequence[Trazo] = ()
    marcas: Sequence[Trazo] = ()


def generar(titulo: str, fecha: str, bloques: Sequence[Bloque], impresa: Impresa | None = None) -> str:
    """Con `impresa`, primero la hoja tal cual y debajo lo escrito, ya en LaTeX."""
    de_hoja = (impresa.trazos, impresa.marcas) if impresa else ()
    s = [_PLANTILLA, _colores(bloques, *de_hoja), r"\begin{document}"]
    s.append(rf"{{\centering{{\Large\bfseries {escapar(titulo)}}}\\[3pt]")
    s.append(rf"{{\small {escapar(fecha)}}}\par}}\vspace{{8pt}}")
    if impresa:
        s.append(hoja_impresa(impresa.papel, impresa.archivo, impresa.trazos, impresa.marcas))
    for i, b in enumerate(bloques):
        if i or impresa:
            s.append(r"\separador")
        nombre = rf"\textbf{{{escapar(b.nombre)}}}"
        nombre = rf"\resalta{{marca{b.marca[1:]}}}{{{nombre}}}" if b.marca else nombre
        s.append(rf"{nombre}\par\nopagebreak\vspace{{-7pt}}")
        en_apartado = False
        for p in _parrafos(b.renglones):
            en_apartado = en_apartado or bool(p.apartado)
            if p.tecleado:
                s.append(componer(p.tecleado, en_apartado))
                continue
            letra = rf"\apartado{{{escapar(p.apartado)}}}" if p.apartado else ""
            letra = letra or (r"\sangrado " if en_apartado else "")
            s.append(r"\leavevmode " + letra + _juntar(p.elementos) + r"\par")
    return "\n".join([*s, r"\end{document}", ""])


def en_github() -> bool:
    """GitHub pone esta variable en todas sus ejecuciones: allí no se puede componer sin aislar."""
    return os.environ.get("GITHUB_ACTIONS") == "true"


def aislada(orden: Sequence[str], carpeta: Path, tiempo: int) -> list[str]:
    """La orden dentro de un contenedor que solo ve esa carpeta: sin red, credenciales ni otros archivos."""
    usuario = f"{os.getuid()}:{os.getgid()}" if hasattr(os, "getuid") else "1000:1000"
    limites = ["--memory", MEMORIA, "--memory-swap", MEMORIA, "--pids-limit", "64", "--cpus", "2"]
    limites += ["--ulimit", f"fsize={ARCHIVO_MAX}", "--ulimit", "core=0"]
    permisos = ["--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", usuario]
    sitio = ["--tmpfs", "/tmp:size=64m", "--mount", f"type=bind,src={carpeta},dst=/pagina", "-w", "/pagina"]  # noqa: S108
    variables = ["openin_any=p", "openout_any=p", "HOME=/tmp", "TEXMFVAR=/tmp/var"]
    return [
        *("docker", "run", "--rm", "--init", "--pull", "never", "--log-driver", "none", "--network", "none"),
        *limites,
        *permisos,
        *sitio,
        *(x for v in variables for x in ("-e", v)),
        IMAGEN,
        # si se cortara desde fuera, el contenedor seguiría en marcha
        *("timeout", "-k", "5", str(tiempo)),
        *orden,
    ]


def _pdflatex(tex: str, carpeta: Path) -> str:
    (carpeta / "pagina.tex").write_text(tex, encoding="utf-8")
    shutil.copy(Path(__file__).with_name("cancel.sty"), carpeta)
    # No puede ejecutar programas. Lo que puede leer lo limitan `formula_valida` y, en GitHub, el contenedor:
    # `openin_any` no basta, ni con MiKTeX ni con TeX Live (comprobado con \input de un archivo del sistema).
    # Tampoco ve las credenciales del proceso: solo recibe las variables que necesita para arrancar.
    entorno = {k: v for k, v in os.environ.items() if k.upper() in _ENTORNO}
    entorno |= {"openin_any": "p", "openout_any": "p"}
    orden = ["pdflatex", "-no-shell-escape", "-interaction=nonstopmode", "pagina.tex"]
    espera = TIEMPO
    if en_github():
        orden, espera = aislada(orden, carpeta, TIEMPO), TIEMPO + 30
    r = subprocess.run(orden, cwd=carpeta, env=entorno, capture_output=True, timeout=espera, check=False)
    if en_github() and r.returncode in (124, 137):
        raise subprocess.TimeoutExpired("pdflatex", TIEMPO)
    if en_github() and r.returncode in (125, 126, 127):  # el contenedor no ha llegado a arrancar
        raise OSError("contenedor")
    return r.stdout.decode("latin-1").replace("\r", "")


def sustituir_rotas(bloques: Sequence[Bloque]) -> list[Bloque]:
    """Prueba cada expresión y deja como dibujo las que LaTeX no acepta."""
    todas = [e for b in bloques for r in b.renglones for e in r.elementos if e.tipo != "dibujo"]
    s = [_PLANTILLA, _colores(bloques), r"\begin{document}"]
    for i, e in enumerate(todas):
        s.append(rf"\typeout{{@@{i}@@}}\setbox0\vbox{{{_componer(e)}}}")
    s.append(r"\typeout{@@fin@@}\end{document}")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        registro = _pdflatex("\n".join(s), Path(d))
    tramos = re.split(r"^@@(\d+|fin)@@$", registro, flags=re.M)
    vistos = dict(zip(tramos[1::2], tramos[2::2], strict=True))
    rotas = {id(e) for i, e in enumerate(todas) if re.search(r"^!", vistos.get(str(i), "!"), re.M)}

    def cambiar(e: Elemento) -> Elemento:
        return replace(e, tipo="dibujo", confianza=0.0) if id(e) in rotas else e

    return [
        replace(
            b, renglones=tuple(replace(r, elementos=tuple(map(cambiar, r.elementos))) for r in b.renglones)
        )
        for b in bloques
    ]


def compilar(tex: str, imagenes: Mapping[str, bytes] | None = None) -> bytes | None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        for nombre, datos in (imagenes or {}).items():
            (Path(d) / nombre).write_bytes(datos)
        for _ in range(2 if r"\duda " in tex else 1):  # la marca se coloca en la segunda pasada
            _pdflatex(tex, Path(d))
        pdf = Path(d) / "pagina.pdf"
        return pdf.read_bytes() if pdf.exists() else None


_EXTRAER = r"""\pdfinclusionerrorlevel=0 \pdfhorigin=0pt \pdfvorigin=0pt \pdfcompresslevel=9
\pdfximage page %d cropbox {impreso.pdf}
\setbox0\hbox{\pdfrefximage\pdflastximage}
\pdfpagewidth=\wd0 \pdfpageheight=\dimexpr\ht0+\dp0\relax
\documentclass{article}\begin{document}\RawShipout\box0 \end{document}
"""


def extraer_hoja(pdf: bytes, pagina: int) -> bytes | None:
    """Un PDF nuevo solo con esa página: ni el documento final ni OneDrive reciben el archivo ajeno."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        (Path(d) / "impreso.pdf").write_bytes(pdf)
        try:
            registro = _pdflatex(_EXTRAER % pagina, Path(d))
        except subprocess.TimeoutExpired:  # un PDF dañado o preparado para no acabar nunca
            return None
        hoja = Path(d) / "pagina.pdf"
        return hoja.read_bytes() if hoja.exists() and not re.search(r"^!", registro, re.M) else None
