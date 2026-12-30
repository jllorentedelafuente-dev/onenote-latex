import json
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "herramientas"))
import autorizar
from test_autorizacion import GH, Microsoft, Respuesta

from onenote_latex import autorizacion
from onenote_latex.autorizacion import Credencial, ErrorAutorizacion, GitHub

APP = "00000000-1111-2222-3333-444444444444"
CODIGO, CREDENCIAL, PERMISO = "CODIGO-SEÑUELO", "CREDENCIAL-SEÑUELO", "PERMISO-SEÑUELO"
DADOS = "Notes.Read Files.ReadWrite.AppFolder"


def entrega(**cambios):
    return Respuesta(200, {"access_token": PERMISO, "refresh_token": CREDENCIAL, "scope": DADOS} | cambios)


class PC:
    """El navegador, Microsoft y `gh`, simulados. El servidor que espera la respuesta es el de verdad."""

    def __init__(self, raiz, monkeypatch):
        self.raiz, self.preguntas, self.paginas = raiz, [], []
        self.contesta = lambda p: {"code": CODIGO, "state": p["state"]}
        self.microsoft = Microsoft(entrega())
        self.codigo_gh = "0"
        real = requests.Session
        self.http = real()
        monkeypatch.setattr(autorizacion.requests, "Session", lambda: self.microsoft)
        monkeypatch.setattr(autorizar.webbrowser, "open", self.abrir)
        monkeypatch.setattr(autorizar, "GitHub", self.github)
        self.publicada = 0
        monkeypatch.setattr(GitHub, "publicar_app", self.publicar)

    def publicar(self, _=None):
        self.publicada += 1
        return True

    def github(self, repositorio, entorno):
        self.gh = GitHub(repositorio, entorno, None, [*GH, str(self.raiz / "gh.json"), self.codigo_gh])
        return self.gh

    def abrir(self, url):
        p = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        self.preguntas.append((url, p))

        def navegar():
            for d in [self.contesta(p)] if isinstance(self.contesta(p), dict) else self.contesta(p):
                r = self.http.request("POST", p["redirect_uri"].replace("localhost", "127.0.0.1"), data=d)
                self.paginas.append((r.status_code, r.text))

        self.hilo = threading.Thread(target=navegar)
        self.hilo.start()
        return True

    def autorizar(self):
        try:
            return autorizar.main([APP, "yo/repo"])
        finally:
            if self.preguntas:
                self.hilo.join(10)


@pytest.fixture
def pc(tmp_path, monkeypatch):
    return PC(tmp_path, monkeypatch)


def test_guarda_la_credencial_en_github(pc):
    assert pc.autorizar() == 0
    gh = json.loads((pc.raiz / "gh.json").read_text(encoding="utf-8"))
    assert gh["orden"][:3] == ["secret", "set", "MICROSOFT_CREDENCIAL"]
    assert Credencial.de(gh["entrada"]).valor == CREDENCIAL
    assert pc.publicada == 1
    [(url, p)] = pc.preguntas
    assert url.startswith("https://login.microsoftonline.com/consumers/")
    assert (p["response_mode"], p["code_challenge_method"]) == ("form_post", "S256")
    [(_, datos)] = pc.microsoft.pedidos
    assert (datos["code"], datos["redirect_uri"]) == (CODIGO, p["redirect_uri"])
    assert datos["code_verifier"] not in url
    assert pc.paginas[0][0] == 200 and CODIGO not in pc.paginas[0][1]


@pytest.mark.parametrize("codigo_gh", ["0", "1"])
def test_la_credencial_no_se_ve_ni_queda_en_disco(codigo_gh, pc, monkeypatch, capfd):
    temporal, actual = pc.raiz / "temporal", pc.raiz / "actual"
    temporal.mkdir()
    actual.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporal))
    for v in ("TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(v, str(temporal))
    monkeypatch.chdir(actual)
    monkeypatch.setattr(GitHub, "preparado", lambda _: True)
    pc.codigo_gh = codigo_gh
    assert pc.autorizar() == int(codigo_gh)
    salida = "".join(capfd.readouterr())
    assert salida
    ordenes = " ".join(json.loads((pc.raiz / "gh.json").read_text(encoding="utf-8"))["orden"])
    for secreto in (CODIGO, CREDENCIAL, PERMISO):
        assert secreto not in salida + ordenes + pc.preguntas[0][0]
    assert [*temporal.rglob("*"), *actual.rglob("*")] == []


def test_sin_github_preparado_no_se_pide_nada(pc):
    pc.codigo_gh = "1"
    assert pc.autorizar() == 1
    assert pc.preguntas == []


def test_una_respuesta_ajena_no_sirve_y_se_sigue_esperando(pc):
    pc.contesta = lambda p: [
        {"code": "ajeno", "state": "otro"},
        {"code": "ajeno"},
        {"relleno": "x" * 30_000, "state": p["state"]},
        {"code": CODIGO, "state": p["state"]},
    ]
    assert pc.autorizar() == 0
    assert [estado for estado, _ in pc.paginas] == [400, 400, 400, 200]
    assert pc.microsoft.pedidos[0][1]["code"] == CODIGO


def test_si_no_acepta_o_no_contesta_no_se_guarda_nada(pc, monkeypatch, capsys):
    pc.contesta = lambda p: {"error": "access_denied", "error_description": CODIGO, "state": p["state"]}
    assert pc.autorizar() == 1
    assert "No se ha dado permiso" in capsys.readouterr().out
    monkeypatch.setattr(autorizar, "ESPERA", 0.3)
    pc.contesta = lambda p: []
    assert pc.autorizar() == 1
    assert "acabado el tiempo" in capsys.readouterr().out
    assert pc.microsoft.pedidos == []


@pytest.mark.parametrize(
    "respuesta",
    [
        entrega(scope="Notes.Read"),
        entrega(scope=DADOS + " Files.ReadWrite.All"),
        entrega(refresh_token=None),
        Respuesta(400, {"error": "invalid_grant", "error_description": CREDENCIAL}),
        Respuesta(200, {"access_token": PERMISO, "scope": 7}),
    ],
)
def test_si_la_entrega_no_es_la_prevista_se_descarta(respuesta, pc, capfd):
    pc.microsoft = Microsoft(respuesta)
    assert pc.autorizar() == 1
    assert "SEÑUELO" not in "".join(capfd.readouterr())
    assert json.loads((pc.raiz / "gh.json").read_text(encoding="utf-8"))["orden"][0] == "api"


def test_permisos_con_cualquiera_de_sus_formas():
    autorizar.comprobar_permisos("https://graph.microsoft.com/notes.read files.readwrite.appfolder openid")
    with pytest.raises(ErrorAutorizacion):
        autorizar.comprobar_permisos("")


@pytest.mark.parametrize("malos", [[], [APP], ["app", "yo/repo"], [APP, "yo/repo/../otro"], [APP, "--x"]])
def test_argumentos_equivocados(malos, pc):
    assert autorizar.main(malos) == 2
    assert pc.preguntas == []
