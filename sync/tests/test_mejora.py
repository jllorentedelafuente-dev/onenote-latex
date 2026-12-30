import json

import pytest
from paginas_inventadas import Pagina

from onenote_latex import ejemplos, mejora
from onenote_latex.almacen import Carpeta
from onenote_latex.ejemplos import MUESTRAS, Ejemplo, elegir, muestra, recoger
from onenote_latex.lector_claude import INSTRUCCIONES
from onenote_latex.mejora import Manera, Mejora, Nota, calificar
from onenote_latex.pagina import trocear
from onenote_latex.recuadros import forma
from onenote_latex.tinta import leer as leer_tinta
from onenote_latex.transcripcion import guardar

LETRAS = "abcdoprtxyz"


def tinta(letras, x=0):
    p = Pagina()
    p.escribir(letras, x, 0)
    return tuple(leer_tinta(p.inkml))


def ejemplo(letras, antes="", fecha="2026-12-30T10:00:00Z"):
    return Ejemplo("formula", letras, tinta(letras), antes, fecha)


VARIOS = [ejemplo(f"{a}{b}={c}", fecha=f"2026-12-{i % 28 + 1:02}") for i, (a, b, c) in enumerate(
    (a, b, c) for a in LETRAS for b in "12345" for c in "ab"
)]  # fmt: skip


def archivo(lista, revisado=True):
    """Como lo escribe la app: un recuadro por ejemplo."""
    recuadros = {}
    for e in lista:
        d = {"tipo": e.tipo, "texto": e.texto, "confianza": 1, "otra": "", "color": "", "antes": e.antes}
        d["trazos"] = [{"puntos": t.puntos, "color": t.color, "grosor": t.grosor} for t in e.trazos]
        d["revisado"] = revisado
        fila = {"apartado": "", "elementos": [d]}
        recuadros[e.huella] = {"fecha": e.fecha, "nombre": "", "anterior": "", "renglones": [fila]}
    return json.dumps({"formato": 1, "recuadros": recuadros}).encode()


def test_solo_se_recoge_lo_que_ha_revisado_el_usuario():
    assert recoger([archivo(VARIOS[:3], revisado=False)]) == []
    assert {e.texto for e in recoger([archivo(VARIOS[:3]), b"estropeado", b"{}"])} == {
        e.texto for e in VARIOS[:3]
    }


def test_de_la_misma_tinta_vale_lo_ultimo_y_nada_peligroso():
    a, b = ejemplo("a=b", fecha="2026-01-01"), ejemplo("a=b", fecha="2026-01-02")
    nuevo = Ejemplo("formula", "a=6", b.trazos, "a=b", b.fecha)
    assert [e.texto for e in recoger([archivo([nuevo]), archivo([a])])] == ["a=6"]
    malo = Ejemplo("formula", r"\input{x}", a.trazos)
    assert recoger([archivo([malo])]) == []


def test_uno_de_cada_cinco_es_de_examen_para_siempre():
    reservados = {e.huella for e in VARIOS if e.de_examen}
    assert 0.1 < len(reservados) / len(VARIOS) < 0.3
    # ni otra corrección, ni moverlo de sitio, ni que lleguen más cambia el reparto
    for e in VARIOS[:20]:
        movido = Ejemplo(e.tipo, "otra", tinta(e.texto, x=5000), "antes", "2027-01-01")
        assert movido.de_examen == e.de_examen
    assert {e.huella for e in recoger([archivo(VARIOS)]) if e.de_examen} == reservados


def test_la_muestra_ensena_lo_que_se_lee_mal_y_nunca_lo_del_examen():
    mal = next(e for e in map(lambda s: ejemplo(s, antes="p=1"), ("z=1", "z=2", "z=3")) if not e.de_examen)
    elegidos = elegir([*VARIOS, mal])
    assert elegidos[0] == mal and len(elegidos) == MUESTRAS
    assert not any(e.de_examen for e in elegidos)
    hojas, texto = muestra(elegidos)
    assert len(hojas) == 1 and texto.startswith("901|f|z=")
    assert elegir([]) == [] and muestra([]) == ([], "")


def test_guardar_y_recuperar_una_manera():
    m = Manera(ejemplos=tuple(VARIOS[:2]))
    assert Manera.de(m.datos()) == m and Manera.de(m.datos()).huella == m.huella
    assert Manera.de(b"{}") is None and Manera.de(None) is None


def test_la_nota_cuenta_simbolos_y_palabras():
    class L:
        def __init__(self, tipo, texto, segura=True):
            self.texto, self.segura = type("T", (), {"tipo": tipo, "texto": texto}), segura

    e = ejemplo("ab=c")
    assert calificar(e, [L("formula", "ab=c")]) == Nota(4)
    assert calificar(e, [L("formula", "ab=d")]) == Nota(4, 1, 1)
    assert calificar(e, [L("formula", "ab=d", False)]) == Nota(4, 1, 0)
    assert calificar(ejemplo("x=1"), [L("formula", "X=1")]).mal == 0
    frase = Ejemplo("frase", "para todo $x$", e.trazos)
    assert calificar(frase, [L("frase", "pasa todo $y$")]) == Nota(1, 1, 1, 2, 1)
    assert calificar(e, []).mal == 4


