"""Lo que el usuario ha corregido o confirmado, como muestra de su letra y como examen de los lectores."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, replace

from .arbitraje import comparable
from .documento import formula_valida, frase_valida
from .hojas import Pieza, Presentacion, hojas
from .recuadros import forma
from .tinta import Trazo, caja_de
from .transcripcion import elemento

UNO_DE_CADA = 5  # se reserva para examen, para siempre
MUESTRAS = 12  # con más, cada lectura gastaría más sin necesidad
PRIMER_NUMERO = 901  # los de la muestra no pueden confundirse con los de la página
_ANCHO, _ENTRE, _ENTRE_FILAS = 14_000, 700, 700  # centésimas de milímetro
_POCO = 0.01  # lo que vale enseñar un símbolo que nunca se ha leído mal


@dataclass(frozen=True)
class Ejemplo:
    """La tinta de una expresión y lo que pone, según el usuario. `antes` es lo que se leyó mal."""

    tipo: str
    texto: str
    trazos: tuple[Trazo, ...]
    antes: str = ""
    fecha: str = ""

    @property
    def huella(self) -> str:
        return forma(self.trazos)

    @property
    def de_examen(self) -> bool:
        # depende solo de la tinta: no cambia al corregirla otra vez ni al llegar otros ejemplos
        return int(self.huella[:8], 16) % UNO_DE_CADA == 0


def de_datos(d: dict) -> Ejemplo:
    e = elemento({"confianza": 1, "otra": "", "color": "", **d})
    return Ejemplo(e.tipo, e.texto, e.trazos, str(d.get("antes") or ""), str(d.get("fecha") or ""))


def a_datos(e: Ejemplo) -> dict:
    return asdict(e)


def recoger(archivos: Iterable[bytes]) -> list[Ejemplo]:
    """Solo lo revisado por el usuario. De una misma tinta vale lo último que dijo."""
    salida: dict[str, Ejemplo] = {}
    for datos in archivos:
        try:
            recuadros = json.loads(datos)["recuadros"].values()
            nuevos = [
                de_datos({**e, "fecha": str(b["fecha"])})
                for b in recuadros
                for r in b["renglones"]
                for e in r["elementos"]
                if e.get("revisado") is True and e["tipo"] != "dibujo" and e["trazos"]
            ]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue  # un archivo estropeado ya se señala al convertir su página
        for e in nuevos:
            valido = formula_valida(e.texto) if e.tipo == "formula" else frase_valida(e.texto)
            if valido and (e.huella not in salida or salida[e.huella].fecha <= e.fecha):
                salida[e.huella] = e
    return sorted(salida.values(), key=lambda e: (e.fecha, e.huella))


def simbolos(e: Ejemplo) -> Counter[str]:
    return Counter(comparable(e.texto)) - Counter("{}^_$")


def elegir(ejemplos: Sequence[Ejemplo], cuantos: int = MUESTRAS) -> list[Ejemplo]:
    """Los que enseñan los símbolos que más se han leído mal, sin repetir siempre el mismo."""
    sirven = [
        e for e in ejemplos if not e.de_examen and r"\cancel" not in e.texto and r"\textcolor" not in e.texto
    ]
    peso: Counter[str] = Counter()
    for e in sirven:
        if e.antes:
            peso.update(simbolos(e) - Counter(comparable(e.antes)))
    vistos: Counter[str] = Counter()
    elegidos: list[Ejemplo] = []

    def aporta(e: Ejemplo) -> tuple[float, str]:
        # un ejemplo largo no gana solo por ser largo
        suma = sum(max(peso[s], _POCO) / (1 + 2 * vistos[s]) for s in simbolos(e))
        return suma / (6 + len(e.trazos)), e.fecha

    while sirven and len(elegidos) < cuantos:
        mejor = max(sirven, key=aporta)
        sirven.remove(mejor)
        elegidos.append(mejor)
        vistos.update(set(simbolos(mejor)))
    return elegidos


def muestra(ejemplos: Sequence[Ejemplo]) -> tuple[list[bytes], str]:
    """Las hojas con la tinta de los ejemplos, numerada, y lo que pone en cada número."""
    if not ejemplos:
        return [], ""
    filas: list[list[tuple[int, Pieza]]] = [[]]
    x = y = alto = 0.0
    for n, e in enumerate(ejemplos, PRIMER_NUMERO):
        x0, y0, x1, y1 = caja_de(e.trazos)
        if x and x + x1 - x0 > _ANCHO:
            x, y, alto = 0.0, y + alto + _ENTRE_FILAS, 0.0
            filas.append([])
        # todo del mismo color: aquí el verde no significaría nada
        movidos = (
            replace(t, color="#000000", puntos=tuple((a - x0 + x, b - y0 + y) for a, b in t.puntos))
            for t in e.trazos
        )
        filas[-1].append((n, Pieza(tuple(movidos))))
        x, alto = x + x1 - x0 + _ENTRE, max(alto, y1 - y0)
    letra = {"formula": "f", "frase": "t"}
    lineas = [f"{n}|{letra[e.tipo]}|{e.texto}" for n, e in enumerate(ejemplos, PRIMER_NUMERO)]
    return hojas([filas], Presentacion()), "\n".join(lineas)
