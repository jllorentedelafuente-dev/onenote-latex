import re
import shutil
import subprocess
import zlib
from dataclasses import replace

import pytest
from notas_inventadas import formula, inkml, letra

from onenote_latex import documento
from onenote_latex.documento import (
    Bloque,
    Elemento,
    Renglon,
    abrir_filas,
    agrandar,
    atar_iguales,
    compilar,
    dudoso,
    escapar,
    formula_valida,
    generar,
    separar_expresiones,
    subir_corregido,
    sustituir_rotas,
)
from onenote_latex.tinta import Trazo, leer

con_latex = pytest.mark.skipif(
    not shutil.which("docker" if documento.en_github() else "pdflatex"), reason="necesita pdflatex"
)
TINTA = tuple(leer(inkml(formula(0, 0))))
MATRIZ = r"\left| \begin{array}{cc} a & b \\\partial & \rho \end{array} \right|"


@pytest.mark.parametrize("bien", [r"\frac{a}{b}=\oint B\,dl", MATRIZ, r"a\\b", r"\{ x \}", "x"])
def test_formulas_admitidas(bien):
    assert formula_valida(bien)


@pytest.mark.parametrize(
    "mal",
    [
        r"\input{C:/secreto}",
        r"\write18{dir}",
        r"\def\a{\a}\a",
        r"\csname input\endcsname",
        r"^^5cinput",
        r"\begin{verbatim}x\end{verbatim}",
        r"\begin{array}{c} a",
        r"\end{array}\begin{array}",
        r"\left( a",
        r"a } { b",
        r"{ a",
        "a $ b",
        "a % b",
        r"\@gobble",
        "",
    ],
)
def test_formulas_rechazadas(mal):
    assert not formula_valida(mal)


def test_escapa_el_texto():
    assert escapar("50% de $x_1$ \\input{a}") == r"50\% de \$x\_1\$ \textbackslash{}input\{a\}"


def test_se_marca_lo_dudoso_y_lo_que_no_se_puede_componer():
    assert not dudoso(Elemento("formula", "x", 0.95, TINTA))
    assert dudoso(Elemento("formula", "x", 0.5, TINTA))
    assert dudoso(Elemento("formula", r"\input{a}", 1.0, TINTA))
    assert not dudoso(Elemento("dibujo", "", 1.0, TINTA))


def pagina(*elementos):
    return [Bloque("P1", (Renglon(elementos, "a"),))]


def test_lo_peligroso_se_sustituye_por_la_tinta_original():
    tex = generar("Prueba", "", pagina(Elemento("formula", r"\input{secreto}", 1.0, TINTA)))
    assert "secreto" not in tex and "tikzpicture" in tex


@con_latex
def test_una_expresion_rota_no_impide_generar_el_pdf():
    # la doble potencia pasa la lista de órdenes, pero LaTeX no la acepta
    malas = pagina(Elemento("formula", "x^a^b", 1.0, TINTA), Elemento("formula", MATRIZ, 1.0, TINTA))
    buenas = sustituir_rotas(malas)
    assert [e.tipo for e in buenas[0].renglones[0].elementos] == ["dibujo", "formula"]
    assert compilar(generar("Prueba ñ", "28-12-2026", buenas)).startswith(b"%PDF")


def _ejecutar(cuerpo, carpeta):
    return documento._pdflatex(
        rf"\documentclass{{article}}\begin{{document}}{cuerpo}a\end{{document}}", carpeta
    )


@con_latex
def test_latex_no_ejecuta_programas(tmp_path):
    _ejecutar(r"\immediate\write18{echo x > hecho}", tmp_path)
    assert (tmp_path / "pagina.pdf").exists() and not (tmp_path / "hecho").exists()


@con_latex
def test_latex_no_lee_fuera_de_su_carpeta(tmp_path):
    if not documento.en_github():
        pytest.skip("MiKTeX no admite esta restricción; se comprueba en GitHub con TeX Live")
    (tmp_path / "secreto.tex").write_text("SENUELO")
    (tmp_path / "trabajo").mkdir()
    ruta = (tmp_path / "secreto.tex").as_posix()
    registro = _ejecutar(
        rf"\newread\f\openin\f={ruta} \ifeof\f\else\errmessage{{LEIDO}}\fi", tmp_path / "trabajo"
    )
    assert "LEIDO" not in registro


@con_latex
def test_un_bucle_infinito_se_corta(tmp_path, monkeypatch):
    monkeypatch.setattr(documento, "TIEMPO", 4)
    with pytest.raises(subprocess.TimeoutExpired):
        _ejecutar(r"\def\a{\a}\a ", tmp_path)


