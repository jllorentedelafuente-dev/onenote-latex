"""Ensayo general: el programa entero con una cuenta inventada llena de señuelos.

    python tests/ensayo.py auditar [carpeta…]   # lo ejecuta y busca los señuelos donde no deben estar
    python tests/ensayo.py sin-credencial <programa>
    python tests/ensayo.py ejemplo <carpeta>    # guarda una biblioteca de muestra para la app

Un señuelo es un texto único puesto donde habría algo privado: títulos, notas, identificadores y
credenciales. Si aparece en la pantalla o en un archivo fuera de OneDrive, hay una vía de fuga.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from datetime import timedelta
from pathlib import Path

import requests
from cuadernos_inventados import cuaderno, tinta
from notas_inventadas import formula
from nube_falsa import Nota, Nube
from paginas_inventadas import Pagina, dos_columnas, sin_recuadros

from onenote_latex import __main__ as arranque
from onenote_latex import lector_claude, mejora
from onenote_latex.almacen import Carpeta
from onenote_latex.claude import Claude, ErrorClaude
from onenote_latex.cola import Sincronizacion
from onenote_latex.graph import ClienteGraph
from onenote_latex.lector_claude import Ejercicio
from onenote_latex.registro import protegido
from onenote_latex.tinta import leer as leer_tinta

SENUELO = "zorro" + str(7391 * 13)  # calculado: así no se confunde con este mismo archivo
SIMULADO = Path(__file__).with_name("claude_simulado.py")
LEER = lector_claude.leer


def _limite() -> dict:
    ventanas = {v: {"utilization": 0.1, "resetsAt": 2_000_000_000} for v in ("five_hour", "seven_day")}
    info = {"status": "allowed", "overageStatus": "rejected", "isUsingOverage": False}
    return {"type": "rate_limit_event", "rate_limit_info": info | {"unifiedWindows": ventanas}}


def _contestar(paginas: Sequence[Pagina], ejercicios: Sequence[Ejercicio]) -> str:
    """Lo que se sabe escrito en la página a la que pertenece esa tinta."""
    tinta = {t for e in ejercicios for f in e for p in f for t in p.trazos}
    suya = next((p for p in paginas if tinta <= set(leer_tinta(p.inkml))), None)
    if suya:
        return suya.respuesta(ejercicios)
    piezas = sum(len(f) for e in ejercicios for f in e)  # la de GoodNotes, con una sola expresión
    return f"1|{','.join(map(str, range(1, piezas + 1)))}|f|q=8"


def cuenta_con_senuelos() -> tuple[Nube, list[Pagina]]:
    buena, texto, mala = dos_columnas(), sin_recuadros(), Pagina()
    texto.expresiones[0].texto = f"{SENUELO}escrito para $x=2$"
    mala.expresion("y=x+1", 0, 0, r"\input{/etc/passwd}")
    mala.expresion("z=3", 0, 1200, rf"\write18{{echo {SENUELO}orden}}")
    tecleado = (
        f'<html><body><div style="position:absolute;left:48px;top:900px"><p>{SENUELO}tecleado</p>'
        f'<img src="https://ajena.example.com/{SENUELO}" width="9" height="9"/></div></body></html>'
    )
    s = f"{SENUELO}-seccion"
    notas = {
        "buena": Nota("Dos columnas", s, buena.inkml),
        "texto": Nota("Frases", s, texto.inkml, tecleado.encode()),
        "mala": Nota("LaTeX malicioso", s, mala.inkml),
        "rota": Nota("Tinta rota", s, f"<ink>{SENUELO}".encode()),
        "caida": Nota("Fallo de Microsoft", s, estado=500),
        "vacia": Nota("Sin tinta", s),
    }
    for i, n in notas.items():
        n.titulo = f"{SENUELO}titulo {n.titulo}"
        notas[i] = n
    nube = Nube(
        {s: (f"{SENUELO}cuaderno", f"{SENUELO}grupo", f"{SENUELO}nombre")},
        {f"{SENUELO}-{i}": n for i, n in notas.items()},
    )
    escrito = cuaderno({1: tinta(formula(0, 0))}, id_=f"{SENUELO}id", titulo=f"{SENUELO}interno")
    nube.archivos |= {
        f"goodnotes/{SENUELO}carpeta/{SENUELO}titulo GoodNotes.goodnotes": escrito,
        f"goodnotes/{SENUELO}roto.goodnotes": f"{SENUELO}".encode(),
    }
    nube.permiso, nube.credencial_nueva = f"{SENUELO}permiso", f"{SENUELO}nueva"
    return nube, [buena, texto, mala]


def correr(onedrive: Path) -> int:
    """Lo mismo que `python -m onenote_latex` en GitHub, con la nube y Claude inventados."""
    nube, paginas = cuenta_con_senuelos()
    vieja = time.time() - 30 * 86400  # obliga a renovar la autorización
    os.environ["MICROSOFT_CREDENCIAL"] = json.dumps({"credencial": f"{SENUELO}microsoft", "desde": vieja})
    os.environ["CLAUDE_CREDENCIAL"] = f"{SENUELO}claude"
    os.environ["GITHUB_CREDENCIAL"] = f"{SENUELO}github"
    os.environ |= {"MICROSOFT_APLICACION": "inventada", "CLAUDE_PROGRAMA": "simulado", "LIMITE_PAGINAS": "0"}
    requests.Session = lambda: nube
    with tempfile.TemporaryDirectory() as claude:
        carpeta = Path(claude)

        def leer(ejercicios, *resto):
            final = {"type": "result", "subtype": "success", "is_error": False}
            final["result"] = _contestar(paginas, ejercicios)
            (carpeta / "guion.json").write_text(json.dumps([[_limite(), final]]), encoding="utf-8")
            return LEER(ejercicios, *resto)

        lector_claude.leer = leer
        orden = [sys.executable, str(SIMULADO), claude]
        arranque.Claude = lambda _, credencial: Claude(orden, credencial)
        arranque.ClienteGraph = lambda permiso: ClienteGraph(permiso, dormir=lambda _: None)
        inicio = time.monotonic()
        codigo = protegido(arranque.sincronizar)
        segundos = time.monotonic() - inicio
        vistos = [json.loads(v.read_text(encoding="utf-8")) for v in carpeta.glob("visto*.json")]
    disco = Carpeta(onedrive)
    for ruta, datos in nube.archivos.items():
        if not ruta.startswith("goodnotes/"):  # eso lo pone GoodNotes, con sus nombres
            disco.escribir(ruta, datos)
    # lo que recibió el lector: su credencial y nada de Microsoft, de GitHub ni de los títulos
    entorno = [json.dumps(v["entorno"]) for v in vistos]
    resumen = {
        "codigo": codigo,
        "segundos": segundos,
        "lector_solo_ve_lo_suyo": bool(vistos)
        and all(f"{SENUELO}claude" in e and e.count(SENUELO) == 1 for e in entorno)
        and not any(SENUELO in json.dumps([v["orden"], v["entrada"], v["archivos"]]) for v in vistos),
        "servidores_ajenos": len(nube.ajenas),
        "ilegibles": json.loads(nube.archivos["estado.json"])["cuadernos_ilegibles"],
    }
    (onedrive / "resumen.json").write_text(json.dumps(resumen), encoding="utf-8")
    return 0


def _formas() -> list[bytes]:
    """El señuelo tal cual y como quedaría al codificarlo."""
    b64 = [base64.b64encode(b"\0" * k + SENUELO.encode())[k + (k > 0) : -4] for k in range(3)]
    return [SENUELO.encode(), SENUELO.encode("utf-16-le"), SENUELO.encode().hex().encode(), *b64]


def archivos_con_senuelos(carpetas: Sequence[Path], menos: Path | None = None) -> int:
    formas, malos = _formas(), 0
    for carpeta in carpetas:
        for raiz, dentro, nombres in os.walk(carpeta):
            dentro[:] = [x for x in dentro if Path(raiz, x) != menos]  # el OneDrive inventado
            for nombre in nombres:
                archivo = Path(raiz, nombre)
                try:
                    if archivo.is_symlink() or not archivo.is_file() or archivo.stat().st_size > 50_000_000:
                        continue
                    datos = archivo.read_bytes()
                except OSError:
                    continue
                if any(f in datos or f in nombre.encode() for f in formas):
                    malos += 1
                    print("Señuelo en", str(archivo).replace(SENUELO, "…"))
    return malos


def auditar(carpetas: Sequence[Path]) -> int:
    """Devuelve 0 si no hay fugas. Enseña la salida del programa tal cual: es lo que vería cualquiera."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        onedrive = Path(d) / "onedrive"
        onedrive.mkdir()
        temporal = Path(d) / "temporal"
        temporal.mkdir()
        sitios = dict.fromkeys(("TMPDIR", "TEMP", "TMP"), str(temporal))
        entorno = {k: v for k, v in os.environ.items() if k != "PYTEST_CURRENT_TEST"} | sitios
        entorno["PYTHONIOENCODING"] = "utf-8"
        orden = [sys.executable, __file__, "correr", str(onedrive)]
        r = subprocess.run(orden, capture_output=True, env=entorno, check=False)
        salida = r.stdout + r.stderr
        limpia = r.returncode == 0 and not any(f in salida for f in _formas())
        if limpia:
            print("--- salida del programa", salida.decode("utf-8", "replace").strip(), "---", sep="\n")
        resumen = json.loads((onedrive / "resumen.json").read_text(encoding="utf-8")) if limpia else {}
        indice = json.loads((onedrive / "indice.json").read_text(encoding="utf-8")) if limpia else {}
        paginas = {p["titulo"].split(" ", 1)[1]: p for p in indice.get("paginas", [])}
        pdf = {t: _texto(onedrive, p) for t, p in paginas.items() if p["version"]}
        pruebas = {
            "nada privado en pantalla": limpia,
            "nada privado en archivos temporales": archivos_con_senuelos([temporal]) == 0,
            "nada privado en las demás carpetas": archivos_con_senuelos(carpetas, Path(d)) == 0,
            "los señuelos sí llegan a OneDrive": SENUELO in json.dumps(indice),
            "el lector solo recibe tinta y su credencial": resumen.get("lector_solo_ve_lo_suyo") is True,
            "ninguna conexión a otros servidores": resumen.get("servidores_ajenos") == 0,
            "las páginas buenas se convierten": {"Dos columnas", "Frases", "GoodNotes"} <= set(pdf),
            "el PDF contiene lo escrito": "P9" in pdf.get("Dos columnas", "")
            and SENUELO in pdf.get("Frases", ""),
            "el cuaderno de GoodNotes dañado se cuenta": resumen.get("ilegibles") == 1,
            "el LaTeX malicioso no se ejecuta ni lee archivos": "LaTeX malicioso" in pdf
            and "root:" not in pdf["LaTeX malicioso"]
            and SENUELO + "orden" not in pdf["LaTeX malicioso"],
            "las páginas con fallos quedan pendientes": all(
                paginas.get(t, {}).get("estado") == "pendiente" for t in ("Tinta rota", "Fallo de Microsoft")
            ),
        }
        for prueba, bien in pruebas.items():
            print("BIEN " if bien else "MAL  ", prueba)
        if resumen and pdf:
            print(f"Tiempo por página convertida: {resumen['segundos'] / len(pdf):.1f} s")
    return 0 if all(pruebas.values()) else 1


