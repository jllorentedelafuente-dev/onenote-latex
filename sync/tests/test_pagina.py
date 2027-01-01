from dataclasses import replace

from onenote_latex.contenido import separar_nombre
from onenote_latex.documento import Bloque, Elemento, Renglon, formula_valida, frase_valida, generar
from onenote_latex.lector_claude import DIBUJO, FORMULA, FRASE, Leida, Texto
from onenote_latex.pagina import EN_DUDA, FUERA, _reubicar, convertir, trocear
from onenote_latex.tinta import Trazo


def equis(x, y, lado=400, color="#000000"):
    return [
        Trazo(((x, y), (x + lado, y + lado)), color),
        Trazo(((x, y + lado), (x + lado, y)), color),
    ]


def marco(x, y, ancho=9000, alto=3000):
    return [Trazo(((x, y), (x + ancho, y), (x + ancho, y + alto), (x, y + alto), (x, y)))]


def leida(pieza, texto, tipo=FORMULA):
    if isinstance(texto, tuple):
        return Leida(pieza.trazos, Texto(tipo, texto[0]), False, texto[1])
    return Leida(pieza.trazos, Texto(tipo, texto) if texto is not None else None, texto is not None)


def lector(*textos, vistos=None, tipo=FORMULA):
    """Un texto por trozo, en orden: dos si hay duda, None si no se puede leer."""

    def leer(ejercicios):
        if vistos is not None:
            vistos.append(len(ejercicios))
        quedan = iter(textos)
        salida = [[[leida(p, next(quedan), tipo) for p in f] for f in e] for e in ejercicios]
        assert not list(quedan)
        return salida

    return leer


def test_secciones_nombres_apartados_y_lo_de_fuera():
    tinta = marco(0, 0) + equis(300, 300) + equis(300, 1800) + equis(300, 5000)
    bloques, _ = convertir(tinta, lector("P5", "a) x=1", "y"))
    assert [b.nombre for b in bloques] == ["P5", FUERA]
    [renglon] = bloques[0].renglones
    assert (renglon.apartado, renglon.elementos[0].texto) == ("a", "x=1")


def test_sin_recuadros_todo_va_en_una_seccion():
    bloques, _ = convertir(equis(0, 0), lector("x"))
    assert [b.nombre for b in bloques] == ["Sección 1"]


def test_solo_se_lee_el_recuadro_que_cambia():
    uno, dos = marco(0, 0) + equis(300, 300), marco(0, 4000) + equis(300, 4300, 500)
    antes, guardadas = convertir(uno + dos, lector("a", "b"))
    vistos = []
    ahora, _ = convertir(uno + dos + equis(5000, 4300, 450), lector("b", "c", vistos=vistos), guardadas)
    assert vistos == [1]
    assert ahora[0] == antes[0]
    mismas, _ = convertir(uno + dos, lector(vistos=vistos), guardadas)
    assert mismas == antes
    assert vistos == [1]


def test_las_dudas_guardan_ambas_lecturas_y_lo_ilegible_queda_como_tinta():
    bloques, _ = convertir(equis(0, 0) + equis(0, 3000), lector((r"\rho", "r"), None))
    primera, segunda = (r.elementos[0] for r in bloques[0].renglones)
    assert (primera.texto, primera.otra, primera.confianza) == (r"\rho", "r", EN_DUDA)
    assert (segunda.texto, segunda.confianza) == ("", 0.0)
    tex = generar("Prueba", "", bloques)
    assert r"\rho" in tex
    assert "tikzpicture" in tex
    assert tex.count(r"\duda ") == 2


def test_una_frase_en_duda_se_compone():
    bloques, _ = convertir(equis(0, 0), lector(("por ser", "por sér"), tipo=FRASE))
    assert "por ser" in generar("Prueba", "", bloques)


def test_un_dibujo_se_copia_sin_marcarlo():
    bloques, _ = convertir(equis(0, 0), lector("", tipo=DIBUJO))
    tex = generar("Prueba", "", bloques)
    assert "tikzpicture" in tex
    assert r"\duda " not in tex


def test_un_apartado_solo_en_su_renglon_se_compone():
    bloques, _ = convertir(equis(0, 0) + equis(0, 3000), lector("x", "b)"))
    assert r"\apartado{b}" in generar("Prueba", "", bloques)


