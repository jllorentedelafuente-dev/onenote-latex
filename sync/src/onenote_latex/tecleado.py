"""Lo que hay en una página además de la tinta: texto tecleado, tablas e imágenes, con su posición."""

from __future__ import annotations

import io
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from html.parser import HTMLParser

from PIL import Image, ImageColor, ImageOps

from .graph import ErrorGraph
from .tinta import Caja, Trazo

PX = 2540 / 96  # OneNote da las posiciones en píxeles; la tinta va en centésimas de milímetro
FORMATOS = ("PNG", "JPEG", "GIF", "BMP")
PIXELES_MAX = 60_000_000  # una foto de iPad tiene 12 millones
LADO_MAX = 2400  # a lo ancho de la hoja son unos 360 puntos por pulgada
SIN_IMAGEN = "Imagen que no se ha podido incluir"


@dataclass(frozen=True)
class Tramo:
    texto: str  # "\n" es un salto de línea
    negrita: bool = False
    cursiva: bool = False
    subrayado: bool = False
    tachado: bool = False
    altura: str = ""  # "sub" o "sup"
    color: str = ""  # RRGGBB


@dataclass(frozen=True)
class Parrafo:
    """Sin tramos, es una línea en blanco."""

    tramos: tuple[Tramo, ...] = ()
    nivel: int = 0  # dentro de cuántas listas está
    marca: str = ""  # «•», «2.»


@dataclass(frozen=True)
class Tabla:
    filas: tuple[tuple[tuple[Parrafo, ...], ...], ...]


@dataclass(frozen=True)
class Imagen:
    urls: tuple[str, ...]  # de mejor a peor calidad
    ancho: float = 0.0  # centésimas de milímetro; cero si OneNote no lo dice
    alto: float = 0.0
    origen: tuple[float, float] | None = None  # solo si se sabe con seguridad dónde está
    archivo: str = ""
    trazos: tuple[Trazo, ...] = ()  # lo dibujado encima
    marcas: tuple[Trazo, ...] = field(default=(), repr=False)  # y lo resaltado con fluorescente

    @property
    def caja(self) -> Caja | None:
        if not self.origen or not self.ancho or not self.alto:
            return None
        x, y = self.origen
        return x, y, x + self.ancho, y + self.alto


@dataclass(frozen=True)
class Aviso:
    """Algo que no se puede imprimir: se dice que estaba, en vez de callarlo."""

    texto: str


@dataclass(frozen=True)
class Papel:
    """La hoja impresa sobre la que se ha escrito: una página de un PDF, a la medida de la nota."""

    adjunto: str
    pagina: int  # desde 1
    ancho: float  # centésimas de milímetro
    alto: float


Parte = Parrafo | Tabla | Imagen | Aviso


@dataclass(frozen=True)
class Objeto:
    x: float
    y: float
    partes: tuple[Parte, ...]

    @property
    def punto(self) -> tuple[float, float]:
        """Un punto que seguro que está dentro: del texto no se conoce el tamaño."""
        primera = self.partes[0]
        caja = primera.caja if isinstance(primera, Imagen) else None
        return ((caja[0] + caja[2]) / 2, (caja[1] + caja[3]) / 2) if caja else (self.x + 200, self.y + 200)


@dataclass(frozen=True)
class Contenido:
    """Todo lo que hay en una página."""

    trazos: list[Trazo]
    objetos: tuple[Objeto, ...] = ()
    marcador: list[Trazo] = field(default_factory=list)  # fluorescente que resalta: no es escritura
    papel: Papel | None = None


def leer(html: bytes) -> tuple[Objeto, ...]:
    lector = _Lector()
    lector.feed(html.decode("utf-8", "replace"))
    lector.close()
    lector.cerrar_objeto()
    return tuple(lector.objetos)


def resumen(objetos: Sequence[Objeto]) -> str:
    """Para saber si algo ha cambiado. Sin direcciones: si variaran solas, no se daría nunca por quieta."""
    return repr(
        [
            replace(o, partes=tuple(replace(p, urls=()) if isinstance(p, Imagen) else p for p in o.partes))
            for o in objetos
        ]
    )


