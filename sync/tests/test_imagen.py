from notas_inventadas import formula, inkml

from onenote_latex.imagen import CELDA, PIXELES_MIN, dibujar, medida
from onenote_latex.tinta import leer


def test_medidas_que_espera_el_modelo():
    for w, h in ((40, 40), (1400, 90), (333, 777)):
        a, b = medida(w, h)
        assert a % CELDA == b % CELDA == 0 and a * b >= PIXELES_MIN
    assert medida(640, 320) == (640, 320)


def test_dibuja_en_negro_sobre_blanco():
    i = dibujar(leer(inkml(formula(0, 0), color="#E71225")))
    assert i.mode == "RGB" and i.getpixel((0, 0)) == (255, 255, 255)
    assert min(i.convert("L").tobytes()) < 60
    assert all(p[0] == p[1] == p[2] for _, p in i.getcolors(1 << 20))
