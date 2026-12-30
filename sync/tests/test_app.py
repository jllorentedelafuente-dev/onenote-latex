"""La app y el programa del PDF deben admitir lo mismo: si no, una corrección se perdería al componer."""

import re
from pathlib import Path

from onenote_latex import documento

APP = Path(__file__).resolve().parents[2] / "app/src"


def test_las_mismas_ordenes_en_la_app_y_en_el_pdf():
    texto = (APP / "ordenes.ts").read_text(encoding="utf-8")
    ordenes, entornos = re.search(r"`\n([^`]*)`", texto)[1], re.search(r'"([^"]*)"\.split', texto)[1]
    assert set(ordenes.split()) == documento._PERMITIDOS
    assert set(entornos.split()) == documento._ENTORNOS
