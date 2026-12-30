import pytest
from notas_inventadas import formula, inkml, linea

from onenote_latex.tinta import ErrorTinta, leer


def test_conserva_orden_posicion_y_color():
    r = leer(inkml([(linea((0, 0), (80, 160)), "#000000"), (linea((500, 0), (580, 0)), "#e71225")]))
    assert [t.color for t in r] == ["#000000", "#E71225"]
    assert r[0].caja == (0, 0, 80, 160) and r[1].caja == (500, 0, 580, 0)
    assert r[0].grosor == 37.5


def test_admite_puntos_con_y_sin_presion():
    assert [len(t.puntos) for t in leer(inkml(formula(0, 0)))] == [25, 9, 9, 25, 25]


def test_pagina_sin_trazos():
    assert leer(inkml([])) == []


@pytest.mark.parametrize(
    "malo",
    [
        b"SENUELO<",
        b'<!DOCTYPE x [<!ENTITY a "SENUELO">]><x>&a;</x>',
        inkml([linea((0, 0), (8, 8))]).replace(b"8 8", b"SENUELO 8"),
        b"\xff\xfe\x00",
    ],
)
def test_tinta_ilegible_no_filtra_su_contenido(malo):
    with pytest.raises(ErrorTinta) as error:
        leer(malo)
    assert "SENUELO" not in str(error.value)
    assert error.value.__cause__ is None
