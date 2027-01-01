"""Aprende de las correcciones: propone otra manera de leer y solo la adopta si no lee peor.

Una «manera» es el modelo, las instrucciones y los ejemplos de la letra. La actual y la anterior se guardan
enteras en OneDrive, así que se puede volver atrás sin preparar nada otra vez.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace

from . import ejemplos, lector_claude
from .almacen import Almacen
from .arbitraje import comparable
from .ejemplos import Ejemplo
from .lector_claude import FORMAS, FRASE, INSTRUCCIONES, Ejercicio, Leida, Preguntable
from .medicion import fallos, palabras_mal
from .pagina import trocear

NUEVOS = 5  # ejemplos que deben llegar para volver a comparar: cada examen gasta suscripción
EXAMEN_MAXIMO = 40
DE_UNA_VEZ = 8  # ejercicios por pregunta


@dataclass(frozen=True)
class Manera:
    modelo: str = FORMAS[0].modelo
    instrucciones: str = INSTRUCCIONES
    ejemplos: tuple[Ejemplo, ...] = ()

    @classmethod
    def de(cls, datos: bytes | None) -> Manera | None:
        try:
            d = json.loads(datos or b"")
            suyos = tuple(map(ejemplos.de_datos, d["ejemplos"]))
            return cls(str(d["modelo"]), str(d["instrucciones"]), suyos)
        except (ValueError, KeyError, TypeError):
            return None

    def datos(self) -> bytes:
        return _json(
            {
                "modelo": self.modelo,
                "instrucciones": self.instrucciones,
                "ejemplos": [ejemplos.a_datos(e) for e in self.ejemplos],
            }
        )

    @property
    def huella(self) -> str:
        partes = [self.modelo, self.instrucciones, *(f"{e.huella}{e.tipo}{e.texto}" for e in self.ejemplos)]
        return _resumen(partes)

    def leer(self, trozos: Sequence[Ejercicio], claude: Preguntable) -> list[list[list[Leida]]]:
        return lector_claude.leer(
            trozos,
            claude,
            tuple(replace(f, modelo=self.modelo) for f in FORMAS),
            self.instrucciones,
            ejemplos.muestra(self.ejemplos),
        )


@dataclass(frozen=True)
class Nota:
    simbolos: int = 0
    mal: int = 0
    mal_sin_aviso: int = 0
    palabras: int = 0
    palabras_mal: int = 0

    def __add__(self, otra: Nota) -> Nota:
        return Nota(*(a + b for a, b in zip(asdict(self).values(), asdict(otra).values(), strict=True)))

    def peor_que(self, otra: Nota) -> bool:
        return (
            self.mal > otra.mal
            or self.palabras_mal > otra.palabras_mal
            or self.mal_sin_aviso > otra.mal_sin_aviso
        )


def calificar(e: Ejemplo, leidas: Sequence[Leida]) -> Nota:
    """Una letra mal es un fallo, no la expresión entera."""
    lectura = [(x.texto.tipo, x.texto.texto) for x in leidas if x.texto]
    simbolos, palabras = _partes([(e.tipo, e.texto)])
    otros, otras = _partes(lectura)
    mal = fallos(simbolos, otros)
    seguro = all(x.segura for x in leidas) and bool(leidas)
    escritos = sum(t not in ("{", "}", "^", "_") for t in simbolos)
    return Nota(escritos, mal, 0 if not seguro else mal, len(palabras.split()), palabras_mal(palabras, otras))


def _partes(expresiones: Sequence[tuple[str, str]]) -> tuple[list[str], str]:
    """Los símbolos de las fórmulas y, aparte, las palabras."""
    simbolos: list[str] = []
    palabras: list[str] = []
    for tipo, texto in expresiones:
        for i, p in enumerate(texto.split("$") if tipo == FRASE else ["", texto]):
            if i % 2:
                # equis mayúscula y minúscula se escriben igual: no cuenta (decisión del usuario)
                simbolos += ["x" if s == "X" else s for s in comparable(p)]
            else:
                palabras.append(p)
    return simbolos, " ".join(palabras)


@dataclass
class _Historia:
    correcciones: str = ""  # cuáles había la última vez que se miró
    ejemplos: int = 0  # cuántos había al comparar por última vez
    rechazadas: list[str] = field(default_factory=list)
    orden: str = ""  # la última petición de volver atrás ya atendida
    fecha: float = 0.0  # cuándo cambió la manera de leer
    actual: Nota | None = None  # la nota de la actual con el examen `examen`
    examen: str = ""

    @classmethod
    def de(cls, datos: bytes | None) -> _Historia:
        try:
            h = cls(**json.loads(datos or b"{}"))
            h.actual = Nota(**h.actual) if h.actual else None
        except (ValueError, TypeError):
            return cls()
        return h


class Mejora:
    def __init__(self, almacen: Almacen, claude: Preguntable):
        self._almacen, self._claude = almacen, claude
        self.actual = Manera.de(almacen.leer("lector/actual.json")) or Manera()
        self._anterior = Manera.de(almacen.leer("lector/anterior.json"))
        self._h = _Historia.de(almacen.leer("lector/examen.json"))

    def leer(self, trozos: Sequence[Ejercicio]) -> list[list[list[Leida]]]:
        return self.actual.leer(trozos, self._claude)

    def resumen(self) -> dict:
        """Para la app: cuántos ejemplos usa y si hay algo a lo que volver."""
        return {
            "ejemplos": len(self.actual.ejemplos),
            "cambio": self._h.fecha,
            "anterior": self._anterior is not None,
            "orden": self._h.orden,
        }

    def atender(self, ahora: float) -> None:
        """Vuelve a la manera anterior si el usuario lo ha pedido desde la app."""
        try:
            orden = str(json.loads(self._almacen.leer("lector/orden.json") or b"{}").get("volver") or "")
        except (ValueError, AttributeError):
            return
        if not orden or orden == self._h.orden:
            return
        self._h.orden = orden
        if self._anterior:
            self._h.rechazadas.append(self.actual.huella)
            self._cambiar(self._anterior, ahora)
        self._guardar()

    def comparar(self, versiones: Mapping[str, str], ahora: float, hoja: Sequence[Ejemplo] = ()) -> None:
        """Si hay correcciones nuevas, o ha cambiado el programa, examina otra manera de leer.

        `hoja` es lo copiado en «Mi letra». Si además se ha corregido a mano, vale la corrección.
        """
        vistas = _resumen([*(f"{k}{v}" for k, v in sorted(versiones.items())), *(e.huella for e in hoja)])
        base = Manera()
        mismo_programa = (self.actual.modelo, self.actual.instrucciones) == (base.modelo, base.instrucciones)
        if vistas == self._h.correcciones and mismo_programa:
            return
        archivos = (self._almacen.leer(f"correcciones/{i}.json") for i in sorted(versiones))
        corregidos = ejemplos.recoger(a for a in archivos if a)
        suyas = {e.huella for e in corregidos}
        todos = [*(e for e in hoja if e.huella not in suyas), *corregidos]
        examen = sorted((e for e in todos if e.de_examen), key=lambda e: e.huella)[:EXAMEN_MAXIMO]
        aprende = [e for e in todos if not e.de_examen]
        self._h.correcciones = vistas
        nueva = replace(base, ejemplos=tuple(ejemplos.elegir(aprende)))
        pocos = self.actual.ejemplos and len(aprende) - self._h.ejemplos < NUEVOS
        repetida = nueva.huella in (self.actual.huella, *self._h.rechazadas)
        if repetida or (pocos and mismo_programa):
            return self._guardar()
        if examen and self._lee_peor(nueva, examen):
            self._h.rechazadas.append(nueva.huella)
        else:
            self._cambiar(nueva, ahora)
        self._h.ejemplos = len(aprende)
        self._guardar()

    def _lee_peor(self, nueva: Manera, examen: Sequence[Ejemplo]) -> bool:
        cual = _resumen([self.actual.huella, *(f"{e.huella}{e.texto}" for e in examen)])
        if self._h.actual is None or self._h.examen != cual:
            self._h.actual, self._h.examen = self.examinar(self.actual, examen), cual
            self._almacen.escribir("lector/examen.json", self._datos())  # no se vuelve a pagar
        nota = self.examinar(nueva, examen)
        peor = nota.peor_que(self._h.actual)
        if not peor:
            self._h.actual = nota
            self._h.examen = _resumen([nueva.huella, *(f"{e.huella}{e.texto}" for e in examen)])
        return peor

    def examinar(self, manera: Manera, examen: Sequence[Ejemplo]) -> Nota:
        nota = Nota()
        for k in range(0, len(examen), DE_UNA_VEZ):
            tanda = examen[k : k + DE_UNA_VEZ]
            leidas = manera.leer([trocear(e.trazos) for e in tanda], self._claude)
            for e, filas in zip(tanda, leidas, strict=True):
                nota += calificar(e, [x for fila in filas for x in fila])
        return nota

    def _cambiar(self, nueva: Manera, ahora: float) -> None:
        # primero la anterior: si se corta a la mitad, siempre queda una de las dos
        self._almacen.escribir("lector/anterior.json", self.actual.datos())
        self._almacen.escribir("lector/actual.json", nueva.datos())
        self._anterior, self.actual, self._h.fecha = self.actual, nueva, ahora

    def _guardar(self) -> None:
        self._almacen.escribir("lector/examen.json", self._datos())

    def _datos(self) -> bytes:
        return _json(asdict(self._h))


def _json(datos: dict) -> bytes:
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":")).encode()


def _resumen(partes: Sequence[str]) -> str:
    return hashlib.sha256(json.dumps(list(partes)).encode()).hexdigest()[:16]
