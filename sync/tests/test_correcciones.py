import json
from dataclasses import replace

import pytest
from notas_inventadas import formula, inkml, letra, recuadro
from test_cola import HOY, Mundo, caja, sin_latex  # noqa: F401

from onenote_latex.claude import LimiteAlcanzado
from onenote_latex.cola import DIA, identificador
from onenote_latex.correcciones import recuperar
from onenote_latex.documento import Bloque, Elemento, Renglon
from onenote_latex.lector_claude import Leida, Texto
from onenote_latex.pagina import _montar_parte, convertir
from onenote_latex.tinta import Trazo, leer
from onenote_latex.transcripcion import elemento, guardar


def corregir(m, nombre, k, texto, fecha=1):
    """Lo que hace la app: guarda entero el recuadro `k` con su primera expresión corregida."""
    ruta = f"correcciones/{identificador(nombre)}.json"
    datos = json.loads(m.disco.leer(ruta) or b'{"formato":1,"recuadros":{}}')
    huella, b = list(secciones(m, nombre).items())[k]
    b["renglones"][0]["elementos"][0] |= {"texto": texto, "revisado": True}
    datos["recuadros"][huella] = b | {"fecha": fecha}
    m.disco.escribir(ruta, json.dumps(datos).encode())
    return huella


def secciones(m, nombre):
    return json.loads(m.archivo(nombre, "transcripcion.json"))["secciones"]


def tex(m, nombre="p1"):
    return m.archivo(nombre, "pagina.tex").decode().replace(r"\nobreak ", "")


def test_la_correccion_sale_en_la_siguiente_ejecucion_sin_volver_a_leer(tmp_path):
    m = Mundo(tmp_path, p1=caja(0) + caja(4000, 50))
    m.pasar()
    cambio, version = m.indice()["p1"]["cambio"], m.indice()["p1"]["version"]
    corregir(m, "p1", 0, "z=7")
    assert m.indice()["p1"]["correcciones"] == ""
    m.pasar()
    p = m.indice()["p1"]
    assert "z=7" in tex(m) and tex(m).count("x=1") == 1
    assert (m.leidos, p["cambio"]) == ([2], cambio)
    assert p["version"] != version
    assert p["correcciones"] == m.disco.versiones("correcciones")[f"{identificador('p1')}.json"]
    m.pasar()
    assert m.indice()["p1"]["version"] == p["version"]


def test_se_mantiene_si_cambia_otro_recuadro_o_se_mueve(tmp_path):
    m = Mundo(tmp_path, p1=caja(0) + caja(4000, 50))
    m.pasar()
    corregir(m, "p1", 0, "z=7")
    m.pasar()
    m.onenote.poner("p1", caja(500) + caja(4000, 90))
    m.pasar()
    m.pasar()
    assert "z=7" in tex(m)
    assert (m.leidos, m.indice()["p1"]["dudas"]) == ([2, 1], 0)


def test_se_mantiene_aunque_haya_que_leer_todo_otra_vez(tmp_path):
    m = Mundo(tmp_path, p1=caja(0) + caja(4000, 50))
    m.pasar()
    corregir(m, "p1", 0, "z=7")
    p = m.indice()["p1"]
    m.disco.escribir(f"paginas/{p['id']}/{p['version']}/transcripcion.json", b"{}")
    m.pasar()
    assert "z=7" in tex(m)
    assert m.leidos == [2, 1]


def test_si_cambia_el_recuadro_corregido_se_relee_y_se_marca(tmp_path):
    m = Mundo(tmp_path, p1=caja(0) + caja(4000, 50))
    m.pasar()
    antigua = corregir(m, "p1", 0, "z=7")
    m.pasar()
    # se añade un renglón: la expresión corregida sigue escrita con los mismos trazos
    m.onenote.poner("p1", caja(0) + formula(300, 2200) + caja(4000, 50))
    m.pasar()
    m.pasar()
    assert m.leidos == [2, 1]
    assert [b["anterior"] for b in secciones(m, "p1").values()] == [antigua, ""]
    assert m.indice()["p1"]["dudas"] == 1
    assert "z=7" in tex(m)
    assert antigua in m.disco.leer(f"correcciones/{identificador('p1')}.json").decode()
    # al revisarlo otra vez deja de estar marcado
    corregir(m, "p1", 0, "z=8", fecha=2)
    m.pasar()
    assert m.indice()["p1"]["dudas"] == 0
    assert "z=8" in tex(m) and "z=7" not in tex(m)


def test_si_cambia_la_expresion_corregida_manda_la_lectura_nueva(tmp_path):
    m = Mundo(tmp_path, p1=caja(0))
    m.pasar()
    corregir(m, "p1", 0, "z=7")
    m.pasar()
    m.onenote.poner("p1", caja(0, 90))
    m.pasar()
    m.pasar()
    assert "z=7" not in tex(m) and "x=1" in tex(m)
    assert m.indice()["p1"]["dudas"] == 1