def preparar(
    objetos: Sequence[Objeto], bajar: Callable[[str], bytes]
) -> tuple[list[Objeto], dict[str, bytes]]:
    """Baja las imágenes y las rehace. Devuelve los objetos con sus archivos, y el contenido de estos."""
    archivos: dict[str, bytes] = {}

    def una(parte: Parte) -> Parte:
        if not isinstance(parte, Imagen):
            return parte
        for url in parte.urls:
            try:
                datos, extension, (ancho, alto) = rehacer(bajar(url))
            except ErrorGraph as error:
                if error.estado in (401, 429) or error.estado >= 500:
                    raise  # es pasajero: se volverá a intentar la página
                continue
            except ValueError:
                continue
            nombre = f"imagen{len(archivos) + 1}.{extension}"
            archivos[nombre] = datos
            if not parte.ancho or not parte.alto:
                parte = replace(parte, ancho=ancho * PX, alto=alto * PX)
            return replace(parte, archivo=nombre)
        return Aviso(SIN_IMAGEN)

    return [replace(o, partes=tuple(map(una, o.partes))) for o in objetos], archivos


def rehacer(datos: bytes) -> tuple[bytes, str, tuple[int, int]]:
    """La misma imagen escrita de nuevo, para que LaTeX nunca abra un archivo ajeno.

    Así tampoco pasan los datos ocultos de una foto, como el lugar donde se hizo.
    """
    try:
        with Image.open(io.BytesIO(datos), formats=FORMATOS) as original:
            if original.width * original.height > PIXELES_MAX:
                raise ValueError
            foto = original.format == "JPEG"
            derecha = ImageOps.exif_transpose(original).convert("RGBA")
        medidas = derecha.size
        derecha.thumbnail((LADO_MAX, LADO_MAX))
        limpia = Image.new("RGB", derecha.size, "white")
        limpia.paste(derecha, mask=derecha.getchannel("A"))
        salida = io.BytesIO()
        limpia.save(salida, "JPEG" if foto else "PNG", **({"quality": 90} if foto else {}))
    except Exception:  # Pillow lanza errores muy distintos según lo dañado que esté el archivo
        raise ValueError("Imagen no admitida") from None
    return salida.getvalue(), "jpg" if foto else "png", medidas


_BLOQUES = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "ul", "ol", "tr", "td", "th", "table"}
_VACIOS = {"br", "img", "meta", "hr", "input", "col", "link", "source", "wbr"}
_CALLADOS = {"script", "style", "title", "head"}
_ROMANOS = (
    (100, "c"),
    (90, "xc"),
    (50, "l"),
    (40, "xl"),
    (10, "x"),
    (9, "ix"),
    (5, "v"),
    (4, "iv"),
    (1, "i"),
)


def _estilo(atributos: dict[str, str]) -> dict[str, str]:
    pares = (p.partition(":") for p in atributos.get("style", "").split(";"))
    return {k.strip().lower(): v.strip().lower() for k, _, v in pares if v}


def _medida(valor: str) -> float | None:
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)", valor)
    return float(m[1]) * PX if m else None


def _numero(n: int, estilo: str) -> str:
    if estilo.endswith("alpha") or estilo.endswith("latin"):
        texto = ""
        while n > 0:
            n, resto = divmod(n - 1, 26)
            texto = chr(97 + resto) + texto
    elif estilo.endswith("roman"):
        texto = ""
        for valor, letras in _ROMANOS:
            veces, n = divmod(n, valor)
            texto += letras * veces
    else:
        return f"{n}."
    return (texto.upper() if estilo.startswith("upper") else texto) + "."


