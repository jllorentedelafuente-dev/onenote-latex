"""El programa entero, de Microsoft al PDF, con una cuenta inventada llena de señuelos."""

import shutil

import ensayo
import pytest
from ensayo import SENUELO, archivos_con_senuelos, auditar

from onenote_latex.documento import en_github

con_latex = pytest.mark.skipif(
    not (en_github() or shutil.which("pdflatex")) or not shutil.which("pdftotext"),
    reason="hace falta LaTeX",
)


@con_latex
def test_nada_privado_sale_de_onedrive(tmp_path, capfd):
    assert auditar([tmp_path]) == 0
    salida = capfd.readouterr().out
    assert "MAL" not in salida and salida.count("BIEN") == 10


def test_la_busqueda_encuentra_un_senuelo_escondido(tmp_path):
    (tmp_path / "limpio").write_text("nada")
    assert archivos_con_senuelos([tmp_path]) == 0
    for k, oculto in enumerate(ensayo._formas()):
        (tmp_path / f"oculto{k}").write_bytes(b"xx" + oculto + b"yy")
    (tmp_path / f"{SENUELO}.txt").write_text("")
    assert archivos_con_senuelos([tmp_path]) == len(ensayo._formas()) + 1