def test_un_recuadro_reescrito_se_reconoce_por_su_nombre():
    def leer(ejercicios):
        raise AssertionError("no hay nada nuevo que leer")

    def trazos(alto):
        return [Trazo(tuple(t)) for t in recuadro(0, 0, 9000, 3000) + letra(300, 300, alto)]

    [vieja] = convertir(trazos(300), None, {}, (), {h: Bloque("P5") for h in huellas(trazos(300))})[1]
    [nueva] = huellas(trazos(500))
    _, secciones_ = convertir(trazos(500), leer, {nueva: Bloque("P5")}, (), {vieja: Bloque("P5")})
    assert secciones_[nueva].anterior == vieja
    _, secciones_ = convertir(trazos(500), leer, {nueva: Bloque("P6")}, (), {vieja: Bloque("P5")})
    assert secciones_[nueva].anterior == ""


def huellas(trazos):
    from onenote_latex.recuadros import separar

    return [s.huella for s in separar(trazos)]


def test_quitar_la_correccion_devuelve_la_lectura(tmp_path):
    m = Mundo(tmp_path, p1=caja(0))
    m.pasar()
    corregir(m, "p1", 0, "z=7")
    m.pasar()
    m.disco.borrar(f"correcciones/{identificador('p1')}.json")
    m.pasar()
    assert "x=1" in tex(m) and m.leidos == [1]


def test_se_incorpora_en_una_pagina_antigua_y_con_el_limite_agotado(tmp_path):
    m = Mundo(tmp_path, vieja=caja(0))
    m.pasar()
    for k in range(80):
        m.onenote.poner(f"p{k}", None, hace=DIA)
    m.pasar()
    corregir(m, "vieja", 0, "z=7")
    m.onenote.poner("nueva", caja(0, 70), hace=2 * 3600)
    m.fallo = LimiteAlcanzado("semanal", int(HOY + DIA))
    m.pasar()
    corregir(m, "vieja", 0, "z=8")
    m.pasar()
    assert "z=8" in tex(m, "vieja")
    assert m.indice()["nueva"]["version"] == ""


@pytest.mark.parametrize("malo", [b"", b"{", b"[]", b'{"formato":9,"recuadros":{}}'])
def test_unas_correcciones_ilegibles_no_borran_lo_corregido(tmp_path, malo):
    m = Mundo(tmp_path, p1=caja(0))
    m.pasar()
    corregir(m, "p1", 0, "z=7")
    m.pasar()
    m.disco.escribir(f"correcciones/{identificador('p1')}.json", malo)
    m.pasar()
    assert "z=7" in tex(m)
    assert m.indice()["p1"]["estado"] != "hecha"


def archivo(e):
    seccion = json.loads(guardar({"h": Bloque("P1", (Renglon((e,)),))}))["secciones"]["h"]
    return json.dumps({"formato": 1, "recuadros": {"h": seccion | {"fecha": 1}}}).encode()


def test_lo_revisado_deja_de_ser_dudoso_y_lo_demas_no():
    e = Elemento("formula", "x", 0.8, (Trazo(((1.0, 2.0),)),), "y")
    assert recuperar(archivo(e))["h"].renglones[0].elementos == (e,)
    [r] = recuperar(archivo(replace(e, revisado=True)))["h"].renglones[0].elementos
    assert (r.confianza, r.otra, r.revisado) == (1.0, "", True)


def test_un_color_o_un_tipo_raro_no_llegan_al_documento():
    e = Elemento("formula", "x", 1.0, (Trazo(((1.0, 2.0),)),))
    raro = r"#}\input{x}"
    for malo in (
        replace(e, color=raro),
        replace(e, tipo="latex"),
        replace(e, trazos=(replace(e.trazos[0], color=raro),)),
    ):
        with pytest.raises(ValueError):
            recuperar(archivo(malo))


def test_lo_guardado_se_mueve_con_su_recuadro():
    def tinta(y):
        return [Trazo(tuple(t)) for t in caja(y)]

    [vieja] = huellas(tinta(0))
    assert huellas(tinta(500)) == [vieja]
    suyos = tuple(tinta(0)[1:])
    corregida = {vieja: Bloque("P1", (Renglon((Elemento("formula", "z", trazos=suyos),)),))}
    [b], _ = convertir(tinta(500), None, {}, (), corregida)
    assert b.renglones[0].elementos[0].trazos == tuple(tinta(500)[1:])


