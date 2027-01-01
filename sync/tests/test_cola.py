import json

import pytest
from notas_inventadas import formula, inkml, letra, png, recuadro

from onenote_latex import cola, documento
from onenote_latex.almacen import Carpeta
from onenote_latex.claude import ErrorClaude, LimiteAlcanzado, UsoExtraActivo
from onenote_latex.cola import DIA, HORA, Sincronizacion, identificador
from onenote_latex.documento import Bloque, Elemento, Renglon
from onenote_latex.graph import ContenidoPagina, ErrorGraph, Respuesta
from onenote_latex.lector_claude import FORMULA, Leida, Texto
from onenote_latex.registro import Mensaje, anotar, protegido
from onenote_latex.tinta import Trazo, leer
from onenote_latex.transcripcion import guardar, recuperar

HOY = 1_800_000_000.0
SENUELO = "SEÑUELO-7391"


class OneNoteFalso:
    def __init__(self, **paginas):
        self.paginas_, self.cerradas, self.bajadas = {}, set(), []
        self.html, self.imagen = {}, b""
        for nombre, trazos in paginas.items():
            self.poner(nombre, trazos)

    def poner(self, nombre, trazos, hace=30 * DIA, seccion="s1", titulo=None):
        creada = cola.datetime.fromtimestamp(HOY - hace, cola.datetime.now().astimezone().tzinfo)
        datos = {
            "id": nombre,
            "title": titulo or f"{SENUELO} {nombre}",
            "createdDateTime": creada.isoformat(),
        }
        self.paginas_[nombre] = (seccion, datos, trazos)

    def secciones(self):
        for s in ("s1", "s2"):
            yield {
                "id": s,
                "displayName": f"{SENUELO} {s}",
                "parentNotebook": {"displayName": "Física"},
                "parentSectionGroup": {"id": "g2", "displayName": "Prácticas"} if s == "s2" else None,
            }

    def grupos(self):
        yield {
            "id": "g2",
            "displayName": "Prácticas",
            "parentSectionGroup": {"id": "g1", "displayName": "Primero"},
        }
        yield {"id": "g1", "displayName": "Primero", "parentSectionGroup": None}

    def paginas(self, seccion):
        if seccion in self.cerradas:
            raise ErrorGraph(403)
        yield from (d for s, d, _ in self.paginas_.values() if s == seccion)

    def contenido(self, i):
        self.bajadas.append(i)
        trazos = self.paginas_[i][2]
        if isinstance(trazos, Exception):
            raise trazos
        return Respuesta("", b""), ContenidoPagina(self.html.get(i, b""), inkml(trazos) if trazos else None)

    def recurso(self, url):
        if isinstance(self.imagen, Exception):
            raise self.imagen
        return self.imagen


class Mundo:
    """Una cuenta inventada, una carpeta y un reloj que se adelanta a mano."""

    def __init__(self, raiz, **paginas):
        self.onenote, self.disco, self.ahora = OneNoteFalso(**paginas), Carpeta(raiz), HOY
        self.leidos, self.fallo = [], None

    def lector(self, ejercicios):
        if self.fallo:
            raise self.fallo
        self.leidos.append(len(ejercicios))
        return [[[Leida(p.trazos, Texto(FORMULA, "x=1"), True) for p in f] for f in e] for e in ejercicios]

    def pasar(self, tiempo=HORA / 2, **opciones):
        self.ahora += tiempo
        s = Sincronizacion(self.onenote, self.disco, self.lector, lambda: self.ahora, **opciones)
        s.ejecutar()
        return s.estado

    def indice(self):
        paginas = json.loads(self.disco.leer("indice.json"))["paginas"]
        return {p["titulo"].split()[-1]: p for p in paginas}

    def archivo(self, nombre, cual="pagina.pdf"):
        p = self.indice()[nombre]
        return self.disco.leer(f"paginas/{p['id']}/{p['version']}/{cual}")


