import pytest

from onenote_latex.almacen import Carpeta, OneDrive
from onenote_latex.graph import ClienteGraph, ErrorGraph, Respuesta, separar

INKML = b'<inkml:ink><inkml:trace id="t0">1 2, 3 4</inkml:trace></inkml:ink>'
MULTIPARTE = (
    b"--abc\r\nContent-Type: text/html\r\n\r\n<html>hola</html>\r\n"
    b"--abc\r\nContent-Type: application/inkml+xml\r\n\r\n" + INKML + b"\r\n--abc--\r\n"
)


class RespuestaFalsa:
    def __init__(self, estado=200, cuerpo=b"{}", **cabeceras):
        self.status_code, self.content = estado, cuerpo
        self.headers = {k.replace("_", "-"): v for k, v in cabeceras.items()}


class SesionFalsa:
    def __init__(self, *respuestas):
        self.respuestas, self.urls, self.pedidos = list(respuestas), [], []

    def request(self, metodo, url, **opciones):
        assert opciones["allow_redirects"] is False
        self.pedidos.append((metodo, url, opciones["headers"], opciones["data"]))
        self.urls.append(url)
        return self.respuestas.pop(0)


def test_separa_html_y_tinta():
    contenido = separar(Respuesta("multipart/mixed; boundary=abc", MULTIPARTE))
    assert contenido.html.strip() == b"<html>hola</html>"
    assert contenido.inkml.strip() == INKML


def test_pagina_sin_tinta():
    assert separar(Respuesta("text/html", b"<html/>")).inkml is None


def test_espera_lo_que_pide_microsoft_y_pagina():
    siguiente = b'{"value":[{"id":"1"}],"@odata.nextLink":"https://graph.microsoft.com/v1.0/x"}'
    sesion = SesionFalsa(
        RespuestaFalsa(429, Retry_After="7"),
        RespuestaFalsa(cuerpo=siguiente),
        RespuestaFalsa(cuerpo=b'{"value":[{"id":"2"}]}'),
    )
    esperas = []
    cliente = ClienteGraph("t", sesion, esperas.append)
    assert [p["id"] for p in cliente.paginas("s")] == ["1", "2"]
    assert esperas == [7]


def test_el_permiso_no_sale_de_graph():
    ajeno = b'{"value":[],"@odata.nextLink":"https://graph.microsoft.com.malo.example/x"}'
    sesion = SesionFalsa(RespuestaFalsa(cuerpo=ajeno))
    with pytest.raises(ValueError):
        list(ClienteGraph("t", sesion).paginas("s"))
    assert len(sesion.urls) == 1


def test_el_error_no_revela_datos():
    sesion = SesionFalsa(RespuestaFalsa(404, b"titulo-secreto"))
    with pytest.raises(ErrorGraph) as error:
        ClienteGraph("t", sesion).contenido("id-secreto")
    assert "secreto" not in str(error.value)


def test_onedrive_guarda_en_su_carpeta_y_descarga_sin_enviar_el_permiso():
    descarga = RespuestaFalsa(302, Location="https://almacen.example/archivo?clave=1")
    sesion = SesionFalsa(RespuestaFalsa(201), descarga, RespuestaFalsa(cuerpo=b"pdf"), RespuestaFalsa(404))
    disco = OneDrive(ClienteGraph("permiso", sesion))
    disco.escribir("paginas/ab12/pagina.pdf", b"pdf")
    assert disco.leer("paginas/ab12/pagina.pdf") == b"pdf"
    assert disco.leer("no-existe.json") is None
    carpeta = "https://graph.microsoft.com/v1.0/me/drive/special/approot:/"
    assert sesion.pedidos[0][:2] == ("PUT", carpeta + "paginas/ab12/pagina.pdf:/content")
    assert [bool(p[2]) for p in sesion.pedidos] == [True, True, False, True]


@pytest.mark.parametrize("ruta", ["../x", "a/../b", "/a", "a//b", "Título", "a:/b", "", "a/"])
def test_una_ruta_no_puede_salir_de_la_carpeta(ruta, tmp_path):
    with pytest.raises(ValueError):
        Carpeta(tmp_path).escribir(ruta, b"")


def test_versiones_de_una_carpeta():
    cuerpo = b'{"value":[{"name":"ab.json","cTag":"c1"},{"name":"carpeta"}]}'
    sesion = SesionFalsa(RespuestaFalsa(cuerpo=cuerpo), RespuestaFalsa(404), RespuestaFalsa(403))
    disco = OneDrive(ClienteGraph("permiso", sesion))
    assert disco.versiones("correcciones") == {"ab.json": "c1"}
    assert disco.versiones("correcciones") == {}
    with pytest.raises(ErrorGraph):
        disco.versiones("correcciones")
    assert "/approot:/correcciones:/children?" in sesion.urls[0]