def test_el_recorte_de_la_app_llega_al_pdf_y_se_conserva_al_mover_el_recuadro(tmp_path):
    m = Mundo(tmp_path, p1=caja(0))
    m.pasar()
    corregir(m, "p1", 0, "")
    ruta = f"correcciones/{identificador('p1')}.json"
    datos = json.loads(m.disco.leer(ruta))
    [b] = datos["recuadros"].values()
    b["renglones"][0]["elementos"][0] |= {"tipo": "dibujo", "recorte": [0, 0, 200, 150]}
    m.disco.escribir(ruta, json.dumps(datos).encode())
    m.pasar()
    assert r"\clip (0,0) rectangle" in tex(m)
    m.onenote.poner("p1", caja(500))
    m.pasar()
    m.pasar()
    assert r"\clip (0,0) rectangle" in tex(m)
    assert m.leidos == [1]


@pytest.mark.parametrize("malo", [[0, 0, 0, 5], [0, 0, float("nan"), 5], [1, 2, 3], ["}", 0, 1, 1]])
def test_un_recorte_imposible_no_llega_al_latex(malo):
    e = {
        "tipo": "dibujo",
        "texto": "",
        "confianza": 1,
        "otra": "",
        "color": "",
        "trazos": [],
        "recorte": malo,
    }
    with pytest.raises(ValueError):
        elemento(e)


def test_una_expresion_separada_en_texto_y_dibujo_sale_entera(tmp_path):
    m = Mundo(tmp_path, p1=caja(0))
    m.pasar()
    corregir(m, "p1", 0, "z=7")
    ruta = f"correcciones/{identificador('p1')}.json"
    datos = json.loads(m.disco.leer(ruta))
    [b] = datos["recuadros"].values()
    [e] = b["renglones"][0]["elementos"]
    texto = e | {"tipo": "frase", "texto": "sea $z=7$ aquí", "trazos": e["trazos"][:1], "separado": "1"}
    dibujo = e | {"tipo": "dibujo", "texto": "", "trazos": e["trazos"][1:], "separado": "1"}
    b["renglones"][0]["elementos"] = [texto, dibujo]
    m.disco.escribir(ruta, json.dumps(datos).encode())
    m.pasar()
    assert "z=7" in tex(m) and tex(m).count(r"\begin{tikzpicture}") == 1
    assert (m.leidos, m.indice()["p1"]["dudas"]) == ([1], 0)


PARTE = "0b0e6c1e-5a50-4f0e-9d1c-0123456789ab"


def separar_dibujo(m, nombre="p1", parte=PARTE):
    """Lo que guarda la app al rodear el dibujo sin escribir el texto."""
    corregir(m, nombre, 0, "z=7")
    ruta = f"correcciones/{identificador(nombre)}.json"
    datos = json.loads(m.disco.leer(ruta))
    b = next(iter(datos["recuadros"].values()))
    [e] = b["renglones"][0]["elementos"]
    texto = e | {
        "tipo": "frase",
        "texto": "",
        "confianza": 0,
        "revisado": False,
        "trazos": e["trazos"][:1],
        "leer": parte,
    }
    dibujo = e | {"tipo": "dibujo", "texto": "", "trazos": e["trazos"][1:]}
    b["renglones"][0]["elementos"] = [texto, dibujo]
    m.disco.escribir(ruta, json.dumps(datos).encode())
    return len(e["trazos"])


def test_el_texto_separado_de_un_dibujo_se_lee_solo_y_una_vez(tmp_path):
    m = Mundo(tmp_path, p1=caja(0) + caja(4000, 50))
    m.pasar()
    separar_dibujo(m)
    pedidos = []
    leer = m.lector
    m.lector = lambda ejercicios: pedidos.append(ejercicios) or leer(ejercicios)
    m.pasar()
    # solo la tinta que quedó fuera del dibujo
    [[[[pieza]]]] = pedidos
    assert len(pieza.trazos) == 1
    assert "z=7" not in tex(m)
    assert tex(m).count("x=1") == 2 and tex(m).count(r"\begin{tikzpicture}") == 1
    assert m.indice()["p1"]["dudas"] == 0
    guardado = json.loads(m.archivo("p1", "transcripcion.json"))
    [leido] = guardado["partes"][PARTE]["renglones"][0]["elementos"]
    assert (leido["texto"], len(leido["trazos"])) == ("x=1", 1)
    # ni al mover el recuadro ni al cambiar otro se vuelve a leer
    m.onenote.poner("p1", caja(500) + caja(4000, 90))
    m.pasar()
    m.pasar()
    assert m.leidos == [2, 1, 1]
    assert tex(m).count("x=1") == 2 and tex(m).count(r"\begin{tikzpicture}") == 1
    # si se escribe a mano, lo leído ya no se guarda
    corregir(m, "p1", 0, "z=8", fecha=2)
    m.pasar()
    assert "partes" not in json.loads(m.archivo("p1", "transcripcion.json"))


