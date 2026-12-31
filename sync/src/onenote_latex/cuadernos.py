"""Los cuadernos que GoodNotes copia en la carpeta de la app: qué páginas tienen y qué hay en cada una.

GoodNotes sube el cuaderno entero cada vez que cambia. Mientras su copia sea la misma no se descarga.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .almacen import CUADERNO, Almacen, Copia
from .goodnotes import Cuaderno, ErrorGoodNotes
from .graph import ErrorGraph
from .tecleado import Contenido

RAIZ = "GoodNotes"  # la carpeta de la app donde salen
BYTES_MAX = 250_000_000
ABIERTOS_MAX = 500_000_000  # en memoria, entre todos los cuadernos abiertos a la vez


@dataclass(frozen=True)
class Pagina:
    copia: Copia
    orden: int
    titulo: str
    creada: float

    @property
    def ruta(self) -> list[str]:
        *carpetas, archivo = self.copia.ruta
        return [RAIZ, *carpetas, archivo[: -len(CUADERNO)]]


class Cuadernos:
    """`fichas` es lo que se recuerda de cada copia entre comprobaciones; se guarda con el estado."""

    def __init__(self, almacen: Almacen, fichas: dict[str, dict], identificador: Callable[[str], str]):
        self._almacen, self._fichas, self._identificador = almacen, fichas, identificador
        self._abiertos: dict[Copia, Cuaderno] = {}
        self.paginas: dict[str, Pagina] = {}
        self.sin_abrir: set[str] = set()  # páginas de cuadernos que esta vez no se han podido abrir
        self.ilegibles = 0

    def listar(self, reloj: Callable[[], float], hasta: float) -> None:
        copias = {self._identificador("/".join(c.ruta)): c for c in self._almacen.copias()}
        for sobra in self._fichas.keys() - copias.keys():
            del self._fichas[sobra]
        mejores: dict[str, tuple[float, float, str]] = {}
        for i, copia in copias.items():
            ficha = self._fichas.get(i, {})
            if ficha.get("marca") != copia.marca:
                if reloj() >= hasta:
                    if ficha:
                        self.sin_abrir.update(p[0] for p in ficha["paginas"])
                    continue
                ficha = self._fichas[i] = {**self._estudiar(copia, ficha), "vista": reloj()}
            if ficha["ilegible"]:
                self.ilegibles += 1
            # al cambiarle el nombre queda también la copia anterior: vale la última
            clave = ficha["cuaderno"] or i
            mejores[clave] = max(mejores.get(clave, (-1.0, 0.0, "")), (ficha["cambio"], ficha["vista"], i))
        for *_, i in mejores.values():
            ficha = self._fichas[i]
            if ficha["ilegible"]:
                self.sin_abrir.update(p[0] for p in ficha["paginas"])
                continue
            varias = len(ficha["paginas"]) > 1
            nombre = copias[i].ruta[-1][: -len(CUADERNO)]
            for k, (pagina, creada) in enumerate(ficha["paginas"]):
                titulo = f"{nombre}, página {k + 1}" if varias else nombre
                self.paginas[pagina] = Pagina(copias[i], k, titulo, creada)

    def _estudiar(self, copia: Copia, anterior: dict) -> dict:
        try:
            if copia.bytes > BYTES_MAX:
                raise ErrorGoodNotes("El cuaderno es demasiado grande")
            c = self._abrir(copia)
        except ErrorGoodNotes:
            vacia = {"cuaderno": "", "cambio": 0.0, "paginas": []}
            return {**vacia, **anterior, "marca": copia.marca, "ilegible": True}
        except ErrorGraph as error:
            if error.estado == 404:  # lo acaba de mover o de sustituir
                return {
                    "cuaderno": "",
                    "cambio": 0.0,
                    "paginas": [],
                    **anterior,
                    "marca": "",
                    "ilegible": True,
                }
            raise
        paginas = [[self._identificador(f"{c.id}/{h.id}"), h.creada] for h in c.hojas]
        return {
            "marca": copia.marca, "ilegible": False, "cuaderno": self._identificador(c.id),
            "cambio": c.cambio, "paginas": paginas,
        }  # fmt: skip

    def _abrir(self, copia: Copia) -> Cuaderno:
        cuaderno = self._abiertos.pop(copia, None)
        while self._abiertos and sum(c.bytes for c in self._abiertos) + copia.bytes > ABIERTOS_MAX:
            del self._abiertos[next(iter(self._abiertos))]  # el que lleva más sin usarse
        self._abiertos[copia] = cuaderno or Cuaderno(self._almacen.leer_copia(copia))
        return self._abiertos[copia]

    def contenido(self, i: str) -> Contenido:
        p = self.paginas[i]
        cuaderno = self._abrir(p.copia)
        hoja = next((h for h in cuaderno.hojas if self._identificador(f"{cuaderno.id}/{h.id}") == i), None)
        if hoja is None:  # GoodNotes ha subido otra copia desde que se hizo la lista
            raise ErrorGoodNotes("La página ya no está en el cuaderno")
        return cuaderno.contenido(hoja)

    def adjunto(self, i: str, id_: str) -> bytes:
        return self._abrir(self.paginas[i].copia).adjunto(id_)
