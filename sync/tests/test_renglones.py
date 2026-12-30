from notas_inventadas import flecha, formula, fraccion, igual, inkml, letra, linea

from onenote_latex.renglones import es_flecha, separar
from onenote_latex.tinta import Trazo, leer


def tamanos(*partes):
    r = separar(leer(inkml([t for p in partes for t in p])))
    assert sorted(i for renglon in r for e in renglon for i in e) == list(range(sum(map(len, partes))))
    return [[len(e) for e in renglon] for renglon in r]


def test_sin_tinta():
    assert separar([]) == []


def test_renglones_de_arriba_abajo_aunque_se_escriban_al_reves():
    assert tamanos(formula(0, 1800), letra(0, 0), formula(0, 900)) == [[1], [5], [5]]


def test_un_espacio_ancho_separa_expresiones_del_mismo_renglon():
    assert tamanos(formula(0, 0), formula(2600, 40)) == [[5, 5]]


def test_fraccion_entera_con_su_igualdad():
    assert tamanos(letra(0, 0), igual(330, 0), fraccion(700, 0)) == [[6]]


def test_fraccion_de_un_renglon_no_se_lleva_el_siguiente():
    assert tamanos(fraccion(0, 0), formula(0, 1300)) == [[3], [5]]


def test_determinante_con_huecos_es_una_sola_expresion():
    barras = [linea((0, 0), (0, 1700)), linea((3300, 0), (3300, 1700))]
    celdas = [t for x in (200, 1500, 2800) for y in (50, 700, 1350) for t in letra(x, y)]
    assert tamanos(barras, celdas) == [[11]]


def test_subindice_y_exponente_van_con_su_letra():
    assert tamanos(letra(0, 0), letra(230, 230, alto=130), letra(230, -90, alto=120), formula(0, 1200)) == [
        [3],
        [5],
    ]


def test_un_signo_aislado_se_une_a_la_expresion_mas_cercana():
    assert tamanos(formula(0, 0), igual(1500, 0), formula(2300, 0)) == [[7, 5]]


def test_la_flecha_separa_y_va_sola():
    assert tamanos(formula(0, 0), flecha(1400, 0), formula(1900, 0)) == [[5, 3, 5]]
    assert tamanos(letra(0, 0), flecha(330, 0), fraccion(900, 0)) == [[1, 3, 3]]


def test_igual_seguido_de_dos_tres_siete_o_parentesis_no_es_flecha():
    dos = linea((230, 80), (330, 60), (350, 130), (230, 280), (360, 280))
    tres = linea((230, 0), (330, 60), (260, 140), (340, 200), (230, 280))
    siete = linea((230, 0), (380, 0), (280, 290))
    cierre = linea((230, -60), (290, 120), (230, 320))
    assert es_flecha(leer(inkml(flecha(0, 0)))) == (True, True)
    for otro in (dos, tres, siete, cierre):
        assert not es_flecha(leer(inkml([*igual(0, 0), otro])))[1]
    for otro in (tres, siete, cierre):
        assert tamanos(letra(-330, 0), igual(0, 0), [otro], letra(480, 0)) == [[5]]


def test_flecha_con_gancho_es_dudosa():
    gancho = linea((230, 50), (330, 130), (270, 230), (345, 235))
    assert es_flecha(leer(inkml([*igual(0, 0), gancho]))) == (True, False)


def test_el_remate_de_una_letra_no_es_una_raya_de_fraccion():
    """Una raya corta, con lo de arriba y lo de abajo escrito en otro momento, no une dos renglones."""
    arriba = [Trazo(tuple(t)) for t in formula(0, 0)]
    remate = Trazo(((0, 420), (230, 420)))
    abajo = [Trazo(tuple(t)) for x in (0, 1400, 2800) for t in formula(x, 640)]
    otros = [Trazo(tuple(t)) for x in (0, 1400, 2800) for t in formula(x, 2400)]
    filas = separar([*arriba, *otros, remate, *abajo])
    de = {i: k for k, f in enumerate(filas) for e in f for i in e}
    assert de[0] != de[len(arriba) + len(otros) + 1]


def test_una_tilde_suelta_va_con_la_letra_de_al_lado():
    letras = [Trazo(tuple(t)) for t in formula(0, 0)]
    tilde = Trazo(((1580, -40), (1620, -90)))
    [[expresion]] = separar([*letras, tilde])
    assert len(expresion) == len(letras) + 1
