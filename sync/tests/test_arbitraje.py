from collections import Counter

import pytest

from onenote_latex.arbitraje import SEGURA, Opcion, coinciden, elegir, partida, simbolos

NADA = Counter()


def test_gana_la_suma_de_los_dos_lectores():
    # cada lector prefiere una lectura distinta; la tercera convence a ambos
    r = elegir([Opcion("a+b", -0.1, -9), Opcion("a+6", -9, -0.1), Opcion("a+h", -1, -1)], NADA)
    assert r.texto == "a+h"
    assert r.ventaja == pytest.approx(7.1)


def test_las_formas_iguales_se_juntan():
    r = elegir([Opcion("x_a^b", -3, -3), Opcion("x ^ { b } _ { a }", -1, -1)], NADA)
    assert (r.texto, r.ventaja) == ("x ^ { b } _ { a }", SEGURA)
    assert coinciden("1 / 3", r"\frac{1}{3}")
    assert not coinciden("v", "V")


def test_la_pagina_desempata_entre_letras_parecidas():
    pagina = simbolos([r"\gamma t", r"\gamma m", "x_0"])
    opciones = [Opcion("Yt", -1.0, -1.0), Opcion(r"\gamma t", -1.2, -1.2)]
    assert elegir(opciones, NADA).texto == "Yt"
    assert elegir(opciones, pagina).texto == r"\gamma t"


def test_la_pagina_no_cambia_una_forma_clara_ni_signos():
    pagina = simbolos([r"\gamma t"] * 5)
    assert elegir([Opcion("Yt", -0.1, -0.1), Opcion(r"\gamma t", -9, -9)], pagina).texto == "Yt"
    assert elegir([Opcion("a-b", -1, -1), Opcion("a+b", -1.1, -1.1)], simbolos(["a+b"] * 9)).texto == "a-b"


def test_sin_lecturas():
    with pytest.raises(ValueError):
        elegir([], NADA)


@pytest.mark.parametrize(
    ("antes", "despues", "sale"),
    [
        ("v =", r"\frac { 1 } { 2 }", True),
        ("F ( v )", "= - x", True),
        (r"v = 0 \Rightarrow", "x", True),
        ("v_0 > 0", "x_0 = 0", False),
        ("B", "=x", True),
        ("m=", r"\frac{1}{2}q", True),
        (r"L\Rightarrow", "x", True),
        (r"x \int", "y", False),
        ("a", r"\inf A", False),
        ("a", r"\in A", True),
    ],
)
def test_cortes_junto_a_un_signo(antes, despues, sale):
    assert partida(antes, despues) is sale