class _Lector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.objetos: list[Objeto] = []
        self._pila: list[tuple[str, Tramo]] = []  # etiquetas abiertas y el estilo que había antes
        self._estilo = Tramo("")
        self._cuerpo = False
        self._callado = 0
        self._matematicas = 0
        self._sitio: tuple[float, float] | None = None
        self._partes: list[Parte] = []
        self._tramos: list[Tramo] = []
        self._listas: list[list] = []  # [etiqueta, último número]
        self._marca = ""
        self._tablas = 0
        self._filas: list[list[tuple[Parrafo, ...]]] = []
        self._celda: list[Parrafo] | None = None
        self._tras_tabla: list[Parte] = []

    # --- etiquetas

    def handle_starttag(self, etiqueta: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if etiqueta == "body":
            self._cuerpo = True
            return
        if etiqueta in _CALLADOS:
            self._callado += 1
        if not self._cuerpo or self._callado:
            return
        if etiqueta in _BLOQUES:
            self._cerrar_parrafo()
        estilo = _estilo(a)
        propio = estilo.get("position") == "absolute" and not self._tablas
        if propio and etiqueta in ("div", "img", "object", "iframe"):
            if etiqueta == "div" or not self._abierto("div"):
                self.cerrar_objeto()
                self._sitio = _medida(estilo.get("left", "")) or 0.0, _medida(estilo.get("top", "")) or 0.0
        if etiqueta not in _VACIOS:
            self._pila.append((etiqueta, self._estilo))
            self._estilo = self._con(etiqueta, estilo)
        if "to-do" in a.get("data-tag", ""):
            self._tramos.append(Tramo("☑ " if "completed" in a["data-tag"] else "☐ "))
        self._empezar(etiqueta, a, estilo)

    def _empezar(self, etiqueta: str, a: dict[str, str], estilo: dict[str, str]) -> None:
        if etiqueta == "br":
            self._tramos.append(Tramo("\n"))
        elif etiqueta == "img":
            self._imagen(a)
        elif etiqueta == "object":
            self._suelta(Aviso(f"Archivo adjunto: {a.get('data-attachment') or 'sin nombre'}"))
        elif etiqueta == "iframe":
            self._suelta(Aviso(f"Vídeo: {a.get('data-original-src') or 'sin dirección'}"))
        elif etiqueta == "math":
            self._matematicas += 1
            self._suelta(Aviso("Ecuación tecleada que no se ha podido incluir"))
        elif etiqueta in ("ul", "ol"):
            inicio = a.get("start", "")
            self._listas.append([etiqueta, int(inicio) - 1 if inicio.isdigit() else 0])
        elif etiqueta == "li" and self._listas:
            lista = self._listas[-1]
            lista[1] = int(a["value"]) if a.get("value", "").isdigit() else lista[1] + 1
            tipo = estilo.get("list-style-type", "")
            self._marca = "" if tipo == "none" else "•" if lista[0] == "ul" else _numero(lista[1], tipo)
        elif etiqueta == "table":
            self._tablas += 1
            if self._tablas == 1:
                self._filas = []
        elif etiqueta == "tr" and self._tablas == 1:
            self._filas.append([])
        elif etiqueta in ("td", "th") and self._tablas == 1:
            self._celda = []

    def handle_startendtag(self, etiqueta: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(etiqueta, attrs)
        if etiqueta not in _VACIOS:
            self.handle_endtag(etiqueta)

    def handle_endtag(self, etiqueta: str) -> None:
        if etiqueta in _CALLADOS:
            self._callado = max(0, self._callado - 1)
        if not self._cuerpo or not self._abierto(etiqueta):
            return
        if etiqueta in _BLOQUES:
            self._cerrar_parrafo()
        while self._pila:
            abierta, self._estilo = self._pila.pop()
            if abierta == etiqueta:
                break
        if etiqueta == "math":
            self._matematicas -= 1
        elif etiqueta in ("ul", "ol") and self._listas:
            self._listas.pop()
        elif etiqueta == "li":
            self._marca = ""
        elif etiqueta in ("td", "th") and self._tablas == 1 and self._celda is not None:
            if not self._filas:
                self._filas.append([])
            self._filas[-1].append(_sin_bordes(self._celda))
            self._celda = None
        elif etiqueta == "table":
            self._tablas -= 1
            if not self._tablas:
                filas = tuple(tuple(f) for f in self._filas if f)
                if any(c for f in filas for c in f):
                    self._partes.append(Tabla(filas))
                self._partes += self._tras_tabla
                self._tras_tabla = []

    def handle_data(self, texto: str) -> None:
        if self._cuerpo and not self._callado and not self._matematicas:
            self._tramos.append(replace(self._estilo, texto=re.sub(r"[ \t\r\n\f]+", " ", texto)))

    # --- piezas

    def _abierto(self, etiqueta: str) -> bool:
        return any(e == etiqueta for e, _ in self._pila)

    def _con(self, etiqueta: str, estilo: dict[str, str]) -> Tramo:
        e, adorno = self._estilo, estilo.get("text-decoration", "")
        peso, altura = estilo.get("font-weight"), {"sub": "sub", "sup": "sup"}.get(etiqueta, e.altura)
        color = e.color
        if "color" in estilo:
            try:
                rgb = ImageColor.getrgb(estilo["color"])[:3]
                color = "" if rgb in ((0, 0, 0), (255, 255, 255)) else "{:02X}{:02X}{:02X}".format(*rgb)
            except ValueError:
                pass
        return Tramo(
            "",
            negrita=peso == "bold" if peso else e.negrita or etiqueta in ("b", "strong") or _titulo(etiqueta),
            cursiva=e.cursiva or etiqueta in ("i", "em", "cite") or estilo.get("font-style") == "italic",
            subrayado=e.subrayado or etiqueta == "u" or "underline" in adorno,
            tachado=e.tachado or etiqueta in ("strike", "del", "s") or "line-through" in adorno,
            altura=altura,
            color=color,
        )

    def _imagen(self, a: dict[str, str]) -> None:
        urls = tuple(dict.fromkeys(u for u in (a.get("data-fullres-src"), a.get("src")) if u))
        # solo se sabe dónde está si no tiene nada por encima en su mismo bloque
        primera = not self._partes and not any(t.texto.strip() for t in self._tramos) and not self._tablas
        origen = (self._sitio or (0.0, 0.0)) if primera else None
        ancho, alto = _medida(a.get("width", "")) or 0.0, _medida(a.get("height", "")) or 0.0
        self._suelta(Imagen(urls, max(ancho, 0.0), max(alto, 0.0), origen))

    def _suelta(self, parte: Parte) -> None:
        self._cerrar_parrafo()
        (self._tras_tabla if self._tablas else self._partes).append(parte)

    def _cerrar_parrafo(self) -> None:
        tramos, self._tramos = self._tramos, []
        en_blanco = any(t.texto == "\n" for t in tramos)
        while tramos and not tramos[0].texto.strip():
            tramos.pop(0)
        while tramos and not tramos[-1].texto.strip():
            tramos.pop()
        destino = self._partes if self._celda is None else self._celda
        if tramos:
            tramos[0] = replace(tramos[0], texto=tramos[0].texto.lstrip(" "))
            tramos[-1] = replace(tramos[-1], texto=tramos[-1].texto.rstrip())
            destino.append(Parrafo(tuple(tramos), len(self._listas), self._marca))
            self._marca = ""
        elif en_blanco and destino and destino[-1] != Parrafo():
            destino.append(Parrafo())

    def cerrar_objeto(self) -> None:
        self._cerrar_parrafo()
        partes, self._partes = _sin_bordes(self._partes), []
        if partes:
            self.objetos.append(Objeto(*(self._sitio or (0.0, 0.0)), partes))


def _titulo(etiqueta: str) -> bool:
    return bool(re.fullmatch("h[1-6]", etiqueta))


def _sin_bordes(partes: list) -> tuple:
    """Sin las líneas en blanco del principio y del final. Tocar la hoja sin querer deja un bloque vacío."""
    while partes and partes[0] == Parrafo():
        partes = partes[1:]
    while partes and partes[-1] == Parrafo():
        partes = partes[:-1]
    return tuple(partes)
