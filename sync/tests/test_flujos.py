"""Lo que un flujo de GitHub no puede hacer, porque lo que deja a la vista es público."""

import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
ALUMNO = (RAIZ / "alumno/.github/workflows/sincronizar.yml").read_text(encoding="utf-8")
FLUJOS = {f.name: f.read_text(encoding="utf-8") for f in (RAIZ / ".github/workflows").iterdir()}


def test_ninguno_publica_archivos_ni_resumenes():
    for texto in FLUJOS.values():
        for prohibido in ("upload-artifact", "GITHUB_STEP_SUMMARY", "pull_request_target", "set -x", "tee "):
            assert prohibido not in texto


def test_solo_la_sincronizacion_ve_secretos_y_nunca_con_cambios_ajenos():
    assert [n for n, t in FLUJOS.items() if "secrets." in t] == ["sincronizar.yml"]
    eventos = FLUJOS["sincronizar.yml"].split("permissions:")[0]
    assert "pull_request" not in eventos and "push" not in eventos


def test_la_cache_solo_guarda_programas():
    rutas = [r for t in FLUJOS.values() for r in re.findall(r"^\s+path: (.*)$", t, re.M)]
    # la app publicada es la otra: solo código y la muestra inventada
    assert set(rutas) == {"~/programas", "app/dist", "estable"}


def test_acciones_fijadas_por_su_huella():
    for texto in FLUJOS.values():
        for accion in re.findall(r"uses: (\S+)", texto):
            assert re.fullmatch(r"actions/[\w-]+@[0-9a-f]{40}", accion)


def test_el_ensayo_repite_los_pasos_de_la_sincronizacion():
    """Si no, la auditoría comprobaría otra cosa."""
    pasos = FLUJOS["sincronizar.yml"].split("    steps:\n")[1].split("      - name: Convertir")[0]
    assert pasos in FLUJOS["ensayo.yml"]


def test_el_flujo_del_alumno_es_el_mismo_con_el_programa_estable():
    """Solo cambia de dónde sale el programa; sus credenciales no salen de su repositorio."""
    de_otro = "          repository: ${{ vars.PROGRAMA }}\n          ref: estable\n"
    assert ALUMNO.count(de_otro) == 1

    def sin_cabecera(texto):
        return texto[texto.index("name: Sincronizar") :]

    assert sin_cabecera(ALUMNO.replace(de_otro, "")) == sin_cabecera(FLUJOS["sincronizar.yml"])


def _estable(monkeypatch, *, pruebas="success", sincronizada="success", en_main=True):
    """Ejecuta scripts/estable.py con un git y un gh falsos. Devuelve la salida y lo que ha cambiado."""
    sys.path.insert(0, str(RAIZ / "scripts"))
    estable = importlib.import_module("estable")
    hechas = []

    def orden(*p):
        if p[:2] == ("git", "rev-parse"):
            return "a" * 40
        if p[:2] == ("git", "merge-base"):
            return "a" * 40 if en_main else "b" * 40
        if p[:3] == ("gh", "run", "list"):
            return json.dumps([{"databaseId": 1, "status": "waiting", "conclusion": pruebas}])
        if p[:3] == ("gh", "run", "view"):
            otro = {"name": "Pedir la siguiente", "conclusion": ""}
            return json.dumps({"jobs": [{"name": "Sincronizar", "conclusion": sincronizada}, otro]})
        if p[:2] in (("git", "push"), ("gh", "workflow")):
            hechas.append(p)
        return ""

    monkeypatch.setattr(estable, "orden", orden)
    return estable.main([]), hechas


def test_solo_pasa_a_los_alumnos_lo_que_ya_ha_funcionado(monkeypatch):
    salida, hechas = _estable(monkeypatch)
    assert salida == 0
    assert hechas[0][-1] == f"{'a' * 40}:refs/heads/estable" and "app.yml" in hechas[1]
    for falla in ({"pruebas": "failure"}, {"sincronizada": "failure"}, {"en_main": False}):
        assert _estable(monkeypatch, **falla) == (1, [])


def test_nombres_que_github_admite():
    """No deja crear secretos que empiecen por GITHUB_, y sin él no se guardaría la renovación."""
    nombres = set(re.findall(r"secrets\.(\w+)", FLUJOS["sincronizar.yml"]))
    assert nombres == {"MICROSOFT_CREDENCIAL", "CLAUDE_CREDENCIAL", "RENOVACION_CREDENCIAL"}
    guia = (Path(__file__).resolve().parents[2] / "docs/guias/credenciales.md").read_text(encoding="utf-8")
    assert all(guia.count(n) >= 1 for n in nombres)


def test_quien_pide_la_siguiente_no_ve_credenciales_ni_ejecuta_codigo_del_repositorio():
    sincronizar, siguiente = FLUJOS["sincronizar.yml"].split("\n  siguiente:\n")
    assert "secrets." not in siguiente and "uses:" not in siguiente
    assert "environment: espera" in siguiente
    assert "actions: write" in siguiente and "actions: write" not in sincronizar
    assert [n for n, t in FLUJOS.items() if "actions: write" in t] == ["sincronizar.yml"]


def _pedir(tmp_path, segundos, otras):
    """Ejecuta el paso de verdad, con un `gh` falso que aplica los filtros con jq."""
    paso = FLUJOS["sincronizar.yml"].split("\n  siguiente:\n")[1].split("        run: |\n")[1]
    guion = "\n".join(linea[10:] for linea in paso.splitlines())
    empezo = datetime.fromtimestamp(time.time() - segundos, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    esta = {"run_number": 7, "conclusion": None, "run_started_at": empezo}
    (tmp_path / "esta.json").write_text(json.dumps(esta), encoding="utf-8")
    (tmp_path / "lista.json").write_text(json.dumps({"workflow_runs": [*otras, esta]}), encoding="utf-8")
    falso = """gh() {
  case "$*" in
    *POST*) echo "$*" >> pedidas ;;
    *per_page*) jq -r "$4" lista.json ;;
    *) jq -r "$4" esta.json ;;
  esac
}
"""
    entorno = {**os.environ, "FLUJO": "flujo", "ESTA": "esta", "GITHUB_RUN_NUMBER": "7"}
    r = subprocess.run(
        [shutil.which("bash"), "-e", "-c", falso + guion],
        cwd=tmp_path,
        env=entorno,
        capture_output=True,
        text=True,
    )
    pedidas = tmp_path / "pedidas"
    return r.returncode, pedidas.read_text().splitlines() if pedidas.exists() else []


@pytest.mark.skipif(not (shutil.which("jq") and shutil.which("bash")), reason="hacen falta bash y jq")
@pytest.mark.parametrize(
    ("segundos", "otras", "codigo", "veces"),
    [
        (1900, [], 0, 1),
        (1900, [{"run_number": 6, "conclusion": "success"}], 0, 1),
        (1900, [{"run_number": 8, "conclusion": None}], 0, 0),
        (1900, [{"run_number": 8, "conclusion": "failure"}], 0, 0),
        (1900, [{"run_number": 8, "conclusion": "cancelled"}], 0, 1),
        (1900, [{"run_number": 8, "conclusion": "skipped"}], 0, 1),
        (120, [], 1, 0),
    ],
)
def test_pide_una_sola_siguiente_y_nunca_sin_espera(tmp_path, segundos, otras, codigo, veces):
    salida, pedidas = _pedir(tmp_path, segundos, otras)
    assert salida == codigo
    assert len(pedidas) == veces
    assert all("flujo/dispatches -f ref=main" in p for p in pedidas)