@pytest.fixture(autouse=True)
def sin_latex(monkeypatch):
    monkeypatch.setattr(documento, "sustituir_rotas", list)
    monkeypatch.setattr(documento, "compilar", lambda tex, _=None: b"%PDF " + tex.encode())


def caja(y, distinta=0):
    """Un recuadro con una fórmula; cada valor de `distinta` da una tinta diferente."""
    return [*recuadro(0, y, 9000, 3000), *formula(300, y + 1200), *letra(1600, y + 1200, 300 + distinta)]


def test_convierte_una_pagina_y_no_la_repite(tmp_path):
    m = Mundo(tmp_path, p1=caja(0), texto=None)
    m.pasar()
    p = m.indice()["p1"]
    assert (p["estado"], p["ruta"]) == ("hecha", ["Física", f"{SENUELO} s1"])
    assert m.archivo("p1").startswith(b"%PDF")
    assert b"polyline" in m.archivo("p1", "original.svg")
    assert m.indice()["texto"]["estado"] == "omitida"
    m.pasar()
    assert m.leidos == [1]


def test_si_cambian_las_reglas_se_rehace_sin_volver_a_leer(tmp_path, monkeypatch):
    m = Mundo(tmp_path, p1=caja(0))
    m.pasar()
    antes = m.indice()["p1"]
    monkeypatch.setattr(cola, "REGLAS", cola.REGLAS + 1)
    m.pasar()
    ahora = m.indice()["p1"]
    assert ahora["version"] != antes["version"] and ahora["cambio"] == antes["cambio"]
    assert m.leidos == [1] and m.archivo("p1")


def test_rehacer_sin_leer_no_gasta_turno_y_todas_salen_a_la_primera(tmp_path, monkeypatch):
    m = Mundo(tmp_path)
    for k in range(6):
        m.onenote.poner(f"p{k}", caja(0, 10 * k), hace=(20 - k) * DIA)
    m.pasar()
    antes = {k: p["version"] for k, p in m.indice().items()}
    monkeypatch.setattr(cola, "REGLAS", cola.REGLAS + 1)
    for k in range(6, 9):  # y además hay tres nuevas
        m.onenote.poner(f"p{k}", caja(0, 10 * k), hace=(20 - k) * DIA)
    estado = m.pasar(limite=2)
    ahora = m.indice()
    assert all(ahora[k]["version"] not in ("", v) for k, v in antes.items())
    assert [k for k in ("p6", "p7", "p8") if ahora[k]["version"]] == ["p7", "p8"]
    assert ahora["p6"]["estado"] == "pendiente"
    hora = estado.actividad[-1]["hora"]
    ultimas = [a for a in estado.actividad if a["hora"] == hora]
    assert (len(ultimas), sum(a["leida"] for a in ultimas), estado.lote) == (8, 2, 2)


def test_lo_que_ha_corregido_el_usuario_va_delante(tmp_path):
    m = Mundo(tmp_path, vieja=caja(0))
    m.pasar()
    for k in range(3):
        m.onenote.poner(f"p{k}", caja(0, 10 * k + 10), hace=(5 - k) * DIA)
    m.disco.escribir(f"correcciones/{identificador('vieja')}.json", b'{"formato":1,"recuadros":{}}')
    assert m.pasar(limite=1).actividad[1]["id"] == identificador("vieja")


def test_ruta_de_una_seccion_anidada(tmp_path):
    m = Mundo(tmp_path)
    m.onenote.poner("p", caja(0), seccion="s2")
    m.pasar()
    assert m.indice()["p"]["ruta"] == ["Física", "Primero", "Prácticas", f"{SENUELO} s2"]


