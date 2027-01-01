"""Lo que el usuario ha corregido a mano. Manda sobre cualquier lectura mientras no cambie la tinta."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import replace

from .documento import Bloque, Elemento, unir_seguidas
from .recuadros import forma
from .tachones import tacha_mucho
from .tinta import Trazo
from .transcripcion import bloque

FORMATO = 1
SEGURA = 0.9  # por debajo, una lectura está en duda
PARECIDO = 0.5  # parte de los trazos que deben coincidir para ser el mismo recuadro, ya cambiado


def recuperar(datos: bytes | None) -> dict[str, Bloque]:
    """Los recuadros corregidos por su huella, el más reciente al final.

    Si el archivo no se entiende, falla: publicar la página sin las correcciones sería perderlas.
    """
    if datos is None:
        return {}
    guardado = json.loads(datos)
    if guardado["formato"] != FORMATO:
        raise ValueError("Correcciones de otro formato")
    recuadros = sorted(guardado["recuadros"].items(), key=lambda r: r[1]["fecha"])
    return {huella: _dar_por_buenas(bloque(b)) for huella, b in recuadros}


def _dar_por_buenas(b: Bloque) -> Bloque:
    def buena(e: Elemento) -> Elemento:
        return replace(e, confianza=1.0, otra="") if e.revisado else e

    return replace(_cambiar(b, buena), anterior="")


def _cambiar(b: Bloque, cambio) -> Bloque:
    filas = (replace(r, elementos=tuple(map(cambio, r.elementos))) for r in b.renglones)
    return replace(b, renglones=tuple(filas))


def por_leer(corregidas: Mapping[str, Bloque]) -> dict[str, Elemento]:
    """El texto que el usuario separó de un dibujo sin escribirlo él."""
    return {
        e.leer: e
        for b in corregidas.values()
        for r in b.renglones
        for e in r.elementos
        if e.leer and e.trazos
    }


def unir(leida: Bloque) -> Bloque:
    """Lo que se leyó aparte era una sola expresión."""
    return replace(
        leida, renglones=tuple(replace(r, elementos=unir_seguidas(r.elementos)) for r in leida.renglones)
    )


def completar(corregidas: Mapping[str, Bloque], partes: Mapping[str, Bloque]) -> dict[str, Bloque]:
    """Pone lo leído donde estaba la tinta sin leer."""

    def leidos(e: Elemento) -> tuple[Elemento, ...]:
        return tuple(x for r in partes[e.leer].renglones for x in r.elementos) if e.leer in partes else (e,)

    return {
        h: replace(
            b,
            renglones=tuple(
                replace(r, elementos=tuple(x for e in r.elementos for x in leidos(e))) for r in b.renglones
            ),
        )
        for h, b in corregidas.items()
    }


def sin_leer(b: Bloque) -> list[Elemento]:
    """Las expresiones que ninguna lectura entendió: se copian a mano hasta que alguna lo consiga."""
    return [e for r in b.renglones for e in r.elementos if _pendiente(e)]


def _pendiente(e: Elemento) -> bool:
    if e.revisado or e.leer or not e.trazos:
        return False
    return (e.tipo != "dibujo" and not e.texto) or tachado_sin_leer(e)


def tachado_sin_leer(e: Elemento) -> bool:
    """Si tiene tachada una parte larga y la lectura no lo refleja."""
    return (
        not e.revisado
        and "cancel" not in e.texto
        and tacha_mucho([t.puntos for t in e.trazos], [t.color for t in e.trazos])
    )


def rellenar(b: Bloque, leidas: Mapping[str, Bloque]) -> Bloque:
    """Pone en su sitio lo que por fin se ha leído. `leidas` va por la forma de la tinta."""

    def leido(e: Elemento) -> tuple[Elemento, ...]:
        nueva = leidas.get(forma(e.trazos)) if _pendiente(e) else None
        nuevos = tuple(x for r in nueva.renglones for x in r.elementos) if nueva else ()
        # lo que ya tenía algo leído solo se cambia por una lectura que sí vea el tachado
        return nuevos if nuevos and (not e.texto or _tachados(nuevos)) else (e,)

    filas = (replace(r, elementos=tuple(x for e in r.elementos for x in leido(e))) for r in b.renglones)
    return replace(b, renglones=tuple(filas))


def _tachados(leidos: Iterable[Elemento]) -> bool:
    return any("cancel" in x.texto for x in leidos)


def recoser(b: Bloque, cortados: Iterable[set[int]]) -> Bloque:
    """Junta, para volver a leerlo entero, lo que una raya que tacha dejó cortado a trozos."""
    elementos = [e for r in b.renglones for e in r.elementos]
    for rotos in cortados:
        trazos = tuple(t for k in sorted(rotos) for t in elementos[k].trazos)
        b = _juntar(b, set(trazos), Elemento("formula", confianza=0.0, trazos=trazos))
    return b


def _juntar(b: Bloque, trazos: set[Trazo], entero: Elemento) -> Bloque:
    """Cambia por `entero` las expresiones que forman justo esa tinta. Lo revisado no se toca."""
    rotos = [e for r in b.renglones for e in r.elementos if trazos & set(e.trazos)]
    if len(rotos) < 2 or any(e.revisado for e in rotos) or {t for e in rotos for t in e.trazos} != trazos:
        return b
    filas = []
    for r in b.renglones:
        suyos = [entero if e is rotos[0] else e for e in r.elementos if e is rotos[0] or e not in rotos]
        if suyos or r.apartado or r.tecleado:
            filas.append(replace(r, elementos=tuple(suyos)))
    return replace(b, renglones=tuple(filas))


def actualizar(corregida: Bloque, leida: Bloque) -> Bloque:
    """En un recuadro corregido, lo que el usuario no ha tocado sigue a la lectura si esta ya es clara.

    La app hace lo mismo (`vigente` en datos.ts).
    """
    leidos = [e for r in leida.renglones for e in r.elementos if e.trazos]
    for nuevo in leidos:
        if "cancel" in nuevo.texto:
            corregida = _juntar(corregida, set(nuevo.trazos), nuevo)

    def al_dia(e: Elemento) -> tuple[Elemento, ...]:
        if e.revisado or e.leer or not e.trazos:
            return (e,)
        suyos = set(e.trazos)
        nuevos = tuple(x for x in leidos if suyos.issuperset(x.trazos))
        if not nuevos or {t for x in nuevos for t in x.trazos} != suyos:
            return (e,)
        if _tachados(nuevos) and "cancel" not in e.texto:
            return nuevos
        if e.texto and e.confianza >= SEGURA:
            return (e,)
        clara = all(x.confianza >= SEGURA and (x.texto or x.tipo == "dibujo") for x in nuevos)
        return nuevos if clara or (not e.texto and any(x.texto for x in nuevos)) else (e,)

    filas = (
        replace(r, elementos=tuple(x for e in r.elementos for x in al_dia(e))) for r in corregida.renglones
    )
    return replace(corregida, renglones=tuple(filas))


def relacionar(secciones: Mapping[str, Bloque], corregidas: Mapping[str, Bloque]) -> dict[str, Bloque]:
    """Señala los recuadros que se corrigieron y después han cambiado, para que se revisen otra vez.

    De la corrección antigua se conserva lo que sigue escrito con los mismos trazos.
    """
    salida = {h: replace(b, anterior="") for h, b in secciones.items()}
    for antigua, corregida in corregidas.items():
        if antigua in secciones:
            continue
        actual = _sucesora(corregida, salida)
        if actual and actual not in corregidas:
            salida[actual] = replace(_reponer(salida[actual], corregida), anterior=antigua)
    return salida


def _trazos(b: Bloque) -> list[Trazo]:
    return [t for r in b.renglones for e in r.elementos for t in e.trazos]


def _sucesora(antigua: Bloque, secciones: Mapping[str, Bloque]) -> str | None:
    """La sección que más trazos comparte con ella; si se reescribió entera, la del mismo nombre."""
    formas = Counter(forma([t]) for t in _trazos(antigua))
    mejor, comunes = None, 0
    for huella, b in secciones.items():
        otras = Counter(forma([t]) for t in _trazos(b))
        n = (formas & otras).total()
        if n > comunes and n >= PARECIDO * min(formas.total(), otras.total()):
            mejor, comunes = huella, n
    if mejor is None and antigua.nombre:
        mejor = next((h for h, b in secciones.items() if b.nombre == antigua.nombre), None)
    return mejor


def _reponer(b: Bloque, corregida: Bloque) -> Bloque:
    revisados = {
        forma(e.trazos): e for r in corregida.renglones for e in r.elementos if e.revisado and e.trazos
    }

    def repuesto(e: Elemento) -> Elemento:
        bueno = revisados.get(forma(e.trazos)) if e.trazos else None
        return replace(bueno, trazos=e.trazos) if bueno else e

    return _cambiar(b, repuesto)
