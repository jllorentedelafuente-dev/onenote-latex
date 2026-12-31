import io
import math
import struct
import zipfile

import pytest
from cuadernos_inventados import (
    AMARILLO,
    AZUL,
    BLANCO,
    boligrafo,
    cuaderno,
    imagen,
    lapiz,
    m,
    pagina_id,
    pluma,
    punto,
    registros,
    texto,
    tinta,
    trazo,
)
from notas_inventadas import formula, letra, recuadro

from onenote_latex import goodnotes, recuadros
from onenote_latex.goodnotes import Cuaderno, ErrorGoodNotes, U, descomprimir
from onenote_latex.tecleado import Aviso, Imagen, Papel, Parrafo, Tramo
from onenote_latex.tinta import caja_de

FORMA = letra(1000, 2000)[0]


def abrir(*elementos, **opciones):
    c = Cuaderno(cuaderno({1: elementos}, **opciones))
    return c.contenido(c.hojas[0])


def cerca(trazo_, puntos, margen=1.0):
    x0, y0, x1, y1 = trazo_.caja
    a0, b0 = map(min, zip(*puntos, strict=True))
    a1, b1 = map(max, zip(*puntos, strict=True))
    return all(abs(p - q) <= margen for p, q in ((x0, a0), (y0, b0), (x1, a1), (y1, b1)))


def test_paginas_en_su_orden_y_con_su_tinta():
    c = Cuaderno(cuaderno({7: tinta(letra(0, 0)), 2: tinta(formula(0, 0)), 5: []}, titulo="Uno", cambio=50.0))
    assert (c.titulo, c.id, c.cambio) == ("Uno", "CUADERNO-1", 50.0)
    assert [h.id for h in c.hojas] == [pagina_id(7), pagina_id(2), pagina_id(5)]
    assert [len(c.contenido(h).trazos) for h in c.hojas] == [1, len(formula(0, 0)), 0]


@pytest.mark.parametrize("forma", [boligrafo, pluma, lambda p: pluma(p, inclinada=True), lapiz])
def test_todos_los_lapices_quedan_en_su_sitio(forma):
    (t,) = abrir(trazo(forma(FORMA), AZUL)).trazos
    assert cerca(t, FORMA)
    assert t.color == "#007AFF"
    assert 20 < t.grosor < 45


def test_un_trazo_borrado_a_medias_son_dos():
    a, b = FORMA[:4], FORMA[10:14]
    p = [(x / U, y / U) for x, y in (*a, *b)]
    curvas = [v for k in (0, 1, 2, 4, 5, 6) for v in (*p[k], *p[k + 1])]
    cuerpo = struct.pack("<Hf", 2, 1.5) + struct.pack("<I8H", 8, 0, 1, 1, 1, 0, 1, 1, 1)
    cuerpo += (
        struct.pack("<I4f", 2, *p[0], *p[4]) + struct.pack("<I24f", 6, *curvas) + struct.pack("<HI", 1, 0)
    )
    from cuadernos_inventados import plantilla

    uno, otro = abrir(trazo(plantilla("vuA(v)A(S(uu))A(S(uuuu))vA(f)", cuerpo))).trazos
    assert cerca(uno, a) and cerca(otro, b)


def test_lo_movido_con_el_lazo_y_lo_borrado():
    movido, fijo = trazo(boligrafo(FORMA), movido=(500, -300)), trazo(boligrafo(FORMA))
    c = abrir((fijo,), movido)
    assert len(c.trazos) == 1
    assert cerca(c.trazos[0], [(x + 500, y - 300) for x, y in FORMA])


