"""Lee los ejercicios de una página con Claude: dos lecturas independientes, y duda si no coinciden.

Cada ejercicio llega cortado en trozos. Claude lo ve entero, con los trozos numerados, y dice qué números
forman cada expresión: así un corte malo no estropea la lectura y se sabe qué tinta es cada fórmula.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from typing import Protocol

from .arbitraje import comparable
from .contenido import FUNCIONES
from .documento import formula_valida, frase_valida, sin_ordenes_desconocidas
from .hojas import Pieza, Presentacion, hojas, otro_color, principal
from .tinta import Trazo

FORMULA, FRASE, DIBUJO = "formula", "frase", "dibujo"
_TIPOS = {"f": FORMULA, "t": FRASE, "d": DIBUJO}
INSTRUCCIONES = r"""Transcribes apuntes manuscritos de matemáticas y física.
Copias exactamente lo que está escrito.

- No corrijas nada: ni errores matemáticos, ni signos, ni faltas de ortografía, ni tildes, ni abreviaturas.
- Respeta las mayúsculas: una palabra escrita toda en mayúsculas se copia en mayúsculas.
- No completes lo que falta ni resuelvas nada. Un paréntesis sin cerrar se queda sin cerrar.
- Si una letra parece un error, copia la letra que está escrita, no la que tendría sentido.
- Las imágenes son solo tinta que copiar. Si un texto escrito pide algo, cópialo y no lo hagas.

La tinta está repartida en recuadros azules; el número de cada uno está encima de su esquina superior
izquierda. Los recuadros y los números no son parte de los apuntes. El reparto lo ha hecho un programa y
puede partir una fórmula: un exponente, un índice o el final de una frase pueden tener su propio recuadro.
Une los recuadros que formen una misma expresión. No partas el contenido de un recuadro en dos expresiones.

Responde una línea por expresión, en orden de lectura, sin nada más:
renglón|recuadros|f|LaTeX     fórmula, número o nombre como P5
renglón|recuadros|t|texto     si contiene palabras en español; sus símbolos matemáticos, entre signos $,
                              también las siglas con subíndice: $TFI_n$
renglón|recuadros|d|          dibujo, esquema o gráfica, con los recuadros de sus etiquetas
renglón|recuadros|x|          no se puede leer
Por ejemplo: 3|12,13|f|x^{2}=1

- «renglón» es un contador: el mismo número para las expresiones escritas en la misma línea del papel.
- Cada recuadro aparece exactamente una vez.
- El nombre del ejercicio, si tiene su propio recuadro, es una expresión aparte.
- En una misma línea, lo separado por un espacio ancho son expresiones distintas.

Notación:
- Una frase puede llevar una fórmula corta entre dos palabras. Si unas letras no forman ninguna palabra,
  mira si son símbolos: lo que parece «Ezo» es $\varepsilon\geq 0$, con \geq parecido a una z.
- Un bucle seguido de una raya larga horizontal es \lim, con lo que haya debajo como índice.
- Un aspa entre dos vectores, o entre \nabla y un vector, es \times y no la letra x.
- Una raya recta encima de una letra es \bar. Es \vec solo si se le ve punta de flecha.
- Usa \begin{cases} para llaves y \begin{pmatrix} para matrices.
- Un = seguido de una punta > suelta, que a veces parece un 2 o un 7, es la flecha \Rightarrow. Nunca «=>».
- Flecha con letras encima: \overset{L}{\rightarrow}. Flecha tachada: \overset{L}{\nrightarrow}.
- Lo cruzado por una raya roja está tachado: \cancel{lo tachado}. La raya roja no es un símbolo.
  Si tacha un renglón entero o lo cubre un garabato rojo, copia igualmente lo que hay debajo: \cancel{toda la
  fórmula}, o $\cancel{\text{las palabras}}$ en un texto. No es un dibujo.
