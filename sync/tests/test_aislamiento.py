"""El contenedor en el que se compone. Lo que necesita Docker solo se ejecuta en GitHub."""

import subprocess
import time
from pathlib import Path

import pytest

from onenote_latex import documento
from onenote_latex.documento import IMAGEN, aislada, compilar

en_github = pytest.mark.skipif(not documento.en_github(), reason="solo en GitHub")


def dentro(carpeta, guion, tiempo=20):
    orden = aislada(["bash", "-c", guion], carpeta, tiempo)
    return subprocess.run(orden, capture_output=True, text=True, timeout=tiempo + 30, check=False)


def test_la_orden_cierra_todo_lo_que_no_hace_falta(tmp_path):
    orden = " ".join(aislada(["pdflatex", "pagina.tex"], tmp_path, 9))
    for cierre in ("--network none", "--read-only", "--cap-drop ALL", "no-new-privileges", "--memory 1g"):
        assert cierre in orden
    assert orden.count("type=bind") == 1
    assert "@sha256:" in IMAGEN
    assert orden.endswith("pdflatex pagina.tex")


@pytest.mark.parametrize(("variable", "usa"), [("true", "docker"), ("", "pdflatex")])
def test_en_github_nunca_se_compone_fuera_del_contenedor(monkeypatch, variable, usa):
    monkeypatch.setenv("GITHUB_ACTIONS", variable)
    monkeypatch.setenv("MICROSOFT_CREDENCIAL", "secreta")
    vistas = []

    def ejecutar(orden, **opciones):
        vistas.append(orden[0])
        assert "MICROSOFT_CREDENCIAL" not in opciones["env"]
        return subprocess.CompletedProcess(orden, 0, b"", b"")

    monkeypatch.setattr(documento.subprocess, "run", ejecutar)
    compilar("x")
    assert vistas == [usa]


@en_github
def test_dentro_no_hay_red_ni_credenciales_ni_otros_archivos(tmp_path, monkeypatch):
    monkeypatch.setenv("SENUELO", "valor-secreto")
    vecino = tmp_path / "vecino.txt"
    vecino.write_text("valor-secreto")
    carpeta = tmp_path / "pagina"
    carpeta.mkdir()
    assert dentro(carpeta, "echo hola > a.txt && cat a.txt").stdout == "hola\n"
    assert dentro(carpeta, "exec 3<>/dev/tcp/1.1.1.1/443").returncode != 0
    assert "valor-secreto" not in dentro(carpeta, f"env; cat {vecino}; cat /proc/1/environ").stdout
    assert dentro(carpeta, "touch /usr/x").returncode != 0
    assert dentro(carpeta, "id -u").stdout.strip() != "0"


@en_github
def test_dentro_se_cortan_la_memoria_el_disco_y_el_tiempo(tmp_path):
    assert dentro(tmp_path, "head -c 3G /dev/zero | tail > /dev/null").returncode != 0
    assert dentro(tmp_path, "head -c 200M /dev/zero > grande").returncode != 0
    assert (tmp_path / "grande").stat().st_size <= documento.ARCHIVO_MAX
    antes = time.monotonic()
    assert dentro(tmp_path, "while :; do :; done", 3).returncode == 124
    assert time.monotonic() - antes < 25


@en_github
@pytest.mark.parametrize(
    "ataque",
    [
        r"\input{/etc/passwd}",
        r"\newread\f\openin\f=/home/runner/.bashrc \ifeof\f\else\read\f to\x \typeout{LEIDO}\fi",
        r"\immediate\write18{echo LEIDO > salida.txt}",
        r"\newwrite\f\immediate\openout\f=/tmp/fuera.txt \immediate\write\f{x}",
    ],
)
def test_latex_malicioso_aunque_se_salte_el_filtro(tmp_path, ataque):
    """Dentro puede leer los archivos públicos de la imagen, pero ninguno de la máquina."""
    usuario = Path.home().name
    assert usuario in Path("/etc/passwd").read_text()
    tex = r"\documentclass{article}\begin{document}" + ataque + r" fin\end{document}"
    registro = documento._pdflatex(tex, tmp_path)
    assert "LEIDO" not in registro.replace(ataque, "")
    assert f"{usuario}:" not in registro
    assert not Path(tmp_path / "salida.txt").exists()
