"""Lo que un flujo de GitHub no puede hacer, porque lo que deja a la vista es público."""

import re
from pathlib import Path

FLUJOS = {
    f.name: f.read_text(encoding="utf-8")
    for f in (Path(__file__).resolve().parents[2] / ".github/workflows").iterdir()
}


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
    assert set(rutas) == {"~/programas", "app/dist"}


def test_acciones_fijadas_por_su_huella():
    for texto in FLUJOS.values():
        for accion in re.findall(r"uses: (\S+)", texto):
            assert re.fullmatch(r"actions/[\w-]+@[0-9a-f]{40}", accion)


def test_el_ensayo_repite_los_pasos_de_la_sincronizacion():
    """Si no, la auditoría comprobaría otra cosa."""
    pasos = FLUJOS["sincronizar.yml"].split("    steps:\n")[1].split("      - name: Convertir")[0]
    assert pasos in FLUJOS["ensayo.yml"]


def test_nombres_que_github_admite():
    """No deja crear secretos que empiecen por GITHUB_, y sin él no se guardaría la renovación."""
    nombres = set(re.findall(r"secrets\.(\w+)", FLUJOS["sincronizar.yml"]))
    assert nombres == {"MICROSOFT_CREDENCIAL", "CLAUDE_CREDENCIAL", "RENOVACION_CREDENCIAL"}
    guia = (Path(__file__).resolve().parents[2] / "docs/guias/credenciales.md").read_text(encoding="utf-8")
    assert all(guia.count(n) >= 1 for n in nombres)
