import dataclasses
import json
import shutil

import pytest
from cuadernos_inventados import AMARILLO, boligrafo, cuaderno, imagen, pdf, texto, tinta, trazo
from notas_inventadas import formula, letra, png, recuadro
from nube_falsa import Nube
from test_cola import HOY, SENUELO, Mundo, sin_latex  # noqa: F401

from onenote_latex import cuadernos, documento
from onenote_latex.almacen import Carpeta, OneDrive
from onenote_latex.cola import DIA, identificador
from onenote_latex.graph import ClienteGraph, ErrorGraph
from onenote_latex.texto import SIN_HOJA


def pagina(y=0, distinta=0):
    return tinta(
        [*recuadro(0, y, 9000, 3000), *formula(300, y + 1200), *letra(1600, y + 1200, 300 + distinta)]
    )


class Mesa(Mundo):
    """Un mundo donde además GoodNotes deja copias. Cuenta las que se descargan."""

    def __init__(self, raiz, **paginas):
        super().__init__(raiz, **paginas)
        self.raiz, self.bajadas = raiz, []
        leer = self.disco.leer_copia
        self.disco.leer_copia = lambda c: (self.bajadas.append(c.ruta[-1]), leer(c))[1]

    def copiar(self, ruta, paginas, **opciones):
        self.dejar(ruta, cuaderno(paginas, creada=HOY - 30 * DIA, **opciones))

    def dejar(self, ruta, datos):
        archivo = self.raiz / "goodnotes" / f"{ruta}.goodnotes"
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_bytes(datos)

    def titulos(self):
        indice = json.loads(self.disco.leer("indice.json"))
        return {p["titulo"]: p for p in indice["paginas"]}


def test_convierte_sus_paginas_junto_a_las_de_onenote(tmp_path):
    m = Mesa(tmp_path, nota=[*recuadro(0, 0, 9000, 3000), *formula(300, 1200)])
    m.copiar("Física/Óptica", {1: pagina(), 2: pagina(0, 60), 3: []})
    m.copiar("Suelto", {1: pagina(0, 30)}, id_="C2")
    m.pasar()
    t = m.titulos()
    assert set(t) == {f"{SENUELO} nota", "Óptica, página 1", "Óptica, página 2", "Óptica, página 3", "Suelto"}
    assert t["Óptica, página 1"]["ruta"] == ["GoodNotes", "Física", "Óptica"]
    assert t["Suelto"]["ruta"] == ["GoodNotes", "Suelto"]
    assert [t[f"Óptica, página {k}"]["estado"] for k in (1, 2, 3)] == ["hecha", "hecha", "omitida"]


def test_sin_cambios_no_descarga_ni_lee_nada(tmp_path):
    m = Mesa(tmp_path)
    m.copiar("A", {1: pagina(), 2: pagina(0, 60)})
    m.pasar()
    leidos, m.bajadas[:] = list(m.leidos), []
    m.pasar()
    assert (m.bajadas, m.leidos) == ([], leidos)


def test_solo_lee_la_pagina_que_cambia(tmp_path):
    m = Mesa(tmp_path)
    m.copiar("A", {1: pagina(), 2: pagina(0, 60)})
    m.pasar()
    m.leidos.clear()
    m.copiar("A", {1: pagina(), 2: pagina(0, 90)}, cambio=2000.0)
    m.pasar()
    m.pasar()  # acaba de cambiar: espera a que se deje de escribir
    assert m.leidos == [1]


def test_insertar_una_pagina_cambia_los_numeros_sin_volver_a_leer(tmp_path):
    m = Mesa(tmp_path)
    m.copiar("A", {1: pagina(), 2: pagina(0, 60)})
    m.pasar()
    ids = {t: p["id"] for t, p in m.titulos().items()}
    m.leidos.clear()
    m.copiar("A", {1: pagina(), 5: [], 2: pagina(0, 60)}, cambio=2000.0)
    m.pasar()
    assert m.titulos()["A, página 3"]["id"] == ids["A, página 2"]
    assert m.leidos == []


