"""Puerta A: comprueba que Microsoft entrega la tinta manuscrita de OneNote.

Ejecutar en una terminal propia. El permiso temporal se escribe sin mostrarse y
no se guarda. Las respuestas se guardan solo en privado/, excluida de git.
En pantalla solo aparecen recuentos.
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

import requests

from onenote_latex.graph import ClienteGraph, ErrorGraph

PRIVADO = Path(__file__).resolve().parents[2] / "privado"
TRAZO = re.compile(rb"<(?:\w+:)?trace[\s>]")
PUNTOS = re.compile(rb"<(?:\w+:)?trace(?:\s[^>]*)?>([^<]*)<")


def normalizar(texto: str) -> str:
    return unicodedata.normalize("NFC", texto).casefold().strip()


def comparar_con_anterior(pagina: dict, tinta: bytes, destino: Path) -> None:
    """Indica si Microsoft actualiza la fecha de la página cuando cambia su tinta."""
    registro = destino / "anterior.json"
    actual = {
        "id": pagina["id"],
        "fecha": pagina["lastModifiedDateTime"],
        "trazos": sorted(hashlib.sha256(t).hexdigest() for t in PUNTOS.findall(tinta)),
    }
    if registro.exists():
        anterior = json.loads(registro.read_text(encoding="utf-8"))
        if anterior["id"] == actual["id"]:
            comunes = len(set(anterior["trazos"]) & set(actual["trazos"]))
            print(
                f"Desde la vez anterior: {len(actual['trazos']) - comunes} trazos nuevos o movidos, "
                f"{len(anterior['trazos']) - comunes} que ya no están"
            )
            print(f"¿Cambió la fecha de la página?: {'sí' if anterior['fecha'] != actual['fecha'] else 'NO'}")
    registro.write_text(json.dumps(actual), encoding="utf-8")


def limpiar_permiso(pegado: str) -> str:
    """Quita lo que se cuela al copiar: espacios, saltos de línea, comillas y «Bearer»."""
    return re.sub(r"\s+", "", pegado.strip().strip("\"'").removeprefix("Bearer "))


def problema_del_permiso(permiso: str) -> str | None:
    """Explica por qué no parece un permiso, sin mostrar nunca su contenido."""
    if not permiso:
        return "No se ha pegado nada."
    if not permiso.isprintable():
        return "El pegado no ha funcionado. Pega con el botón derecho del ratón en vez de Ctrl+V."
    if len(permiso) < 200 or not permiso.isascii():
        return f"Eso no parece el permiso: tiene {len(permiso)} caracteres y debería tener muchos más."
    return None


def main() -> int:
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("titulo", help="título de la página de prueba")
    analizador.add_argument("--carpeta", default="puerta_a", help="subcarpeta de privado/ donde guardar")
    opciones = analizador.parse_args()
    if not re.fullmatch(r"[a-z0-9_]+", opciones.carpeta):
        analizador.error("la carpeta solo admite minúsculas, números y _")
    titulo = normalizar(opciones.titulo)
    destino = PRIVADO / opciones.carpeta

    permiso = limpiar_permiso(getpass.getpass("Pega el permiso temporal (no se verá) y pulsa Intro: "))
    if problema := problema_del_permiso(permiso):
        print(problema)
        return 1
    print(f"Permiso recibido: {len(permiso)} caracteres.")
    cliente = ClienteGraph(permiso)
    destino.mkdir(parents=True, exist_ok=True)
    try:
        secciones = list(cliente.secciones())
        paginas, ilegibles = [], 0
        for i, seccion in enumerate(secciones, 1):
            print(f"\rLeyendo secciones: {i}/{len(secciones)}", end="", flush=True)
            try:
                paginas += [{**p, "seccion": seccion} for p in cliente.paginas(seccion["id"])]
            except ErrorGraph as error:
                if error.estado == 401:
                    raise
                ilegibles += 1
        cuadernos = {(s.get("parentNotebook") or {}).get("id") for s in secciones}
        print(f"\nCuadernos: {len(cuadernos)}  Secciones: {len(secciones)}  Páginas: {len(paginas)}")
        print(f"Secciones que no se pudieron leer: {ilegibles}")
        (destino / "listado.json").write_text(
            json.dumps(paginas, ensure_ascii=False, indent=1), encoding="utf-8"
        )

        candidatas = [p for p in paginas if normalizar(p.get("title") or "") == titulo]
        if not candidatas:
            print("No hay ninguna página con ese título. Comprueba que OneNote ha sincronizado.")
            return 1
        elegida = max(candidatas, key=lambda p: p["lastModifiedDateTime"])
        respuesta, contenido = cliente.contenido(elegida["id"])
    except ErrorGraph as error:
        print(f"\n{error}.")
        if error.estado in (401, 403):
            print("El permiso ha caducado o no incluye Notes.Read. Copia uno nuevo.")
        return 1
    except requests.RequestException:
        print("\nNo se pudo conectar con Microsoft.")
        return 1

    comparar_con_anterior(elegida, contenido.inkml or b"", destino)
    (destino / "respuesta.bin").write_bytes(respuesta.cuerpo)
    (destino / "respuesta_tipo.txt").write_text(respuesta.tipo, encoding="utf-8")
    (destino / "pagina.html").write_bytes(contenido.html)
    trazos = len(TRAZO.findall(contenido.inkml or b""))
    if contenido.inkml:
        (destino / "tinta.inkml").write_bytes(contenido.inkml)
    print(f"Peticiones: {cliente.peticiones}  Esperas por límite: {cliente.esperas}")
    print(f"Trazos de tinta recibidos: {trazos}")
    print("RESULTADO: hay tinta." if trazos else "RESULTADO: Microsoft no ha enviado tinta.")
    return 0 if trazos else 1


if __name__ == "__main__":
    sys.exit(main())
