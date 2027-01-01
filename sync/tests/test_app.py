"""La app y el programa del PDF deben admitir lo mismo: si no, una corrección se perdería al componer."""

import re
from pathlib import Path

from onenote_latex import documento, hoja

APP = Path(__file__).resolve().parents[2] / "app/src"


def test_las_mismas_ordenes_en_la_app_y_en_el_pdf():
    texto = (APP / "ordenes.ts").read_text(encoding="utf-8")
    ordenes, entornos = re.search(r"`\n([^`]*)`", texto)[1], re.search(r'"([^"]*)"\.split', texto)[1]
    assert set(ordenes.split()) == documento._PERMITIDOS
    assert set(entornos.split()) == documento._ENTORNOS


def test_la_hoja_de_la_letra_es_la_misma_en_la_app_y_en_el_programa():
    formulas, frases = re.findall(r"`\n([^`]*)`", (APP / "hoja.ts").read_text(encoding="utf-8"))
    assert formulas.strip() == hoja.FORMULAS.strip() and frases.strip() == hoja.FRASES.strip()
    assert all(
        (documento.formula_valida if tipo == "formula" else documento.frase_valida)(texto)
        for tipo, texto in hoja.LINEAS
    )
