"""El control previo al commit debe bloquear credenciales y apuntes."""

import importlib.util
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("privacidad", RAIZ / "scripts/comprobar_privacidad.py")
privacidad = importlib.util.module_from_spec(spec)
spec.loader.exec_module(privacidad)

# Las credenciales falsas se construyen por partes para que este archivo pase el control.
SECRETOS = [
    "gh" + "p_" + "a1" * 18,
    "github" + "_pat_" + "a1" * 25,
    "h" + "f_" + "a1" * 17,
    "ey" + "J" + "a1" * 10 + "." + "b2" * 10,
    "M." + "C540_BAY.0.U." + "a1" * 20,
    "-----BEGIN " + "RSA PRIVATE KEY-----",
    "client" + '_secret = "' + "a1" * 10 + '"',
    "persona" + "@" + "gmail.com",
    "C:" + "\\Users\\" + "Fulano\\x",
]


@pytest.mark.parametrize("secreto", SECRETOS)
def test_bloquea_datos_privados_sin_repetirlos(secreto):
    problemas = privacidad.revisar("sync/x.py", f"a = 1\n{secreto}\n".encode(), set())
    assert problemas and problemas[0].startswith("línea 2")
    assert secreto not in " ".join(problemas)


@pytest.mark.parametrize(
    "ruta",
    [
        *("a.pdf", "x/b.INKML", "privado/n.txt", "openspec/a.md", ".env", ".env.local"),
        *("docs/nota.svg", "nota.tex", "sync/tests/lectura.json", "notas.txt", "sin_extension"),
    ],
)
def test_bloquea_archivos_de_apuntes(ruta):
    assert privacidad.revisar(ruta, b"texto", set())


def test_binarios_solo_por_huella():
    datos = b"\x89PNG\0icono"
    assert privacidad.revisar("app/icono.png", datos, set())
    assert not privacidad.revisar("app/icono.png", datos, {privacidad.hashlib.sha256(datos).hexdigest()})


def test_no_bloquea_codigo_normal():
    texto = b'correo = "alguien@example.com"\ntoken = obtener_token(app)\n# noreply@github.com\n'
    assert privacidad.revisar("sync/x.py", texto, set()) == []


def test_git_ignora_los_apuntes():
    for ruta in ("Apuntes.pdf", "privado/respuesta.txt", "sync/pagina.inkml", ".env"):
        assert subprocess.run(["git", "check-ignore", "-q", ruta], cwd=RAIZ).returncode == 0


@pytest.mark.parametrize(
    "linea",
    ["12 34, " * 9, "x" * 1001, "data:image/" + "png;base64,AAAA", "Qk0" * 120],
)
def test_bloquea_tinta_y_archivos_incrustados(linea):
    assert privacidad.revisar("sync/x.py", linea.encode(), set())


@pytest.fixture
def reales(tmp_path):
    (tmp_path / "onenote" / "abc123def").mkdir(parents=True)
    (tmp_path / "a.json").write_text(
        r'[{"texto": "\\frac{a}{b} = \\oint C dz", "corto": "x = 1"}, "la frase inventada sirve de prueba"]'
    )
    (tmp_path / "vigilar.txt").write_text("carpetas onenote\npalabra Tema Inventado\ntextos *.json\n")
    return privacidad.DatosReales(tmp_path)


@pytest.mark.parametrize(
    "texto",
    ["id abc123DEF", "# tema inventado", "aquí la Frase inventada sirve", r"f(r'\frac {a}{b}=\oint  Cdz')"],
)
def test_bloquea_lo_que_coincide_con_los_datos_reales_sin_repetirlo(reales, texto):
    [problema] = reales.en("x.py", texto.encode())
    assert "real" in problema and texto not in problema


def test_los_datos_reales_no_molestan_a_lo_demas(reales, tmp_path):
    assert reales.en("x.py", b"x = 1") == []
    assert privacidad.DatosReales(tmp_path / "no-existe").en("x.py", b"abc123def") == []


def test_sin_datos_con_los_que_comparar_no_deja_pasar(tmp_path):
    (tmp_path / "vigilar.txt").write_text("")
    with pytest.raises(SystemExit):
        privacidad.DatosReales(tmp_path)
