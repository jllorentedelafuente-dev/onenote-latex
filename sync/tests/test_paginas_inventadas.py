"""De la tinta al PDF con páginas inventadas completas."""

import pytest
from paginas_inventadas import PAGINAS, dos_columnas, sin_recuadros

from onenote_latex import documento
from onenote_latex.pagina import convertir
from onenote_latex.tinta import leer


def leida(pagina):
    bloques, _ = convertir(leer(pagina.inkml), pagina.lector)
    return bloques


def contenido(bloques):
    return {
        b.nombre: [(r.apartado, [(e.tipo, e.texto) for e in r.elementos]) for r in b.renglones]
        for b in bloques
    }


def test_dos_columnas_con_todo():
    bloques = leida(dos_columnas())
    rojo = r"y=\textcolor{tintaE71225}{r+2}"
    assert contenido(bloques) == {
        "P5": [("", [("formula", r"\cancel{\pi}a=\cancel{\pi}c")])],
        "P9": [("a", [("formula", rojo)]), ("b", [("formula", "x=4")])],
        "Sección 3": [("", [("formula", r"\frac{a}{b}=2")]), ("", [("dibujo", "")])],
        "P1": [("", [("frase", "para todo $x$")])],
        "P2": [("", [("formula", "z=3")]), ("", [("dibujo", "")])],
        "Fuera de recuadros": [("", [("formula", "x=1")])],
    }
    assert list(contenido(bloques)) == ["P5", "P9", "Sección 3", "P1", "P2", "Fuera de recuadros"]
    esquema, bloque = (bloques[k].renglones[1].elementos[0] for k in (2, 4))
    assert (len(esquema.trazos), len(bloque.trazos)) == (7, 2)  # con sus etiquetas


def test_sin_recuadros_es_una_sola_seccion():
    assert contenido(leida(sin_recuadros())) == {
        "Sección 1": [
            ("", [("frase", "para $x=2$")]),
            ("", [("formula", "y=x+1"), ("formula", "z=y+3")]),
            ("", [("formula", r"x^{\cancel{3}2}=4")]),
        ]
    }


@pytest.mark.parametrize("nombre", PAGINAS)
def test_se_compone_sin_dudas(nombre):
    bloques = documento.sustituir_rotas(leida(PAGINAS[nombre]()))
    assert not any(documento.dudoso(e) for b in bloques for r in b.renglones for e in r.elementos)
    assert documento.compilar(documento.generar(nombre, "", bloques)).startswith(b"%PDF")


def test_el_lector_inventado_nota_un_corte_equivocado():
    """Si no lo notara, las demás pruebas pasarían siempre."""
    pagina = sin_recuadros()
    pagina.expresiones[1].trazos |= pagina.expresiones[0].trazos
    assert "" in [e.texto for b in leida(pagina) for r in b.renglones for e in r.elementos]
