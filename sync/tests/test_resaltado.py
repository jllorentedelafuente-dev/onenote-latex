import re

import pytest
from cuadernos_inventados import pdf
from notas_inventadas import formula, letra, linea, recuadro
from test_documento import con_latex

from onenote_latex import documento
from onenote_latex.documento import Bloque, Elemento, Impresa, Renglon
from onenote_latex.resaltado import escritos, resaltar
from onenote_latex.tecleado import Papel
from onenote_latex.tinta import Trazo

AMARILLO, VERDE = "#FFFF36", "#66F266"


def negro(formas):
    return [Trazo(tuple(p)) for p in formas]


def raya(x0, x1, y, color=AMARILLO, grosor=460.0):
    return Trazo(((x0, y), (x1, y)), color, grosor)


def bloque(*renglones, nombre="Uno"):
    """Cada renglón, una lista de grupos de trazos."""
    return Bloque(
        nombre, tuple(Renglon(tuple(Elemento("formula", "x", 1.0, tuple(g)) for g in r)) for r in renglones)
    )


def marcados(b):
    return [[len(e.marcas) for e in r.elementos] for r in b.renglones]


def de(b):
    return [[t for r in b.renglones for e in r.elementos for t in e.trazos]]


A, B, C = (negro(formula(0, y)) for y in (0, 1000, 2000))
D = negro(letra(5000, 1000))


def test_resalta_solo_lo_que_tiene_debajo():
    b = bloque([A], [B, D], [C])
    x0, y0, x1, y1 = documento.caja_de(B)
    (r,) = resaltar([b], [raya(x0, x1, (y0 + y1) / 2)], de(b))
    assert marcados(r) == [[0], [1, 0], [0]]
    (r,) = resaltar([b], [raya(x0, 5400, (y0 + y1) / 2)], de(b))
    assert marcados(r) == [[0], [1, 1], [0]]


def test_una_sola_palabra_o_una_raya_por_debajo_tambien_cuentan():
    b = bloque([A], [B], [C])
    x0, y0, x1, y1 = documento.caja_de(B)
    trozo = raya(x0, x0 + 50, (y0 + y1) / 2, grosor=200)
    assert marcados(resaltar([b], [trozo], de(b))[0]) == [[0], [1], [0]]
    debajo = raya(x0, x1, y1 + 200, grosor=100)
    assert marcados(resaltar([b], [debajo], de(b))[0]) == [[0], [1], [0]]


def test_el_nombre_del_ejercicio_resaltado():
    b, titulo = bloque([B]), negro(letra(0, 0))
    raya_ = raya(0, 300, 150, VERDE)
    (r,) = resaltar([b], [raya_], [[*titulo, *B]])
    assert (r.marca, marcados(r)) == (VERDE, [[0]])
    assert r"\resalta{marca66F266}{\textbf{Uno}}" in documento.generar("t", "f", [r])


def test_sin_fluorescente_no_cambia_nada():
    b = bloque([A])
    assert resaltar([b], [], de(b)) == [b]


def test_que_se_ha_escrito_con_el_fluorescente():
    def con(formas):
        return [Trazo(tuple(p), AMARILLO, 300.0) for p in formas]

    tinta = negro(formula(0, 0))
    assert escritos(con(formula(0, 9000)), tinta) == set(range(len(formula(0, 9000))))
    assert escritos(con(letra(0, 0)), tinta) == set()  # encima de algo
    assert escritos([raya(0, 4000, 9000)], tinta) == set()  # una raya suelta no dice nada
    assert escritos(con(letra(100, 9000)), tinta, [(0, 8000, 5000, 12000)]) == set()  # sobre una imagen
    assert escritos(con(recuadro(-500, -500, 9000, 3000)), tinta) == {0}  # separa un ejercicio
    assert escritos(con(recuadro(0, 9000, 9000, 3000)), []) == {0}  # sin nada debajo, es un dibujo
    assert escritos(con([linea((0, 0), (10, 0))]), []) == set()


def test_un_texto_resaltado_se_reparte_por_palabras():
    partes = documento._por_palabras(
        r"La \textcolor{tinta0000FF}{luz \uline{muy roja}} es $a b$\ y \unidad{$c d$}."
    )
    assert partes == [
        "La",
        r"\textcolor{tinta0000FF}{luz}",
        r"\textcolor{tinta0000FF}{\uline{muy}}",
        r"\textcolor{tinta0000FF}{\uline{roja}}",
        "es",
        "$a",
        r"b$\ y",
        r"\unidad{$c d$}.",
    ]


@con_latex
def test_se_compone_lo_resaltado():
    larga = "Una frase con muchas palabras y $\\frac{1}{2}$ que no cabe en una sola línea de la hoja " * 2
    textos = [
        ("formula", r"a=\frac{1}{2}\; b=2"),
        ("formula", "a" + "+b" * 90),
        ("frase", larga),
        ("dibujo", ""),
    ]
    marca = (raya(0, 900, 100),)
    b = Bloque("U", tuple(Renglon((Elemento(t, x, 1.0, tuple(A), marcas=marca),)) for t, x in textos))
    assert documento.sustituir_rotas([b]) == [b]
    assert documento.compilar(documento.generar("t", "f", [b]))


@con_latex
def test_la_hoja_impresa_va_delante():
    hoja = documento.extraer_hoja(pdf("Una", "Dos", ("Tres", 90)), 3)
    assert b"/Count 1" in hoja or b"/ObjStm" in hoja
    caja = re.search(rb"/MediaBox\s*\[([^\]]+)\]", hoja)
    if caja:  # girada, queda apaisada
        assert float(caja[1].split()[2]) > float(caja[1].split()[3])
    papel = Papel("P", 3, 29700, 21000)
    tex = documento.generar("t", "f", [bloque([A])], Impresa(papel, "hoja.pdf", A, [raya(0, 900, 100)]))
    assert tex.index("hoja.pdf") < tex.index(r"\textbf{Uno}")
    assert documento.compilar(tex, {"hoja.pdf": hoja})


@con_latex
@pytest.mark.parametrize(
    ("datos", "pagina"), [(pdf("Una"), 2), (b"no es un PDF", 1), (pdf("Una")[:300], 1), (b"", 1)]
)
def test_un_pdf_danado_no_estropea_la_pagina(datos, pagina):
    assert documento.extraer_hoja(datos, pagina) is None