def test_herramienta_de_formas():
    vacio = boligrafo([(0, 0)])
    raya = {1: {1: punto(10, 20)}, 15: 1.5}
    raya[1] = m([(1, punto(10, 20)), (1, punto(60, 20))])
    curva = {2: {1: punto(0, 0), 2: punto(50, 20), 3: punto(100, 0)}, 15: 1.5}
    caja = {3: {1: punto(100, 100), 2: punto(80, 40)}, 15: 1.5}
    elipse = {4: {1: punto(100, 100), 2: punto(30, 10), 3: math.pi / 2}, 15: 1.5}
    r, c, q, e = abrir(*(trazo(vacio, figura=f) for f in (raya, curva, caja, elipse))).trazos
    assert cerca(r, [(10 * U, 20 * U), (60 * U, 20 * U)])
    assert cerca(c, [(0, 0), (100 * U, 20 * U)])  # pasa por el punto del medio
    assert cerca(q, [(60 * U, 80 * U), (140 * U, 120 * U)])
    assert cerca(e, [(90 * U, 70 * U), (110 * U, 130 * U)], 3)


def test_un_recuadro_separa_ejercicios():
    lados = {3: {1: punto(250, 90), 2: punto(460, 150)}, 15: 1.5}
    otro = {3: {1: punto(250, 290), 2: punto(460, 150)}, 15: 1.5}
    vacio = boligrafo([(0, 0)])
    dentro = tinta(formula(1500, 1500)), tinta(formula(1500, 5400))
    c = abrir(trazo(vacio, figura=lados), *dentro[0], trazo(vacio, figura=otro), *dentro[1])
    assert [bool(s.borde) for s in recuadros.separar(c.trazos)] == [True, True]
    a_mano = abrir(*tinta(recuadro(0, 0, 9000, 3000)), *tinta(formula(500, 1000)))
    assert [bool(s.borde) for s in recuadros.separar(a_mano.trazos)] == [True]


def test_papel_oscuro_se_pasa_a_papel_blanco():
    trazos = abrir(
        *tinta(formula(0, 0), BLANCO), *tinta(letra(0, 900), AZUL), *tinta(letra(0, 1800), AMARILLO)
    )
    colores = [t.color for t in trazos.trazos]
    assert colores[0] == "#000000" and colores[-2] == "#007AFF"
    assert goodnotes._luz(colores[-1]) <= 0.5 and colores[-1] != "#000000"  # sigue siendo amarillo
    # casi todo en azul: lo dice el papel
    c = abrir(*tinta(formula(0, 0), AZUL), *tinta(letra(0, 900), BLANCO), oscuro=True)
    assert {t.color for t in c.trazos} == {"#007AFF", "#000000"}
    # en papel blanco, lo blanco es corrector: no se ve
    c = abrir(*tinta(formula(0, 0)), *tinta(letra(0, 900), BLANCO))
    assert [t.visible for t in c.trazos] == [True] * len(formula(0, 0)) + [False]


def test_el_fluorescente_no_es_escritura():
    encima = trazo(boligrafo(letra(0, 0)[0], 24), AMARILLO, fluorescente=True)
    c = abrir(*tinta(letra(0, 0)), encima)
    assert (len(c.trazos), len(c.marcador)) == (1, 1)


def test_salvo_si_se_escribe_con_el():
    aparte = trazo(boligrafo(FORMA, 24), AMARILLO, fluorescente=True)
    c = abrir(*tinta(letra(0, 0)), aparte, *tinta(letra(0, 5000)))
    assert (len(c.trazos), c.marcador) == (3, [])
    assert cerca(c.trazos[1], FORMA)  # en su orden
    assert goodnotes._luz(c.trazos[1].color) <= 0.5  # y se puede leer sobre blanco
    # en una hoja impresa puede estar resaltando lo que hay debajo
    c = abrir(*tinta(letra(0, 0)), aparte, adjuntos={"PAPEL": b"/Font "})
    assert (len(c.trazos), len(c.marcador)) == (1, 1)


def test_texto_tecleado_y_notas():
    negrita, rojo = {60: (1 << 64) - 30}, {3: {1: 0.9, 4: 1.0}}
    c = abrir(
        *tinta(letra(0, 0)),
        texto(1000, 2000, ("Uno ", {}, {}), ("dos", negrita, {}), ("\nTres", rojo, {4: 2})),
        texto(0, 5000, ("Nota", {}, {}), campo=31),
        texto(0, 6000, ("  \n", {}, {})),
    )
    a, b = c.objetos
    assert (round(a.x), round(a.y)) == (1000, 2000)
    assert a.partes[0] == Parrafo((Tramo("Uno "), Tramo("dos", negrita=True)))
    assert a.partes[1] == Parrafo((Tramo("Tres", color="E50000"),), 1, "•")
    assert b.partes == (Parrafo((Tramo("Nota"),)),)