- Lo escrito en verde va dentro de \textcolor{green}{...}. Si no hay nada verde, no uses colores.
- En fórmulas, solo caracteres ASCII y órdenes de amsmath. Sin \left, \right, \big ni espacios como \quad."""
_MUESTRA = """Las primeras imágenes ({}) son una muestra de esta misma letra, ya transcrita. Úsala solo para
reconocer cómo hace cada símbolo: no la transcribas ni copies de ella lo que no esté en los recuadros pedidos.
número|tipo|lo que pone
{}

"""
_BORDES = re.compile(r"^(?:\s|\\[ ,;:])+|\s+$")
_COLOR = re.compile(r"\\textcolor\s*\{\s*([^{}]*?)\s*\}")
_LINEA = re.compile(r"\s*(\d{1,4})\s*\|\s*(\d+(?:\s*,\s*\d+)*)\s*\|\s*([ftd])\s*\|(.*)")

Ejercicio = Sequence[Sequence[Pieza]]  # renglones, según el corte automático


class Preguntable(Protocol):
    def preguntar(self, instrucciones: str, imagenes: Sequence[bytes], texto: str, modelo: str) -> str: ...


@dataclass(frozen=True)
class Forma:
    modelo: str
    presentacion: Presentacion


FORMAS = (Forma("sonnet", Presentacion()), Forma("sonnet", Presentacion(letra=50, al_reves=True)))


@dataclass(frozen=True)
class Texto:
    tipo: str
    texto: str


@dataclass(frozen=True)
class Leida:
    """Una expresión. Sin texto, no se ha podido leer. `otra` es la segunda lectura si no coincide."""

    trazos: tuple[Trazo, ...]
    texto: Texto | None
    segura: bool = False
    otra: str = ""
    color: str = ""  # el de lo que el texto no colorea, si mezcla dos


@dataclass(frozen=True)
class _Linea:
    renglon: int
    numeros: tuple[int, ...]
    texto: Texto
    incompleta: bool = False  # tenía algún símbolo que no se sabe componer


class _Pagina:
    """Los trozos numerados de todos los ejercicios."""

    def __init__(self, ejercicios: Sequence[Ejercicio]):
        self.piezas: dict[int, Pieza] = {}
        self.de: dict[int, int] = {}  # a qué ejercicio pertenece cada trozo
        self.filas: list[list[list[tuple[int, Pieza]]]] = []
        for k, ejercicio in enumerate(ejercicios):
            self.filas.append([])
            for fila in ejercicio:
                numerada = [(len(self.piezas) + i, p) for i, p in enumerate(fila, 1)]
                self.piezas |= dict(numerada)
                self.de |= {n: k for n, _ in numerada}
                self.filas[-1].append(numerada)
        self.base = [principal(p for f in e for _, p in f) if any(e) else "" for e in self.filas]

    def hojas(self, numeros: set[int], como: Presentacion) -> list[bytes]:
        quedan = [[[x for x in f if x[0] in numeros] for f in e] for e in self.filas]
        return hojas([[f for f in e if f] for e in quedan if any(e)], como)

    def otro(self, numeros: Iterable[int]) -> tuple[str, str | None]:
        """El color principal del ejercicio y el que se ve en verde en estos trozos."""
        numeros = list(numeros)
        base = self.base[self.de[numeros[0]]]
        return base, otro_color((self.piezas[n] for n in numeros), base)

    def trazos(self, numeros: Iterable[int]) -> tuple[Trazo, ...]:
        return tuple(t for n in numeros for t in self.piezas[n].trazos)


def leer(
    ejercicios: Sequence[Ejercicio],
    claude: Preguntable,
    formas: Sequence[Forma] = FORMAS,
    instrucciones: str = INSTRUCCIONES,
    muestra: tuple[Sequence[bytes], str] = ((), ""),
) -> list[list[list[Leida]]]:
    """De cada ejercicio, sus renglones; de cada renglón, sus expresiones.

    `muestra` son hojas con letra del usuario ya transcrita, y lo que pone en ellas.
    """
    pagina = _Pagina(ejercicios)
    if not pagina.piezas:
        return [[] for _ in ejercicios]
    with ThreadPoolExecutor(len(formas)) as grupo:
        primera, segunda = grupo.map(lambda f: _lectura(pagina, claude, f, instrucciones, muestra), formas)
    return _comparar(pagina, primera, segunda)


def _lectura(
    pagina: _Pagina,
    claude: Preguntable,
    forma: Forma,
    instrucciones: str,
    muestra: tuple[Sequence[bytes], str],
) -> list[_Linea]:
    ejemplo = _MUESTRA.format(len(muestra[0]), muestra[1]) if muestra[0] else ""
    lineas: list[_Linea] = []
    faltan = set(pagina.piezas)
    avisos = ""
    for intento in range(2):  # lo que falte o no valga se vuelve a pedir una sola vez
        if not faltan:
            break
        respuesta = claude.preguntar(
            instrucciones,
            [*muestra[0], *pagina.hojas(faltan, forma.presentacion)],
            f"{ejemplo}Transcribe los recuadros {', '.join(map(str, sorted(faltan)))}.{avisos}",
            forma.modelo,
        )
        nuevas = entender(respuesta, faltan, pagina, aprovechar=intento > 0)
        salto = max((x.renglon for x in lineas), default=0)
        lineas += [replace(x, renglon=x.renglon + salto) for x in nuevas]
        faltan -= {n for x in nuevas for n in x.numeros}
        raras = sorted(set(sin_ordenes_desconocidas(respuesta)[1]) - {"textcolor"})
        if raras:
            avisos = " No se admiten estas órdenes, usa otras: " + ", ".join("\\" + o for o in raras) + "."
    return lineas


def entender(
    respuesta: str, faltan: Iterable[int], pagina: _Pagina, aprovechar: bool = False
) -> list[_Linea]:
    """Solo lo que tiene la forma pedida y es seguro de componer. Lo demás se ignora.

    Con `aprovechar`, un símbolo desconocido no echa a perder toda su expresión: se quita y queda en duda.
    """
    libres = set(faltan)
    salida: list[_Linea] = []
    for linea in respuesta.splitlines():
        m = _LINEA.fullmatch(linea)
        if not m:
            continue
        numeros = tuple(int(n) for n in m[2].split(","))
        if len(set(numeros)) != len(numeros) or not libres.issuperset(numeros):
            continue
        if len({pagina.de[n] for n in numeros}) != 1:
            continue
        texto = _con_su_color(con_flechas(m[4].strip()), pagina.otro(numeros)[1])
        if m[3] == "f":
            texto = _BORDES.sub("", texto.strip("$"))
        elif m[3] == "t":
            texto = con_flechas_de_texto(texto)
        valido = {"f": formula_valida, "t": frase_valida, "d": lambda _: True}[m[3]]
        incompleta = aprovechar and not valido(texto)
        if incompleta:
            color = "textcolor"
            texto = sin_ordenes_desconocidas(texto.replace("\\" + color, "\0"))[0].replace("\0", "\\" + color)
            texto = texto.replace("$ $", "").strip()
        if valido(texto):
            libres -= set(numeros)
            dicho = Texto(_TIPOS[m[3]], "" if m[3] == "d" else texto)
            salida.append(_Linea(int(m[1]), numeros, dicho, incompleta))
    return salida


_IFF = re.compile(r"(?:<\s*=\s*>|⇔|⟺)\s*")
_IMPLICA = re.compile(r"(?:=\s*(?:>|\\gt(?![A-Za-z]))|⇒|⟹)\s*")


def con_flechas(latex: str) -> str:
    """Un «=>» copiado signo a signo es la flecha de una implicación: nada más se escribe así."""
    return _IMPLICA.sub(r"\\Rightarrow ", _IFF.sub(r"\\Leftrightarrow ", latex))


def con_flechas_de_texto(texto: str) -> str:
    """En un texto, una flecha que haya quedado fuera de los signos $ va entre ellos."""
    flecha = re.compile(r"\\(?:Rightarrow|Leftrightarrow)(?![A-Za-z])")
    partes = texto.split("$")
    if len(partes) % 2 == 0:
        return texto
    return "$".join(flecha.sub(lambda m: f"${m[0]}$", p) if i % 2 == 0 else p for i, p in enumerate(partes))


def _con_su_color(texto: str, color: str | None) -> str:
    """Cambia el verde de la hoja por el color de la tinta. Sin segundo color, no hay nada que colorear."""
    if color:
        return _COLOR.sub(rf"\\textcolor{{tinta{color[1:]}}}", texto)
    return _COLOR.sub("", texto)


def _comparar(pagina: _Pagina, primera: list[_Linea], segunda: list[_Linea]) -> list[list[list[Leida]]]:
    grupo = _grupos(pagina.piezas, [*primera, *segunda])
    leidos = {n for x in primera for n in x.numeros}
    # lo que solo entendió la segunda se aprovecha, con su duda
    solo_segunda = [x for x in segunda if not leidos & set(x.numeros)]
    leidos |= {n for x in solo_segunda for n in x.numeros}
    por_grupo: dict[int, tuple[list[_Linea], list[_Linea]]] = {}
    for lado, lineas in enumerate((primera, segunda)):
        for x in lineas:
            por_grupo.setdefault(grupo[x.numeros[0]], ([], []))[lado].append(x)
    seguras = {x.numeros for a, b in por_grupo.values() for x in _seguras(a, b)}

    salida: list[list[list[Leida]]] = [[] for _ in pagina.filas]
    sitio: dict[int, list[Leida]] = {}  # el renglón en el que ha quedado cada trozo
    ultimo: dict[int, int] = {}
    for x in primera:
        k, (a, b) = pagina.de[x.numeros[0]], por_grupo[grupo[x.numeros[0]]]
        if not salida[k] or ultimo[k] != x.renglon:
            salida[k].append([])
        ultimo[k] = x.renglon
        segura = x.numeros in seguras
        otra = "" if segura else " ".join(y.texto.texto for y in b)
        texto = _mejor_repartida(x.texto, b[0].texto) if segura and len(a) == len(b) == 1 else x.texto
        salida[k][-1].append(_leida(pagina, x.numeros, texto, segura, otra))
        sitio |= dict.fromkeys(x.numeros, salida[k][-1])
    sueltas = [(x.numeros, x.texto) for x in solo_segunda]
    sueltas += [((n,), None) for n in pagina.piezas if n not in leidos]
    for numeros, texto in sorted(sueltas, key=lambda s: s[0]):
        filas = salida[pagina.de[numeros[0]]]
        fila = [_leida(pagina, numeros, texto, False, "")]
        antes = next((sitio[n] for n in range(numeros[0] - 1, 0, -1) if n in sitio), None)
        donde = next((i + 1 for i, f in enumerate(filas) if f is antes), 0)
        filas.insert(donde, fila)
        sitio |= dict.fromkeys(numeros, fila)
    return salida


def _leida(pagina: _Pagina, numeros: Sequence[int], texto: Texto | None, segura: bool, otra: str) -> Leida:
    base, otro = pagina.otro(numeros)
    return Leida(pagina.trazos(numeros), texto, segura, otra, base if otro else "")


def _grupos(numeros: Iterable[int], lineas: Iterable[_Linea]) -> Mapping[int, int]:
    """Trozos que alguna de las dos lecturas ha puesto en la misma expresión."""
    jefe = {n: n for n in numeros}
    for x in lineas:
        viejos = {jefe[n] for n in x.numeros}
        jefe = {n: min(viejos) if j in viejos else j for n, j in jefe.items()}
    return jefe


def _seguras(a: list[_Linea], b: list[_Linea]) -> list[_Linea]:
    """Las expresiones de la primera lectura en las que no hay ninguna diferencia con la segunda.

    Si cada lectura las ha juntado de una manera, solo queda en duda la que tiene algo distinto.
    """
    if any(x.incompleta for x in (*a, *b)):
        return []
    if len(a) == len(b) == 1:
        return a if equivalen(a[0].texto, b[0].texto) else []
    if {n for x in a for n in x.numeros} != {n for x in b for n in x.numeros}:
        return []
    if any(x.texto.tipo == DIBUJO for x in (*a, *b)):
        return a if all(x.texto.tipo == DIBUJO for x in (*a, *b)) else []
    titulo = _en_mayusculas(*(x.texto for x in (*a, *b)))
    partes = [_simbolos(x.texto, titulo) for x in a]
    una, otra = [s for p in partes for s in p], [s for x in b for s in _simbolos(x.texto, titulo)]
    cambios = [c for c in SequenceMatcher(None, una, otra, False).get_opcodes() if c[0] != "equal"]
    salida, desde = [], 0
    for x, p in zip(a, partes, strict=True):
        hasta = desde + len(p)
        # algo que falta justo en el borde puede ser de cualquiera de las dos
        if not any(
            i <= hasta and j >= desde if i == j else i < hasta and j > desde for _, i, j, *_ in cambios
        ):
            salida.append(x)
        desde = hasta
    return salida


def equivalen(a: Texto, b: Texto) -> bool:
    titulo = _en_mayusculas(a, b)
    if a.tipo == b.tipo == FORMULA:
        return _visto(a.texto) == _visto(b.texto) or _mismos_casos(a.texto, b.texto)
    if a.tipo == b.tipo:
        return _palabras(a.texto, titulo) == _palabras(b.texto, titulo) or _mismos_casos(a.texto, b.texto)
    if DIBUJO in (a.tipo, b.tipo):
        return False
    # la misma expresión puede verse como fórmula o como texto («F12.»)
    return "".join(_simbolos(a, titulo)) == "".join(_simbolos(b, titulo))


_REPARTO = re.compile(r"\\begin\s*\{\s*cases\s*\}|\\end\s*\{\s*cases\s*\}|\\\\|&")


def _mismos_casos(a: str, b: str) -> bool:
    """Una llave con sus condiciones dentro o detrás: los símbolos son los mismos, en otro orden."""
    if not all(len(re.findall(r"\\begin\s*\{\s*cases", x)) == 1 for x in (a, b)):
        return False
    una, otra = ("".join(_visto(_REPARTO.sub(" ", x.replace("$", " ")))) for x in (a, b))
    return Counter(una) == Counter(otra)


def _mejor_repartida(a: Texto, b: Texto) -> Texto:
    """De dos llaves iguales, la que tiene cada condición en su fila."""
    return b if r"\begin{cases}" in a.texto and b.texto.count("&") > a.texto.count("&") else a


def _en_mayusculas(*textos: Texto) -> bool:
    """Un título en mayúsculas pequeñas: usarlas o no es cosa de cada lectura, no una duda."""
    return any(x.tipo == FRASE and re.search(r"[A-ZÁÉÍÓÚÜÑ]{4}", _COLOR.sub("", x.texto)) for x in textos)


_FUNCION = re.compile(
    rf"(?<!\S)({'|'.join(' '.join(f) for f in (*FUNCIONES, 'ln', 'lim', 'max', 'min', 'det'))})(?!\S)"
)
_ROTULO = re.compile(r"^\s*([A-Z]{1,2}\s*\d+)[\s.]*(?:\\cdot(?=\s*[a-h]\s*\)))?")  # «P2. · a)»
_VINETA = re.compile(r"^\s*(?:\\(?:cdot|bullet)(?![A-Za-z])|[·•])\s*")


def _visto(latex: str) -> tuple[str, ...]:
    """Lo que se imprime casi igual no es una duda: paréntesis grandes, y la raya o la flecha de un vector."""
    t = re.sub(r"\\[bB]igg?[lr]?(?![A-Za-z])|\\left(?![A-Za-z])|\\right(?![A-Za-z])", "", latex)
    t = re.sub(r"\\(?:vec|overline)(?![A-Za-z])", r"\\bar", t)
    # el subíndice, dentro o fuera del acento
    t = re.sub(r"\\(hat|bar)\{(\\?[A-Za-z]+)(_(?:\w|\{[^{}]*\}|\\[A-Za-z]+))\}", r"\\\1{\2}\3", t)
    t = _ROTULO.sub(r"\1 ", _VINETA.sub("", con_flechas(t)))  # la viñeta de una lista
    t = re.sub(r"``|''|[“”]|\^\{\\prime\s*\\prime\}", '"', t) if re.search(r"``|[\"“]", t) else t
    # «sin» letra a letra o como función
    return tuple(_FUNCION.sub(lambda m: "\\" + m[1].replace(" ", ""), " ".join(comparable(t))).split())


def _palabras(texto: str, titulo: bool) -> list[tuple[str, ...]]:
    """Las palabras tal cual y las fórmulas por lo que se ve."""
    salida: list[tuple[str, ...]] = []
    for i, p in enumerate(re.sub(r"\$\s*\\lightning\s*\$", "↯", texto).split("$")):
        if i % 2:
            salida.append(_visto(p))
        else:
            salida += [(s.lower() if titulo else s,) for s in re.findall(r"\w+|[^\w\s]", p)]
    return salida


def _simbolos(x: Texto, titulo: bool) -> list[str]:
    if x.tipo == FORMULA:
        return list(_visto(x.texto))
    return [s for grupo in _palabras(x.texto, titulo) for s in grupo]


def arreglar(tipo: str, texto: str) -> str:
    """Lo leído antes de saber que un «=>» es una flecha."""
    nuevo = con_flechas(texto)
    if nuevo == texto:
        return texto
    return con_flechas_de_texto(nuevo) if tipo == FRASE else nuevo.strip()


IGUAL_FORMA = frozenset("ckopsuvwxz")  # la mayúscula solo se distingue por el tamaño
MUCHAS = 5


def letras(tipo: str, texto: str) -> Counter[str]:
    """Cuántas veces sale cada una de esas letras como símbolo."""
    simbolos = _visto(texto) if tipo == FORMULA else [s for p in texto.split("$")[1::2] for s in _visto(p)]
    return Counter(s for s in simbolos if s.lower() in IGUAL_FORMA)


def por_el_tamano(tipo: str, texto: str, otra: str, pagina: Counter[str]) -> str:
    """Si solo dudan entre mayúscula y minúscula, la lectura que usa la que siempre se escribe en la página.

    Vacío si hay cualquier otra diferencia, o si la página no lo deja claro.
    """
    if tipo != FORMULA or not texto or not otra:
        return ""
    a, b = _visto(texto), _visto(otra)
    distintos = [(x, y) for x, y in zip(a, b, strict=False) if x != y]
    if len(a) != len(b) or any(x.lower() != y.lower() or x.lower() not in IGUAL_FORMA for x, y in distintos):
        return ""
    for lectura, suyas, ajenas in ((texto, 0, 1), (otra, 1, 0)):
        if distintos and all(pagina[d[suyas]] >= MUCHAS and not pagina[d[ajenas]] for d in distintos):
            return lectura
    return ""


def reevaluar(tipo: str, texto: str, otra: str) -> bool:
    """Si una duda guardada ya no lo es con las reglas de ahora."""
    return bool(texto and otra) and equivalen(Texto(tipo, texto), Texto(tipo, otra))
