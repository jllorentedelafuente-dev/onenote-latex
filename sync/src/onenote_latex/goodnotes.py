"""Lee un cuaderno de GoodNotes (`.goodnotes`): sus páginas, con la tinta en las mismas unidades que OneNote.

El formato no está documentado por su fabricante. Es un ZIP: `index.events.pb` dice qué páginas hay y en
qué orden, y cada `notes/<id>` lleva lo que se ha puesto en una. Los mensajes son de Protocol Buffers y la
forma de cada trazo va comprimida con LZ4.

Descripción de partida: github.com/Taylor-Nilsen/goodnotes-codec (MIT).
"""

from __future__ import annotations

import colorsys
import io
import math
import re
import struct
import zipfile
import zlib
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace

from .resaltado import escritos
from .tecleado import Aviso, Contenido, Imagen, Objeto, Papel, Parrafo, Parte, Tramo
from .tinta import Trazo

U = 2540 / 132  # una unidad de GoodNotes son 6/11 de punto; aquí todo va en centésimas de milímetro
ARCHIVO_MAX = 60_000_000  # bytes ya descomprimidos de cada página o índice
FORMA_MAX = 20_000_000  # y de un solo trazo
PASO = 60.0  # al convertir una curva en puntos
CLARO = 0.8
CASI_BLANCO = 0.95

MARCADOR_MAX = 1500.0  # grosor del fluorescente; un bolígrafo no pasa de 400
_IMPRESO = re.compile(rb"/Font(?![A-Za-z])|/Subtype\s*/Image(?![A-Za-z])")

Mensaje = dict[int, list]
Punto = tuple[float, float]


class ErrorGoodNotes(ValueError):
    """Cuaderno ilegible. El mensaje nunca incluye su contenido."""


@dataclass(frozen=True)
class Hoja:
    id: str
    creada: float
    papel: Papel | None = None
    oscura: bool = False


def _errores(funcion):
    def envuelta(*args):
        try:
            return funcion(*args)
        except ErrorGoodNotes:
            raise
        except (
            ValueError, IndexError, KeyError, TypeError, AttributeError, OverflowError, RecursionError,
            struct.error, zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError,
        ):  # fmt: skip
            raise ErrorGoodNotes("El cuaderno no tiene el formato esperado") from None

    return envuelta