def test_solo_lee_el_recuadro_que_cambia_y_deja_una_version(tmp_path):
    m = Mundo(tmp_path, p1=caja(0) + caja(4000) + caja(8000))
    m.pasar()
    m.onenote.poner("p1", caja(0) + caja(4000, 90) + caja(8000))
    antes = m.archivo("p1")
    m.pasar()  # acaba de cambiar: puede faltar tinta
    assert m.leidos == [3]
    assert m.archivo("p1") == antes
    m.pasar()
    assert m.leidos == [3, 1]
    assert len(list((tmp_path / "paginas" / identificador("p1")).iterdir())) == 1


def test_no_lee_mientras_se_esta_escribiendo(tmp_path):
    m = Mundo(tmp_path)
    m.onenote.poner("p", caja(0), hace=60)
    m.pasar(0)
    for k in range(1, 4):
        m.onenote.poner("p", caja(0) + formula(300, 300 + 100 * k), hace=60)
        m.pasar()
    assert m.leidos == []
    m.pasar()
    assert m.leidos == [1]


def test_primero_lo_reciente_y_continua_donde_lo_dejo(tmp_path):
    m = Mundo(tmp_path)
    for k in range(4):
        m.onenote.poner(f"p{k}", caja(0, 10 * k), hace=(10 - k) * DIA)
    m.pasar(limite=2)
    hechas = {k for k, p in m.indice().items() if p["version"]}
    assert hechas == {"p3", "p2"}
    m.onenote.poner("nueva", caja(0, 90), hace=2 * HORA)
    m.pasar(limite=1)
    assert m.indice()["nueva"]["version"]
    m.pasar()
    assert all(p["version"] for p in m.indice().values())
    assert sum(m.leidos) == 5


def test_una_interrupcion_no_deja_una_pagina_a_medias_ni_repite_la_lectura(tmp_path, monkeypatch):
    m = Mundo(tmp_path, p1=caja(0))
    m.pasar()
    antes = m.archivo("p1")
    m.onenote.poner("p1", caja(0, 90))
    m.pasar()
    escribir = m.disco.escribir

    def cortar(ruta, datos):
        if ruta.endswith(".svg"):
            raise KeyboardInterrupt
        escribir(ruta, datos)

    monkeypatch.setattr(m.disco, "escribir", cortar)
    with pytest.raises(KeyboardInterrupt):
        m.pasar()
    assert m.archivo("p1") == antes
    monkeypatch.undo()
    monkeypatch.setattr(documento, "sustituir_rotas", list)
    monkeypatch.setattr(documento, "compilar", lambda tex, _: b"%PDF nuevo")
    m.pasar()
    assert m.archivo("p1") == b"%PDF nuevo"
    assert m.leidos == [1, 1]


def test_si_el_pdf_falla_se_conserva_el_anterior_y_no_se_insiste(tmp_path, monkeypatch):
    m = Mundo(tmp_path, p1=caja(0))
    m.pasar()
    antes = m.archivo("p1")
    m.onenote.poner("p1", caja(0, 90))
    intentos = []
    monkeypatch.setattr(documento, "compilar", lambda tex, _: intentos.append(1))
    for _ in range(8):
        m.pasar()
    assert m.archivo("p1") == antes
    assert (len(intentos), m.leidos) == (3, [1, 1])
    assert m.indice()["p1"]["estado"] == "error"
    m.pasar(DIA)
    assert len(intentos) == 4


def test_eliminada_conserva_su_pdf_y_una_seccion_cerrada_no_elimina(tmp_path):
    m = Mundo(tmp_path, p1=caja(0), p2=caja(0, 70))
    m.onenote.poner("p3", caja(0, 80), seccion="s2")
    m.pasar()
    del m.onenote.paginas_["p1"]
    m.onenote.cerradas = {"s2"}
    estado = m.pasar()
    assert {k: p["eliminada"] for k, p in m.indice().items()} == {"p1": True, "p2": False, "p3": False}
    assert m.archivo("p1").startswith(b"%PDF")
    assert estado.secciones_omitidas == 1


