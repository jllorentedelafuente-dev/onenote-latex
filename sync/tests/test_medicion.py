import pytest

from onenote_latex.medicion import (
    distancia,
    evaluar,
    evaluar_pareja,
    evaluar_simbolos,
    fallos,
    palabras_mal,
    tokens,
)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (r"\frac{1}{2}", r"\frac12"),
        (r"x_1^2", r"x^{2}_{1}"),
        (r"\left( a \right)", "(a)"),
        (r"u_\varphi", r"u_{\phi}"),
        (r"\mathrm{d} l", "dl"),
        (r"a \lt b", "a<b"),
        (r"$ {a} + b $", "a+b"),
        (r"\[a+b\]", "a+b"),
        (r"I_{\mathrm{enc}}=0", "I_{enc}=0"),
    ],
)
def test_misma_expresion(a, b):
    assert tokens(a) == tokens(b)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (r"\rho", "p"),
        ("r", r"\Gamma"),
        (r"\frac{a}{b}", "ab"),
        ("a_1", "a^1"),
        ("a_{12}", "a_12"),
        ("B", "b"),
    ],
)
def test_expresiones_distintas(a, b):
    assert tokens(a) != tokens(b)


def test_llaves_rotas_no_fallan():
    assert tokens(r"\frac{a}{b}}") and tokens(r"\frac{a") and tokens("x^") is not None


def test_distancia():
    assert distancia(list("abc"), list("abc")) == 0
    assert distancia(list("abc"), list("axcd")) == 2
    assert distancia([], list("ab")) == 2


def test_resultado_conocido():
    r = evaluar([("a+b", "a+b", 1.0), ("a+b", "a-b", 2.0)])
    assert (r.total, r.aciertos, r.segundos) == (2, 1, 3.0)
    assert r.error_simbolos == pytest.approx(1 / 6)


def test_errores_no_senalados():
    r = evaluar_pareja([("a", "a", "a"), ("a", "b", "b"), ("a", "a", "b"), ("a", "b", "c")])
    assert (r.coinciden, r.errores_no_senalados, r.dudas, r.dudas_con_alguna_correcta) == (2, 1, 2, 1)


def test_primas_y_raices():
    assert tokens("f'(x)") == tokens(r"f ^ { \prime } ( x )")
    assert tokens("f''") == tokens(r"f^{\prime\prime}") != tokens("f'")
    assert tokens(r"\sqrt2") == tokens(r"\sqrt { 2 }")
    assert tokens(r"\sqrt{ab}") != tokens(r"\sqrt{a}b")


def test_una_letra_mal_cuenta_una():
    larga = "a+b+c+d+e"
    r = evaluar_simbolos([(tokens(larga), tokens("a+b+c+d+f"), False), (tokens("x^2"), tokens("x_2"), True)])
    assert (r.total, r.mal, r.mal_sin_aviso) == (11, 2, 1)
    assert r.acierto == pytest.approx(9 / 11)


def test_las_llaves_solo_cuentan_si_cambian_algo():
    assert fallos(tokens("a_{12}"), tokens("a_12")) == 1
    assert fallos(tokens("a_{12}"), tokens("a_{13}")) == 1
    assert fallos(tokens("a_{12}"), tokens("a _ { 1 2 }")) == 0


def test_palabras():
    assert palabras_mal("se anula en t finito", "se anula en t finito") == 0
    assert palabras_mal("se anula en t finito", "se amola en finito") == 2
