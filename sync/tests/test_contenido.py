import pytest
from notas_inventadas import formula, inkml, linea

from onenote_latex.contenido import es_dibujo, es_frase, frases, nombre_seccion, separar_apartado
from onenote_latex.tinta import leer


@pytest.mark.parametrize(
    ("latex", "frase"),
    [
        ("p o r s e r p o l i n o m i c a", True),
        ("N 0 e s p t c .", True),
        (r"B 2 \pi r = \mu_0 I_{e n c}", False),
        (r"\begin {array} { c c c } 0 & a \end {array}", False),
        (r"\sin x + \cos y", False),
        ("a r c t a n ( x )", False),
    ],
)
def test_distingue_frases(latex, frase):
    assert es_frase(latex) is frase


def test_apartados_y_nombres():
    assert separar_apartado(r"a ) \oint H = I") == ("a", r"\oint H = I")
    assert separar_apartado("b )") == ("b", "")
    assert separar_apartado(r"a)\ y=2") == ("a", "y=2")
    assert separar_apartado(r"a)\int x") == ("a", r"\int x")
    assert separar_apartado(r"\cdot a) I=2") == ("a", "I=2")
    assert separar_apartado("-a)") == ("", "-a)")
    assert separar_apartado(r"\cdot a)=3") == ("", r"\cdot a)=3")
    assert separar_apartado("f ( a ) = 3") == ("", "f ( a ) = 3")
    assert [nombre_seccion(v) for v in ("P 2 .", "R 3 . 1", "D 1", "x = 1", "v 0")] == [
        "P2",
        "R3.1",
        "D1",
        "",
        "",
    ]


def test_el_punto_mal_leido_no_entra_en_el_nombre():
    assert nombre_seccion("D 1 _") == "D1"
    assert nombre_seccion("D 2 _ { 1 }", 0.36) == "D2" and nombre_seccion("D 2 _ { 1 }", 0.99) == ""


def test_un_trazo_grande_en_las_dos_direcciones_es_un_dibujo():
    assert es_dibujo(leer(inkml([linea((0, 0), (1500, 0), (1500, 1500))])), 300)
    assert not es_dibujo(
        leer(inkml([*formula(0, 0), linea((0, 0), (0, 2000)), linea((0, 0), (3000, 40))])), 300
    )


def test_une_los_trozos_de_una_frase_cortada():
    assert frases(["S e", r"c _ { n } \cup l a", "e n t _ { S }", r"\sqrt { v } = 0"]) == [
        True,
        True,
        True,
        False,
    ]
    assert frases(["x _ { 0 }", "= 0", "a b"]) == [False, False, False]
    assert frases([]) == []