class Lector:
    """Lee bien; con ejemplos, tan mal como se le diga."""

    def __init__(self, errores_con_muestra=0):
        self.errores, self.preguntas, self.con_muestra = errores_con_muestra, 0, 0

    def preguntar(self, instrucciones, imagenes, texto, modelo):
        self.preguntas += 1
        assert instrucciones == INSTRUCCIONES
        hay = "muestra de esta misma letra" in texto
        self.con_muestra += hay
        numeros = texto.rsplit("recuadros ", 1)[1].rstrip(".").split(", ")
        respuesta = self.pagina(set(map(int, numeros)))
        return respuesta.replace("=", "+") if hay and self.errores else respuesta


@pytest.fixture
def mundo(tmp_path, monkeypatch):
    """Una carpeta con correcciones y un lector que sabe lo que pone en cada tinta."""
    disco, lector = Carpeta(tmp_path), Lector()
    sabe = {e.huella: e.texto for e in VARIOS}
    leer = mejora.lector_claude.leer

    def espia(ejercicios, *resto):
        lineas, n = [], 0
        for k, e in enumerate(ejercicios):
            piezas = [p for f in e for p in f]
            numeros = [str(n + i + 1) for i in range(len(piezas))]
            n += len(piezas)
            texto = sabe[forma([t for p in piezas for t in p.trazos])]
            lineas.append(f"{k + 1}|{','.join(numeros)}|f|{texto}")
        lector.pagina = lambda _: "\n".join(lineas)
        return leer(ejercicios, *resto)

    monkeypatch.setattr(mejora.lector_claude, "leer", espia)
    return disco, lector


def poner(disco, lista):
    disco.escribir("correcciones/p1.json", archivo(lista))
    return {k.removesuffix(".json"): v for k, v in disco.versiones("correcciones").items()}


def test_adopta_los_ejemplos_si_no_lee_peor_y_los_usa(mundo):
    disco, lector = mundo
    m = Mejora(disco, lector)
    m.comparar(poner(disco, VARIOS[:30]), 5.0)
    assert len(m.actual.ejemplos) == MUESTRAS and lector.con_muestra
    assert m.resumen() == {"ejemplos": MUESTRAS, "cambio": 5.0, "anterior": True, "orden": ""}
    otra = Mejora(disco, lector)  # en la ejecución siguiente sigue igual
    lector.con_muestra = 0
    otra.leer([trocear(VARIOS[0].trazos)])
    assert lector.con_muestra == 2


def test_unos_ejemplos_peores_no_se_adoptan_ni_se_vuelven_a_examinar(mundo):
    disco, lector = mundo
    lector.errores = 1
    m = Mejora(disco, lector)
    versiones = poner(disco, VARIOS[:30])
    m.comparar(versiones, 5.0)
    assert m.actual == Manera() and disco.leer("lector/actual.json") is None
    gastadas = lector.preguntas
    for _ in range(2):
        Mejora(disco, lector).comparar(versiones, 6.0)
    assert lector.preguntas == gastadas > 0


def test_volver_atras_no_prepara_ni_lee_nada(mundo):
    disco, lector = mundo
    versiones = poner(disco, VARIOS[:30])
    Mejora(disco, lector).comparar(versiones, 5.0)
    gastadas = lector.preguntas
    disco.escribir("lector/orden.json", b'{"volver":"2026-12-31T00:00:00Z"}')
    for _ in range(2):  # una petición se atiende una sola vez
        m = Mejora(disco, lector)
        m.atender(7.0)
        m.comparar(versiones, 7.0)
        assert m.actual == Manera()
    assert lector.preguntas == gastadas
    assert m.resumen()["orden"] == "2026-12-31T00:00:00Z"


def test_con_pocas_correcciones_nuevas_espera(mundo):
    disco, lector = mundo
    Mejora(disco, lector).comparar(poner(disco, VARIOS[:30]), 5.0)
    gastadas = lector.preguntas
    aprende = [e for e in VARIOS[30:] if not e.de_examen]
    Mejora(disco, lector).comparar(poner(disco, [*VARIOS[:30], *aprende[:4]]), 6.0)
    assert lector.preguntas == gastadas


def test_si_cambian_las_instrucciones_del_programa_tambien_se_examinan(mundo):
    disco, lector = mundo
    versiones = poner(disco, VARIOS[:30])
    Mejora(disco, lector).comparar(versiones, 5.0)
    viejas = Manera("sonnet", "Otras instrucciones", Mejora(disco, lector).actual.ejemplos)
    disco.escribir("lector/actual.json", viejas.datos())
    m = Mejora(disco, lector)
    m._h.actual, m._h.examen = Nota(), "antiguo"
    lector.preguntar = lambda *_: "nada legible"  # la comparación cuenta los dos exámenes igual de mal
    m.comparar(versiones, 6.0)
    assert m.actual.instrucciones == INSTRUCCIONES
    assert Manera.de(disco.leer("lector/anterior.json")) == viejas


def test_formato_compartido_con_las_transcripciones():
    e = VARIOS[0]
    assert ejemplos.de_datos(json.loads(json.dumps(ejemplos.a_datos(e)))) == e
    assert guardar({})
