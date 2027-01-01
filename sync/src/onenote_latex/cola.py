"""Decide qué páginas revisar, cuáles leer y cuándo publicarlas. Vienen de OneNote y de GoodNotes.

La fecha que da OneNote no cambia al añadir tinta, así que los cambios se detectan por su contenido.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import datetime
from typing import Protocol

from . import correcciones, documento, tecleado, tinta
from .almacen import Almacen
from .claude import ErrorClaude, LimiteAlcanzado, UsoExtraActivo
from .cuadernos import Cuadernos
from .ejemplos import Ejemplo
from .graph import ContenidoPagina, ErrorGraph, Respuesta
from .hoja import aprender, es_hoja
from .mejora import Mejora
from .pagina import Lector, convertir
from .registro import Mensaje, anotar, codigo
from .tecleado import Contenido
from .tinta import Trazo, caja_de
from .transcripcion import guardar, recuperar

HORA, DIA = 3600, 86400
RECIENTES = 20  # se revisan en todas las comprobaciones
POR_TURNO = 40  # del resto, las que más tiempo llevan sin revisar
REPOSO = HORA  # una página recién creada puede estar a medio escribir
INTENTOS = 3  # después, un intento al día para no gastar la suscripción en la misma página
DURACION = 20 * 60  # pasado este tiempo no se empieza otra página

ESPERANDO, HECHA, OMITIDA, ERROR = "pendiente", "hecha", "omitida", "error"
ACTIVIDAD = 60  # páginas que recuerda la lista de lo último sincronizado
ELIMINADOS = "Eliminados"  # la carpeta de la app con los PDF de lo que ya no está en OneNote

REGLAS = 6  # al cambiarlo se rehacen todas las páginas, casi sin volver a leer

HOJA = "hoja.pdf"  # el papel impreso de una página de GoodNotes


class _SinTurno(Exception):
    """Hay que leer, pero ya se han leído las de esta comprobación: espera a la siguiente."""


class OneNote(Protocol):
    def secciones(self) -> Iterator[dict]: ...
    def grupos(self) -> Iterator[dict]: ...
    def paginas(self, id_seccion: str) -> Iterator[dict]: ...
    def contenido(self, id_pagina: str) -> tuple[Respuesta, ContenidoPagina]: ...
    def recurso(self, url: str) -> bytes: ...


@dataclass
class Ficha:
    """Lo que se recuerda de cada página entre comprobaciones."""

    titulo: str = ""
    ruta: list[str] = field(default_factory=list)
    seccion: str = ""  # de OneNote; vacía si la página es de GoodNotes
    copia: str = ""  # la del cuaderno de GoodNotes con la que se revisó por última vez
    creada: float = 0.0
    cambio: float = 0.0  # última vez que se vio distinta
    revisada: float = 0.0
    vista: str = ""  # huella de lo último descargado
    hecha: str = ""  # huella de lo publicado
    correcciones: str = ""  # versión de las correcciones que ya están en lo publicado
    estado: str = ESPERANDO
    dudas: int = 0
    error: int = 0
    intentos: int = 0
    ultimo_intento: float = 0.0
    eliminada: bool = False

    @property
    def reciente(self) -> float:
        return max(self.cambio, self.creada)


@dataclass
class Estado:
    paginas: dict[str, Ficha] = field(default_factory=dict)
    ultima: float = 0.0
    espera_hasta: float = 0.0
    aviso: str = ""
    limite: str = ""  # cuál se ha alcanzado
    uso: dict[str, float] = field(default_factory=dict)  # parte gastada de cada límite
    lector: dict = field(default_factory=dict)  # lo que ha aprendido de las correcciones
    secciones_omitidas: int = 0
    cuadernos: dict[str, dict] = field(default_factory=dict)  # lo que se sabe de cada copia de GoodNotes
    cuadernos_ilegibles: int = 0
    # lo último publicado, lo más reciente al final: página, comprobación en la que se hizo y si se leyó algo
    actividad: list[dict] = field(default_factory=list)
    lote: int = 0  # páginas que se leen como mucho en cada comprobación; 0, sin tope
    caducan: dict[str, float] = field(default_factory=dict)  # cuándo caduca cada autorización

    @classmethod
    def de(cls, datos: bytes | None) -> Estado:
        if datos is None:
            return cls()
        d = json.loads(datos)
        conocidos = {f.name for f in fields(Ficha)}
        fichas = {
            i: Ficha(**{k: v for k, v in f.items() if k in conocidos}) for i, f in d.pop("paginas").items()
        }
        return cls(fichas, **{f.name: d[f.name] for f in fields(cls) if f.name in d})


def identificador(id_pagina: str) -> str:
    return hashlib.sha256(id_pagina.encode()).hexdigest()[:16]


def _segundos(fecha: str | None) -> float:
    return datetime.fromisoformat(fecha).timestamp() if fecha else 0.0


def _huella(titulo: str, c: Contenido) -> str:
    # el título sale en el PDF: si cambia hay que rehacerlo, aunque no se vuelva a leer nada
    tinta_ = [(t.color, t.puntos) for t in c.trazos]
    todo = [titulo, tinta_, tecleado.resumen(c.objetos)]
    if c.marcador or c.papel:  # solo si hay: así no cambia la huella de las páginas de antes
        todo.append(repr((c.marcador, c.papel)))
    datos = json.dumps(todo, separators=(",", ":"))
    return hashlib.sha256(datos.encode()).hexdigest()[:16]


def _version(huella: str, correcciones_: str) -> str:
    """Corregir una página también da una versión nueva, para no pisar la que se está viendo.

    Y un cambio de reglas: la página se rehace con lo ya leído, sin volver a leerla.
    """
    return f"{huella}-{hashlib.sha256(f'{REGLAS}/{correcciones_}'.encode()).hexdigest()[:8]}"


def _tinta(version: str) -> str:
    return version.partition("-")[0]


def original(trazos: list[Trazo], marcador: list[Trazo] | None = None) -> bytes:
    """La página tal como se escribió, para compararla con el resultado."""
    marcador = marcador or []
    x0, y0, x1, y1 = caja_de([*trazos, *marcador])
    lineas = "".join(
        f"<polyline{' opacity="0.4"' if i < len(marcador) else ''} "
        f'stroke="{t.color}" stroke-width="{t.grosor:g}" points="'
        + " ".join(f"{x:.0f},{y:.0f}" for x, y in (t.puntos if len(t.puntos) > 1 else t.puntos * 2))
        + '"/>'
        for i, t in enumerate([*marcador, *trazos])
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0 - 200:.0f} {y0 - 200:.0f} '
        f'{x1 - x0 + 400:.0f} {y1 - y0 + 400:.0f}" fill="none" stroke-linecap="round" '
        f'stroke-linejoin="round">{lineas}</svg>'
    ).encode()


class Sincronizacion:
    def __init__(
        self,
        onenote: OneNote,
        almacen: Almacen,
        lector: Lector,
        reloj: Callable[[], float],
        limite: int | None = None,
        mejora: Mejora | None = None,
        uso: Callable[[], dict[str, float]] = dict,
    ):
        self._onenote = onenote
        self._almacen = almacen
        self._leer = lector
        self._leidas, self._ha_leido, self._inicio = 0, False, 0.0
        self._reloj = reloj
        self._limite = limite  # páginas por comprobación, para las primeras pruebas con la cuenta real
        self._mejora, self._uso = mejora, uso
        self.estado = Estado.de(almacen.leer("estado.json"))
        self._ids: dict[str, str] = {}  # identificador propio -> el de OneNote, que no se guarda
        self._goodnotes = Cuadernos(almacen, self.estado.cuadernos, identificador)
        self._corregidas: dict[str, str] = {}  # versión de las correcciones de cada página

    def ejecutar(self) -> None:
        anotar(Mensaje.INICIO)
        inicio = self._inicio = self._reloj()
        e = self.estado
        e.aviso, e.lote = "", self._limite or 0
        self._listar()
        versiones = self._almacen.versiones("correcciones")
        self._corregidas = {nombre.removesuffix(".json"): v for nombre, v in versiones.items()}
        if self._mejora:
            self._mejora.atender(inicio)
        if e.secciones_omitidas:
            anotar(Mensaje.SECCIONES_OMITIDAS)
        fallo = False
        fallos_seguidos = 0
        for i in self._turno():
            if self._reloj() - inicio >= DURACION or fallos_seguidos == 2:
                break
            if self._completo() and self._hay_que_leer(e.paginas[i]):
                continue
            try:
                contenido = self._revisar(i)
                if contenido and self._toca_leer(e.paginas[i]):
                    self._convertir(i, contenido)
                    if self._mejora and self._ha_leido and es_hoja(e.paginas[i].titulo):
                        # lo que queda de esta comprobación ya se lee conociendo la letra
                        fallo |= self._aprender(self._mejora, inicio, fallo, esperar=False)
                fallos_seguidos = 0
            except _SinTurno:
                e.paginas[i].estado = ESPERANDO
            except LimiteAlcanzado as limite:
                self._esperar(limite)
            except UsoExtraActivo:
                e.aviso = "uso_extra"
                anotar(Mensaje.USO_EXTRA)
                break
            except Exception as error:
                if isinstance(error, ErrorGraph) and error.estado == 401:
                    raise
                fallo = True
                fallos_seguidos += isinstance(error, ErrorClaude)
                self._anotar_fallo(e.paginas[i], error)
                self._guardar_estado()  # para no perder la cuenta de intentos si se interrumpe
        if self._mejora:
            fallo |= self._aprender(self._mejora, inicio, fallo)
        e.uso = self._uso() or e.uso
        e.ultima = self._reloj()
        self._publicar_indice()
        self._guardar_estado()
        if fallo:
            anotar(Mensaje.FALLIDAS)
        anotar(Mensaje.FIN)

    def _completo(self) -> bool:
        return self._limite is not None and self._leidas >= self._limite

    @staticmethod
    def _hay_que_leer(f: Ficha) -> bool:
        """Por lo que se sabe sin descargarla. Rehacerla con lo ya leído no gasta turno."""
        return not f.hecha or _tinta(f.hecha) != _tinta(f.vista)

    def _lector(self, ejercicios):
        if self._completo():
            raise _SinTurno
        self._ha_leido = True
        return self._leer(ejercicios)

    def _esperar(self, limite: LimiteAlcanzado) -> None:
        self.estado.espera_hasta, self.estado.aviso = limite.renueva, "limite"
        self.estado.limite = limite.limite
        anotar(Mensaje.ESPERA)

    def _aprender(self, mejora: Mejora, inicio: float, fallo: bool, esperar: bool = True) -> bool:
        """Con las páginas al día, prueba lo aprendido de las correcciones. Devuelve si ha fallado."""
        e, ahora = self.estado, self._reloj()
        pendientes = esperar and any(f.estado == ESPERANDO and not f.eliminada for f in e.paginas.values())
        try:
            hay_tiempo = ahora - inicio < DURACION / 2 and ahora >= e.espera_hasta
            if not (fallo or e.aviso or pendientes) and hay_tiempo:
                mejora.comparar(self._corregidas, ahora, self._hoja())
        except LimiteAlcanzado as limite:
            self._esperar(limite)
        except UsoExtraActivo:
            e.aviso = "uso_extra"
            anotar(Mensaje.USO_EXTRA)
        except Exception as error:
            if isinstance(error, ErrorGraph) and error.estado == 401:
                raise
            return True
        finally:
            e.lector = mejora.resumen()
        return False

    def _hoja(self) -> list[Ejemplo]:
        salida = []
        for i, f in self.estado.paginas.items():
            if es_hoja(f.titulo) and f.hecha and not f.eliminada:
                leida = recuperar(self._almacen.leer(f"paginas/{i}/{f.hecha}/transcripcion.json"))
                salida += aprender(list(leida.values()))
        return salida

    def _listar(self) -> None:
        """Pone al día qué páginas existen. Lo que no se ha podido listar no se da por eliminado."""
        # lo que no quepa en este rato se deja para la próxima vez
        self._goodnotes.listar(self._reloj, self._reloj() + DURACION / 2)
        self.estado.cuadernos_ilegibles = self._goodnotes.ilegibles
        try:
            secciones = list(self._onenote.secciones())
            padres = {g["id"]: g for g in self._onenote.grupos()}
        except ErrorGraph as error:
            usa_onenote = any(f.seccion for f in self.estado.paginas.values())
            if (
                error.estado in (401, 429)
                or error.estado >= 500
                or usa_onenote
                or not self._goodnotes.paginas
            ):
                raise
            secciones, padres = [], {}  # quien solo usa GoodNotes puede no tener OneNote
        sin_abrir, vistas = set(), set()
        for s in secciones:
            try:
                paginas = list(self._onenote.paginas(s["id"]))
            except ErrorGraph as error:
                if error.estado == 401:
                    raise
                sin_abrir.add(identificador(s["id"]))
                continue
            for p in paginas:
                i = identificador(p["id"])
                vistas.add(i)
                self._ids[i] = p["id"]
                f = self.estado.paginas.setdefault(i, Ficha())
                f.titulo, f.ruta = p.get("title") or "", _ruta(s, padres)
                f.seccion, f.creada = identificador(s["id"]), _segundos(p.get("createdDateTime"))
                f.eliminada = False
        for i, p in self._goodnotes.paginas.items():
            f = self.estado.paginas.setdefault(i, Ficha())
            f.titulo, f.ruta, f.creada, f.eliminada = p.titulo, p.ruta, p.creada, False
        vistas |= self._goodnotes.paginas.keys() | self._goodnotes.sin_abrir
        self.estado.secciones_omitidas = len(sin_abrir)
        for i, f in self.estado.paginas.items():
            f.eliminada = f.eliminada or (i not in vistas and (not f.seccion or f.seccion not in sin_abrir))

    def _turno(self) -> list[str]:
        """Las pendientes, corregidas y recientes siempre; del resto, las que llevan más sin revisar.

        Delante van «Mi letra», que sirve para leer las demás, y las corregidas, que el usuario espera.
        """
        fichas = self.estado.paginas
        orden = sorted(
            [*self._ids, *filter(self._ha_cambiado, self._goodnotes.paginas)],
            key=lambda i: -fichas[i].reciente,
        )
        siempre = [
            i
            for k, i in enumerate(orden)
            if k < RECIENTES
            or fichas[i].estado == ESPERANDO
            or fichas[i].correcciones != self._corregidas.get(i, "")
        ]
        resto = sorted(set(orden) - set(siempre), key=lambda i: fichas[i].revisada)[:POR_TURNO]
        al_dia = {i: fichas[i].correcciones == self._corregidas.get(i, "") for i in orden}
        primero = {i: es_hoja(fichas[i].titulo) and fichas[i].estado == ESPERANDO for i in orden}
        return sorted([*siempre, *resto], key=lambda i: (not primero[i], al_dia[i], -fichas[i].reciente))

    def _ha_cambiado(self, i: str) -> bool:
        """Una página de GoodNotes solo se revisa si su cuaderno se ha vuelto a copiar o le falta algo."""
        f, p = self.estado.paginas[i], self._goodnotes.paginas[i]
        al_dia = f.estado in (HECHA, OMITIDA) and f.correcciones == self._corregidas.get(i, "")
        return not al_dia or f.copia != _copia(p.copia.marca, f.titulo)

    def _bajar(self, i: str) -> Contenido:
        if i in self._goodnotes.paginas:
            c = self._goodnotes.contenido(i)
            return replace(c, trazos=[t for t in c.trazos if t.visible])
        _, contenido = self._onenote.contenido(self._ids[i])
        trazos = [t for t in tinta.leer(contenido.inkml) if t.visible] if contenido.inkml else []
        return Contenido(trazos, tecleado.leer(contenido.html))

    def _revisar(self, i: str) -> Contenido | None:
        """Descarga la página y anota si ha cambiado. La devuelve si toca leerla."""
        f, ahora = self.estado.paginas[i], self._reloj()
        contenido = self._bajar(i)
        huella = _huella(f.titulo, contenido)
        version = _version(huella, self._corregidas.get(i, ""))
        conocida, igual, misma_tinta = bool(f.vista), f.vista == version, _tinta(f.vista) == huella
        f.revisada, f.vista = ahora, version
        if i in self._goodnotes.paginas:
            f.copia = _copia(self._goodnotes.paginas[i].copia.marca, f.titulo)
        if not igual:
            f.intentos = f.error = 0
            if conocida and not misma_tinta:
                f.cambio = ahora
        if not contenido.trazos:
            # si la tinta se ha borrado, el PDF anterior se conserva
            f.estado = HECHA if f.hecha else OMITIDA
            return None
        if version == f.hecha:
            f.estado = HECHA
            return None
        if f.estado != ERROR or not igual:
            f.estado = ESPERANDO
        # si acaba de cambiar o de crearse puede faltar tinta: se lee cuando siga igual la próxima vez
        en_marcha = (conocida and not misma_tinta) or (not conocida and ahora - f.creada < REPOSO)
        return None if en_marcha else contenido

    def _toca_leer(self, f: Ficha) -> bool:
        ahora = self._reloj()
        solo_corregida = _tinta(f.hecha) == _tinta(f.vista)  # no hay nada que leer
        if ahora < self.estado.espera_hasta and not solo_corregida:
            self.estado.aviso = "limite"
            return False
        return f.intentos < INTENTOS or ahora - f.ultimo_intento >= DIA

    def _convertir(self, i: str, contenido: Contenido) -> None:
        f = self.estado.paginas[i]
        self._ha_leido = False
        anterior, carpeta = f.hecha, f"paginas/{i}/{f.vista}"
        conocidas, partes = {}, {}
        esperando = self._reloj() < self.estado.espera_hasta
        for version in filter(None, (anterior, f.vista)):
            guardada = self._almacen.leer(f"paginas/{i}/{version}/transcripcion.json")
            conocidas |= recuperar(guardada)
            partes |= recuperar(guardada, "partes")
        corregidas = correcciones.recuperar(
            self._almacen.leer(f"correcciones/{i}.json") if i in self._corregidas else None
        )
        if esperando and correcciones.por_leer(corregidas).keys() - partes.keys():
            raise LimiteAlcanzado(
                self.estado.limite, int(self.estado.espera_hasta)
            )  # hay texto separado que leer
        con_imagenes, imagenes = tecleado.preparar(contenido.objetos, self._recurso(i))
        bloques, secciones = convertir(
            contenido.trazos,
            self._lector,
            conocidas,
            con_imagenes,
            corregidas,
            partes,
            contenido.marcador,
            releer=not esperando,
        )
        # antes que el PDF: si algo falla después, lo leído no se vuelve a pagar
        self._almacen.escribir(f"{carpeta}/transcripcion.json", guardar(secciones, partes))
        bloques = documento.sustituir_rotas(bloques)
        fecha = f"{datetime.fromtimestamp(f.creada):%d/%m/%Y}" if f.creada else ""
        impresa, hojas = self._impresa(i, contenido)
        imagenes |= hojas
        tex = documento.generar(f.titulo, fecha, bloques, impresa)
        pdf = documento.compilar(tex, imagenes)
        if pdf is None:
            raise RuntimeError("No se ha podido generar el PDF")
        self._almacen.escribir(f"{carpeta}/pagina.tex", tex.encode())
        for nombre, datos in imagenes.items():  # el .tex las necesita para volver a compilarse
            self._almacen.escribir(f"{carpeta}/{nombre}", datos)
        self._almacen.escribir(f"{carpeta}/pagina.pdf", pdf)
        self._almacen.escribir(f"{carpeta}/original.svg", original(contenido.trazos, contenido.marcador))
        f.correcciones = self._corregidas.get(i, "")
        f.hecha, f.estado, f.error, f.intentos = f.vista, HECHA, 0, 0
        f.dudas = sum(documento.dudoso(e) for b in bloques for r in b.renglones for e in r.elementos)
        f.dudas += sum(bool(b.anterior) for b in bloques)  # corregidos que han cambiado: hay que revisarlos
        self._leidas += self._ha_leido
        hecha = {"id": i, "hora": self._inicio, "leida": self._ha_leido}
        self.estado.actividad = [*self.estado.actividad, hecha][-ACTIVIDAD:]
        self._publicar_indice()  # hasta aquí la app sigue viendo la versión anterior
        self._guardar_estado()
        if anterior:
            self._almacen.borrar(f"paginas/{i}/{anterior}")

    def _impresa(self, i: str, c: Contenido) -> tuple[documento.Impresa | None, dict[str, bytes]]:
        """La hoja de PDF sobre la que se ha escrito, sacada a un archivo propio."""
        if not c.papel:
            return None, {}
        hoja = documento.extraer_hoja(self._goodnotes.adjunto(i, c.papel.adjunto), c.papel.pagina)
        archivo = HOJA if hoja else ""
        return documento.Impresa(c.papel, archivo, c.trazos, c.marcador), {HOJA: hoja} if hoja else {}

    def _recurso(self, i: str) -> Callable[[str], bytes]:
        if i in self._goodnotes.paginas:
            return lambda id_: self._goodnotes.adjunto(i, id_)
        return self._onenote.recurso

    def _anotar_fallo(self, f: Ficha, error: Exception) -> None:
        f.error, f.ultimo_intento = codigo(error), self._reloj()
        f.intentos = min(f.intentos + 1, INTENTOS)
        f.estado = ERROR if f.intentos >= INTENTOS else ESPERANDO

    def _publicar_indice(self) -> None:
        paginas = [
            {
                "id": i,
                "titulo": f.titulo,
                "ruta": [ELIMINADOS, *f.ruta] if f.eliminada else f.ruta,
                "creada": f.creada,
                "cambio": f.cambio,
                "version": f.hecha,
                "correcciones": f.correcciones,
                "estado": f.estado,
                "dudas": f.dudas,
                "eliminada": f.eliminada,
            }
            for i, f in self.estado.paginas.items()
            if f.hecha or not f.eliminada
        ]
        self._almacen.escribir("indice.json", _json({"paginas": paginas}))

    def _guardar_estado(self) -> None:
        self._almacen.escribir("estado.json", _json(asdict(self.estado)))


def _json(datos: dict) -> bytes:
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":")).encode()


def _copia(marca: str, titulo: str) -> str:
    """El título lleva el número de página: si cambia hay que rehacer el PDF."""
    return hashlib.sha256(f"{marca}/{titulo}".encode()).hexdigest()[:16]


def _ruta(seccion: dict, grupos: dict[str, dict]) -> list[str]:
    """Cuaderno, grupos de fuera adentro y sección."""
    ruta = [seccion.get("displayName") or ""]
    padre = seccion.get("parentSectionGroup")
    vistos: set[str] = set()
    while padre and padre["id"] not in vistos:
        vistos.add(padre["id"])
        ruta.insert(0, padre.get("displayName") or "")
        padre = grupos.get(padre["id"], {}).get("parentSectionGroup")
    return [(seccion.get("parentNotebook") or {}).get("displayName") or "", *ruta]