def test_imagenes():
    datos = cuaderno(
        {
            1: [
                imagen("FOTO", 100, 200, 3000, 2000),
                imagen("X", 0, 0, 100, 100, 3),
                imagen("F", 0, 0, 9, 9, giro=0.5),
            ]
        },
        adjuntos={"FOTO": b"datos"},
    )
    c = Cuaderno(datos)
    foto, pegatina, girada = (o.partes[0] for o in c.contenido(c.hojas[0]).objetos)
    assert isinstance(foto, Imagen) and [round(v) for v in foto.caja] == [100, 200, 3100, 2200]
    assert c.adjunto(foto.urls[0]) == b"datos"
    assert isinstance(pegatina, Aviso) and isinstance(girada, Aviso)
    with pytest.raises(ErrorGoodNotes):
        c.adjunto("../otra")


def test_lo_desconocido_se_dice():
    (o,) = abrir(*tinta(letra(0, 0)), {99: {1: "q"}}).objetos
    assert isinstance(o.partes[0], Aviso)


@pytest.mark.parametrize(
    ("papel", "impreso"),
    [
        (b"%PDF 1 0 obj /ProcSet[/ImageB]", False),
        (b"%PDF /Font <<", True),
        (b"%PDF /Subtype /Image", True),  # un escaneo
    ],
)
def test_reconoce_la_hoja_impresa(papel, impreso):
    c = abrir(*tinta(letra(0, 0)), adjuntos={"PAPEL": papel}, hoja=3)
    assert c.papel == (Papel("PAPEL", 3, 21000, 29700) if impreso else None)


def test_lz4_con_repeticiones():
    bloque = (
        bytes([0x35]) + b"abc" + bytes([3, 0]) + bytes([0x10]) + b"!"
    )  # abc, nueve letras más repetidas, !
    datos = (
        b"bv41" + struct.pack("<II", 13, len(bloque)) + bloque + b"bv4-" + struct.pack("<I", 2) + b"??bv4$"
    )
    assert descomprimir(datos) == b"abcabcabcabc!??"


def zip_con(**archivos):
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w") as z:
        for nombre, datos in archivos.items():
            z.writestr(nombre.replace("__", "."), datos)
    return salida.getvalue()


@pytest.mark.parametrize(
    "datos",
    [
        b"",
        b"SENUELO",
        zip_con(otro=b""),
        zip_con(index__events__pb=b"\xff" * 30),
        zip_con(index__events__pb=registros(m({1: "sin cuaderno", 54: {1: "x"}}))),
        cuaderno({1: tinta(letra(0, 0))})[:400],
    ],
)
def test_un_archivo_danado_da_su_error_y_no_ensena_nada(datos):
    with pytest.raises(ErrorGoodNotes) as error:
        Cuaderno(datos)
    assert "SENUELO" not in str(error.value) and error.value.__cause__ is None


def test_un_trazo_danado_da_su_error():
    for forma in (
        b"bv41",
        b"bv41" + struct.pack("<II", 9, 4) + b"\x05\x01\x00\x00bv4$",
        b"bv4-\xff\xff\xff\xff",
    ):
        with pytest.raises(ErrorGoodNotes):
            abrir(trazo(forma))


def test_no_se_llena_la_memoria(monkeypatch):
    monkeypatch.setattr(goodnotes, "ARCHIVO_MAX", 1000)
    with pytest.raises(ErrorGoodNotes):
        Cuaderno(zip_con(index__events__pb=b"\0" * 5000))


def test_valores_imposibles_no_pasan():
    malos = [(float("nan"), 0), (1e30, 1e30), *FORMA]
    (t,) = abrir(trazo(boligrafo(malos))).trazos
    assert all(math.isfinite(v) for p in t.puntos for v in p)
    assert max(map(abs, caja_de([t]))) < 1e7