class Cuaderno:
    @_errores
    def __init__(self, datos: bytes):
        self._zip = zipfile.ZipFile(io.BytesIO(datos))
        self._nombres = set(self._zip.namelist())
        self.id = self.titulo = ""
        self.cambio = 0.0  # la última anotación: entre dos copias del mismo cuaderno, dice cuál es la buena
        self.hojas: list[Hoja] = []
        self._indice()
        if not self.id:
            raise ErrorGoodNotes("El cuaderno no dice cuál es")

    def _abrir(self, nombre: str) -> bytes:
        with self._zip.open(nombre) as archivo:
            datos = archivo.read(ARCHIVO_MAX + 1)
        if len(datos) > ARCHIVO_MAX:
            raise ErrorGoodNotes("El cuaderno es demasiado grande")
        return datos

    def _indice(self) -> None:
        papeles: dict[str, Mensaje] = {}
        paginas: dict[str, Mensaje] = {}
        for registro in _registros(self._abrir("index.events.pb")):
            m = _mensaje(registro)
            quien = _texto(m, 1)
            for numero, (cuerpo, *_) in m.items():
                if not isinstance(cuerpo, bytes) or numero == 1:
                    continue
                if numero in (30, 31):
                    d = _mensaje(cuerpo)
                    self.id = self.id or quien
                    self.titulo = _texto(_sub(d, 2), 1) or self.titulo
                elif numero == 2:
                    papeles[quien] = _mensaje(cuerpo)
                elif numero == 54:
                    # las anotaciones van en orden: la última dice dónde está la página
                    paginas[quien] = {**paginas.get(quien, {}), **_mensaje(cuerpo)}
                if numero in (2, 6, 30, 31, 54, 102, 104):
                    momento = _mensaje(cuerpo).get(10, [0.0])[0]
                    if isinstance(momento, float) and math.isfinite(momento):
                        self.cambio = max(self.cambio, momento / 1000)
        for i in sorted(paginas, key=lambda i: (_texto(_sub(paginas[i], 4), 1), i)):
            p = paginas[i]
            papel = papeles.get(_texto(_sub(p, 3), 1), {})
            if not re.fullmatch(r"[0-9A-Fa-f-]{36}", i):
                continue
            momento = p.get(10, [0.0])[0]
            creada = momento / 1000 if isinstance(momento, float) and math.isfinite(momento) else 0.0
            oscura = _entero(_sub(papel, 18), 5) == 2
            self.hojas.append(Hoja(i, max(0.0, min(creada, 4e9)), _papel(papel), oscura))

    @_errores
    def contenido(self, hoja: Hoja) -> Contenido:
        nombre = f"notes/{_siguiente(hoja.id)}"
        if nombre not in self._nombres:
            return Contenido([])
        tinta: list[Trazo] = []
        marcador: list[tuple[int, Trazo]] = []  # con cuánta tinta había antes de cada uno
        objetos: list[Objeto] = []
        ficha: Mensaje = {}
        for m in _por_escritura(map(_mensaje, _registros(self._abrir(nombre)))):
            if len(m) > 1 or not all(isinstance(v, bytes) for v in m[next(iter(m))]):
                ficha = m  # la descripción va siempre delante de lo que describe
                continue
            ((clase, (cuerpo, *_)),) = m.items()
            borrado, ficha = _entero(ficha, 3) == 1, {}
            if borrado or clase == 9:  # el 9 repite una forma que ya está como trazo
                continue
            m = _mensaje(cuerpo)
            if clase == 7:
                if _entero(m, 5) == 1:
                    marcador += [(len(tinta), t) for t in _trazo(m, MARCADOR_MAX)]
                else:
                    tinta += _trazo(m)
            elif clase in (20, 21):
                tinta += _figura(m) if clase == 21 else []
                objetos += _tecleado(m, 32 if clase == 21 else 31)
            elif clase == 22:
                tinta += _conector(m)
            elif clase == 1:
                objetos.append(_imagen(m))
            else:
                objetos.append(_suelto("Algo de GoodNotes que no se ha podido incluir", tinta))
        oscura = hoja.oscura or _parece_oscura(tinta)
        tinta = [replace(t, color=_para_papel_blanco(t.color, oscura)) for t in tinta]
        papel = hoja.papel if hoja.papel and self._impreso(hoja.papel.adjunto) else None
        rayas = [t for _, t in marcador]
        imagenes = [p.caja for o in objetos for p in o.partes if isinstance(p, Imagen) and p.caja]
        # sobre una hoja impresa no se sabe qué hay debajo: todo se toma por resaltado
        letra = set() if papel else escritos(rayas, [t for t in tinta if t.visible], imagenes)
        for k in sorted(letra, reverse=True):  # en su sitio según el orden en que se escribió
            # un color tan claro no se lee como letra: se oscurece igual que el de un papel negro
            escrito = replace(rayas[k], color=_para_papel_blanco(rayas[k].color, True))
            tinta.insert(marcador[k][0], escrito)
        rayas = [t for k, t in enumerate(rayas) if k not in letra]
        return Contenido(tinta, tuple(objetos), rayas, papel)

    @_errores
    def adjunto(self, id_: str) -> bytes:
        nombre = f"attachments/{id_}"
        if nombre not in self._nombres:
            raise ErrorGoodNotes("Falta un adjunto")
        return self._abrir(nombre)

    def _impreso(self, fondo: str) -> bool:
        """El papel de GoodNotes son solo rayas; un PDF importado lleva letra o es una foto."""
        if f"attachments/{fondo}" not in self._nombres:
            return False
        pdf = self.adjunto(fondo)
        if _IMPRESO.search(pdf):
            return True
        gastado = 0
        for m in re.finditer(rb"/ObjStm.{0,300}?stream\r?\n", pdf, re.DOTALL):
            abierto = zlib.decompressobj()
            try:
                trozo = abierto.decompress(pdf[m.end() :], 2_000_000)
            except zlib.error:
                continue
            gastado += len(trozo)
            if _IMPRESO.search(trozo):
                return True
            if gastado > ARCHIVO_MAX:
                break
        return False


# --- mensajes


def _numero(b: bytes, i: int) -> tuple[int, int]:
    n = giro = 0
    while True:
        c = b[i]
        i += 1
        n |= (c & 127) << giro
        if c < 128:
            return n, i
        giro += 7
        if giro > 63:
            raise ValueError


def _registros(b: bytes) -> Iterator[bytes]:
    i = 0
    while i < len(b):
        n, i = _numero(b, i)
        if i + n > len(b):
            raise ValueError
        if n:
            yield b[i : i + n]
        i += n


