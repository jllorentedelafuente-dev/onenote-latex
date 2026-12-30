import io
import shutil
import tempfile
from pathlib import Path

import pytest
from notas_inventadas import png
from PIL import Image
from test_pagina import equis, lector, marco

from onenote_latex import documento
from onenote_latex.documento import Bloque, compilar, generar
from onenote_latex.graph import ClienteGraph, ErrorGraph
from onenote_latex.pagina import FUERA, convertir
from onenote_latex.tecleado import (
    PX,
    SIN_IMAGEN,
    Aviso,
    Imagen,
    Objeto,
    Parrafo,
    Tabla,
    leer,
    preparar,
    rehacer,
)
from onenote_latex.texto import componer, escapar
from onenote_latex.tinta import Trazo

con_latex = pytest.mark.skipif(
    not shutil.which("docker" if documento.en_github() else "pdflatex"), reason="necesita pdflatex"
)


def pagina(dentro, x=48, y=120):
    estilo = f"position:absolute;left:{x}px;top:{y}px;width:624px"
    return f'<head><title>T</title></head><body><div style="{estilo}">{dentro}</div></body>'.encode()


def textos(partes):
    return ["".join(t.texto for t in p.tramos) for p in partes]


def test_lee_los_parrafos_con_su_estilo_y_su_sitio():
    [o] = leer(
        pagina(
            '<h1>Tema</h1><p>\n Una <span style="font-weight:bold;color:#1e4e79">carga</span>'
            " H<sub>2</sub>O</p><br/><p>dos<br/>líneas<br/></p>"
        )
    )
    assert (o.x, o.y) == (48 * PX, 120 * PX)
    assert textos(o.partes) == ["Tema", "Una carga H2O", "", "dos\nlíneas"]
    assert o.partes[0].tramos[0].negrita
    carga, dos = o.partes[1].tramos[1], o.partes[1].tramos[3]
    assert (carga.negrita, carga.color, dos.altura) == (True, "1E4E79", "sub")


def test_un_toque_sin_querer_y_el_titulo_no_cuentan():
    assert leer(pagina("<br />")) == ()
    assert leer(b"") == ()


def test_listas_anidadas_y_numeradas():
    [o] = leer(
        pagina(
            '<ol><li>uno<ul><li>punto</li></ul></li><li style="list-style-type:lower-alpha">dos</li>'
            '<li value="9" style="list-style-type:upper-roman">nueve</li></ol><p>fin</p>'
        )
    )
    assert [(p.nivel, p.marca) for p in o.partes] == [(1, "1."), (2, "•"), (1, "b."), (1, "IX."), (0, "")]


def test_tablas_y_lo_que_llevan_dentro():
    [o] = leer(
        pagina(
            "<table><tr><td>a</td><td><p>b</p><p>c</p></td></tr>"
            '<tr><td><table><tr><td>d</td></tr></table></td><td><img src="u"/></td></tr></table><p>e</p>'
        )
    )
    tabla, imagen, parrafo = o.partes
    assert [[textos(c) for c in f] for f in tabla.filas] == [[["a"], ["b", "c"]], [["d"], []]]
    assert isinstance(imagen, Imagen) and imagen.origen is None and textos([parrafo]) == ["e"]


def test_lo_que_no_se_puede_imprimir_se_dice():
    [o] = leer(pagina('<object data-attachment="t.pdf" data="u"/><p>x <math><mi>y</mi></math></p>'))
    assert [p.texto for p in o.partes if isinstance(p, Aviso)] == [
        "Archivo adjunto: t.pdf",
        "Ecuación tecleada que no se ha podido incluir",
    ]


def test_solo_se_sabe_donde_esta_una_imagen_si_no_tiene_nada_encima():
    foto = '<img src="chica" data-fullres-src="grande" width="100" height="50"/>'
    [sola], [debajo] = leer(pagina(foto)), leer(pagina(f"<p>a</p>{foto}"))
    assert sola.partes[0].urls == ("grande", "chica")
    assert sola.partes[0].caja == pytest.approx((48 * PX, 120 * PX, 148 * PX, 170 * PX))
    assert debajo.partes[1].caja is None