def test_latex_no_recibe_las_credenciales(tmp_path, monkeypatch):
    recibido = {}

    def falso(orden, **opciones):
        recibido.update(opciones["env"])
        return subprocess.CompletedProcess(orden, 0, b"", b"")

    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "SENUELO")
    monkeypatch.setattr(documento.subprocess, "run", falso)
    _ejecutar("", tmp_path)
    assert "SENUELO" not in recibido.values() and recibido["openin_any"] == "p"


def test_color_de_la_tinta():
    roja = tuple(leer(inkml(letra(0, 0), color="#E71225")))
    assert r"\color{tintaE71225}" in generar("t", "", pagina(Elemento("formula", "r", 1.0, roja)))


def test_parentesis_del_alto_de_su_contenido():
    assert agrandar(r"( \frac{a}{b} ) ^ 2 ( c )") == r"\left( \frac{a}{b} \right) ^ 2 ( c )"
    assert agrandar(r"[ \frac{a}{b} ) + \frac{( c}{d )}") == r"[ \frac{a}{b} ) + \frac{( c}{d )}"
    assert agrandar(r"\sqrt[3]{a}") == r"\sqrt[3]{a}"


def test_una_frase_poco_fiable_se_deja_como_tinta():
    tex = generar("t", "", pagina(Elemento("frase", "inventado", 0.2, TINTA)))
    assert "inventado" not in tex and "tikzpicture" in tex


def test_titulo_centrado_y_solo_lineas_entre_ejercicios():
    uno = documento.Bloque("D1", (documento.Renglon((documento.Elemento("formula", "x=1"),)),))
    dos = documento.Bloque("D2", (documento.Renglon((documento.Elemento("formula", "y=2"),)),))
    cuerpo = documento.generar("Día 1", "28/12/2026", [uno, dos]).split(r"\begin{document}")[1]
    assert r"\centering" in cuerpo and "recuadro" not in cuerpo
    assert cuerpo.count(r"\separador") == 1
    assert cuerpo.index("D1") < cuerpo.index(r"\separador") < cuerpo.index("D2")


def test_el_subindice_vuelve_dentro_de_la_raiz():
    from onenote_latex.documento import limpiar_formula

    assert limpiar_formula(r"\sqrt { v } _ { 0 } + 1") == r"\sqrt{v_ { 0 }} + 1"
    assert limpiar_formula(r"\sqrt { v + 1 } _ { 0 }") == r"\sqrt { v + 1 } _ { 0 }"


def test_el_exponente_corregido_va_mas_alto_que_el_tachado():
    assert subir_corregido(r"a^{\cancel{3}2}") == r"a^{\cancel{3}\,\masalto{2}}"
    assert subir_corregido(r"a^{2\cancel{3}}") == r"a^{\cancel{3}\,\masalto{2}}"
    assert subir_corregido(r"a_{\cancel{1}2}") == r"a_{\cancel{1}\,\masbajo{2}}"
    for igual in (r"r^{\cancel{2}}", r"e^{\cancel{2}x}", r"\cancel{3}2", r"x^{\cancel{a}b}"):
        assert subir_corregido(igual) == igual


def test_dos_expresiones_juntas_se_separan():
    assert separar_expresiones("z=t n=+u") == r"z=t \hueco n=+u"
    assert (
        separar_expresiones(r"\textcolor{tintaE71225}{z=t n=u}") == r"\textcolor{tintaE71225}{z=t \hueco n=u}"
    )
    assert separar_expresiones(r"u=x \; du=dx") == r"u=x \hueco du=dx"
    assert separar_expresiones(r"a=b c=d \; e=f") == r"a=b \hueco c=d \hueco e=f"
    for igual in (
        r"A=\int_{0}^{1} f(x)=1",
        r"A=\int_{0}^{1}t dt ds=\frac{1}{2}",
        r"\begin{cases}z=x \\ T=y\end{cases}",
        r"a=b \Rightarrow c=d",
        "A=(b c=d)",
        r"B 2\pi r=\mu_0 J A=\mu_0 J \pi r^2",
        r"i=J \cdot A=J \pi\rho^2=\sigma_1 E \pi\rho^2",
        r"B=(a-b) \textcolor{tintaE71225}{=c=d}",
    ):
        assert separar_expresiones(igual) == igual


def test_una_linea_no_se_corta_tras_el_primer_igual():
    assert atar_iguales("B=a+b=0") == r"B=\nobreak a+b=\nobreak 0"
    assert atar_iguales("E[Y|X=x]") == r"E[Y|X=\nobreak x]"
    assert atar_iguales(r"\frac{a=b}{c}") == r"\frac{a=b}{c}"