def _por_escritura(registros: Iterable[Mensaje]) -> Iterator[Mensaje]:
    """En el archivo van en cualquier orden. El de escritura hace falta para saber qué raya tacha a qué."""
    grupos: list[list[Mensaje]] = []
    for m in registros:
        if len(m) > 1 or not grupos:  # una descripción, con lo que describe detrás
            grupos.append([])
        grupos[-1].append(m)
    for g in sorted(grupos, key=lambda g: _entero(g[0], 9)):
        yield from g


def _mensaje(b: bytes) -> Mensaje:
    m: Mensaje = {}
    i = 0
    while i < len(b):
        clave, i = _numero(b, i)
        clase, valor = clave & 7, None
        if clase == 0:
            valor, i = _numero(b, i)
        elif clase == 1:
            (valor,), i = struct.unpack_from("<d", b, i), i + 8
        elif clase == 5:
            (valor,), i = struct.unpack_from("<f", b, i), i + 4
        elif clase == 2:
            n, i = _numero(b, i)
            valor, i = b[i : i + n], i + n
            if i > len(b):
                raise ValueError
        else:
            raise ValueError
        m.setdefault(clave >> 3, []).append(valor)
    return m


def _sub(m: Mensaje, *camino: int) -> Mensaje:
    for n in camino:
        valor = m.get(n, [b""])[-1]
        m = _mensaje(valor) if isinstance(valor, bytes) else {}
    return m


def _texto(m: Mensaje, n: int) -> str:
    valor = m.get(n, [b""])[-1]
    return valor.decode("utf-8", "replace") if isinstance(valor, bytes) else ""


def _entero(m: Mensaje, n: int) -> int:
    valor = m.get(n, [0])[-1]
    return valor if isinstance(valor, int) else 0


def _real(m: Mensaje, n: int) -> float:
    valor = m.get(n, [0.0])[-1]
    return float(valor) if isinstance(valor, float) and math.isfinite(valor) else 0.0


def _punto(m: Mensaje) -> Punto:
    return _real(m, 1), _real(m, 2)


def _siguiente(id_: str) -> str:
    """La tinta de una página se guarda con el identificador siguiente al suyo."""
    n = (int(id_.replace("-", ""), 16) + 1) % (1 << 128)
    t = f"{n:032X}"
    return "-".join((t[:8], t[8:12], t[12:16], t[16:20], t[20:]))


# --- formas


def descomprimir(b: bytes) -> bytes:
    salida = bytearray()
    i = 0
    while b[i : i + 4] != b"bv4$":
        marca = b[i : i + 4]
        if marca == b"bv4-":
            (n,) = struct.unpack_from("<I", b, i + 4)
            salida += b[i + 8 : i + 8 + n]
            i += 8 + n
        elif marca == b"bv41":
            _, n = struct.unpack_from("<II", b, i + 4)
            _lz4(b[i + 12 : i + 12 + n], salida)
            i += 12 + n
        else:
            raise ValueError
        if len(salida) > FORMA_MAX:
            raise ValueError
    return bytes(salida)


