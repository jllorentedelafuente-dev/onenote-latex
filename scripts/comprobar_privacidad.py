"""Impide que credenciales o apuntes reales entren en el repositorio.

Uso:
    python scripts/comprobar_privacidad.py              # lo preparado para el commit
    python scripts/comprobar_privacidad.py --historial  # todos los archivos y mensajes del historial
    python scripts/comprobar_privacidad.py --mensaje F  # el mensaje de un commit

En el PC del usuario compara además con sus datos reales: `privado/vigilar.txt` dice cuáles.

Solo usa la biblioteca estándar para que funcione sin instalar nada. Nunca
muestra el texto encontrado: solo el archivo, la línea y el tipo de problema.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

RAIZ = Path(__file__).resolve().parent.parent
MENSAJE = "mensaje.md"  # se revisa como si fuera un archivo
BINARIOS_PERMITIDOS = "scripts/binarios_permitidos.txt"

CARPETAS_PROHIBIDAS = {"privado", "openspec", ".claude", "modelos"}
# Solo pasa lo conocido. Lo demás se rechaza, aunque parezca inofensivo: un SVG puede ser una nota y un JSON,
# una transcripción.
EXTENSIONES = {".py", ".ts", ".css", ".html", ".md", ".toml", ".yml", ".sty"}
NOMBRES = {
    ".gitattributes", ".gitignore", ".npmrc", "requirements.lock", "package.json", "package-lock.json",
    "tsconfig.json", "requisitos-flujos.txt", "binarios_permitidos.txt",
    "pre-commit", "commit-msg", "pre-push",
}  # fmt: skip
LINEA_MAXIMA = 1000  # más larga no la escribe una persona: serían datos incrustados
TAMANO_MAXIMO = 1_000_000

PATRONES = {
    "token de GitHub": r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})",
    "token de Hugging Face": r"\bhf_[A-Za-z0-9]{30,}",
    "token web (JWT)": r"\beyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}",
    "credencial de Microsoft": r"\b(?:M\.[CR]\d{1,4}_[A-Za-z0-9_.!*$-]{20,}|EwB[A-Za-z0-9+/=]{60,})",
    "clave de AWS": r"\bAKIA[0-9A-Z]{16}\b",
    "clave privada": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "credencial asignada": (
        r"(?i)(?:refresh_token|access_token|client_secret|password|contrase(?:n|ñ)a|api_key)"
        r"[\"']?\s*[:=]\s*[\"'][^\"'\s]{16,}[\"']"
    ),
    "tinta de OneNote": r"<(?:\w+:)?ink\s[^>]*xmlns",
    "trazo": r"(?:-?\d+(?:\.\d+)? -?\d+(?:\.\d+)?(?: \d+)?\s*,\s*){8}",
    "archivo incrustado": r"data:[\w/+.-]+;base64,[A-Za-z0-9+/]|[A-Za-z0-9+/]{300}",
    "correo electrónico": (
        r"\b(?!noreply@)[A-Za-z0-9._%+-]+@(?!(?:[\w-]+\.)*(?:example\.(?:com|org)|invalid)\b)"
        r"(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}\b"
    ),
    "carpeta personal": r"(?i)\b[A-Z]:[\\/]+Users[\\/]+(?!<|usuario\b|runner)[\w.-]+",
}
PATRONES_COMPILADOS = {nombre: re.compile(patron) for nombre, patron in PATRONES.items()}


def git(*argumentos: str) -> bytes:
    return subprocess.run(["git", *argumentos], cwd=RAIZ, check=True, capture_output=True).stdout


def revisar(ruta: str, contenido: bytes, permitidos: set[str]) -> list[str]:
    """Devuelve los problemas de un archivo, sin incluir nunca su contenido."""
    camino = PurePosixPath(ruta)
    problemas = []
    if camino.parts[0].lower() in CARPETAS_PROHIBIDAS:
        problemas.append("carpeta privada")
    nombre = camino.name.lower()
    if nombre not in NOMBRES and camino.suffix.lower() not in EXTENSIONES and b"\0" not in contenido:
        problemas.append("tipo de archivo no admitido")
    if len(contenido) > TAMANO_MAXIMO:
        problemas.append("archivo demasiado grande")
    if b"\0" in contenido:
        if hashlib.sha256(contenido).hexdigest() not in permitidos:
            problemas.append(f"archivo binario no autorizado en {BINARIOS_PERMITIDOS}")
        return problemas
    texto = contenido.decode("utf-8", errors="replace")
    for numero, linea in enumerate(texto.splitlines(), 1):
        if len(linea) > LINEA_MAXIMA:
            problemas.append(f"línea {numero}: demasiado larga")
        for tipo, patron in PATRONES_COMPILADOS.items():
            if patron.search(linea):
                problemas.append(f"línea {numero}: posible {tipo}")
    return problemas


class DatosReales:
    """Lo que hay en la carpeta privada, para comprobar que no aparece en lo que se va a publicar.

    `privado/vigilar.txt` tiene una entrada por línea: `palabra X` (tal cual, sin distinguir mayúsculas),
    `carpetas RUTA` (los nombres de sus subcarpetas) o `textos PATRÓN` (todos los textos de esos JSON).
    """

    CORTO = 12  # un texto más corto, como «x = 1», puede coincidir por casualidad

    def __init__(self, privado: Path):
        self.palabras: set[str] = set()
        self.textos: set[str] = set()
        self.trozos: set[tuple[str, ...]] = set()  # palabras seguidas de una frase
        if not privado.is_dir():
            return  # en GitHub no hay nada privado con lo que comparar
        for linea in (privado / "vigilar.txt").read_text(encoding="utf-8").splitlines():
            clase, _, valor = linea.partition(" ")
            if clase == "palabra":
                self.palabras.add(valor.lower())
            elif clase == "carpetas":
                self.palabras |= {p.name.lower() for p in (privado / valor).iterdir() if p.is_dir()}
            elif clase == "textos":
                for archivo in privado.glob(valor):
                    self._recoger(json.loads(archivo.read_text(encoding="utf-8")))
        if not self.palabras or not self.textos:
            raise SystemExit("BLOQUEADO  privado/vigilar.txt no aporta datos con los que comparar")

    @staticmethod
    def _junto(texto: str) -> str:
        return re.sub(r"[\s{}$]|\\[,;!]", "", texto)

    @classmethod
    def _seguidas(cls, texto: str) -> set[tuple[str, ...]]:
        """Cada grupo de cuatro palabras seguidas, para reconocer una frase copiada a medias."""
        palabras = re.findall(r"(?<![\\\w])[^\W\d_]{2,}", texto.lower())
        return {tuple(palabras[i : i + 4]) for i in range(len(palabras) - 3)}

    def _recoger(self, dato: object) -> None:
        if isinstance(dato, dict):
            dato = list(dato.values())
        if isinstance(dato, list):
            for x in dato:
                self._recoger(x)
        elif isinstance(dato, str) and re.search(r"[=\\ ]", dato):
            self.trozos |= self._seguidas(dato)
            junto = self._junto(dato)
            if len(junto) >= self.CORTO:
                self.textos.add(junto)

    def en(self, ruta: str, contenido: bytes) -> list[str]:
        texto = f"{ruta}\n{contenido.decode('utf-8', errors='replace')}"
        minusculas, junto = texto.lower(), self._junto(texto)
        problemas = []
        if any(p in minusculas for p in self.palabras):
            problemas.append("contiene un nombre, título o identificador real")
        if any(t in junto for t in self.textos) or self.trozos & self._seguidas(texto):
            problemas.append("contiene un texto de las notas reales")
        return problemas


def leer_permitidos(contenido: bytes) -> set[str]:
    lineas = contenido.decode("utf-8").splitlines()
    return {linea.split()[0] for linea in lineas if linea.strip() and not linea.startswith("#")}


def archivos_preparados() -> list[tuple[str, bytes]]:
    # ACMRT: todo menos los borrados. Se lee el índice, que es lo que se guardará.
    nombres = git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMRT").split(b"\0")
    rutas = [n.decode("utf-8", errors="surrogateescape") for n in nombres if n]
    return [(ruta, git("show", f":{ruta}")) for ruta in rutas]


def archivos_del_historial() -> list[tuple[str, bytes]]:
    resultado = []
    for linea in git("-c", "core.quotepath=off", "rev-list", "--objects", "--all").splitlines():
        partes = linea.decode("utf-8", errors="surrogateescape").split(" ", 1)
        if len(partes) == 2 and git("cat-file", "-t", partes[0]).strip() == b"blob":
            resultado.append((partes[1], git("cat-file", "blob", partes[0])))
    return resultado


def mensajes_del_historial() -> list[tuple[str, bytes]]:
    commits = git("rev-list", "--all").decode().split()
    return [(MENSAJE, git("log", "-1", "--format=%B", c)) for c in commits]


def autores_no_anonimos() -> int:
    correos = set(git("log", "--all", "--format=%ae%n%ce").decode("utf-8").split())
    return sum(
        not c.endswith((".invalid", "@users.noreply.github.com", "noreply@github.com")) for c in correos
    )


def main() -> int:
    for salida in (sys.stdout, sys.stderr):
        salida.reconfigure(encoding="utf-8", errors="replace")
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("--historial", action="store_true")
    analizador.add_argument("--mensaje", type=Path)
    opciones = analizador.parse_args()

    lista = RAIZ / BINARIOS_PERMITIDOS
    permitidos = leer_permitidos(lista.read_bytes()) if lista.exists() else set()
    if opciones.mensaje:
        archivos = [(MENSAJE, opciones.mensaje.read_bytes())]
    elif opciones.historial:
        archivos = archivos_del_historial() + mensajes_del_historial()
    else:
        archivos = archivos_preparados()
    reales = DatosReales(RAIZ / "privado")

    fallos = [
        (ruta, p)
        for ruta, datos in archivos
        for p in [*revisar(ruta, datos, permitidos), *reales.en(ruta, datos)]
    ]
    if opciones.historial:
        if autores_no_anonimos():
            fallos.append(("(historial)", "hay commits con un correo personal"))
    else:
        correo = git("var", "GIT_AUTHOR_IDENT").decode("utf-8", errors="replace")
        if not re.search(r"<[^>]+(?:\.invalid|@users\.noreply\.github\.com)>", correo):
            fallos.append(("(commit)", "el autor usa un correo personal"))

    for ruta, problema in fallos:
        print(f"BLOQUEADO  {ruta.encode('ascii', 'backslashreplace').decode()}: {problema}", file=sys.stderr)
    print(f"Privacidad: {len(archivos)} archivos revisados, {len(fallos)} problemas.")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
