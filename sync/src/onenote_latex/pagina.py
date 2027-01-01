"""De la tinta de una página a sus secciones ya leídas, listas para componer el PDF."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace

from . import correcciones, recuadros, renglones
from .contenido import altura_letra, es_dibujo, separar_apartado, separar_nombre
from .documento import Bloque, Elemento, Renglon
from .hojas import Pieza
from .lector_claude import (
    DIBUJO,
    FORMULA,
    FRASE,
    Ejercicio,
    Leida,
    arreglar,
    letras,
    por_el_tamano,
    reevaluar,
)
from .recuadros import dentro
from .resaltado import resaltar, sobre_imagenes
from .tachones import limpiar, tacha_mucho
from .tecleado import Imagen, Objeto
from .tinta import Trazo, caja_de

EN_DUDA = 0.8  # se compone, pero con la marca en el margen
FUERA = "Fuera de recuadros"

Lector = Callable[[Sequence[Ejercicio]], list[list[list[Leida]]]]


def convertir(
    trazos: Sequence[Trazo],
    leer: Lector,
    conocidas: Mapping[str, Bloque] | None = None,
    objetos: Sequence[Objeto] = (),
    corregidas: Mapping[str, Bloque] | None = None,
    partes: dict[str, Bloque] | None = None,
    marcador: Sequence[Trazo] = (),
    releer: bool = True,
) -> tuple[list[Bloque], dict[str, Bloque]]:
    """Las secciones en orden, y las mismas por su huella para no volver a leerlas si no cambian.

    `objetos` es lo tecleado y las imágenes: se copia en su sitio sin pasar por el lector.
    `corregidas` son los recuadros revisados por el usuario: no se vuelven a leer.
    `marcador` es el fluorescente: resalta lo que tiene debajo, sin pasar por el lector.
    Con `releer`, lo que no se entendió la otra vez se vuelve a intentar.
    `partes` es lo ya leído del texto que separó de un dibujo: aquí se completa y se quita lo que sobre.
    """
    conocidas, corregidas = conocidas or {}, corregidas or {}
    partes = {} if partes is None else partes
    if releer:
        # en un recuadro corregido solo se vuelve a leer esa expresión: lo demás es del usuario
        conocidas = {h: b for h, b in conocidas.items() if h in corregidas or not _tachado_sin_leer(b)}
    visibles, objetos = _dibujado_encima([t for t in trazos if t.visible], objetos, marcador)
    secciones = recuadros.separar(visibles, [o.punto for o in objetos])
    if releer:
        tinta = {s.huella: [visibles[i] for i in s.trazos] for s in secciones}
        corregidas = {h: correcciones.actualizar(b, conocidas.get(h, b)) for h, b in corregidas.items()}
        # sin corregir, se lee otra vez el recuadro entero; corregido, solo lo que quedó cortado
        corregidas = {
            h: correcciones.recoser(b, _tachado_cortado(b, tinta.get(h, ()))) for h, b in corregidas.items()
        }
        conocidas = {
            h: correcciones.recoser(b, cortado) if h in corregidas else b
            for h, b in conocidas.items()
            if not (cortado := _tachado_cortado(b, tinta.get(h, ()))) or h in corregidas
        }
    nuevas = [s for s in secciones if s.trazos and s.huella not in {**conocidas, **corregidas}]
    presentes = {s.huella for s in secciones}
    sueltas = correcciones.por_leer({h: b for h, b in corregidas.items() if h in presentes})
    for sobra in partes.keys() - sueltas.keys():
        del partes[sobra]
    faltan = {k: e for k, e in sueltas.items() if k not in partes}
    trozos = [trocear([visibles[i] for i in s.trazos]) for s in nuevas]
    trozos += [trocear(e.trazos) for e in faltan.values()]
    corregidas = {h: correcciones.actualizar(b, conocidas.get(h, b)) for h, b in corregidas.items()}
    vistas = [b for h, b in {**conocidas, **corregidas}.items() if h in presentes and releer]
    vacios = dict(enumerate(map(correcciones.sin_leer, vistas)))
    vacios = {recuadros.forma(e.trazos): e for suyos in vacios.values() for e in suyos}
    trozos += [trocear(e.trazos) for e in vacios.values()]
    leidas = leer(trozos) if trozos else []
    recien = {s.huella: _montar(filas) for s, filas in zip(nuevas, leidas[: len(nuevas)], strict=True)}
    partes |= {
        k: _montar_parte(filas)
        for k, filas in zip(faltan, leidas[len(nuevas) : len(nuevas) + len(faltan)], strict=True)
    }
    partes |= {k: correcciones.unir(b) for k, b in partes.items()}  # también lo leído antes de saber unirlo
    otra_vez = zip(vacios, leidas[len(nuevas) + len(faltan) :], strict=True)
    relleno = {k: correcciones.unir(_montar_parte(filas)) for k, filas in otra_vez}
    conocidas = {h: _reevaluar(correcciones.rellenar(b, relleno)) for h, b in conocidas.items()}
    corregidas = correcciones.completar(corregidas, partes)
    corregidas = {
        h: correcciones.actualizar(correcciones.rellenar(b, relleno), conocidas.get(h, b))
        for h, b in corregidas.items()
    }
    todas = {**corregidas, **conocidas, **recien}
    por_huella = {
        s.huella: _recolocar(todas[s.huella], [visibles[i] for i in s.trazos]) for s in secciones if s.trazos
    }
    por_huella = correcciones.relacionar(por_huella, corregidas)
    por_huella = _desempatar(por_huella)
    hay_recuadros = any(s.borde for s in secciones)
    con_borde = {
        o: k for o in objetos for k, s in enumerate(secciones) if s.borde and dentro(o.punto, s.caja)
    }
    if len(con_borde) < len(set(objetos)) and (not secciones or secciones[-1].borde):
        secciones.append(recuadros.Seccion((), (0, 0, 0, 0)))
    bloques = []
    for i, s in enumerate(secciones):
        bloque = por_huella.get(s.huella, Bloque(""))
        if s.huella in corregidas:
            bloque = _recolocar(corregidas[s.huella], [visibles[j] for j in s.trazos])
        nombre = FUERA if hay_recuadros and not s.borde else bloque.nombre or f"Sección {i + 1}"
        # lo que no está en ningún recuadro va en la última sección, la de lo escrito fuera
        suyos = [o for o in objetos if con_borde.get(o, len(secciones) - 1) == i]
        bloques.append(replace(bloque, nombre=nombre, renglones=_intercalar(bloque.renglones, suyos)))
    de_cada_una = [[visibles[i] for i in s.trazos] for s in secciones]
    return resaltar(bloques, marcador, de_cada_una), por_huella


def _tachado_sin_leer(bloque: Bloque) -> bool:
    """Si tiene tachada una parte larga y la lectura no lo refleja: hay que leerlo otra vez."""
    return any(correcciones.tachado_sin_leer(e) for r in bloque.renglones for e in r.elementos)


def _tachado_cortado(bloque: Bloque, trazos: Sequence[Trazo]) -> list[set[int]]:
    """Lo que una raya larga tacha y se leyó a trozos: la posición de esas expresiones en el recuadro."""
    if not tacha_mucho([t.puntos for t in trazos], [t.color for t in trazos]):
        return []
    en_su_sitio = _recolocar(bloque, trazos)
    suyos = [set(map(_sitio, e.trazos)) for r in en_su_sitio.renglones for e in r.elementos]
    cortados = []
    for p in (p for fila in trocear(trazos) for p in fila if p.rayas):
        if tacha_mucho([t.puntos for t in p.trazos], [t.color for t in p.trazos]):
            sitios = set(map(_sitio, p.trazos))
            rotos = {k for k, s in enumerate(suyos) if s & sitios}
            if len(rotos) > 1:
                cortados.append(rotos)
    return cortados


def _sitio(t: Trazo) -> tuple[int, ...]:
    return (len(t.puntos), *(round(v) for v in t.caja))


def _reevaluar(bloque: Bloque) -> Bloque:
    """Lo guardado, con las reglas de ahora: deja de dudar de lo que se imprime igual en las dos lecturas."""

    def mirar(e: Elemento) -> Elemento:
        if e.revisado or e.tipo == DIBUJO or not e.texto:
            return e
        e = replace(e, texto=arreglar(e.tipo, e.texto))
        return replace(e, confianza=1.0, otra="") if reevaluar(e.tipo, e.texto, e.otra) else e

    filas = (replace(r, elementos=tuple(map(mirar, r.elementos))) for r in bloque.renglones)
    return replace(bloque, renglones=tuple(filas))


def _desempatar(secciones: Mapping[str, Bloque]) -> dict[str, Bloque]:
    """«v» o «V»: se decide por cómo está en el resto de la página, si siempre es la misma."""
    todos = [e for b in secciones.values() for r in b.renglones for e in r.elementos if e.tipo != DIBUJO]
    vistas: Counter[str] = Counter()
    for e in todos:
        if e.confianza > EN_DUDA:
            vistas += letras(e.tipo, e.texto)

    def decidir(e: Elemento) -> Elemento:
        buena = "" if e.revisado else por_el_tamano(e.tipo, e.texto, e.otra, vistas)
        return replace(e, texto=buena, confianza=1.0, otra="") if buena else e

    def con(b: Bloque) -> Bloque:
        filas = (replace(r, elementos=tuple(map(decidir, r.elementos))) for r in b.renglones)
        return replace(b, renglones=tuple(filas))

    return {h: con(b) for h, b in secciones.items()}


def _recolocar(bloque: Bloque, trazos: Sequence[Trazo]) -> Bloque:
    """Si el recuadro se ha movido, lo guardado se lleva a donde está ahora."""
    guardado = next((t for r in bloque.renglones for e in r.elementos for t in e.trazos), None)
    if guardado is None or guardado in trazos:
        return bloque
    ahora = next((t for t in trazos if recuadros.forma([t]) == recuadros.forma([guardado])), None)
    if ahora is None:
        return bloque
    dx, dy = (a - b for a, b in zip(ahora.caja[:2], guardado.caja[:2], strict=True))

    def mover(e: Elemento) -> Elemento:
        movidos = (replace(t, puntos=tuple((x + dx, y + dy) for x, y in t.puntos)) for t in e.trazos)
        return replace(e, trazos=tuple(movidos))

    filas = (replace(r, elementos=tuple(map(mover, r.elementos))) for r in bloque.renglones)
    return replace(bloque, renglones=tuple(filas))


def _dibujado_encima(
    trazos: Sequence[Trazo], objetos: Sequence[Objeto], marcador: Sequence[Trazo] = ()
) -> tuple[list[Trazo], list[Objeto]]:
    """La tinta que cae entera dentro de una imagen se queda dibujada sobre ella: leerla la separaría."""
    quedan = list(trazos)
    salida = []
    for o in objetos:
        partes = []
        for p in o.partes:
            if isinstance(p, Imagen) and p.caja:
                encima = [t for t in quedan if dentro(t.caja[:2], p.caja) and dentro(t.caja[2:], p.caja)]
                quedan = [t for t in quedan if t not in encima]
                p = replace(p, trazos=tuple(encima), marcas=sobre_imagenes(marcador, p.caja))
            partes.append(p)
        salida.append(replace(o, partes=tuple(partes)))
    return quedan, salida


def _intercalar(renglones: Sequence[Renglon], objetos: Sequence[Objeto]) -> tuple[Renglon, ...]:
    """Cada cosa tecleada, delante del primer renglón escrito que queda por debajo de ella."""
    salida = list(renglones)
    for o in sorted(objetos, key=lambda o: (o.y, o.x), reverse=True):
        k = next((k for k, r in enumerate(salida) if _altura(r) > o.y), len(salida))
        # una letra de apartado que se quedó sola va con lo que la sigue
        while 0 < k < len(salida) and _altura(salida[k - 1]) == _SIN_ALTURA and not salida[k - 1].tecleado:
            k -= 1
        salida.insert(k, Renglon((), tecleado=o.partes))
    return tuple(salida)


_SIN_ALTURA = -float("inf")


def _altura(r: Renglon) -> float:
    trazos = [t for e in r.elementos for t in e.trazos]
    if not trazos:
        return _SIN_ALTURA
    _, y0, _, y1 = caja_de(trazos)
    return (y0 + y1) / 2


def trocear(trazos: Sequence[Trazo]) -> list[list[Pieza]]:
    """Los trozos de un ejercicio, por renglones. Cada raya que tacha va con lo que tacha."""
    limpieza = limpiar([t.puntos for t in trazos], [t.color for t in trazos])
    quedan = [i for i in range(len(trazos)) if i not in limpieza.quitar]
    if not quedan:  # todo se ha tomado por tachado: mejor enseñarlo tal cual
        limpieza, quedan = limpiar([]), list(range(len(trazos)))
    altura = altura_letra([trazos[i] for i in quedan])
    grupos = [
        [p for e in renglon for p in _apartar_dibujo(trazos, [quedan[i] for i in e], altura)]
        for renglon in renglones.separar([trazos[i] for i in quedan])
    ]
    _reubicar(trazos, [g for fila in grupos for g in fila], altura)
    filas = []
    puestas: set[int] = set()
    for renglon in _unir_tachados(grupos, limpieza.rayas.values()):
        fila = []
        for suyos in renglon:
            rayas = {r for r, t in limpieza.rayas.items() if suyos & set(t)} - puestas
            puestas |= rayas
            orden = sorted(suyos | rayas)
            tachan = frozenset(k for k, i in enumerate(orden) if i in rayas)
            fila.append(Pieza(tuple(trazos[i] for i in orden), tachan))
        filas.append(fila)
    return filas


def _unir_tachados(
    filas: Sequence[list[set[int]]], tachados: Iterable[tuple[int, ...]]
) -> list[list[set[int]]]:
    """Lo que una misma raya tacha en un renglón va en un solo trozo, para que se vea tachado entero."""
    salida = [list(f) for f in filas]
    for bajo in map(set, tachados):
        for fila in salida:
            suyos = [g for g in fila if g & bajo]
            if len(suyos) > 1:
                donde = fila.index(suyos[0])
                fila[:] = [g for g in fila if g not in suyos]
                fila.insert(donde, set().union(*suyos))
    return salida


PARTE_MIN = 8  # trazos; menos es un signo o un nombre que sigue con lo que tiene al lado


def _reubicar(trazos: Sequence[Trazo], grupos: Sequence[set[int]], altura: float) -> None:
    """Una parte suelta de un trozo que cae entera dentro del recuadro de otro pasa a ese otro.

    El lector solo sabe de quién es la tinta por el recuadro que la rodea: si no, se la deja sin leer.
    """
    justas = [caja_de([trazos[i] for i in g]) for g in grupos]
    m = altura / 2  # una raya encima de una letra puede asomar
    cajas = [(x0 - m, y0 - m, x1 + m, y1 + m) for x0, y0, x1, y1 in justas]
    con_dibujo = [es_dibujo([trazos[i] for i in g], altura) for g in grupos]
    for k, grupo in enumerate(grupos):
        for parte in _sueltas(trazos, grupo, altura):
            if len(parte) < PARTE_MIN:
                continue
            x0, y0, x1, y1 = caja_de([trazos[i] for i in parte])
            for j, caja in enumerate(cajas):
                if j != k and not con_dibujo[j] and dentro((x0, y0), caja) and dentro((x1, y1), caja):
                    grupo -= parte
                    grupos[j].update(parte)
                    break


def _sueltas(trazos: Sequence[Trazo], grupo: set[int], altura: float) -> list[set[int]]:
    """Las partes de un trozo separadas por un hueco del ancho de una letra. Si no hay huecos, ninguna."""
    partes: list[set[int]] = []
    fin = -float("inf")
    for i in sorted(grupo, key=lambda i: trazos[i].caja[0]):
        if trazos[i].caja[0] - fin > altura:
            partes.append(set())
        partes[-1].add(i)
        fin = max(fin, trazos[i].caja[2])
    return partes if len(partes) > 1 else []


def _apartar_dibujo(trazos: Sequence[Trazo], suyos: Sequence[int], altura: float) -> list[set[int]]:
    """Si hay un dibujo, lo que tiene a cada lado va en su propio trozo. Claude vuelve a unir lo que toque."""
    grandes = [trazos[i] for i in suyos if es_dibujo([trazos[i]], altura)]
    if not grandes:
        return [set(suyos)]
    x0, _, x1, _ = caja_de(grandes)
    partes: list[set[int]] = [set(), set(), set()]
    for i in suyos:
        x = trazos[i].centro[0]
        partes[0 if x < x0 else 2 if x > x1 else 1].add(i)
    return [p for p in partes if p]


def _montar(filas: Sequence[Sequence[Leida]]) -> Bloque:
    nombre = ""
    salida = []
    for k, fila in enumerate(filas):
        elementos: list[Elemento] = []
        apartado = ""
        for j, leida in enumerate(fila):
            if leida.texto is None:
                elementos.append(_elemento(leida))
                continue
            texto = leida.texto.texto
            if j == k == 0:
                nombre, texto = separar_nombre(texto)
                if nombre and not texto:
                    continue
            if not elementos and not apartado:
                apartado, texto = separar_apartado(texto)
                if apartado and not texto:
                    continue
            elementos.append(replace(_elemento(leida), texto=texto))
        if elementos or apartado:
            salida.append(Renglon(tuple(elementos), apartado))
    return Bloque(nombre, tuple(salida))


def _elemento(leida: Leida) -> Elemento:
    if leida.texto is None:
        return Elemento(FORMULA, confianza=0.0, trazos=leida.trazos)
    confianza = 1.0 if leida.segura else EN_DUDA
    return Elemento(leida.texto.tipo, leida.texto.texto, confianza, leida.trazos, leida.otra, leida.color)


def _montar_parte(filas: Sequence[Sequence[Leida]]) -> Bloque:
    """Lo que acompañaba a un dibujo. Era una sola expresión: un texto en varias líneas sigue siendo uno."""
    salida: list[Elemento] = []
    for e in (_elemento(leida) for fila in filas for leida in fila):
        antes = salida[-1] if salida else None
        if antes and antes.tipo == e.tipo == FRASE and antes.color == e.color:
            otra = f"{antes.otra or antes.texto} {e.otra or e.texto}" if antes.otra or e.otra else ""
            salida[-1] = replace(
                antes,
                texto=f"{antes.texto} {e.texto}",
                confianza=min(antes.confianza, e.confianza),
                trazos=antes.trazos + e.trazos,
                otra=otra,
            )
        else:
            salida.append(e)
    return Bloque("", (Renglon(tuple(salida)),))
