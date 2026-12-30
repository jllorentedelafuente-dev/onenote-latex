import importlib.util
import json
import sys
from pathlib import Path

import pytest

from onenote_latex import graph

RUTA = Path(__file__).resolve().parents[1] / "herramientas/puerta_a.py"
spec = importlib.util.spec_from_file_location("puerta_a", RUTA)
puerta_a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(puerta_a)

SENUELO = "titulo-senuelo"
PERMISO = "permiso-senuelo" * 20


class RespuestaFalsa:
    status_code = 200

    def __init__(self, cuerpo, tipo="application/json"):
        self.content, self.headers = cuerpo, {"Content-Type": tipo}


def servidor_falso(self, metodo, url, **_):
    if url.endswith("includeInkML=true"):
        cuerpo = (
            b"--b\r\nContent-Type: text/html\r\n\r\n<html/>\r\n"
            b"--b\r\nContent-Type: application/inkml+xml\r\n\r\n<ink><trace>1 2</trace>"
            b"<trace>3 4</trace></ink>"
            b"\r\n--b--\r\n"
        )
        return RespuestaFalsa(cuerpo, "multipart/mixed; boundary=b")
    valor = {"id": "x", "title": SENUELO, "lastModifiedDateTime": "2026-01-01T00:00:00Z"}
    return RespuestaFalsa(json.dumps({"value": [valor]}).encode())


def test_recorrido_completo_sin_mostrar_datos(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(graph.requests.Session, "request", servidor_falso)
    monkeypatch.setattr(puerta_a, "PRIVADO", tmp_path)
    monkeypatch.setattr(puerta_a.getpass, "getpass", lambda _: PERMISO)
    monkeypatch.setattr(sys, "argv", ["puerta_a.py", SENUELO.upper(), "--carpeta", "muestras"])
    assert puerta_a.main() == 0
    salida = capsys.readouterr()
    assert "Trazos de tinta recibidos: 2" in salida.out
    assert SENUELO not in salida.out + salida.err
    assert PERMISO not in salida.out + salida.err
    archivos = [f for f in tmp_path.rglob("*") if f.is_file()]
    assert all(PERMISO.encode() not in f.read_bytes() for f in archivos)
    assert tmp_path / "muestras" / "tinta.inkml" in archivos
    assert {f.parent for f in archivos} == {tmp_path / "muestras"}


def test_la_carpeta_no_puede_salir_de_privado(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["puerta_a.py", "x", "--carpeta", "../fuera"])
    with pytest.raises(SystemExit):
        puerta_a.main()


def test_detecta_tinta_nueva_y_si_cambia_la_fecha(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(puerta_a, "PRIVADO", tmp_path)
    pagina = {"id": "x", "lastModifiedDateTime": "2026-01-01"}
    puerta_a.comparar_con_anterior(pagina, b'<i:trace id="a">1 2</i:trace>', tmp_path)
    assert capsys.readouterr().out == ""
    puerta_a.comparar_con_anterior(
        pagina, b'<i:trace id="b">1 2</i:trace><i:trace id="c">3 4</i:trace>', tmp_path
    )
    salida = capsys.readouterr().out
    assert "1 trazos nuevos" in salida and "0 que ya no están" in salida and "NO" in salida


def test_permiso_mal_pegado_se_explica_sin_mostrarlo():
    bueno = "aB3." * 100
    assert puerta_a.limpiar_permiso(f' "Bearer {bueno[:50]}\r\n{bueno[50:]}" ') == bueno
    assert puerta_a.problema_del_permiso(bueno) is None
    for malo in ("", "\x16", "secreto-corto", "…" * 300):
        aviso = puerta_a.problema_del_permiso(malo)
        assert aviso and (not malo or malo not in aviso)
