"""Trazos inventados: ninguno procede de apuntes reales."""

import math

import pytest

from onenote_latex.tachones import limpiar, tacha_mucho


def linea(*puntos, x=0, y=0):
    """Une los puntos con tramos cortos, como los guarda OneNote."""
    r = []
    for (a, b), (c, d) in zip(puntos, puntos[1:], strict=False):
        r += [(x + a + (c - a) * k / 8, y + b + (d - b) * k / 8) for k in range(8)]
    return [*r, (x + puntos[-1][0], y + puntos[-1][1])]


def pi(x):
    return [
        linea((0, 0), (300, 0), x=x),
        linea((80, 0), (80, 300), x=x),
        linea((210, 0), (230, 300), x=x),
    ]


def igual(x):
    return [linea((0, 100), (200, 100), x=x), linea((0, 180), (200, 180), x=x)]


def raya(x):
    return linea((-40, 330), (330, -60), x=x)


def letra_b(x):
    return [linea((0, -200), (0, 300), x=x), linea((-20, 50), (200, 80), (200, 280), (-20, 290), x=x)]


def letra_x(x):
    return [linea((0, 0), (250, 300), x=x), linea((250, 0), (0, 300), x=x)]


def test_pi_tachado_a_ambos_lados_de_una_igualdad():
    r = limpiar([*pi(0), *igual(500), *pi(1000), raya(0), raya(1000)])
    assert r.rayas == {8: (0, 1, 2), 9: (5, 6, 7)}
    assert r.quitar == {8, 9}


def test_raya_con_gancho_al_apoyar_el_lapiz():
    gancho = linea((20, 230), (-40, 330), (330, -60))
    assert set(limpiar([*pi(0), *igual(500), gancho]).rayas) == {5}


def test_la_equis_no_es_un_tachado():
    assert not limpiar([*pi(0), *letra_x(500), *igual(1000), *letra_x(1500)]).quitar


def test_equis_seguida_de_un_tachado_en_otro_sitio():
    r = limpiar([*pi(0), *igual(500), *letra_x(1000), raya(0)])
    assert set(r.rayas) == {7}


def test_la_barra_de_fraccion_no_queda_tachada():
    barra = linea((-300, 350), (900, 350))
    larga = linea((-60, 420), (330, -60))
    r = limpiar([barra, *pi(0), *igual(500), larga])
    assert r.rayas == {6: (1, 2, 3)}


def test_barra_inclinada_entre_numeros_no_es_un_tachado():
    uno, dos = linea((0, 0), (0, 200)), linea((250, 200), (400, 250), (250, 400), (420, 400))
    assert not limpiar([*pi(-900), uno, linea((60, 380), (230, 0)), dos]).quitar


def test_radio_de_una_circunferencia_no_es_un_tachado():
    circulo = linea((0, 0), (800, 0), (800, 800), (0, 800), (0, 0))
    assert not limpiar([circulo, *igual(2000), *igual(3000), linea((400, 400), (900, -60))]).quitar


def test_erre_sobre_be_deja_solo_la_erre():
    erre = [linea((60, -200), (60, 300)), linea((60, 0), (120, -150), (330, -170))]
    r = limpiar([*letra_b(0), *igual(500), *pi(1000), *erre])
    assert r.tapados == {0: (7, 8), 1: (7, 8)}
    assert r.quitar == {0, 1} and not r.rayas


def test_convertir_menos_en_mas_no_quita_nada():
    menos, palo = linea((0, 100), (200, 100)), linea((100, 0), (100, 200))
    assert not limpiar([menos, *igual(500), *pi(1000), palo]).quitar


def test_pagina_vacia_y_puntos_sueltos():
    assert not limpiar([]).quitar
    assert not limpiar([[(0, 0)], [(5, 5), (5, 5)]]).quitar


def test_negar_una_flecha_no_es_tachar():
    flecha = [linea((0, 100), (500, 100), x=500), linea((440, 40), (520, 100), (440, 160), x=500)]
    negada = [*flecha, *pi(1500), linea((170, 230), (330, -30), x=500)]
    assert not limpiar(negada).quitar


def test_curva_anadida_despues_a_una_t():
    t = [linea((100, 0), (105, 200)), linea((0, 50), (200, 45))]
    curva = linea((102, 60), (104, 190), (130, 215), (190, 190))
    assert not limpiar([*t, *pi(500), *igual(1000), curva]).quitar


def test_una_letra_tapada_se_quita_entera_aunque_sus_trazos_solo_se_toquen():
    be = [linea((0, -200), (0, 300)), linea((12, 60), (200, 80), (200, 280), (12, 290))]
    erre = [linea((60, -200), (60, 300)), linea((60, 0), (120, -150), (330, -170))]
    assert set(limpiar([*be, *igual(500), *pi(1000), *erre]).tapados) == {0, 1}


