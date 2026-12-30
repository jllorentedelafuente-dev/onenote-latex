"""Un paquete alterado no puede quedar instalado, ni siquiera a medias."""

import hashlib
import importlib.util
import io
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("instalar_claude", RAIZ / "scripts/instalar_claude.py")
instalador = importlib.util.module_from_spec(spec)
spec.loader.exec_module(instalador)

BUENO = b"programa bueno" * 1000


@pytest.fixture
def servidor(monkeypatch):
    ficha = ("claude", len(BUENO), hashlib.sha256(BUENO).hexdigest())
    monkeypatch.setitem(instalador.ARCHIVOS, "linux-x64", ficha)
    monkeypatch.setattr(instalador, "TROZO", 999)
    monkeypatch.setattr(instalador.platform, "system", lambda: "Linux")
    monkeypatch.setattr(instalador.platform, "machine", lambda: "x86_64")

    class Servidor:
        datos, pedidos = BUENO, []

        def abrir(self, url):
            self.pedidos.append(url)
            if isinstance(self.datos, Exception):
                raise self.datos
            return io.BytesIO(self.datos)

    s = Servidor()
    s.pedidos = []
    return s


def archivos(carpeta):
    return [a for a in carpeta.rglob("*") if a.is_file()]


def test_instala_el_previsto_y_no_lo_descarga_dos_veces(tmp_path, servidor):
    programa = instalador.instalar(tmp_path, "linux-x64", servidor.abrir)
    assert programa.read_bytes() == BUENO
    assert instalador.instalar(tmp_path, "linux-x64", servidor.abrir) == programa
    [url] = servidor.pedidos
    assert url.startswith("https://downloads.claude.ai/") and instalador.VERSION in url
    assert archivos(tmp_path) == [programa]


@pytest.mark.parametrize(
    "datos",
    [BUENO[:-1] + b"X", BUENO[:-1], BUENO + b"X", BUENO * 50, b""],
    ids=["un byte cambiado", "cortado", "con algo añadido", "enorme", "vacío"],
)
def test_uno_alterado_se_rechaza_y_no_deja_nada(datos, tmp_path, servidor):
    servidor.datos = datos
    with pytest.raises(instalador.Rechazado):
        instalador.instalar(tmp_path, "linux-x64", servidor.abrir)
    assert archivos(tmp_path) == []


def test_uno_alterado_en_la_cache_se_sustituye_o_se_borra(tmp_path, servidor):
    programa = instalador.instalar(tmp_path, "linux-x64", servidor.abrir)
    programa.write_bytes(BUENO[:-1] + b"X")
    assert instalador.instalar(tmp_path, "linux-x64", servidor.abrir).read_bytes() == BUENO
    programa.write_bytes(b"otro")
    servidor.datos = OSError("sin red")
    with pytest.raises(OSError):
        instalador.instalar(tmp_path, "linux-x64", servidor.abrir)
    assert archivos(tmp_path) == []


def test_si_se_rechaza_no_da_ninguna_ruta_que_ejecutar(tmp_path, servidor, monkeypatch, capsys):
    servidor.datos = b"malo"
    monkeypatch.setattr(instalador.instalar, "__defaults__", (servidor.abrir,))
    assert instalador.main([str(tmp_path)]) == 1
    salida = capsys.readouterr()
    assert salida.out == "" and "RECHAZADO" in salida.err
    monkeypatch.setattr(instalador.platform, "machine", lambda: "arm64")
    assert instalador.main([str(tmp_path)]) == 1


def test_las_huellas_fijadas_tienen_su_forma():
    for _, tamano, huella in instalador.ARCHIVOS.values():
        assert tamano > 0 and re.fullmatch("[0-9a-f]{64}", huella)