def _lz4(b: bytes, salida: bytearray) -> None:
    i = 0

    def largo(n: int, i: int) -> tuple[int, int]:
        if n == 15:
            while True:
                c = b[i]
                i += 1
                n += c
                if c < 255:
                    break
        return n, i

    while i < len(b):
        marca = b[i]
        n, i = largo(marca >> 4, i + 1)
        salida += b[i : i + n]
        i += n
        if i >= len(b):
            return
        atras = b[i] | b[i + 1] << 8
        n, i = largo(marca & 15, i + 2)
        n += 4
        if not 0 < atras <= len(salida) or len(salida) + n > FORMA_MAX:
            raise ValueError
        if atras >= n:
            salida += salida[-atras : len(salida) - atras + n]
        else:
            trozo = bytes(salida[-atras:])
            salida += (trozo * (n // atras + 1))[:n]


def _valores(b: bytes) -> tuple[str, list]:
    """La firma dice qué viene: `v` entero corto, `u` y `f` decimales, `A(…)` lista y `S(…)` grupo."""
    if b[:4] != b"tpl\0":
        raise ValueError
    fin = b.index(0, 8)
    firma = b[8:fin].decode("ascii")
    i = fin + 1
    valores: list = []
    for lista, sueltos in re.findall(r"A\((S\([uvf]+\)|[uvf])\)|([uvf])", firma):
        campos = "".join("H" if c == "v" else "f" for c in (lista.strip("S()") or sueltos))
        n = 1
        if lista:
            (n,) = struct.unpack_from("<I", b, i)
            i += 4
            if n * struct.calcsize("<" + campos) > len(b) - i:
                raise ValueError
        formato = "<" + campos * n
        valores.append(struct.unpack_from(formato, b, i))
        i += struct.calcsize(formato)
    return firma, valores


def _papel(m: Mensaje) -> Papel | None:
    ancho, alto = (v * U for v in _punto(_sub(m, 8)))
    if not (500 < ancho < 1e6 and 500 < alto < 1e6 and 1 <= _entero(m, 5) < 100_000 and _texto(m, 4)):
        return None
    return Papel(_texto(m, 4), _entero(m, 5), round(ancho, 1), round(alto, 1))


def _trazo(m: Mensaje, grosor_max: float = 400.0) -> list[Trazo]:
    color = _color(_sub(m, 4))
    dx, dy = _punto(_sub(m, 6))  # lo que se ha movido desde que se escribió
    figura = _sub(m, 9)
    if figura:
        lineas, grosor = _contorno(figura), _real(figura, 15)
    else:
        lineas, grosor = _recorrido(descomprimir(m[2][-1]))
    return [t for p in lineas if (t := _hacer([(x + dx, y + dy) for x, y in p], color, grosor, grosor_max))]


def _hacer(puntos: Sequence[Punto], color: str, grosor: float, grosor_max: float = 400.0) -> Trazo | None:
    """En las unidades del programa. Los valores imposibles se quitan: acaban dentro del LaTeX."""
    buenos = [(round(x * U, 1), round(y * U, 1)) for x, y in puntos if abs(x) < 1e5 and abs(y) < 1e5]
    return Trazo(tuple(buenos), color, round(min(max(grosor * U, 5.0), grosor_max), 1)) if buenos else None


# de cada lápiz, dónde están la x y la y del punto inicial, y las del control y el final de cada curva
_CURVAS = {4: (0, 1, 2, 3), 6: (0, 1, 3, 4), 9: (0, 1, 3, 4), 11: (1, 2, 6, 7)}


def _recorrido(b: bytes) -> tuple[list[list[Punto]], float]:
    _, valores = _valores(b)
    grosor = valores.pop(1)[0] if isinstance(valores[1][0] if len(valores[1]) == 1 else None, float) else 0.0
    ordenes, inicios, curvas = valores[1:4]
    # los lápices con inclinación añaden un 4 a la orden
    empiezan = sum(o & 1 == 0 for o in ordenes)
    siguen = len(ordenes) - empiezan
    ancho_inicio = len(inicios) // empiezan if empiezan else 0
    ancho_curva = len(curvas) // siguen if siguen else 0
    if len(inicios) != empiezan * ancho_inicio or len(curvas) != siguen * ancho_curva:
        raise ValueError
    if siguen and ancho_curva not in _CURVAS:
        raise ValueError
    lineas: list[list[Punto]] = []
    anchos = []
    a = c = 0
    for o in ordenes:
        if o & 1 == 0:
            lineas.append([(inicios[a], inicios[a + 1])])
            if ancho_inicio in (3, 4):
                anchos.append(inicios[a + 2])
            a += ancho_inicio
            continue
        cx, cy, x, y = (curvas[c + k] for k in _CURVAS[ancho_curva])
        if ancho_curva in (6, 9):
            anchos.append(curvas[c + 5])
        c += ancho_curva
        if not lineas:
            lineas.append([(cx, cy)])
        lineas[-1] += _curva(lineas[-1][-1], (cx, cy), (x, y))
    if not grosor and anchos:
        grosor = sorted(anchos)[len(anchos) // 2]
    return lineas, grosor


def _curva(a: Punto, c: Punto, b: Punto) -> list[Punto]:
    largo = math.dist(a, c) + math.dist(c, b)
    n = max(1, min(60, math.ceil(largo * U / PASO))) if math.isfinite(largo) else 1
    return [
        tuple((1 - t) ** 2 * p + 2 * t * (1 - t) * q + t * t * r for p, q, r in zip(a, c, b, strict=True))
        for t in (k / n for k in range(1, n))
    ] + [b]  # exacto: así un punto imposible no estropea los siguientes


def _elipse(cx: float, cy: float, rx: float, ry: float, giro: float) -> list[Punto]:
    seno, coseno = math.sin(giro), math.cos(giro)
    angulos = [2 * math.pi * k / 48 for k in range(49)]
    pares = [(rx * math.cos(t), ry * math.sin(t)) for t in angulos]
    return [(cx + x * coseno - y * seno, cy + x * seno + y * coseno) for x, y in pares]


def _rectangulo(cx: float, cy: float, ancho: float, alto: float, giro: float = 0.0) -> list[Punto]:
    seno, coseno = math.sin(giro), math.cos(giro)
    esquinas = [(-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1)]
    pares = [(x * ancho / 2, y * alto / 2) for x, y in esquinas]
    return [(cx + x * coseno - y * seno, cy + x * seno + y * coseno) for x, y in pares]


def _contorno(figura: Mensaje) -> list[list[Punto]]:
    """Lo dibujado con la herramienta de formas no guarda el recorrido, solo qué figura es."""
    if 1 in figura:
        return [[_punto(_mensaje(p)) for p in _sub(figura, 1).get(1, [])]]
    if 2 in figura:
        # el segundo punto es por donde pasa la curva, no el que tira de ella
        a, medio, b = (_punto(_sub(figura, 2, k)) for k in (1, 2, 3))
        control = tuple(2 * m - (p + q) / 2 for p, m, q in zip(a, medio, b, strict=True))
        return [[a, *_curva(a, control, b)]]
    if 3 in figura:
        f = _sub(figura, 3)
        return [_rectangulo(*_punto(_sub(f, 1)), *_punto(_sub(f, 2)), _real(f, 3))]
    if 4 in figura:
        f = _sub(figura, 4)
        return [_elipse(*_punto(_sub(f, 1)), *_punto(_sub(f, 2)), _real(f, 3))]
    raise ValueError


def _figura(m: Mensaje) -> list[Trazo]:
    """El borde de una figura. Una caja de texto no lo tiene."""
    borde = _sub(m, 31)
    grosor, color = _real(borde, 1), _sub(borde, 3, 1)
    if not grosor or _real(color, 4) < 0.05:
        return []
    x, y = _punto(_sub(m, 20, 1))
    ancho, alto = _punto(_sub(m, 21, 2))
    forma = _sub(m, 22)
    if 2 in forma:
        puntos = _elipse(x + ancho / 2, y + alto / 2, ancho / 2, alto / 2, 0.0)
    elif 3 in forma:
        vertices = [_punto(_sub(_mensaje(v), 1)) for v in _sub(forma, 3, 1).get(1, [])]
        puntos = [(x + a * ancho, y + b * alto) for a, b in [*vertices, *vertices[:1]]]
    else:
        puntos = _rectangulo(x + ancho / 2, y + alto / 2, ancho, alto)
    trazo = _hacer(puntos, _color(color), grosor)
    return [trazo] if trazo else []


def _conector(m: Mensaje) -> list[Trazo]:
    estilo = _sub(m, 32)
    recta, codo = _sub(m, 20), _sub(m, 21)
    if recta:
        puntos = _contorno({2: [_unir(_sub(recta, 1).get(1), recta.get(2), _sub(recta, 3).get(1))]})[0]
    else:
        puntos = [_punto(_sub(codo, 1, 1)), _punto(_sub(codo, 5, 2)), _punto(_sub(codo, 3, 1))]
    lineas = [puntos]
    for punta, (final, antes) in ((30, (puntos[0], puntos[1])), (31, (puntos[-1], puntos[-2]))):
        if _entero(m, punta):
            angulo = math.atan2(antes[1] - final[1], antes[0] - final[0])
            alas = [
                (final[0] + 12 * math.cos(angulo + g), final[1] + 12 * math.sin(angulo + g))
                for g in (0.5, -0.5)
            ]
            lineas.append([alas[0], final, alas[1]])
    color = _color(_sub(estilo, 3, 1))
    return [t for p in lineas if (t := _hacer(p, color, _real(estilo, 1)))]


def _unir(*puntos: list | None) -> bytes:
    """Tres puntos ya codificados, como los guarda una curva: así se dibujan igual."""
    salida = b""
    for n, p in enumerate(puntos, 1):
        dato = p[-1] if p else b""
        salida += bytes([n << 3 | 2, len(dato)]) + dato
    return salida


# --- lo que no es tinta


def _tecleado(m: Mensaje, campo: int) -> list[Objeto]:
    guardado = _sub(m, campo, 1).get(2)
    if not guardado:
        return []
    parrafos: list[list[Tramo]] = [[]]
    marcas = [""]
    for tramo in _mensaje(descomprimir(guardado[-1])).get(1, []):
        t = _mensaje(tramo)
        estilo, texto = _sub(t, 2), _texto(t, 1)
        color = _para_papel_blanco(_color(_sub(estilo, 3)), oscura=True) if 3 in estilo else "#000000"
        neutro = max(_canales(color)) < 0.25
        peso = _entero(estilo, 60)
        base = Tramo(
            "",
            negrita=peso == (1 << 64) - 30,
            cursiva=_entero(estilo, 50) == 1,
            color="" if neutro else color[1:],
        )
        marca = "•" if _entero(_sub(t, 3), 4) == 2 else ""
        for k, linea in enumerate(re.split(r"\r\n|[\n\r\u2028\u2029]", texto)):
            if k:
                parrafos.append([])
                marcas.append("")
            limpia = "".join(c for c in linea.replace("\t", " ") if c.isprintable())
            if limpia:
                parrafos[-1].append(replace(base, texto=limpia))
                marcas[-1] = marca
    partes: list[Parte] = [Parrafo(tuple(p), int(bool(q)), q) for p, q in zip(parrafos, marcas, strict=True)]
    while partes and partes[-1] == Parrafo():
        partes.pop()
    while partes and partes[0] == Parrafo():
        partes.pop(0)
    if not any(t.texto.strip() for p in partes for t in p.tramos):
        return []
    x, y = _punto(_sub(m, 20, 1))
    return [Objeto(x * U, y * U, tuple(partes))]


def _imagen(m: Mensaje) -> Objeto:
    x, y = _punto(_sub(m, 2, 1))
    ancho, alto = _punto(_sub(m, 2, 2))
    giro = _real(_sub(m, 3), 3)
    if abs(giro) > 0.02 or _entero(m, 6) not in (0, 1, 5):
        aviso = "Imagen girada" if abs(giro) > 0.02 else "Pegatina o imagen"
        return Objeto(x * U, y * U, (Aviso(f"{aviso} de GoodNotes que no se ha podido incluir"),))
    imagen = Imagen((_texto(m, 4),), max(ancho, 0.0) * U, max(alto, 0.0) * U, (x * U, y * U))
    return Objeto(x * U, y * U, (imagen,))


def _suelto(aviso: str, tinta: Sequence[Trazo]) -> Objeto:
    """No se sabe dónde está: se pone junto a lo que se escribió justo antes."""
    x, _, _, y = tinta[-1].caja if tinta else (0.0, 0.0, 0.0, 0.0)
    return Objeto(x, y, (Aviso(aviso),))


# --- colores


def _color(m: Mensaje) -> str:
    return "#" + "".join(f"{round(255 * min(max(_real(m, k), 0.0), 1.0)):02X}" for k in (1, 2, 3))


def _canales(color: str) -> tuple[float, float, float]:
    return tuple(int(color[k : k + 2], 16) / 255 for k in (1, 3, 5))


def _luz(color: str) -> float:
    r, g, b = _canales(color)
    return 0.299 * r + 0.587 * g + 0.114 * b


def _parece_oscura(tinta: Sequence[Trazo]) -> bool:
    """Nadie llena de blanco una hoja blanca. No todos los papeles dicen de qué color son."""
    return bool(tinta) and sum(_luz(t.color) > CLARO for t in tinta) > len(tinta) / 2


def _para_papel_blanco(color: str, oscura: bool) -> str:
    """El PDF es siempre blanco: sobre papel oscuro, lo claro se oscurece sin cambiar de color."""
    if not oscura:
        return (
            "#FFFFFF"
            if _luz(color) > CASI_BLANCO and max(_canales(color)) - min(_canales(color)) < 0.05
            else color
        )
    r, g, b = _canales(color)
    if max(r, g, b) - min(r, g, b) < 0.1:
        return "#000000"
    tono, luz, viveza = colorsys.rgb_to_hls(r, g, b)
    while _luz(color) > 0.5 and luz > 0.1:
        luz -= 0.05
        r, g, b = colorsys.hls_to_rgb(tono, luz, viveza)
        color = "#" + "".join(f"{round(255 * v):02X}" for v in (r, g, b))
    return color
