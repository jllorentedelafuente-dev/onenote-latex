import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

from onenote_latex import __main__ as arranque
from onenote_latex import autorizacion
from onenote_latex.autorizacion import (
    DIA,
    AutorizacionCaducada,
    Credencial,
    ErrorAutorizacion,
    GitHub,
    renovar,
)
from onenote_latex.cola import Estado
from onenote_latex.registro import protegido

HOY = 1_800_000_000.0
VIEJA, NUEVA, PERMISO = "credencial-vieja", "credencial-nueva", "permiso-de-una-hora"
GH = [sys.executable, str(Path(__file__).with_name("gh_simulado.py"))]


class Respuesta:
    def __init__(self, estado, cuerpo):
        self.status_code = estado
        self.content = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()


class Microsoft:
    def __init__(self, *respuestas):
        self.respuestas, self.pedidos = list(respuestas), []

    def post(self, url, data, timeout, allow_redirects):
        assert not allow_redirects
        self.pedidos.append((url, data))
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


BIEN = Respuesta(200, {"access_token": PERMISO, "refresh_token": NUEVA, "expires_in": 3600})


def pedir(*respuestas, esperas=None):
    m = Microsoft(*respuestas)
    dormir = esperas.append if esperas is not None else lambda _: None
    return m, lambda: renovar("app", Credencial(VIEJA, HOY - DIA), HOY, m, dormir)


def test_cambia_la_credencial_por_un_permiso_y_otra_nueva():
    m, renueva = pedir(BIEN)
    assert renueva() == (PERMISO, Credencial(NUEVA, HOY))
    [(url, datos)] = m.pedidos
    assert url.startswith("https://login.microsoftonline.com/consumers/")
    assert datos["refresh_token"] == VIEJA and "client_secret" not in datos
    permisos = {p.rsplit("/", 1)[-1] for p in datos["scope"].split()}
    assert permisos == {"Notes.Read", "Files.ReadWrite.AppFolder", "offline_access"}


def test_si_no_llega_otra_se_queda_con_la_que_tiene():
    _, renueva = pedir(Respuesta(200, {"access_token": PERMISO}))
    assert renueva() == (PERMISO, Credencial(VIEJA, HOY - DIA))


def test_espera_si_microsoft_falla_un_momento():
    esperas = []
    _, renueva = pedir(
        Respuesta(429, b""), requests.ConnectionError("x"), Respuesta(503, b"<html>"), BIEN, esperas=esperas
    )
    assert renueva()[0] == PERMISO
    assert esperas == [2, 4, 8]


@pytest.mark.parametrize(
    ("respuestas", "clase"),
    [
        ([Respuesta(400, {"error": "invalid_grant", "error_description": VIEJA})], AutorizacionCaducada),
        ([Respuesta(400, {"error": "interaction_required"})], AutorizacionCaducada),
        ([Respuesta(400, {"error": "invalid_client"})], ErrorAutorizacion),
        ([Respuesta(400, b"<html>" + VIEJA.encode())], ErrorAutorizacion),
        ([Respuesta(200, b"[]")], ErrorAutorizacion),
        ([Respuesta(302, b"")], ErrorAutorizacion),
        ([requests.ConnectionError(VIEJA)] * 4, ErrorAutorizacion),
    ],
)
def test_los_errores_no_revelan_nada_y_no_se_insiste(respuestas, clase):
    m, renueva = pedir(*respuestas)
    with pytest.raises(ErrorAutorizacion) as error:
        renueva()
    assert type(error.value) is clase
    assert VIEJA not in str(error.value) and not m.respuestas


def test_la_credencial_guarda_su_fecha_y_no_se_muestra():
    c = Credencial(VIEJA, HOY)
    assert Credencial.de(c.texto()) == c
    assert c.caduca == HOY + 90 * DIA
    assert VIEJA not in repr(c)
    for malo in ("", VIEJA, "[]", "{}", '{"credencial":"","desde":1}', '{"credencial":"x"}'):
        with pytest.raises(ErrorAutorizacion) as error:
            Credencial.de(malo)
        assert VIEJA not in str(error.value)