def test_cambiar_el_nombre_o_la_carpeta_no_repite_paginas(tmp_path):
    m = Mesa(tmp_path)
    m.copiar("Antes", {1: pagina()})
    m.pasar()
    m.leidos.clear()
    m.copiar("Carpeta/Después", {1: pagina()})  # GoodNotes no borra la copia vieja
    m.pasar()
    assert list(m.titulos()) == ["Después"]
    assert m.leidos == []


def test_un_cuaderno_borrado_va_a_eliminados_y_uno_ilegible_no(tmp_path):
    m = Mesa(tmp_path)
    m.copiar("A", {1: pagina()})
    m.copiar("B", {1: pagina(0, 60)}, id_="C2")
    m.pasar()
    m.dejar("A", b"a medio subir")
    (tmp_path / "goodnotes/B.goodnotes").unlink()
    m.bajadas.clear()
    estado = m.pasar()
    assert estado.cuadernos_ilegibles == 1
    fichas = {f.titulo: f.eliminada for f in estado.paginas.values()}
    assert fichas == {"A": False, "B": True}
    m.bajadas.clear()
    m.pasar()
    assert m.bajadas == []  # hasta que no cambie no se vuelve a probar
    m.copiar("A", {1: pagina()}, cambio=3000.0)
    assert m.pasar().cuadernos_ilegibles == 0


def test_un_cuaderno_enorme_no_se_descarga(tmp_path, monkeypatch):
    monkeypatch.setattr(cuadernos, "BYTES_MAX", 10)
    m = Mesa(tmp_path)
    m.copiar("A", {1: pagina()})
    assert m.pasar().cuadernos_ilegibles == 1
    assert m.bajadas == []


def test_si_no_da_tiempo_a_mirarlos_todos_sigue_otro_dia(tmp_path):
    m = Mesa(tmp_path)
    m.copiar("A", {1: pagina()})
    m.pasar()
    m.copiar("A", {1: pagina(0, 60)}, cambio=2000.0)
    c = cuadernos.Cuadernos(m.disco, m.pasar().cuadernos, identificador)
    m.copiar("A", {1: pagina(0, 90)}, cambio=3000.0)
    c.listar(lambda: 1.0, 0.0)
    assert not c.paginas and len(c.sin_abrir) == 1  # ni eliminada ni al día


def test_quien_no_tiene_onenote(tmp_path):
    m = Mesa(tmp_path)

    def sin_cuenta():
        raise ErrorGraph(404)

    m.onenote.secciones = sin_cuenta
    with pytest.raises(ErrorGraph):
        m.pasar()
    m.copiar("A", {1: pagina()})
    m.pasar()
    assert m.titulos()["A"]["estado"] == "hecha"


@pytest.mark.parametrize("estado", [401, 429, 503])
def test_un_fallo_pasajero_de_onenote_no_se_calla(tmp_path, estado):
    m = Mesa(tmp_path)
    m.copiar("A", {1: pagina()})

    def fallar():
        raise ErrorGraph(estado)

    m.onenote.secciones = fallar
    with pytest.raises(ErrorGraph):
        m.pasar()


def test_texto_imagenes_y_fluorescente(tmp_path):
    m = Mesa(tmp_path)
    foto = imagen("FOTO", 0, 4000, 3000, 2000)
    subrayado = trazo(boligrafo([(0, 0), (900, 0)], 24), AMARILLO, fluorescente=True)
    escrito = texto(0, 9000, ("Hola", {}, {}))
    m.copiar("A", {1: [*pagina(), foto, subrayado, escrito]}, adjuntos={"FOTO": png(20, 20)})
    m.pasar()
    p = m.titulos()["A"]
    carpeta = f"paginas/{p['id']}/{p['version']}"
    tex = m.disco.leer(f"{carpeta}/pagina.tex").decode()
    assert "Hola" in tex and "includegraphics" in tex
    assert m.disco.leer(f"{carpeta}/original.svg").count(b'opacity="0.4"') == 1