# --- imágenes


def test_la_imagen_se_rehace_sin_sus_datos_ocultos():
    exif = Image.Exif()
    exif[0x010E] = "SECRETO"
    exif[0x0112] = 6  # girada
    datos, extension, medidas = rehacer(png(3000, 600, "JPEG", exif=exif))
    assert b"SECRETO" not in datos and extension == "jpg" and medidas == (600, 3000)
    assert Image.open(io.BytesIO(datos)).size == (480, 2400)


@pytest.mark.parametrize("malo", [b"", b"%PDF-1.4", b"%!PS-Adobe", png()[:60], png(20000, 4000, modo="1")])
def test_rechaza_lo_que_no_es_una_imagen(malo):
    with pytest.raises(ValueError):
        rehacer(malo)


def test_si_falla_la_grande_prueba_la_pequena():
    foto = [Objeto(0, 0, (Imagen(("grande", "chica")),))]
    [o], archivos = preparar(foto, lambda u: png() if u == "chica" else b"nada")
    assert (o.partes[0].archivo, list(archivos)) == ("imagen1.png", ["imagen1.png"])
    assert o.partes[0].ancho == pytest.approx(50 * PX)

    def falla(estado):
        def bajar(_):
            raise ErrorGraph(estado)

        return bajar

    [o], archivos = preparar(foto, falla(404))
    assert o.partes == (Aviso(SIN_IMAGEN),) and not archivos
    with pytest.raises(ErrorGraph):
        preparar(foto, falla(503))


@pytest.mark.parametrize(
    "url",
    [
        "https://malo.example/v1.0/me/onenote/resources/1/$value",
        "https://graph.microsoft.com/v1.0/me/messages",
        "https://graph.microsoft.com/v1.0/me/onenote/resources/../../messages/$value",
        "file:///C:/secreto",
    ],
)
def test_solo_se_bajan_imagenes_de_onenote(url):
    with pytest.raises(ValueError):
        ClienteGraph("t", object()).recurso(url)


# --- colocación


def texto(x, y, t="tecleado"):
    return leer(pagina(f"<p>{t}</p>", x / PX, y / PX))[0]


def orden(bloque):
    return [
        r.tecleado and textos(r.tecleado)[0] or r.apartado or r.elementos[0].texto for r in bloque.renglones
    ]


def test_lo_tecleado_va_en_su_recuadro_y_a_su_altura():
    tinta = marco(0, 0) + equis(300, 300) + equis(300, 1800) + marco(0, 4000) + equis(300, 4300)
    objetos = [texto(300, 1000), texto(300, 5200, "abajo"), texto(300, 9000, "suelto")]
    bloques, _ = convertir(tinta, lector("x", "y", "z"), objetos=objetos)
    assert [orden(b) for b in bloques] == [["x", "tecleado", "y"], ["z", "abajo"], ["suelto"]]
    assert bloques[2].nombre == FUERA


def test_no_separa_una_letra_de_apartado_de_su_contenido():
    tinta = equis(300, 300) + equis(300, 3000) + equis(300, 4500)
    bloques, _ = convertir(tinta, lector("x", "b)", "y"), objetos=[texto(300, 2000)])
    assert orden(bloques[0]) == ["x", "tecleado", "b", "y"]


def test_un_recuadro_con_solo_texto_es_una_seccion():
    tinta = marco(0, 0) + marco(0, 4000) + equis(300, 4300)
    bloques, guardadas = convertir(tinta, lector("z"), objetos=[texto(300, 300)])
    assert [orden(b) for b in bloques] == [["tecleado"], ["z"]]
    assert "" not in guardadas


def test_lo_dibujado_sobre_una_imagen_se_queda_en_ella():
    foto = Objeto(0, 0, (Imagen(("u",), 5000, 3000, (0, 0), "imagen1.png"),))
    # el recuadro que la rodea no es un dibujo suyo
    tinta = marco(-300, -300, 9000, 6000) + equis(1000, 1000) + equis(1000, 4000)
    [bloque], _ = convertir(tinta, lector("x"), objetos=[foto])
    assert orden_tipos(bloque) == ["tecleado", "x"]
    assert len(bloque.renglones[0].tecleado[0].trazos) == 2