def renglones(*textos, apartado=""):
    return [Renglon((Elemento("formula", t, 1.0, TINTA),), apartado) for t in textos]


def test_los_renglones_seguidos_llenan_el_ancho():
    filas = (*renglones("a", "b"), *renglones("c", apartado="b"), *renglones("d"))
    cuerpo = generar("t", "", [Bloque("P1", filas)]).split(r"\begin{document}")[1]
    parrafos = [p for p in cuerpo.split(r"\par") if "displaystyle" in p]
    assert [p.count("displaystyle") for p in parrafos] == [2, 2]
    assert r"\apartado{b}" in parrafos[1]


@con_latex
def test_una_expresion_no_se_parte_si_cabe_en_una_linea(tmp_path):
    def lineas(*textos):
        (tmp_path / "p.pdf").write_bytes(compilar(generar("t", "", [Bloque("P", tuple(renglones(*textos)))])))
        subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", "p.pdf", "p.txt"], cwd=tmp_path, check=True)
        texto = (tmp_path / "p.txt").read_text("utf-8")
        return [linea.split() for linea in texto.splitlines() if "=" in linea]

    cadena = "=".join(["a+b+c+d"] * 4)
    # la segunda no cabe detrás de la primera: baja entera
    assert [linea.count("=") for linea in lineas(cadena, cadena)] == [3, 3]
    # las dos que el lector juntó tampoco se parten
    assert [linea.count("=") for linea in lineas(rf"{cadena} \; {cadena}")] == [3, 3]
    # más ancha que la hoja: se parte por donde la cortó el usuario
    assert [linea.count("=") for linea in lineas(cadena + "=", cadena)] == [4, 3]
    # y si no la cortó, tras la implicación
    larga = "a=" + "+".join(["b"] * 12)
    assert [linea.count("=") for linea in lineas(rf"{larga} \Rightarrow {larga}")] == [1, 1]


@con_latex
def test_las_lineas_normales_van_mas_juntas_que_las_altas(tmp_path):
    def lineas(texto):  # cuántas caben en la primera hoja, a una expresión por línea
        fila = "+".join([texto] * 8)
        bloque = Bloque("P", tuple(renglones(*[fila] * 60)))
        (tmp_path / "p.pdf").write_bytes(compilar(generar("t", "", [bloque])))
        subprocess.run(
            ["pdftotext", "-enc", "UTF-8", "-l", "1", "-layout", "p.pdf", "p.txt"], cwd=tmp_path, check=True
        )
        return (tmp_path / "p.txt").read_text("utf-8").count("+") / fila.count("+")

    normales, altas = lineas("a+b"), lineas(r"\frac{a}{b}+b")
    assert normales >= 36  # con la separación de las altas eran 32
    assert altas <= 22


@con_latex
def test_el_texto_pasa_de_linea_por_palabras_y_su_formula_no_se_parte(tmp_path):
    frases = [texto("palabra " * n + "$a+b+c+d=e+f+g+h$ sinvergüenza", 0, 4000) for n in range(6, 13)]
    for frase in frases:
        (tmp_path / "p.pdf").write_bytes(compilar(generar("t", "", [Bloque("P", (frase, frase))])))
        subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", "p.pdf", "p.txt"], cwd=tmp_path, check=True)
        lineas = (tmp_path / "p.txt").read_text("utf-8").splitlines()
        cuerpo = [linea for linea in lineas if "palabra" in linea or "=" in linea or "sinv" in linea]
        assert all(linea.count("+") % 6 == 0 for linea in cuerpo)
        assert "".join(cuerpo).count("sinvergüenza") == 2  # sin guiones
        assert len(cuerpo[0]) > 60  # la segunda empieza en la misma línea en que acaba la primera


def test_un_dibujo_empieza_linea_pero_una_mota_no():
    grande = Elemento("dibujo", "", 1.0, TINTA)
    x, y = TINTA[0].puntos[0]
    mota = Elemento("dibujo", "", 1.0, (replace(TINTA[0], puntos=((x, y), (x + 50, y))),))
    for dibujo, esperados in ((grande, 2), (mota, 1)):
        filas = (*renglones("a"), Renglon((dibujo,)), *renglones("b"))
        assert len(documento._parrafos(filas)) == esperados