def test_con_el_limite_agotado_el_texto_separado_espera_sin_gastar(tmp_path):
    m = Mundo(tmp_path, p1=caja(0))
    m.pasar()
    antes = m.indice()["p1"]["version"]
    m.onenote.poner("nueva", caja(0, 70), hace=2 * 3600)
    m.fallo = LimiteAlcanzado("semanal", int(HOY + DIA))
    m.pasar()
    m.fallo = None
    separar_dibujo(m)
    m.pasar()
    assert (m.leidos, m.indice()["p1"]["version"]) == ([1], antes)
    m.pasar(tiempo=2 * DIA)
    assert m.indice()["p1"]["version"] != antes
    assert tex(m).count(r"\begin{tikzpicture}") == 1


def test_un_texto_separado_en_varias_lineas_sigue_siendo_uno():
    def leida(x, texto, tipo="frase", segura=True, otra=""):
        return Leida((Trazo(((x, 0.0),)),), Texto(tipo, texto), segura, otra)

    filas = [
        [leida(1, "a) la bola")],
        [leida(2, "cae", segura=False, otra="cal")],
        [leida(3, "v=1", "formula")],
    ]
    [r] = _montar_parte(filas).renglones
    assert [(e.tipo, e.texto, e.confianza, e.otra, len(e.trazos)) for e in r.elementos] == [
        ("frase", "a) la bola cae", 0.8, "a) la bola cal", 2),
        ("formula", "v=1", 1.0, "", 1),
    ]


def test_lo_que_no_se_pudo_leer_se_reintenta_y_llega_a_un_recuadro_ya_corregido():
    ilegible = lambda ejercicios: [[[Leida(p.trazos, None) for p in f] for f in e] for e in ejercicios]  # noqa: E731
    tinta = leer(inkml(caja(0)))
    _, antes = convertir(tinta, ilegible)
    [(huella, b)] = antes.items()
    assert all(not e.texto for r in b.renglones for e in r.elementos)
    vistos = []

    def lector(ejercicios):
        vistos.append(len(ejercicios))
        return [[[Leida(p.trazos, Texto("formula", "x=1"), True) for p in f] for f in e] for e in ejercicios]

    # sin permiso para leer, todo sigue igual
    assert convertir(tinta, lector, antes, releer=False)[1] == antes
    corregida = {huella: replace(b, nombre="P7")}
    bloques, ahora = convertir(tinta, lector, antes, corregidas=corregida)
    textos = [e.texto for r in bloques[0].renglones for e in r.elementos]
    assert bloques[0].nombre == "P7" and textos and set(textos) == {"x=1"}
    assert vistos == [sum(len(r.elementos) for r in b.renglones)]
    convertir(tinta, lector, ahora, corregidas=corregida)
    assert len(vistos) == 1  # ya leído


def test_una_duda_guardada_desaparece_con_las_reglas_nuevas_sin_leer():
    def lector(_):
        raise AssertionError

    tinta = leer(inkml(caja(0)))
    _, base = convertir(
        tinta, lambda es: [[[Leida(p.trazos, Texto("formula", "x")) for p in f] for f in e] for e in es]
    )
    [(huella, b)] = base.items()

    def con(texto, otra, **mas):
        cambio = lambda e: replace(e, texto=texto, otra=otra, confianza=0.8, **mas)  # noqa: E731
        return {
            huella: replace(
                b, renglones=tuple(replace(r, elementos=tuple(map(cambio, r.elementos))) for r in b.renglones)
            )
        }

    def sale(leidas, corregidas=None):
        bloques, _ = convertir(tinta, lector, leidas, corregidas=corregidas)
        return {(e.texto, e.confianza) for r in bloques[0].renglones for e in r.elementos}

    assert sale(con("x=>y", r"x\Rightarrow y")) == {(r"x\Rightarrow y", 1.0)}
    assert sale(con("v", "V")) == {("v", 0.8)}
    # también en un recuadro corregido, salvo en lo que ha tocado el usuario
    falsa = con(r"\sin x", "sin x")
    assert sale(falsa, falsa) == {(r"\sin x", 1.0)}
    assert sale(falsa, con("z", "", revisado=True)) == {("z", 0.8)}


def test_un_nombre_de_parte_raro_no_se_admite():
    e = {"tipo": "frase", "texto": "", "confianza": 0, "otra": "", "color": "", "trazos": []}
    assert elemento(e | {"leer": PARTE}).leer == PARTE
    for malo in ("../estado", "x" * 99, 7):
        with pytest.raises((ValueError, TypeError)):
            elemento(e | {"leer": malo})