def test_la_hoja_impresa_y_lo_resaltado(tmp_path, monkeypatch):
    m = Mesa(tmp_path)
    pedidas = []
    monkeypatch.setattr(
        documento, "extraer_hoja", lambda datos, n: (pedidas.append((datos, n)), b"%PDF h")[1]
    )
    papel = {"adjuntos": {"PAPEL": pdf("Uno", "Dos")}, "hoja": 2}
    m.copiar("A", {1: pagina()}, **papel)
    m.pasar()
    p = m.titulos()["A"]
    carpeta = f"paginas/{p['id']}/{p['version']}"
    assert pedidas == [(papel["adjuntos"]["PAPEL"], 2)]
    assert m.disco.leer(f"{carpeta}/hoja.pdf") == b"%PDF h"
    assert "{hoja.pdf}" in m.disco.leer(f"{carpeta}/pagina.tex").decode()
    # subrayar algo rehace el PDF, pero no se vuelve a leer nada
    m.leidos.clear()
    raya = trazo(boligrafo([(300, 1300), (2000, 1300)], 24), AMARILLO, fluorescente=True)
    m.copiar("A", {1: [*pagina(), raya]}, cambio=2000.0, **papel)
    m.pasar()
    m.pasar()
    p2 = m.titulos()["A"]
    assert p2["version"] != p["version"] and m.leidos == []
    assert r"\resalta{marca" in m.disco.leer(f"paginas/{p2['id']}/{p2['version']}/pagina.tex").decode()


def test_si_la_hoja_no_se_puede_sacar_se_dice(tmp_path, monkeypatch):
    m = Mesa(tmp_path)
    monkeypatch.setattr(documento, "extraer_hoja", lambda datos, n: None)
    m.copiar("A", {1: pagina()}, adjuntos={"PAPEL": pdf("Uno")})
    m.pasar()
    p = m.titulos()["A"]
    assert SIN_HOJA in m.disco.leer(f"paginas/{p['id']}/{p['version']}/pagina.tex").decode()


def test_una_correccion_se_aplica_sin_que_cambie_el_cuaderno(tmp_path):
    m = Mesa(tmp_path)
    m.copiar("A", {1: pagina()})
    m.pasar()
    i = m.titulos()["A"]["id"]
    m.bajadas.clear()
    m.disco.escribir(f"correcciones/{i}.json", b"{}")
    m.pasar()
    assert m.bajadas == ["A.goodnotes"]


def test_la_copia_en_onedrive(tmp_path):
    nube = Nube({}, {})
    disco = OneDrive(ClienteGraph(nube.permiso, nube))
    assert disco.copias() == []
    nube.archivos |= {
        "goodnotes/Suelto.goodnotes": b"1",
        "goodnotes/Año 1/C++ & 50%.goodnotes": b"2",
        "goodnotes/Año 1/apuntes.pdf": b"3",
        "indice.json": b"4",
    }
    copias = {c.ruta: c for c in disco.copias()}
    assert set(copias) == {("Suelto.goodnotes",), ("Año 1", "C++ & 50%.goodnotes")}
    assert disco.leer_copia(copias["Año 1", "C++ & 50%.goodnotes"]) == b"2"
    with pytest.raises(ValueError):
        disco.leer_copia(dataclasses.replace(copias["Suelto.goodnotes",], ruta=("..", "indice.json")))


def test_la_carpeta_local_y_onedrive_ven_lo_mismo(tmp_path):
    m = Mesa(tmp_path)
    assert Carpeta(tmp_path).copias() == []
    m.copiar("x/B", {1: []})
    assert [c.ruta for c in Carpeta(tmp_path).copias()] == [("x", "B.goodnotes")]
    shutil.rmtree(tmp_path / "goodnotes")
    assert m.disco.copias() == []