@con_latex
def test_la_duda_va_al_margen_de_su_linea(tmp_path):
    filas = renglones("a", *["x=y"] * 40)
    filas[25] = Renglon((Elemento("formula", "z", 0.5, TINTA),))
    (tmp_path / "p.pdf").write_bytes(compilar(generar("t", "", [Bloque("P1", tuple(filas))])))
    subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", "p.pdf", "p.txt"], cwd=tmp_path, check=True)
    lineas = (tmp_path / "p.txt").read_text("utf-8").splitlines()
    marcada = [linea for linea in lineas if "?" in linea]
    assert len(marcada) == 1 and marcada[0].lstrip().startswith("?") and "z" in marcada[0]
    assert "x" in marcada[0].split("z")[0]  # la duda no estaba al principio de la línea
    # así la reconoce la app para quitarla al exportar (`app/src/limpio.ts`)
    flujos = re.findall(rb"stream\r?\n(.*?)endstream", (tmp_path / "p.pdf").read_bytes(), re.S)
    contenido = b"".join(zlib.decompress(f) for f in flujos if f[:1] == b"\x78")
    assert len(re.findall(rb"0\.9 0\.45 0 rg 0\.9 0\.45 0 RG\s[^?]*\(\?\)\]TJ\s0 g 0 G", contenido)) == 1


def texto(linea, y, hasta, *, desde=0, tipo="frase"):
    """Una línea del papel: letras de 200 de alto entre esas dos x."""
    trazos = tuple(replace(TINTA[0], puntos=((x, y), (x + 150, y + 200))) for x in range(desde, hasta, 250))
    return Renglon((Elemento(tipo, linea, 1.0, trazos),))


def parrafos(*filas):
    return [" / ".join(e.texto for e in p.elementos) for p in documento._parrafos(filas)]


ANCHA = "Una frase que ocupa todo el ancho"


@pytest.mark.parametrize(
    "siguiente, juntas",
    [
        (texto("sigue aquí abajo", 600, 4000), True),
        (texto("Otra frase distinta", 600, 4000), False),  # cabía detrás
        (texto("sigue tras un hueco", 1200, 4000), False),
        (texto("x=1", 600, 2000, tipo="formula"), False),
        (texto("x=1", 1200, 9000, tipo="formula"), True),  # no cabía
        (texto("Otra a la derecha", -600, 9000, desde=7000), True),
    ],
)
def test_el_texto_conserva_sus_parrafos(siguiente, juntas):
    filas = (texto(ANCHA, -600, 9000), texto("y acaba pronto.", 0, 4000), siguiente)
    assert len(parrafos(*filas)) == (1 if juntas else 2)


def test_una_frase_que_llega_al_borde_sigue_en_la_linea_de_abajo():
    assert len(parrafos(texto(ANCHA, 0, 9000), texto("Euler lo demostró", 600, 4000))) == 1


def test_lo_que_anuncia_una_formula_va_con_ella():
    ancha = texto("a=b", -1200, 9000, tipo="formula")
    formula_ = texto("x=1", 600, 2000, tipo="formula")
    assert len(parrafos(ancha, texto("Con el valor $z$:", 0, 4000), formula_)) == 1
    assert len(parrafos(ancha, texto("Luego converge", 0, 4000), formula_)) == 1  # una nota, no un texto


def test_una_nota_corta_no_se_corta():
    nota, larga = (Elemento("frase", t, 1.0, TINTA) for t in ("Con el valor $z$:", "a b c d e f"))
    assert documento._juntar([nota]).startswith(r"\unidad{Con el valor")
    assert documento._juntar([larga]) == "a b c d e f"


def test_un_dibujo_recortado_no_lleva_lo_de_fuera():
    dentro, fuera, cruza = (
        replace(TINTA[0], puntos=p)
        for p in (((0, 0), (1000, 1000)), ((3000, 0), (4000, 1000)), ((500, 500), (3500, 500)))
    )
    e = Elemento("dibujo", "", 1.0, (dentro, fuera, cruza), recorte=(0, 0, 1500, 1200))
    entero, cortado = (documento.grafico(x) for x in (replace(e, recorte=None), e))
    assert (entero.count(r"\draw"), cortado.count(r"\draw")) == (3, 2)
    assert r"\clip (0,0) rectangle (1.200,0.960);" in cortado and "clip" not in entero
    # si deja de ser un dibujo, el recorte no cuenta
    assert "clip" not in documento.grafico(replace(e, tipo="formula"))


@con_latex
def test_el_recorte_se_puede_componer():
    e = Elemento("dibujo", "", 1.0, TINTA, recorte=(0, 0, 300, 300))
    assert compilar(generar("t", "", [Bloque("P1", (Renglon((e,)),))]))


APILADAS = r"\begin{matrix}%s\end{matrix}"