def test_la_raya_que_tacha_va_con_lo_tachado_y_no_se_pierde():
    letras = equis(0, 0) + equis(600, 0) + equis(1200, 0) + equis(1800, 0)
    raya = Trazo(((-50, 480), (450, -60)))
    piezas = [p for f in trocear([*letras, raya]) for p in f]
    assert sum(len(p.trazos) for p in piezas) == 9
    assert [t for p in piezas for i, t in enumerate(p.trazos) if i in p.rayas] == [raya]


def test_el_nombre_puede_ir_pegado_a_la_primera_formula():
    assert separar_nombre("R 5.1. P(X)=1") == ("R5.1", "P(X)=1")
    assert separar_nombre("F13.a) f(x)") == ("F13", "a) f(x)")
    assert separar_nombre("P5") == ("P5", "")
    assert separar_nombre("F12.") == ("F12", "")
    assert separar_nombre("B2=3") == ("", "B2=3")


def test_corchetes_grandes_y_color_de_base():
    trazos = tuple(equis(0, 0, color="#E71225"))
    e = Elemento(FORMULA, r"\Big[\frac{a}{b}\Big]", 1.0, trazos, color="#000000")
    tex = generar("Prueba", "", [Bloque("P1", (Renglon((e,)),))])
    assert r"\left[\frac{a}{b}\right]" in tex
    assert r"{\color{tintaE71225}" not in tex


def test_texto_y_colores_admitidos():
    assert formula_valida(r"x=\text{función} y")
    assert not formula_valida("función")
    assert not formula_valida(r"\text{\input{función}}")
    assert formula_valida(r"\textcolor{tintaE71225}{x}")
    assert not formula_valida(r"\textcolor{red}{x}")
    assert not formula_valida(r"\textcolor[HTML]{E71225}{x}")
    assert frase_valida(r"por \textcolor{tintaE71225}{ser} $x$")
    assert not frase_valida(r"por $\input{x}$ ser")
    assert not frase_valida(r"\textcolor{tintaE71225}{por $\input{x}$}")


def test_una_frase_de_otro_color_con_formulas():
    e = Elemento(FRASE, r"\textcolor{tintaE71225}{Falta $t>\frac{a_1}{b}$} y", 1.0, tuple(equis(0, 0)))
    tex = generar("Prueba", "", [Bloque("P1", (Renglon((e,)),))])
    assert r"\textcolor{tintaE71225}{Falta \unidad{$\displaystyle t>\frac{a_1}{b}$}} y" in tex


def test_lo_que_rodea_a_un_dibujo_va_en_otro_trozo():
    letras = equis(0, 1000) + equis(6500, 1000) + equis(7100, 1000)
    dibujo = [Trazo(((1000, 0), (5900, 0), (5900, 2500), (3000, 2000), (1000, 0)))]
    [fila] = trocear(letras + dibujo + equis(3000, 900))
    assert [len(p.trazos) for p in fila] == [2, 3, 4]


def test_lo_que_cae_dentro_del_recuadro_de_otro_es_suyo():
    def signo(x, y):
        return Trazo(((x, y), (x + 100, y + 100)), "#000000", 30)

    # el primero se alarga hasta meterse en el segundo, como una igualdad junto a una llave alta
    largo = [signo(x, 0) for x in (0, 150, 300)] + [signo(1000 + 150 * k, 0) for k in range(8)]
    alto = [signo(950, 500), signo(2300, 500), signo(950, -20)]
    grupos = [set(range(11)), {11, 12, 13}]
    _reubicar([*largo, *alto], grupos, 200.0)
    assert grupos == [{0, 1, 2}, set(range(3, 14))]
    grupos = [set(range(7)), {11, 12, 13}]  # menos de una expresión: se queda
    _reubicar([*largo, *alto], grupos, 200.0)
    assert grupos == [set(range(7)), {11, 12, 13}]


def letras_y_raya(tintas=12):
    letras = [t for k in range(tintas) for t in equis(600 * k, 0)]
    return letras, Trazo(tuple((x, 200) for x in range(-100, 600 * tintas, 50)), "#E71225")