def test_lo_borrado_va_a_eliminados_y_vuelve_a_su_sitio_si_se_recupera(tmp_path):
    m = Mundo(tmp_path, p1=caja(0), sin_pdf=None)
    m.onenote.poner("p2", caja(0, 80), seccion="s2")
    m.pasar()
    antes = m.indice()
    borradas, m.onenote.paginas_ = m.onenote.paginas_, {}
    m.pasar()
    m.pasar()
    ahora = m.indice()
    assert {k: p["ruta"] for k, p in ahora.items()} == {
        "p1": ["Eliminados", "Física", f"{SENUELO} s1"],
        "p2": ["Eliminados", "Física", "Primero", "Prácticas", f"{SENUELO} s2"],
    }
    assert m.archivo("p1").startswith(b"%PDF")
    m.onenote.paginas_ = borradas
    m.pasar()
    assert m.indice()["p1"] == antes["p1"]
    assert sum(m.leidos) == 2


def test_borrar_toda_la_tinta_conserva_el_pdf(tmp_path):
    m = Mundo(tmp_path, p1=caja(0))
    m.pasar()
    m.onenote.poner("p1", None)
    m.pasar()
    assert m.archivo("p1").startswith(b"%PDF")


def test_cambiar_el_titulo_rehace_el_pdf_sin_volver_a_leer(tmp_path):
    m = Mundo(tmp_path, p1=caja(0))
    m.pasar()
    m.onenote.poner("p1", caja(0), titulo="Otro p1")
    m.pasar()
    m.pasar()
    assert b"Otro p1" in m.archivo("p1")
    assert m.leidos == [1]


def test_en_el_limite_espera_a_que_se_renueve(tmp_path):
    m = Mundo(tmp_path, p1=caja(0), p2=caja(0, 70))
    m.fallo = LimiteAlcanzado("semanal", int(HOY + DIA))
    assert m.pasar().aviso == "limite"
    m.fallo = None
    assert m.pasar().aviso == "limite"
    assert m.leidos == []
    assert m.pasar(DIA).aviso == ""
    assert len(m.leidos) == 2


def test_con_uso_extra_se_detiene_y_avisa(tmp_path):
    m = Mundo(tmp_path, p1=caja(0), p2=caja(0, 70))
    m.fallo = UsoExtraActivo("x")
    assert m.pasar().aviso == "uso_extra"
    assert len(m.onenote.bajadas) == 1


def test_un_fallo_no_impide_las_demas(tmp_path):
    m = Mundo(tmp_path, mala=ErrorGraph(404), rara=RuntimeError(SENUELO), buena=caja(0))
    m.pasar()
    assert m.indice()["buena"]["version"]


def test_si_claude_no_responde_no_se_prueba_con_todas(tmp_path):
    m = Mundo(tmp_path, **{f"p{k}": caja(0, 10 * k) for k in range(5)})
    m.fallo = ErrorClaude("x")
    m.pasar()
    assert len(m.onenote.bajadas) == 2


def test_todas_se_revisan_al_menos_una_vez_al_dia(tmp_path):
    m = Mundo(tmp_path)
    for k in range(300):
        m.onenote.poner(f"p{k}", None, hace=(k + 1) * DIA)
    m.pasar()
    m.onenote.bajadas.clear()
    for _ in range(48):
        m.pasar()
    assert len(set(m.onenote.bajadas)) == 300


def test_el_registro_no_contiene_nada_privado(tmp_path, capsys):
    m = Mundo(tmp_path, a=RuntimeError(SENUELO), b=caja(0), c=ErrorGraph(500))
    m.pasar()

    def falla():
        raise RuntimeError(SENUELO) from ValueError(SENUELO)

    assert protegido(falla) == 1
    salida = "".join(capsys.readouterr())
    assert SENUELO not in salida and "Física" not in salida and identificador("b") not in salida
    permitidos = tuple(x.value for x in Mensaje)
    assert all(linea.startswith(permitidos) for linea in salida.splitlines())
    for malo in ((SENUELO, None), (Mensaje.FIN, SENUELO), (Mensaje.FIN, True), (Mensaje.FIN, 3)):
        with pytest.raises(TypeError):
            anotar(*malo)


