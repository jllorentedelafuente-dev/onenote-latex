import json
import sys
from pathlib import Path

import pytest

from onenote_latex.claude import Claude, ErrorClaude, LimiteAlcanzado, UsoExtraActivo

SIMULADO = Path(__file__).with_name("claude_simulado.py")


def limite(cinco=0.1, semana=0.2, **cambios):
    ventanas = {
        "five_hour": {"utilization": cinco, "resetsAt": 1000},
        "seven_day": {"utilization": semana, "resetsAt": 2000},
    }
    info = {"status": "allowed", "overageStatus": "rejected", "isUsingOverage": False}
    return {"type": "rate_limit_event", "rate_limit_info": info | {"unifiedWindows": ventanas} | cambios}


def bien(texto="ok"):
    return {"type": "result", "subtype": "success", "is_error": False, "result": texto}


def preparar(carpeta, *turnos, **opciones):
    (carpeta / "guion.json").write_text(json.dumps(turnos), encoding="utf-8")
    return Claude([sys.executable, str(SIMULADO), str(carpeta)], **opciones)


def llamadas(carpeta):
    return len(list(carpeta.glob("visto*.json")))


def test_consulta_el_uso_antes_de_enviar_nada_del_usuario(tmp_path):
    c = preparar(tmp_path, [limite(), bien()], [limite(), bien("1|f|x")])
    assert c.preguntar("copia", [b"imagen"], "lee", "sonnet") == "1|f|x"
    primera = json.loads((tmp_path / "visto0.json").read_text(encoding="utf-8"))
    assert [p["type"] for p in primera["entrada"]["message"]["content"]] == ["text"]
    assert c.uso.gastado == {"five_hour": 0.1, "seven_day": 0.2}


@pytest.mark.parametrize(
    ("uso", "cual", "hora"),
    [({"cinco": 0.8}, "5 horas", 1000), ({"semana": 0.8}, "semanal", 2000)],
)
def test_al_80_por_ciento_no_empieza_otra_lectura(tmp_path, uso, cual, hora):
    c = preparar(tmp_path, [limite(**uso), bien()])
    for _ in range(2):
        with pytest.raises(LimiteAlcanzado) as e:
            c.preguntar("copia", [b"imagen"], "lee", "sonnet")
    assert (e.value.limite, e.value.renueva) == (cual, hora)
    assert llamadas(tmp_path) == 1


def test_si_llega_al_limite_a_mitad_conserva_esa_respuesta_y_para(tmp_path):
    c = preparar(tmp_path, [limite(0.79), bien()], [limite(0.81), bien("1|f|x")])
    assert c.preguntar("copia", [], "lee", "sonnet") == "1|f|x"
    with pytest.raises(LimiteAlcanzado):
        c.preguntar("copia", [], "lee", "sonnet")
    assert llamadas(tmp_path) == 2


@pytest.mark.parametrize(
    "cambio",
    [
        {"isUsingOverage": True},
        {"overageStatus": "allowed"},
        {"overageStatus": None},
        {"isUsingOverage": None},
    ],
)
def test_con_uso_extra_o_sin_saberlo_no_lee(tmp_path, cambio):
    c = preparar(tmp_path, [limite(**cambio), bien()])
    with pytest.raises(UsoExtraActivo):
        c.preguntar("copia", [b"imagen"], "lee", "sonnet")
    assert llamadas(tmp_path) == 1


@pytest.mark.parametrize(
    "turno",
    [
        [bien()],
        [limite(unifiedWindows={}), bien()],
        [limite(unifiedWindows=None), bien()],
        [limite()],
        [],
        [limite(), {"type": "result", "subtype": "error", "is_error": True, "result": "SEÑUELO"}],
    ],
)
def test_si_no_se_entiende_la_respuesta_no_lee_ni_cuenta_nada_de_ella(tmp_path, turno):
    with pytest.raises(ErrorClaude) as e:
        preparar(tmp_path, turno).preguntar("copia", [b"imagen"], "lee", "sonnet")
    assert "SEÑUELO" not in str(e.value)
    assert llamadas(tmp_path) == 1


def test_sin_programa_es_un_error_sin_detalles():
    with pytest.raises(ErrorClaude) as e:
        Claude(["no-existe-este-programa"]).preguntar("copia", [], "lee", "sonnet")
    assert "no-existe" not in str(e.value)


def test_trabaja_sin_herramientas_archivos_ni_otros_secretos(tmp_path, monkeypatch):
    monkeypatch.setenv("CREDENCIAL_MICROSOFT", "SEÑUELO")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "SEÑUELO")
    c = preparar(tmp_path, [limite(), bien()], credencial="prueba")
    c.preguntar("copia", [b"imagen"], "lee", "sonnet")
    visto = json.loads((tmp_path / "visto1.json").read_text(encoding="utf-8"))
    orden = visto["orden"]
    assert orden[orden.index("--tools") + 1] == ""
    assert orden[orden.index("--setting-sources") + 1] == ""
    assert {"--no-session-persistence", "--strict-mcp-config"} <= set(orden)
    assert "SEÑUELO" not in visto["entorno"].values()
    assert visto["entorno"]["CLAUDE_CODE_OAUTH_TOKEN"] == "prueba"
    assert "prueba" not in orden
    assert visto["archivos"] == []