def test_lo_que_tacha_un_renglon_va_en_un_solo_trozo_con_todo_lo_tachado():
    letras, raya = letras_y_raya()
    [[pieza]] = trocear([*letras, raya])
    assert len(pieza.trazos) == 25
    assert [pieza.trazos[i] for i in pieza.rayas] == [raya]


def test_un_renglon_tachado_que_no_se_leyo_bien_se_lee_otra_vez():
    letras, raya = letras_y_raya()
    for mala, tipo in ((None, FORMULA), ("", DIBUJO), ("x=1", FORMULA)):
        _, guardadas = convertir([*letras, raya], lector(mala, tipo=tipo))
        vistos = []
        buena = r"\cancel{x=1}"
        convertir([*letras, raya], lector(vistos=vistos), guardadas, releer=False)
        bloques, guardadas = convertir([*letras, raya], lector(buena, vistos=vistos), guardadas)
        assert bloques[0].renglones[0].elementos[0].texto == buena
        convertir([*letras, raya], lector(vistos=vistos), guardadas)
        assert vistos == [1]


def test_lo_tachado_se_vuelve_a_leer_tambien_en_un_recuadro_corregido():
    letras, raya = letras_y_raya()
    otra = equis(0, 3000)
    for mala, tipo in ((None, FORMULA), ("x=1", FORMULA)):
        _, guardadas = convertir([*letras, raya, *otra], lector(mala, "y", tipo=tipo))
        [(huella, b)] = guardadas.items()
        filas = list(b.renglones)
        filas[1] = Renglon((replace(filas[1].elementos[0], texto="z=7", revisado=True),))
        corregida = {huella: replace(b, renglones=tuple(filas))}
        bloques, ahora = convertir(
            [*letras, raya, *otra], lector(r"\cancel{x=1}"), guardadas, corregidas=corregida
        )
        assert [r.elementos[0].texto for r in bloques[0].renglones] == [r"\cancel{x=1}", "z=7"]
        convertir([*letras, raya, *otra], lector(), ahora, corregidas=corregida)  # ya no se lee más


def test_lo_que_un_tachado_dejo_cortado_a_trozos_se_vuelve_a_leer_entero():
    letras, raya = letras_y_raya()
    otra = equis(0, 3000)
    tinta = [*letras, raya, *otra]
    _, guardadas = convertir(tinta, lector(r"\cancel{x=1}", "y"))
    [(huella, b)] = guardadas.items()
    entera = b.renglones[0].elementos[0]
    partes = (entera.trazos[:8], entera.trazos[8:16], entera.trazos[16:])
    cortes = [
        replace(entera, texto=t, trazos=p) for t, p in zip(("a", r"\cancel{b}", "c"), partes, strict=True)
    ]
    pedida = replace(cortes[2], texto="", leer="abcdef12-0000-4000-8000-000000000000")
    for trozos in (cortes, [*cortes[:2], pedida]):
        filas = (Renglon(tuple(trozos[:2])), Renglon((trozos[2],)), b.renglones[1])
        cortado = {huella: replace(b, renglones=filas)}
        for corregidas in ({}, cortado):
            vistos = []
            # corregido, solo se lee la línea cortada; sin corregir, el recuadro entero
            leer = lector(r"\cancel{x=1}", *([] if corregidas else ["y"]), vistos=vistos)
            bloques, ahora = convertir(tinta, leer, cortado, corregidas=corregidas)
            assert [[e.texto for e in r.elementos] for r in bloques[0].renglones] == [
                [r"\cancel{x=1}"],
                ["y"],
            ]
            assert len(vistos) == 1
            convertir(tinta, lector(vistos=vistos), ahora, corregidas=corregidas)
            assert len(vistos) == 1  # ya está entero
    # lo que el usuario ha dado por bueno no se toca
    suyos = tuple(replace(e, revisado=True) for e in cortes)
    suyo = {huella: replace(b, renglones=(Renglon(suyos), b.renglones[1]))}
    bloques, _ = convertir(tinta, lector(), suyo, corregidas=suyo)
    assert [e.texto for e in bloques[0].renglones[0].elementos] == ["a", r"\cancel{b}", "c"]
