import math

from notas_inventadas import flecha, formula, inkml

from onenote_latex.lector import Lectura
from onenote_latex.lector_trazos import Propuesta
from onenote_latex.lectura import leer
from onenote_latex.tinta import leer as tinta


class Imagen:
    def __init__(self, textos, notas=None):
        self.textos, self.notas, self.puntuadas = iter(textos), notas or {}, []

    def leer(self, imagen):
        return Lectura(next(self.textos), 0.9, 0.9, -0.5)

    def puntuar(self, imagen, texto):
        self.puntuadas.append(texto)
        return self.notas.get(texto, -math.inf)


class DeTrazos:
    def __init__(self, propuestas):
        self.propuestas, self.vistas = iter(propuestas), []

    def leer(self, trazos, ajenas=()):
        self.vistas.append(tuple(ajenas))
        return [Propuesta(*p) for p in next(self.propuestas)]


def trozos(*xs):
    t = tinta(inkml([p for x in xs for p in formula(x, 0)]))
    n = len(t) // len(xs)
    return [tuple(t[i * n : (i + 1) * n]) for i in range(len(xs))]


def test_si_coinciden_no_se_vota():
    i = Imagen(["x _ 1"])
    r = leer([trozos(0)], i, DeTrazos([[("x_{1}", -0.1)]]))
    assert [(e.texto, e.segura) for e in r[0]] == [("x _ 1", True)]
    assert i.puntuadas == []


def test_si_discrepan_deciden_los_dos_y_queda_dudosa():
    i = Imagen(["Y t"], {"Y t": -0.5, r"\gamma t": -0.6})
    r = leer([trozos(0)], i, DeTrazos([[(r"\gamma t", -0.1), ("Y t", -3)]]))
    assert [(e.texto, e.segura) for e in r[0]] == [(r"\gamma t", False)]


def test_la_lectura_del_de_imagen_siempre_se_puntua():
    otras = [(f"x_{k}", -k) for k in range(1, 6)]
    i = Imagen(["z"], {"z": -0.1})
    r = leer([trozos(0)], i, DeTrazos([[*otras, ("z", -9)]]))
    assert r[0][0].texto == "z" and i.puntuadas == ["x_1", "x_2", "z"]


def test_un_corte_junto_a_un_signo_se_relee_unido():
    a = trozos(0, 1500)
    d = DeTrazos([[("v=1", -0.1)]])
    r = leer([a], Imagen(["v =", "1", "v = 1"]), d)
    assert [(e.texto, len(e.trazos)) for e in r[0]] == [("v = 1", len(a[0]) + len(a[1]))]


def test_no_se_unen_expresiones_distintas_ni_muy_largas():
    d = [[("a", -0.1)], [("b", -0.1)]]
    assert len(leer([trozos(0, 1500)], Imagen(["a", "b"]), DeTrazos(d))[0]) == 2
    d = [[("a=", -0.1)], [("b", -0.1)]]
    assert len(leer([trozos(0, 30000)], Imagen(["a =", "b"]), DeTrazos(d))[0]) == 2


def test_las_frases_no_pasan_por_el_lector_de_trazos():
    d = DeTrazos([])
    r = leer([trozos(0)], Imagen(["p o r s e r"]), d)
    assert r[0][0].texto == "p o r s e r" and not r[0][0].segura and d.vistas == []


def test_la_flecha_no_se_lee_ni_se_une():
    f = tuple(tinta(inkml(flecha(1400, 0))))
    a, b = trozos(0, 1900)
    r = leer([[a, f, b]], Imagen(["x =", "= y"]), DeTrazos([[("x=", -1)], [("=y", -1)]]))
    assert [(e.texto, e.segura) for e in r[0]] == [("x =", True), (r"\Rightarrow", True), ("= y", True)]