def test_el_secreto_solo_viaja_por_la_entrada(tmp_path, monkeypatch, capfd):
    monkeypatch.setenv("CLAUDE_CREDENCIAL", "otra-credencial")
    visto = tmp_path / "visto.json"
    assert GitHub("yo/repo", "ent", "permiso-github", [*GH, str(visto), "0"]).guardar("NOMBRE", NUEVA)
    d = json.loads(visto.read_text(encoding="utf-8"))
    assert d["orden"] == ["secret", "set", "NOMBRE", "--repo", "yo/repo", "--env", "ent"]
    assert d["entrada"] == NUEVA
    assert d["entorno"]["GH_TOKEN"] == "permiso-github" and "CLAUDE_CREDENCIAL" not in d["entorno"]
    assert "".join(capfd.readouterr()) == ""
    # una variable no es secreta y también la usa la app, que no tiene acceso al entorno
    assert GitHub("yo/repo", "ent", "p", [*GH, str(visto), "0"]).guardar("N", "v", "variable")
    assert json.loads(visto.read_text(encoding="utf-8"))["orden"] == [
        "variable",
        "set",
        "N",
        "--repo",
        "yo/repo",
    ]
    assert not GitHub("yo/repo", "ent", "p", [*GH, str(visto), "1"]).guardar("NOMBRE", NUEVA)
    assert not GitHub("yo/repo", "ent", "p", ["no-existe-este-programa"]).guardar("NOMBRE", NUEVA)


@pytest.fixture
def github(monkeypatch):
    """Lo que hay alrededor al ejecutarse en GitHub, sin red."""

    class Github:
        guardados, guarda, estado, heredado = [], True, None, None
        respuesta = BIEN

    class Secreto:
        def __init__(self, *destino):
            self.destino = destino

        def guardar(self, nombre, valor):
            Github.guardados.append((*self.destino, nombre, Credencial.de(valor)))
            return Github.guarda

    class Sincronizacion:
        def __init__(self, *_):
            self.estado = Estado()

        def ejecutar(self):
            Github.estado, Github.heredado = self.estado, dict(os.environ)

    Github.guardados = []
    monkeypatch.setattr(arranque, "GitHub", Secreto)
    monkeypatch.setattr(arranque, "Sincronizacion", Sincronizacion)
    monkeypatch.setattr(arranque, "Mejora", lambda *_: SimpleNamespace(leer=None))
    monkeypatch.setattr(autorizacion.requests, "Session", lambda: Microsoft(Github.respuesta))

    def poner(dias):
        for nombre, valor in {
            "MICROSOFT_CREDENCIAL": Credencial(VIEJA, HOY - dias * DIA).texto(),
            "MICROSOFT_APLICACION": "app",
            "CLAUDE_CREDENCIAL": "de-claude",
            "GITHUB_CREDENCIAL": "de-github",
            "GITHUB_REPOSITORY": "yo/repo",
            "CLAUDE_CADUCA": "2027-12-30",
            "CLAUDE_PROGRAMA": "/programas/claude",
        }.items():
            monkeypatch.setenv(nombre, valor)

    Github.poner = staticmethod(poner)
    return Github


def test_renueva_cada_semana_y_no_en_cada_ejecucion(github):
    github.poner(dias=2)
    arranque.sincronizar(lambda: HOY)
    assert github.guardados == []
    assert github.estado.caducan["microsoft"] == HOY + 88 * DIA
    assert github.estado.caducan["claude"] > HOY
    github.poner(dias=8)
    arranque.sincronizar(lambda: HOY)
    assert github.guardados == [
        ("yo/repo", "sincronizacion", "de-github", "MICROSOFT_CREDENCIAL", Credencial(NUEVA, HOY))
    ]
    assert github.estado.caducan["microsoft"] == HOY + 90 * DIA


def test_si_no_puede_guardarla_sigue_y_la_fecha_no_se_mueve(github, capsys):
    github.poner(dias=80)
    github.guarda = False
    arranque.sincronizar(lambda: HOY)
    assert github.estado.caducan["microsoft"] == HOY + 10 * DIA
    assert "sigue valiendo la anterior" in capsys.readouterr().out


def test_ninguna_credencial_queda_en_el_entorno(github):
    github.poner(dias=8)
    arranque.sincronizar(lambda: HOY)
    todo = json.dumps(github.heredado)
    assert not [s for s in (VIEJA, NUEVA, PERMISO, "de-claude", "de-github") if s in todo]


def test_caducada_se_detiene_con_su_codigo_y_sin_mostrar_nada(github, capfd):
    github.poner(dias=95)
    github.respuesta = Respuesta(400, {"error": "invalid_grant", "error_description": VIEJA})
    assert protegido(lambda: arranque.sincronizar(lambda: HOY)) == 1
    salida = "".join(capfd.readouterr())
    assert salida.strip().endswith("código: 32") and VIEJA not in salida
    assert github.estado is None