def test_lineas_apiladas_con_su_llave():
    apiladas = APILADAS % r"a=\frac{1}{2}\\b"
    assert abrir_filas(apiladas + r"\}\Rightarrow c") == (
        r"\left." + APILADAS % r"a=\frac{1}{2}\\[6pt]b" + r"\right\}\Rightarrow c"
    )
    assert abrir_filas(r"\{" + APILADAS % "a") == r"\left\{" + APILADAS % "a" + r"\right."
    for igual in (
        r"\begin{cases}a\\b\end{cases}",
        r"\{a,b\}",
        MATRIZ,
        r"\begin{pmatrix}\frac{1}{2}\\b\end{pmatrix}",
    ):
        assert abrir_filas(igual) == igual


@con_latex
def test_se_componen_las_lineas_apiladas_y_lo_subrayado():
    textos = [
        ("formula", APILADAS % r"a=\frac{1}{2}\\b=\frac{3}{4}" + r"\}\Rightarrow c"),
        ("frase", r"\underline{Sí} $a_n$: \underline{uno $x^2$}"),
    ]
    bloques = [Bloque("1", tuple(Renglon((Elemento(t, x, 1.0, TINTA),)) for t, x in textos))]
    assert [e.tipo for b in sustituir_rotas(bloques) for r in b.renglones for e in r.elementos] == [
        "formula",
        "frase",
    ]
    assert r"\uline{Sí}" in generar("t", "f", bloques)


def test_un_titulo_de_otro_color_va_en_su_linea():
    def linea(tipo, texto):
        return Renglon((Elemento(tipo, texto, 1.0, TINTA, color="#000000"),))

    azul = r"\textcolor{tinta007AFF}{%s}"
    renglones = [
        linea("formula", "a=1"),
        linea("frase", azul % "Tema dos,"),
        linea("frase", azul % "sigue"),
        linea("formula", "b=2"),
        linea("frase", azul % "ojo" + " aquí"),
    ]
    juntos = [len(r.elementos) for r in documento._parrafos(renglones)]
    assert juntos == [1, 2, 2]


def test_una_frase_tachada_se_tacha_palabra_a_palabra():
    from onenote_latex.documento import _frase, frase_valida

    compuesta = _frase(r"Hola $\cancel{\text{uno dos}}$ y $x$")
    assert compuesta.count(r"\cancel") == 2
    assert frase_valida(r"$\cancel{\text{uno dos}}$")


def suelta(latex, x0, x1, y=0, **mas):
    """Una fórmula de letras de 200 de alto entre esas dos posiciones."""
    trazos = tuple(Trazo(((x, y), (x + 100, y + 200))) for x in (x0, x1 - 100))
    return Elemento("formula", latex, 1.0, trazos, **mas)


@pytest.mark.parametrize(
    ("a", "b", "desde", "hueco"),
    [
        ("q=1", "w=2", 1300, "1.1"),  # a letra y media
        ("q=1", "w=2", 2000, "3"),
        ("q=1", "w=2", 900, "1"),  # se pisan un poco
        (r"\cancel{q=1}", r"\cancel{w=2}", 1500, "0.4"),
        (r"\cancel{q=1}", r"\cancel{w=2}", 2500, "3"),
    ],
)
def test_el_espacio_entre_dos_formulas_es_como_el_de_la_hoja(a, b, desde, hueco):
    fila = (suelta(a, 0, 1000), suelta(b, desde, desde + 800))
    tex = generar("t", "", [Bloque("P", (Renglon(fila),))])
    assert rf"\huecode{{{hueco}}}" in tex.split(r"\begin{document}")[1]


def test_un_menos_lejos_de_lo_anterior_empieza_otra_expresion():
    for desde, seguidas in ((1300, True), (3000, False)):
        fila = (suelta("q=1", 0, 1000), suelta("-w=2", desde, desde + 800))
        tex = generar("t", "", [Bloque("P", (Renglon(fila),))])
        assert (r"\huecode" not in tex.split(r"\begin{document}")[1]) is seguidas


def test_lo_que_se_vuelve_a_leer_sigue_siendo_una_expresion():
    from onenote_latex.documento import unir_seguidas

    a, b = suelta(r"\cancel{q=1}", 0, 1000), suelta(r"\cancel{w=2}", 1400, 2000, otra="w=3")
    [una] = unir_seguidas([a, b])
    assert una.texto == r"\cancel{q=1\, w=2}"
    assert una.otra == r"\cancel{q=1}\, w=3"
    assert una.trazos == a.trazos + b.trazos
    lejos, debajo = suelta("w", 2500, 3000), suelta("w", 1200, 2000, y=900)
    for otra in (lejos, debajo, replace(b, revisado=True), replace(b, tipo="frase")):
        assert unir_seguidas([a, otra]) == (a, otra)