@pytest.mark.parametrize("etapa", ["lector", "latex", "guardar", "listar"])
def test_un_error_en_cualquier_etapa_no_revela_nada(etapa, tmp_path, capsys, monkeypatch):
    m = Mundo(tmp_path, p1=caja(0))

    def falla(*_):
        raise OSError(SENUELO)

    if etapa == "lector":
        m.fallo = OSError(SENUELO)
    objeto, nombre = {
        "lector": (m, "nada"),
        "latex": (documento, "compilar"),
        "guardar": (m.disco, "escribir"),
        "listar": (m.onenote, "secciones"),
    }[etapa]
    monkeypatch.setattr(objeto, nombre, falla, raising=False)
    protegido(m.pasar)
    salida = "".join(capsys.readouterr())
    assert SENUELO not in salida and "Traceback" not in salida
    assert Mensaje.FALLIDAS in salida or "código: 40" in salida


def test_la_transcripcion_se_recupera_igual():
    e = Elemento(
        "frase", "así $x$", 0.8, (Trazo(((1.0, 2.0), (3.5, 4.0)), "#E71225", 20.0),), "asi", "#000000"
    )
    secciones = {"h": Bloque("P1", (Renglon((e,), "a"),))}
    assert recuperar(guardar(secciones)) == secciones
    for malo in (None, b"", b"{", b"[]", b'{"formato":0}', b'{"formato":1,"secciones":{"a":1}}'):
        assert recuperar(malo) == {}


def test_un_color_raro_no_llega_al_documento():
    assert leer(inkml([(formula(0, 0)[0], r"#}\input{x}")]))[0].color == "#000000"


def con_foto(url="https://x/1", texto="Enunciado"):
    return (
        f'<body><div style="position:absolute;left:20px;top:20px"><p>{texto}</p>'
        f'<img src="{url}" width="50" height="20"/></div></body>'
    ).encode()


def test_lo_tecleado_se_publica_sin_pasar_por_el_lector(tmp_path):
    m = Mundo(tmp_path, p1=caja(0))
    m.onenote.html["p1"], m.onenote.imagen = con_foto(), png()
    m.pasar()
    tex = m.archivo("p1", "pagina.tex").decode()
    assert "Enunciado" in tex and "{imagen1.png}" in tex
    assert m.archivo("p1", "imagen1.png").startswith(b"\x89PNG")
    # otra dirección para la misma imagen no es un cambio; otro texto sí, y no hay que volver a leer
    m.onenote.html["p1"] = con_foto("https://x/2")
    m.pasar()
    assert m.leidos == [1] and m.indice()["p1"]["estado"] == "hecha"
    m.onenote.html["p1"] = con_foto(texto="Corregido")
    m.pasar()
    m.pasar()
    assert "Corregido" in m.archivo("p1", "pagina.tex").decode() and m.leidos == [1]


def test_una_imagen_que_falta_no_deja_la_pagina_sin_pdf(tmp_path):
    m = Mundo(tmp_path, p1=caja(0))
    m.onenote.html["p1"], m.onenote.imagen = con_foto(), ErrorGraph(404)
    m.pasar()
    assert "Imagen que no se ha podido incluir" in m.archivo("p1", "pagina.tex").decode()


def test_si_microsoft_falla_un_momento_se_reintenta_sin_gastar_lectura(tmp_path):
    m = Mundo(tmp_path, p1=caja(0))
    m.onenote.html["p1"], m.onenote.imagen = con_foto(), ErrorGraph(503)
    m.pasar()
    assert m.leidos == [] and m.indice()["p1"]["estado"] == "pendiente"
    m.onenote.imagen = png()
    m.pasar()
    assert m.indice()["p1"]["estado"] == "hecha"
