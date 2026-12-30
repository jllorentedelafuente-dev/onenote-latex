import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "herramientas"))
import bajar_todo
from test_puerta_a import PERMISO, SENUELO, RespuestaFalsa, servidor_falso

from onenote_latex import graph


@pytest.fixture
def preparado(tmp_path, monkeypatch):
    monkeypatch.setattr(graph.requests.Session, "request", servidor_falso)
    monkeypatch.setattr(bajar_todo, "PRIVADO", tmp_path)
    monkeypatch.setattr(bajar_todo.getpass, "getpass", lambda _: PERMISO)
    return tmp_path


def test_baja_todo_sin_mostrar_ni_guardar_secretos(preparado, capsys):
    assert bajar_todo.main() == 0
    salida = capsys.readouterr()
    assert "Páginas bajadas: 1  Con tinta: 1  Sin poder leer: 0" in salida.out
    assert SENUELO not in salida.out + salida.err
    archivos = [f for f in preparado.rglob("*") if f.is_file()]
    assert len(archivos) == 3
    assert all(f.is_relative_to(preparado / "onenote") for f in archivos)
    assert all(PERMISO.encode() not in f.read_bytes() for f in archivos)
    indice = json.loads((preparado / "onenote/indice.json").read_text(encoding="utf-8"))
    assert indice[0]["titulo"] == SENUELO and indice[0]["trazos"] == 2


def test_permiso_caducado_se_explica(preparado, monkeypatch, capsys):
    respuesta = RespuestaFalsa(b"{}")
    respuesta.status_code = 401
    monkeypatch.setattr(graph.requests.Session, "request", lambda *a, **k: respuesta)
    assert bajar_todo.main() == 1
    assert "caducado" in capsys.readouterr().out


def test_guarda_las_imagenes_y_cuenta_las_que_no_puede(tmp_path):
    class Cliente:
        def recurso(self, url):
            if url == "mala":
                raise ValueError
            return b"foto"

    html = b'<body><img src="buena"/><img src="mala"/></body>'
    assert bajar_todo.bajar_imagenes(Cliente(), html, tmp_path) == (1, 1)
    [archivo] = tmp_path.iterdir()
    assert archivo.read_bytes() == b"foto" and archivo.suffix == ".bin"
