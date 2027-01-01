"""Pasa a LaTeX lo tecleado: párrafos, listas, tablas e imágenes. Todo carácter se escapa aquí."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence

from .tecleado import Aviso, Imagen, Papel, Parrafo, Parte, Tabla, Tramo
from .tinta import Caja, Trazo

ANCHO_HOJA = 16.5  # cm; entre los márgenes hay 16,6 y un trazo en el borde de una imagen sobresale algo
SANGRIA = 0.8
ALTO_IMAGEN = 22.0
PALABRA_LARGA = 25  # a partir de aquí una palabra (una dirección web) puede partirse por cualquier letra
TABLA_ESTRECHA = 70  # caracteres: si caben en la hoja, las columnas se ajustan a su contenido

_ESPECIALES = {
    "\\": r"\textbackslash{}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    "\u00a0": r"\ ",
    "\u00ad": "",
    **{c: "\\" + c for c in "&%$#_{}"},
}
_GRIEGAS = (
    "α alpha β beta γ gamma δ delta ε varepsilon ϵ epsilon ζ zeta η eta θ theta ϑ vartheta ι iota κ kappa "
    "λ lambda μ mu ν nu ξ xi π pi ρ rho σ sigma ς varsigma τ tau υ upsilon φ varphi ϕ phi χ chi ψ psi "
    "ω omega Γ Gamma Δ Delta Θ Theta Λ Lambda Ξ Xi Π Pi Σ Sigma Υ Upsilon Φ Phi Ψ Psi Ω Omega"
)
_SIGNOS = (
    "→ rightarrow ← leftarrow ↔ leftrightarrow ⇒ Rightarrow ⇐ Leftarrow ⇔ Leftrightarrow ↑ uparrow "
    "↓ downarrow ↦ mapsto ≤ leq ≥ geq ≠ neq ≈ approx ≡ equiv ≅ cong ∼ sim ∝ propto ∞ infty ∂ partial "
    "∇ nabla ∫ int ∮ oint ∑ sum ∏ prod √ surd ∈ in ∉ notin ∋ ni ⊂ subset ⊆ subseteq ⊃ supset "
    "⊇ supseteq ∪ cup ∩ cap ∅ emptyset ∀ forall ∃ exists ¬ neg ∧ wedge ∨ vee ⊕ oplus ⊗ otimes "
    "⊥ perp ∥ parallel ∠ angle ∴ therefore ∵ because ⋅ cdot ∘ circ ∙ bullet ⋯ cdots ⟨ langle "
    "⟩ rangle ℏ hbar ′ prime ★ bigstar ☐ square ☑ boxtimes ✓ checkmark ✔ checkmark ↯ lightning − - ∗ ast"
)
_SIMBOLOS = {
    k: rf"\ensuremath{{{v if v == '-' else chr(92) + v}}}"
    for lista in (_GRIEGAS.split(), _SIGNOS.split())
    for k, v in zip(lista[::2], lista[1::2], strict=True)
}


def escapar(texto: str) -> str:
    limpio = "".join(map(_caracter, unicodedata.normalize("NFC", texto.replace("\n", " "))))
    # LaTeX une «--», «<<» o «?`» en otro signo
    return re.sub(r"([-<>,'`!?])(?=[-<>,'`])", r"\1{}", limpio)


def _caracter(c: str) -> str:
    if c in _ESPECIALES:
        return _ESPECIALES[c]
    if " " <= c <= "~" or "\u00a1" <= c <= "\u00ff" or c in "–—…€‘’“”•":
        return c
    if c in _SIMBOLOS:
        return _SIMBOLOS[c]
    tipo, partido = unicodedata.category(c), unicodedata.normalize("NFKD", c)
    if tipo[0] in "CM" and tipo != "Co":
        return ""  # invisibles y acentos sueltos
    if tipo[0] == "Z":
        return " "
    if partido != c:
        dentro = "".join(map(_caracter, partido))
        orden = {"<super>": "textsuperscript", "<sub>": "textsubscript"}
        orden = orden.get(unicodedata.decomposition(c).split(" ")[0], "")
        return rf"\{orden}{{{dentro}}}" if orden else dentro
    return r"\ensuremath{\square}"  # que se vea que falta algo


def _con_cortes(texto: str) -> str:
    """El texto escapado, con sitio para partir las palabras que no caben en una línea."""
    trozos = re.split(r"([ \u00a0]+)", texto)
    return "".join(
        r"\allowbreak{}".join(escapar(c) for c in t) if len(t) > PALABRA_LARGA and t.strip() else escapar(t)
        for t in trozos
    )


def _tramo(t: Tramo) -> str:
    if t.texto == "\n":
        return r"\newline "
    salida = _con_cortes(t.texto)
    if not t.texto.strip():
        return salida
    for hay, orden in (
        (t.altura, "textsuperscript" if t.altura == "sup" else "textsubscript"),
        (t.tachado, "sout"),
        (t.subrayado, "uline"),
        (t.cursiva, "textit"),
        (t.negrita, "textbf"),
        (t.color, rf"textcolor[HTML]{{{t.color}}}"),
    ):
        salida = rf"\{orden}{{{salida}}}" if hay else salida
    return salida


def _linea(p: Parrafo) -> str:
    return "".join(map(_tramo, p.tramos))


def _parrafo(p: Parrafo) -> str:
    if not p.tramos:
        return r"\vspace{6pt}"
    if not p.nivel:
        return rf"\noindent {_linea(p)}\par"
    marca = rf"\llap{{{escapar(p.marca)}\hskip .5em}}" if p.marca else ""
    return rf"{{\advance\leftskip {1.8 * p.nivel:.1f}em\relax\leavevmode{marca}{_linea(p)}\par}}"


def _celda(parrafos: Sequence[Parrafo]) -> str:
    lineas = [(escapar(p.marca) + r"\ " if p.marca else "") + _linea(p) for p in parrafos if p.tramos]
    return r"\newline ".join(lineas)


def _tabla(t: Tabla, ancho: float) -> str:
    columnas = max(map(len, t.filas))
    filas = [[*f, *([()] * (columnas - len(f)))] for f in t.filas]

    def largo(celda: Sequence[Parrafo]) -> int:
        return max((sum(len(x.texto) for x in p.tramos) for p in celda), default=0)

    anchos = [max(3, *(largo(f[k]) for f in filas)) for k in range(columnas)]
    sencilla = all(
        len(c) <= 1 and not any(x.texto == "\n" for p in c for x in p.tramos) for f in t.filas for c in f
    )
    if sencilla and sum(anchos) + 3 * columnas <= TABLA_ESTRECHA:
        modelo = "|" + "l|" * columnas
    else:
        pesos = [min(a, 60) + 6 for a in anchos]
        # 12pt de separación y la raya, por columna
        util = ancho - 0.44 * columnas
        medidas = [max(0.3, util * p / sum(pesos)) for p in pesos]
        modelo = "|" + "".join(rf">{{\raggedright\arraybackslash}}p{{{m:.2f}cm}}|" for m in medidas)
    cuerpo = "\n".join(" & ".join(map(_celda, f)) + r" \\ \hline" for f in filas)
    return rf"\begin{{longtable}}{{{modelo}}}\hline" + "\n" + cuerpo + "\n" + r"\end{longtable}"


SIN_HOJA = "El PDF sobre el que está escrita esta página no se ha podido incluir"
CLARO = 0.45  # cuánto color queda en un resaltado: lo de encima se tiene que leer


def resaltes(trazos: Sequence[Trazo], caja: Caja, escala: float, transparente: bool = False) -> str:
    """Las rayas de fluorescente con su grosor. Van debajo de la tinta, o transparentes sobre algo impreso."""
    if not trazos:
        return ""
    x0, y0, x1, y1 = caja
    m = 0.1
    fin = f"({(x1 - x0) / 1000 * escala + m:.3f},{(y1 - y0) / 1000 * escala + m:.3f})"
    lineas = [r"\begin{scope}", rf"\clip (-{m},-{m}) rectangle {fin};"]
    for t in trazos:
        estilo = f"line width={t.grosor / 1000 * escala:.3f}cm,line cap=round,line join=round,"
        estilo += f"tinta{t.color[1:]},opacity={CLARO}" if transparente else f"marca{t.color[1:]}"
        lineas.append(rf"\draw[{estilo}] {_camino(t, caja, escala)};")
    return "\n".join([*lineas, r"\end{scope}", ""])


def definir_colores(tintas: Iterable[str], marcas: Iterable[str]) -> str:
    def claro(c: str) -> str:
        canales = (int(c[k : k + 2], 16) for k in (1, 3, 5))
        return "".join(f"{round(255 - (255 - v) * CLARO):02X}" for v in canales)

    marcas = set(marcas)
    lineas = [rf"\definecolor{{tinta{c[1:]}}}{{HTML}}{{{c[1:]}}}" for c in sorted({*tintas, *marcas})]
    lineas += [rf"\definecolor{{marca{c[1:]}}}{{HTML}}{{{claro(c)}}}" for c in sorted(marcas)]
    return "".join(x + "\n" for x in lineas)


def _camino(t: Trazo, caja: Caja, escala: float) -> str:
    x0, _, _, y1 = caja
    puntos = [t.puntos[0]]
    for p in t.puntos[1:-1]:
        if abs(p[0] - puntos[-1][0]) + abs(p[1] - puntos[-1][1]) >= 25:
            puntos.append(p)
    puntos.append(t.puntos[-1])
    return " -- ".join(f"({(x - x0) / 1000 * escala:.3f},{(y1 - y) / 1000 * escala:.3f})" for x, y in puntos)


def lineas_tinta(trazos: Sequence[Trazo], caja: Caja, escala: float) -> str:
    return "\n".join(rf"\draw[tinta{t.color[1:]}] {_camino(t, caja, escala)};" for t in trazos)


def hoja_impresa(p: Papel, archivo: str, trazos: Sequence[Trazo], marcas: Sequence[Trazo]) -> str:
    """La hoja del PDF tal cual, con lo escrito encima. Sin `archivo` es que no se ha podido sacar."""
    if not archivo:
        return rf"\noindent\textcolor{{black!60}}{{\textit{{[{SIN_HOJA}]}}}}\par"
    escala = min(1.0, ANCHO_HOJA / (p.ancho / 1000), ALTO_IMAGEN / (p.alto / 1000))
    ancho, alto = (f"{v / 1000 * escala:.3f}cm" for v in (p.ancho, p.alto))
    caja = (0.0, 0.0, p.ancho, p.alto)
    # la letra, con su grosor: al reducir la hoja, uno fijo la emborrona
    tinta = "\n".join(
        rf"\draw[tinta{t.color[1:]},line width={max(t.grosor / 1000 * escala, 0.009):.3f}cm] "
        rf"{_camino(t, caja, escala)};"
        for t in trazos
    )
    return "\n".join(
        [
            r"\noindent\begin{tikzpicture}[line cap=round,line join=round]",
            rf"\clip (0,0) rectangle ({ancho},{alto});",
            rf"\node[anchor=south west,inner sep=0pt] at (0,0) "
            rf"{{\includegraphics[width={ancho},height={alto}]{{{archivo}}}}};",
            resaltes(marcas, caja, escala, transparente=True) + tinta,
            r"\end{tikzpicture}\par",
        ]
    )


def _imagen(i: Imagen, ancho: float) -> str:
    escala = min(1.0, ancho / (i.ancho / 1000), ALTO_IMAGEN / (i.alto / 1000))
    medidas = f"width={i.ancho / 1000 * escala:.3f}cm,height={i.alto / 1000 * escala:.3f}cm"
    foto = rf"\includegraphics[{medidas}]{{{i.archivo}}}"
    if (i.trazos or i.marcas) and i.caja:
        estilo = "line width=.7pt,line cap=round,line join=round"
        foto = (
            rf"\begin{{tikzpicture}}[{estilo}]\node[anchor=south west,inner sep=0pt] at (0,0) {{{foto}}};"
            + "\n"
            + resaltes(i.marcas, i.caja, escala, transparente=True)
            + lineas_tinta(i.trazos, i.caja, escala)
            + "\n"
            + r"\end{tikzpicture}"
        )
    return rf"\noindent {foto}\par"


def componer(partes: Sequence[Parte], sangrado: bool) -> str:
    """`sangrado`: va dentro de un apartado, bajo su letra."""
    ancho = ANCHO_HOJA - (SANGRIA if sangrado else 0)
    izquierda = f"{SANGRIA if sangrado else 0}cm"
    s = [
        r"{\vspace{7pt}\LTpost=4pt\parskip=4pt\hyphenpenalty=10000\exhyphenpenalty=10000",
        rf"\leftskip={izquierda}\LTleft={izquierda}",
    ]
    for p in partes:
        if isinstance(p, Parrafo):
            s.append(_parrafo(p))
        elif isinstance(p, Tabla):
            s.append(_tabla(p, ancho))
        elif isinstance(p, Imagen):
            s.append(_imagen(p, ancho))
        elif isinstance(p, Aviso):
            s.append(rf"\noindent\textcolor{{black!60}}{{\textit{{[{_con_cortes(p.texto)}]}}}}\par")
    return "\n".join([*s, r"\par}"])