def sin_credencial(programa: str) -> int:
    """El Claude Code de verdad, con una credencial inventada: debe fallar sin decir nada."""
    try:
        Claude([programa], f"{SENUELO}claude").preguntar("Responde: ok", [], "ok", "haiku")
    except ErrorClaude:
        print("BIEN  Claude Code arranca y sin credencial válida no lee")
        return 0
    return 1


def _texto(onedrive: Path, p: dict) -> str:
    pdf = onedrive / f"paginas/{p['id']}/{p['version']}/pagina.pdf"
    r = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"], capture_output=True, check=True)
    return r.stdout.decode()


def ejemplo(destino: Path) -> int:
    """Una biblioteca de muestra, hecha con el programa de verdad y páginas inventadas."""
    buena, frases, borrada = dos_columnas(), sin_recuadros(), Pagina()
    borrada.expresion("a+b=c", 0, 0)
    nube = Nube(
        {
            "s1": ("Física", "Primer curso", "Mecánica"),
            "s2": ("Física", "Primer curso", "Óptica"),
            "s3": ("Matemáticas", "", "Análisis"),
        },
        {
            "1": Nota("Práctica con recuadros", "s1", buena.inkml),
            "2": Nota("Apuntes sin recuadros", "s1", frases.inkml, hace=timedelta(days=9)),
            "3": Nota("Lentes", "s2", hace=timedelta(days=12)),
            "4": Nota("Límites", "s3", hace=timedelta(minutes=5), inkml=frases.inkml),
            "5": Nota("Nota borrada", "s3", borrada.inkml, hace=timedelta(days=30)),
        },
    )
    requests.Session = lambda: nube
    disco = Carpeta(destino)

    class Simulado:
        """La segunda lectura cambia una letra, para que haya algo que revisar."""

        def __init__(self) -> None:
            self.vez = 0

        def preguntar(self, *_) -> str:
            self.vez += 1
            texto = self.respuesta
            return texto.replace("x=4", "x=9").replace("z=y+3", "z=y+5") if self.vez % 2 else texto

    claude = Simulado()

    def leer(ejercicios):
        claude.respuesta = _contestar([buena, frases, borrada], ejercicios)
        return LEER(ejercicios, claude)

    aprende = mejora.Mejora(disco, claude)
    for vez in range(2):
        s = Sincronizacion(
            ClienteGraph(nube.permiso),
            disco,
            leer,
            time.time,
            mejora=aprende,
            uso=lambda: {"five_hour": 0.12, "seven_day": 0.05},
        )
        s.ejecutar()
        if vez == 0:
            del nube.notas["5"]
    return 0


def main(argumentos: list[str]) -> int:
    match argumentos:
        case ["correr", carpeta]:
            return correr(Path(carpeta))
        case ["auditar", *carpetas]:
            return auditar([Path(c) for c in carpetas])
        case ["sin-credencial", programa]:
            return sin_credencial(programa)
        case ["ejemplo", carpeta]:
            return ejemplo(Path(carpeta))
    print("Uso: python tests/ensayo.py auditar [carpeta…] | sin-credencial <programa> | ejemplo <carpeta>")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