def test_rayar_una_zona_de_un_dibujo_no_borra_sus_lineas():
    lados = [linea((0, 0), (1500, 1000)), linea((1500, 0), (1500, 1000)), linea((0, 0), (1500, 0))]
    rayado = linea(*((x, y) for x in range(100, 1500, 100) for y in (-20, x * 2 // 3 + 20)))
    assert not limpiar([*lados, *pi(3000), *igual(3500), rayado]).tapados


def test_un_exponente_tachado_nada_mas_escribirlo():
    tres = linea((0, 0), (60, 0), (30, 40), (70, 80), (0, 110))
    corta = linea((-50, 130), (110, 10))
    assert limpiar([*pi(500), tres, corta]).rayas == {4: (3,)}


@pytest.mark.parametrize(
    "letra",
    [
        letra_x(0),
        [linea((0, 0), (0, 200)), linea((-60, 130), (250, -60)), linea((0, 90), (200, 200))],  # k
        [linea((0, 0), (40, 90), (110, 70)), linea((150, -10), (0, 260))],  # y
        [linea((0, 0), (90, -20), (100, 90), (10, 100), (0, 5)), linea((-60, 190), (160, -90))],  # vacío
    ],
)
def test_una_letra_que_acaba_en_una_raya_larga_no_esta_tachada(letra):
    assert not limpiar([*pi(900), *letra]).rayas


def test_una_phi_con_el_circulo_sin_cerrar_no_esta_tachada():
    circulo = [(130 + 120 * math.cos(a / 10), 200 + 120 * math.sin(a / 10)) for a in range(0, 54)]
    raya = [(60, 400), (200, 0)]
    assert not limpiar([circulo, raya]).quitar


def renglon(n=8):
    return [t for k in range(n) for t in pi(600 * k)]


def zigzag(ancho):
    return linea(*((x, -40 if k % 2 else 340) for k, x in enumerate(range(-50, ancho, 150))))


@pytest.mark.parametrize(
    "raya",
    [
        linea((-100, 150), (4700, 150)),
        linea((-100, 380), (4700, -60)),
        linea((-100, -60), (4700, 380)),
        zigzag(4700),
    ],
)
def test_una_raya_larga_tacha_el_renglon_entero(raya):
    r = limpiar([*renglon(), raya])
    assert set(r.rayas) == {24}
    assert len(r.rayas[24]) >= 5
    assert tacha_mucho([*renglon(), raya])


@pytest.mark.parametrize(
    "trazo",
    [
        linea((-100, 330), (4700, 335)),  # subrayado
        linea((-100, 295), (4700, 295)),  # pegado a los pies de las letras
        linea((-100, -60), (4700, -60), (4700, 360), (-100, 360), (-100, -60)),  # recuadro
        linea((1300, 150), (1900, -80), (3100, -80), (3700, 150), (3100, 380), (1900, 380), (1300, 150)),
    ],
)
def test_subrayar_o_rodear_no_es_tachar(trazo):
    assert not tacha_mucho([*renglon(), trazo])


def test_lo_escrito_despues_de_una_linea_larga_no_esta_tachado():
    assert not tacha_mucho([linea((-100, 150), (4700, 150)), *renglon()])


def letras_en_fila(n, paso=300):
    return [[(paso * k, 0), (paso * k + 150, 250), (paso * k + 20, 300)] for k in range(n)]


def test_las_dos_rayas_de_un_aspa_tachan_aunque_una_cruce_poco():
    letras = letras_en_fila(8)
    baja, sube = [(-100, -500), (2500, 900)], [(-100, 400), (2500, -50)]
    limpieza = limpiar([*letras, baja, sube])
    assert set(limpieza.rayas) == {8, 9}
    assert limpieza.rayas[8] == limpieza.rayas[9]
    assert not limpiar([*letras, baja]).rayas.get(8)  # sola no basta
    lejos = [(6000, -500), (8600, 900)]
    assert not limpiar([*letras, lejos, [(6000, 900), (8600, -500)]]).rayas  # dos rectas de un dibujo


def test_una_raya_de_otro_color_tacha_aunque_cruce_pocas_letras():
    trazos = [*letras_en_fila(4), [(-100, 320), (1300, -20)]]
    assert 4 in limpiar(trazos, ["#000000"] * 4 + ["#E71225"]).rayas
    assert len(limpiar(trazos, ["#000000"] * 5).rayas.get(4, ())) < 5