def orden_tipos(bloque):
    return ["tecleado" if r.tecleado else r.elementos[0].texto for r in bloque.renglones]


# --- LaTeX


def test_todo_caracter_se_escapa_o_se_ve():
    assert escapar(r"\input{a}") == r"\textbackslash{}input\{a\}"
    assert escapar("α→β") == r"\ensuremath{\alpha}\ensuremath{\rightarrow}\ensuremath{\beta}"
    assert escapar("n\u0303 xⁿ \u200b") == r"ñ x\textsuperscript{n} "
    assert escapar("😀") == r"\ensuremath{\square}"
    assert escapar("a--b") == "a-{}-b"


def avisos_latex(tex, imagenes):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        for nombre, datos in imagenes.items():
            (Path(d) / nombre).write_bytes(datos)
        registro = documento._pdflatex(tex, Path(d))
    return [x for x in registro.splitlines() if x.startswith("!") or "Overfull" in x or "undefined" in x]


RARO = "".join(
    map(chr, [*range(0x20, 0x7F), *range(0xA0, 0x250), *range(0x370, 0x400), *range(0x2000, 0x2300)])
)
LARGO = "palabras corrientes que llenan la línea de sobra y obligan a seguir en la siguiente, " * 3


@con_latex
def test_nada_tecleado_rompe_el_pdf_ni_se_sale_de_la_hoja():
    seguro = RARO.replace("&", "&amp;").replace("<", "&lt;")
    raros = "".join(f"<p>{seguro[i : i + 40]}</p>" for i in range(0, len(seguro), 40))
    partes = [
        f"<h1>{LARGO}</h1><p><u>{LARGO}</u> <strike>{LARGO}</strike></p>",
        f"<p>https://ejemplo.example/{'direccion/' * 30}</p>",
        f"<ol><li>{LARGO}<ul><li>{LARGO}</li></ul></li></ol>",
        f"<table><tr><td>corta</td><td>{LARGO}</td><td>{'x' * 80}</td></tr><tr><td>1</td></tr></table>",
        "<table>" + "<tr><td>fila</td><td>dato</td></tr>" * 70 + "</table>",
        f'<object data-attachment="{"nombre_largo_" * 12}.pdf"/>',
        raros,
    ]
    ancha = Imagen(("u",), 30000, 9000, (0, 0), "imagen1.png", (Trazo(((0, 0), (30000, 9000)), "#FF0000"),))
    alta = Imagen(("u",), 9000, 60000, None, "imagen1.png")
    [o] = leer(pagina("".join(partes)))
    assert sum(isinstance(p, Tabla) for p in o.partes) == 2
    for apartado in ("", "a"):
        filas = (documento.Renglon((), apartado),) if apartado else ()
        filas += (documento.Renglon((), tecleado=(*o.partes, ancha, alta)),)
        assert avisos_latex(generar("T", "", [Bloque("P", filas)]), {"imagen1.png": png()}) == []


@con_latex
def test_una_pagina_mixta_incluye_lo_escrito_y_lo_tecleado():
    objetos, imagenes = preparar(
        leer(pagina('<p>Enunciado</p><img src="u" width="80" height="40"/>')), lambda _: png()
    )
    bloques, _ = convertir(equis(300, 9000), lector("x=1"), objetos=objetos)
    tex = generar("T", "", documento.sustituir_rotas(bloques))
    assert "Enunciado" in tex and r"x=\nobreak 1" in tex and "includegraphics" in tex
    assert b"/Image" in compilar(tex, imagenes)


def test_dentro_de_un_apartado_va_sangrado():
    p = Parrafo(leer(pagina("<p>a</p>"))[0].partes[0].tramos)
    assert r"\leftskip=0.8cm" in componer([p], True) and r"\leftskip=0cm" in componer([p], False)
