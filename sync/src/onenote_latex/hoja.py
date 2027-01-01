"""La hoja «Mi letra»: unas líneas ya conocidas que el usuario copia a mano para que se aprenda su letra.

Es una página como las demás. Al saber lo que debía poner, cada línea vale como una corrección, sin que
el usuario revise nada: enseña justo los símbolos que se le han leído mal.
"""

from __future__ import annotations

from collections.abc import Sequence
from difflib import SequenceMatcher

from .arbitraje import comparable
from .documento import Bloque, Renglon
from .ejemplos import Ejemplo

TITULO = "mi letra"
# las mismas que enseña la app (hoja.ts)
FORMULAS = r"""
a+b=c-d
x^{2}+y^{2}=z^{2}
\alpha+\beta=\gamma\delta
\theta\neq\varphi+\psi
\lambda\mu\leq\nu\rho
\sigma\tau\geq\omega\varepsilon
\frac{1}{2}+\frac{3}{4}=\frac{5}{6}
7\cdot 8-9=0
\int_{0}^{1}f(t)dt
\sum_{n=1}^{k}a_{n}
\nabla\times F=\frac{\partial g}{\partial h}
\sqrt{p+q}\Rightarrow r<s
\lim_{m\to\infty}u(m)=v
\begin{pmatrix} i & j \\ k & l \end{pmatrix}
A\in B\cup C\cap D
\forall E\subset G\exists H
\vec{M}=\pi N^{3}
P\Phi=Q\Omega
R\Delta+S\Psi=T
U\xi\approx V\eta W
"""
FRASES = """
Queda claro bajo esa hipótesis
Mi vecina guarda fuego y jabón
"""
LINEAS = tuple(
    (tipo, linea)
    for tipo, texto in (("formula", FORMULAS), ("frase", FRASES))
    for linea in texto.strip().splitlines()
)
PARECIDA = 0.5  # parte de los símbolos que coinciden para saber qué línea ha copiado


def es_hoja(titulo: str) -> bool:
    return " ".join(titulo.split()).casefold().rstrip(".") == TITULO


def aprender(bloques: Sequence[Bloque]) -> list[Ejemplo]:
    """Empareja cada renglón con su línea, en el mismo orden. Lo que no se parece a ninguna no enseña nada."""
    filas = [r for b in bloques for r in b.renglones if any(e.trazos for e in r.elementos)]
    salida = []
    for i, k in _emparejar([_leido(r) for r in filas], [t for _, t in LINEAS]):
        tipo, texto = LINEAS[k]
        leido = _leido(filas[i])
        trazos = tuple(t for e in filas[i].elementos for t in e.trazos)
        antes = leido if comparable(leido) != comparable(texto) else ""
        salida.append(Ejemplo(tipo, texto, trazos, antes))
    return salida


def _leido(r: Renglon) -> str:
    return " ".join(e.texto.replace("$", "") for e in r.elementos if e.texto)


def _emparejar(leidas: Sequence[str], lineas: Sequence[str]) -> list[tuple[int, int]]:
    """Las parejas que más se parecen en conjunto sin cruzarse: puede faltar o sobrar algún renglón."""
    n, m = len(leidas), len(lineas)
    a, b = [comparable(t) for t in leidas], [comparable(t) for t in lineas]
    igual = [[SequenceMatcher(None, x, y, False).ratio() for y in b] for x in a]
    mejor = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in reversed(range(n)):
        for k in reversed(range(m)):
            juntas = igual[i][k] + mejor[i + 1][k + 1] if igual[i][k] >= PARECIDA else 0.0
            mejor[i][k] = max(juntas, mejor[i + 1][k], mejor[i][k + 1])
    parejas, i, k = [], 0, 0
    while i < n and k < m:
        if igual[i][k] >= PARECIDA and mejor[i][k] == igual[i][k] + mejor[i + 1][k + 1]:
            parejas.append((i, k))
            i, k = i + 1, k + 1
        elif mejor[i][k] == mejor[i + 1][k]:
            i += 1
        else:
            k += 1
    # un renglón que no se entendió, entre dos que sí: solo puede ser la línea que falta ahí
    extremos = [(-1, -1), *parejas, (n, m)]
    for (i, k), (j, q) in zip(extremos, extremos[1:], strict=False):
        if j - i == q - k == 2:
            parejas.append((i + 1, k + 1))
    return sorted(parejas)
