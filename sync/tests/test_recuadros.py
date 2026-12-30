from notas_inventadas import formula, inkml, linea, recuadro, recuadro_a_mano

from onenote_latex.recuadros import separar
from onenote_latex.tinta import Trazo, leer


def pagina(*partes):
    return leer(inkml([t for p in partes for t in p]))


def cajas(secciones):
    return [tuple(round(v, -3) for v in s.caja[:2]) for s in secciones]


def test_tres_recuadros_que_se_tocan():
    r = separar(
        pagina(
            *(recuadro(0, y, 9000, 4000) for y in (0, 4000, 8000)),
            *(formula(900, y) for y in (900, 4900, 8900)),
        )
    )
    assert cajas(r) == [(0, 0), (0, 4000), (0, 8000)]
    assert [len(s.trazos) for s in r] == [5, 5, 5]


def test_recuadro_a_mano_sin_cerrar():
    r = separar(pagina(recuadro_a_mano(0, 0, 9000, 5000), formula(900, 900)))
    assert len(r) == 1 and len(r[0].borde) == 4 and len(r[0].trazos) == 5


def test_primero_la_columna_izquierda():
    sitios = [(10000, 0), (0, 4100), (10100, 8000), (0, 0), (10000, 4000), (50, 8200)]
    r = separar(
        pagina(*(p for x, y in sitios for p in (recuadro(x, y, 9000, 3900), formula(x + 900, y + 900))))
    )
    assert cajas(r) == [(0, 0), (0, 4000), (0, 8000), (10000, 0), (10000, 4000), (10000, 8000)]


def test_rectangulo_de_un_dibujo_no_es_seccion():
    r = separar(pagina(recuadro(0, 0, 12000, 9000), recuadro(3000, 3000, 3000, 2500), formula(3500, 3900)))
    assert len(r) == 1 and len(r[0].trazos) == 6


def test_lo_de_fuera_va_al_final():
    r = separar(pagina(formula(0, 0), recuadro(0, 1000, 9000, 4000), formula(900, 1900)))
    assert [bool(s.borde) for s in r] == [True, False]
    assert r[1].trazos == (0, 1, 2, 3, 4)


def test_pagina_sin_recuadros():
    r = separar(pagina(formula(0, 0), formula(0, 900)))
    assert len(r) == 1 and r[0].borde == () and len(r[0].trazos) == 10
    assert separar([]) == []


def test_barras_de_un_determinante_no_son_un_recuadro():
    barras = [linea((0, 0), (0, 3000)), linea((3000, 0), (3000, 3000))]
    assert separar(pagina(barras, formula(500, 900)))[0].borde == ()


def test_huella_no_cambia_al_mover_y_si_al_escribir():
    def huella(x, y, ancho, *mas):
        return separar(pagina(recuadro(x, y, ancho, 4000), formula(x + 900, y + 900), *mas))[0].huella

    assert huella(0, 0, 9000) == huella(713, 2468, 9000) == huella(0, 0, 9500)
    assert huella(0, 0, 9000) != huella(0, 0, 9000, formula(4000, 900))


def test_recuadro_de_una_sola_linea():
    assert len(separar(pagina(recuadro(0, 0, 9000, 1200), formula(900, 400)))[0].trazos) == 5


def test_el_marco_no_se_lleva_lo_ultimo_escrito():
    escrito = formula(900, 900)
    for marco in (recuadro(0, 0, 9000, 5000), recuadro_a_mano(0, 0, 9000, 5000)):
        r = separar(pagina(escrito, marco))
        assert len(r) == 1 and len(r[0].borde) == len(marco)
        assert len(r[0].trazos) == len(escrito)


def test_un_lado_del_recuadro_dibujado_como_linea_suelta_no_es_contenido():
    letras = [Trazo(((500 + 400 * i, 800), (800 + 400 * i, 1100))) for i in range(20)]
    abajo = Trazo(((0, 6000), (9000, 6010)))
    izquierda = Trazo(((100, 700), (110, 5900)))
    [s] = separar([*letras, Trazo(((500, 5000), (800, 5500))), abajo, izquierda])
    assert len(s.trazos) == 21


def test_una_raya_larga_entre_la_tinta_no_es_un_borde():
    letras = [Trazo(((500 + 400 * i, y), (800 + 400 * i, y + 300))) for i in range(20) for y in (800, 3000)]
    [s] = separar([*letras, Trazo(((400, 2000), (8900, 2010)))])
    assert len(s.trazos) == 41


def test_recuadro_que_aprovecha_el_lado_de_su_vecino():
    letras = [Trazo(((500 + 400 * i, y), (800 + 400 * i, y + 300))) for i in range(9) for y in (800, 4000)]
    vecino = Trazo(((0, 0), (9000, 0), (9000, 3000), (0, 3000), (0, 0)))
    arriba, ele = Trazo(((0, 3100), (9000, 3100))), Trazo(((9000, 3100), (9000, 6000), (0, 6000)))
    a, b = separar([*letras, vecino, arriba, ele])
    assert [len(s.trazos) for s in (a, b)] == [9, 9]
    assert a.borde and b.borde


def test_dos_ejes_no_son_un_recuadro():
    letras = [Trazo(((500 + 400 * i, 800), (800 + 400 * i, 1100))) for i in range(9)]
    [s] = separar([*letras, Trazo(((400, 100), (400, 4000), (9000, 4000)))])
    assert not s.borde or len(s.trazos) >= 9


def test_un_borron_sobre_el_borde_no_es_contenido():
    marco = Trazo(((0, 0), (9000, 0), (9000, 3000), (0, 3000), (0, 0)))
    borron, letra = Trazo(((-60, -50), (40, 60))), Trazo(((500, 500), (900, 900)))
    [s] = separar([marco, borron, letra])
    assert s.trazos == (2,)
    assert len(separar([marco, letra, Trazo(((500, 3500), (900, 3900)))])) == 2
