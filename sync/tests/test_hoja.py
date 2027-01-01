import pytest
from test_cola import DIA, Mundo, caja, sin_latex  # noqa: F401

from onenote_latex import hoja, mejora
from onenote_latex.documento import Bloque, Elemento, Renglon
from onenote_latex.hoja import LINEAS, aprender, es_hoja
from onenote_latex.lector_claude import Leida, Texto
from onenote_latex.mejora import Mejora
from onenote_latex.tinta import Trazo


def raya(y, x=0):
    return Trazo(((x, y), (x + 100 + y, y + 200)))


def copiada(textos):
    return [Bloque("", tuple(Renglon((Elemento("formula", t, trazos=(raya(300 * k),)),)) for k, t in textos))]


def test_el_titulo_de_la_hoja():
    assert all(map(es_hoja, ("Mi letra", "mi  letra", " MI LETRA.")))
    assert not any(map(es_hoja, ("Mi letra 2", "Letra", "")))


def test_cada_linea_ensena_lo_que_se_leyo_mal():
    textos = [t for _, t in LINEAS]
    mal = {1: textos[1].replace("z", "2"), 4: "", 7: textos[7].replace("9", "g")}
    salida = aprender(copiada([(k, mal.get(k, t)) for k, t in enumerate(textos)]))
    assert [(e.tipo, e.texto) for e in salida] == list(LINEAS)
    assert {k: e.antes for k, e in enumerate(salida) if e.antes} == {1: mal[1], 7: mal[7]}


def test_si_falta_o_sobra_algo_las_demas_siguen_en_su_sitio():
    textos = [t for _, t in LINEAS]
    filas = [(k, t) for k, t in enumerate(textos) if k not in (3, 9, 10)]
    filas.insert(5, (40, "otra cosa que no toca"))
    salida = aprender(copiada(filas))
    assert [e.texto for e in salida] == [t for k, t in enumerate(textos) if k not in (3, 9, 10)]
    assert aprender(copiada([(0, "q")])) == [] and aprender([]) == []


def test_una_linea_leida_en_dos_trozos_es_una_sola():
    partes = (
        Elemento("formula", "a+b=", trazos=(raya(0),)),
        Elemento("formula", "c-d", trazos=(raya(0, 900),)),
    )
    [e] = aprender([Bloque("", (Renglon(partes),))])
    assert (e.texto, e.antes, len(e.trazos)) == ("a+b=c-d", "", 2)


class Letra(Mundo):
    """En «Mi letra» cada recuadro tiene una línea de la hoja; lo demás es x=1."""

    def pasar(self, **opciones):
        self.mejora = Mejora(self.disco, None)
        return super().pasar(mejora=self.mejora, **opciones)

    def lector(self, ejercicios):
        self.leidos.append((len(ejercicios), len(self.mejora.actual.ejemplos)))
        linea = iter(LINEAS)
        return [[[Leida(p.trazos, Texto(*next(linea)), True) for p in f] for f in e] for e in ejercicios]


@pytest.fixture
def letra(tmp_path, monkeypatch):
    monkeypatch.setattr(mejora.Mejora, "_lee_peor", lambda *_: False)
    m = Letra(tmp_path)
    for k in range(3):
        m.onenote.poner(f"p{k}", caja(0, 10 * k), hace=(k + 1) * DIA)
    tinta = [t for k in range(20) for t in caja(4000 * k, 7 * k)]
    m.onenote.poner("letra", tinta, hace=90 * DIA, titulo="Mi letra")
    return m


def test_la_hoja_va_la_primera_y_lo_demas_ya_se_lee_con_ella(letra):
    letra.pasar(limite=3)
    assert letra.leidos[0] == (20, 0)  # aunque sea la más antigua
    assert [n for n, _ in letra.leidos[1:]] == [1, 1]
    assert all(ejemplos > 5 for _, ejemplos in letra.leidos[1:])
    cuantas = len(letra.leidos)
    estado = letra.pasar(limite=3)  # la que faltaba; y no se vuelve a aprender lo mismo
    assert len(letra.leidos) == cuantas + 1
    assert estado.lector["ejemplos"] > 5


def test_lo_corregido_a_mano_manda_sobre_la_hoja(letra, monkeypatch):
    vistos = []
    monkeypatch.setattr(mejora.ejemplos, "elegir", lambda e: vistos.append(e) or e[:3])
    letra.pasar()
    suya = letra.mejora.actual.ejemplos[0]
    corregida = hoja.Ejemplo("formula", "q=7", suya.trazos, fecha="2027")
    monkeypatch.setattr(mejora.ejemplos, "recoger", lambda _: [corregida])
    m = Mejora(letra.disco, None)
    m._h.ejemplos = -99
    m.comparar({"p": "1"}, 1.0, [suya])
    assert vistos[-1] == [corregida]
